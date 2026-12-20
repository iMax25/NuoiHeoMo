from datetime import UTC, datetime, timedelta
from io import BytesIO

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.timezone import business_today
from app.modules.buyer.alerts_service import AlertEscalationService
from app.modules.buyer.models import ExportLog
from app.shared.models import Department
from tests.conftest import backdate_buyer_next_action, login_headers


def test_alert_4_level_escalation_no_ownership_mutation_and_no_action_reason(
    client: TestClient, db_session: Session
) -> None:
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    director = login_headers(client, "director@vietdelta.com.vn")

    buyer = client.post(
        "/api/v1/buyers",
        json={"legal_name": "Escalation Test GmbH", "country_code": "DE", "buyer_source": "alibaba"},
        headers=sales_a1,
    ).json()
    buyer_id = buyer["id"]
    original_owner_id = buyer["owner_user_id"]
    original_dept_id = buyer["department_id"]

    # Create Next Action and backdate to overdue -> alert is created at sales_rep level
    na_resp = client.post(
        f"/api/v1/buyers/{buyer_id}/next-actions",
        json={"action_description": "Gửi mẫu hợp đồng", "due_date": business_today().isoformat()},
        headers=sales_a1,
    )
    assert na_resp.status_code == 201
    backdate_buyer_next_action(db_session, na_resp.json()["id"], business_today() - timedelta(days=1))

    # Sweep 1 (now): alert already exists idempotently at sales_rep level (no duplicate created)
    now = datetime.now(UTC)
    s1 = AlertEscalationService.run_sweep(db_session, now_utc=now)
    assert s1["created_alerts"] == 0

    sales_alerts = client.get("/api/v1/alerts?alert_type=next_action_overdue", headers=sales_a1).json()
    assert len(sales_alerts) == 1
    alert_id = sales_alerts[0]["id"]
    assert sales_alerts[0]["current_level"] == "sales_rep"

    # Sweep 2 (+3 days): escalates sales_rep -> dept_manager
    s2 = AlertEscalationService.run_sweep(db_session, now_utc=now + timedelta(days=3))
    assert s2["escalated_alerts"] >= 1

    # Sweep 3 (+10 days): escalates dept_manager -> group_manager
    s3 = AlertEscalationService.run_sweep(db_session, now_utc=now + timedelta(days=10))
    assert s3["escalated_alerts"] >= 1

    # Sweep 4 (+20 days): escalates group_manager -> director
    s4 = AlertEscalationService.run_sweep(db_session, now_utc=now + timedelta(days=20))
    assert s4["escalated_alerts"] >= 1

    history = client.get(f"/api/v1/alerts/{alert_id}/history", headers=director).json()
    levels = [h["to_level"] for h in history]
    assert levels == ["sales_rep", "dept_manager", "group_manager", "director"]

    # CRITICAL (Rule XXI): Buyer owner & department MUST remain 100% untouched!
    buyer_after = client.get(f"/api/v1/buyers/{buyer_id}", headers=mgr_a1).json()
    assert buyer_after["owner_user_id"] == original_owner_id
    assert buyer_after["department_id"] == original_dept_id

    # Updating status to no_action_required WITHOUT reason -> 422
    bad_update = client.patch(
        f"/api/v1/alerts/{alert_id}/status",
        json={"status": "no_action_required"},
        headers=director,
    )
    assert bad_update.status_code == 422
    assert bad_update.json()["error"]["code"] == "REASON_REQUIRED_FOR_NO_ACTION"

    # With reason -> 200
    ok_update = client.patch(
        f"/api/v1/alerts/{alert_id}/status",
        json={
            "status": "no_action_required",
            "resolution_reason": "Khách hàng nghỉ lễ châu Âu, đã thống nhất xử lý vào tuần sau",
        },
        headers=director,
    )
    assert ok_update.status_code == 200
    assert ok_update.json()["status"] == "no_action_required"


def test_four_role_dashboards_six_reports_and_excel_pdf_exports(
    client: TestClient, db_session: Session
) -> None:
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    sales_a3 = login_headers(client, "sales3@vietdelta.com.vn")
    group_a = login_headers(client, "group.a@vietdelta.com.vn")
    director = login_headers(client, "director@vietdelta.com.vn")

    dept_b1 = db_session.scalar(select(Department).where(Department.code == "B1"))
    assert dept_b1 is not None

    # Seed Buyers across A1, A3, and B1
    client.post(
        "/api/v1/buyers",
        json={"legal_name": "A1 Dashboard Buyer", "country_code": "DE", "buyer_source": "alibaba"},
        headers=sales_a1,
    )
    client.post(
        "/api/v1/buyers",
        json={"legal_name": "A3 Dashboard Buyer", "country_code": "US", "buyer_source": "tradesparq"},
        headers=sales_a3,
    )
    client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "B1 Dashboard Buyer",
            "country_code": "JP",
            "buyer_source": "google_search",
            "department_id": str(dept_b1.id),
            "leave_unassigned": True,
        },
        headers=director,
    )

    # 1. Unified Dashboard RBAC & Scope checks (legacy separate endpoints removed -> 404)
    assert client.get("/api/v1/dashboard/dept_manager", headers=sales_a1).status_code == 404
    assert client.get("/api/v1/dashboard/auto", headers=sales_a1).status_code == 404
    assert client.get("/api/v1/opportunity-dashboard/auto", headers=director).status_code == 404

    it_admin = login_headers(client, "it.admin@vietdelta.com.vn")
    assert client.get("/api/v1/dashboard/unified", headers=it_admin).status_code == 403

    u_sales = client.get("/api/v1/dashboard/unified", headers=sales_a1).json()
    assert u_sales["view"] == "sales_rep"
    assert u_sales["buyer"]["view"] == "sales_rep"
    assert u_sales["buyer"]["kpis"]["total_my_buyers"] == 1
    assert u_sales["opportunity"]["view"] == "sales_rep"

    u_mgr = client.get("/api/v1/dashboard/unified", headers=mgr_a1).json()
    assert u_mgr["view"] == "dept_manager"
    assert u_mgr["buyer"]["buyer_metrics"]["total_buyers"] == 1
    assert u_mgr["opportunity"]["view"] == "dept_manager"

    u_group = client.get("/api/v1/dashboard/unified", headers=group_a).json()
    assert u_group["view"] == "group_manager"
    assert u_group["buyer"]["summary"]["total_buyers"] == 2
    assert len(u_group["buyer"]["department_comparison"]) == 7  # A1..A7 only

    u_dir = client.get("/api/v1/dashboard/unified", headers=director).json()
    assert u_dir["view"] == "director"
    assert u_dir["buyer"]["company_summary"]["total_buyers"] == 3
    assert len(u_dir["buyer"]["group_comparison"]) == 2
    assert len(u_dir["buyer"]["department_comparison"]) == 14
    assert len(u_dir["cross_module"]["group_cross_comparison"]) == 2

    # 2. All 6 report groups work with period comparison and strict scope
    for rtype in (
        "buyer_database",
        "buyer_development",
        "buyer_ownership",
        "buyer_potential",
        "customer_retention",
        "buyer_performance",
    ):
        r_dir = client.get(f"/api/v1/reports/{rtype}?period=this_month&compare_previous=true", headers=director)
        assert r_dir.status_code == 200, f"{rtype}: {r_dir.text}"
        r_mgr = client.get(f"/api/v1/reports/{rtype}?period=this_month&compare_previous=true", headers=mgr_a1)
        assert r_mgr.status_code == 200
        if rtype == "buyer_database":
            assert r_dir.json()["metrics"]["total_buyers"] == 3
            assert r_mgr.json()["metrics"]["total_buyers"] == 1

    # 3. Export Reports as Excel (.xlsx) and PDF (.pdf) + Export Logs
    # Sales rep blocked from report export by default policy
    assert (
        client.post(
            "/api/v1/reports/buyer_database/export",
            json={"file_format": "xlsx", "period": "this_month"},
            headers=sales_a1,
        ).status_code
        == 403
    )

    xlsx_resp = client.post(
        "/api/v1/reports/buyer_database/export",
        json={"file_format": "xlsx", "period": "this_month"},
        headers=director,
    )
    assert xlsx_resp.status_code == 200
    wb = load_workbook(filename=BytesIO(xlsx_resp.content))
    assert wb.active is not None

    pdf_resp = client.post(
        "/api/v1/reports/buyer_development/export",
        json={"file_format": "pdf", "period": "this_month"},
        headers=mgr_a1,
    )
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert pdf_resp.content.startswith(b"%PDF-")

    # Both exports recorded in export_logs
    logs = db_session.scalars(select(ExportLog)).all()
    assert len(logs) == 2
    assert {log.file_format for log in logs} == {"xlsx", "pdf"}
