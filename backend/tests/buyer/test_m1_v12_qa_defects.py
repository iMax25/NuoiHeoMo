"""Regression tests covering Module 1 v1.2 QA Audit Defects DEF-01 through DEF-09."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.timezone import business_today
from app.modules.buyer.alerts_service import AlertEscalationService
from app.modules.buyer.models import Alert, Buyer
from app.modules.buyer.service import _strip_vietnamese_accents
from app.shared.models import Department, ProductGroup, User
from tests.conftest import backdate_buyer_next_action, login_headers


def test_def01_and_def03_sales_rep_report_isolation_multicriteria_kpi_and_no_50_cap(
    client: TestClient, db_session: Session
) -> None:
    """
    DEF-01: sales_rep must NOT see same-department peers' orders, profits, or churn risks
            in customer_retention and buyer_performance reports.
    DEF-03: Reports support multi-criteria filtering, period date filtering, 3-tier KPI metrics,
            and do NOT truncate buyer_performance rows at 50.
    """
    director = login_headers(client, "director@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    it_admin = login_headers(client, "it.admin@vietdelta.com.vn")

    dept_a1 = db_session.scalar(select(Department).where(Department.code == "A1"))
    pg = db_session.scalar(select(ProductGroup).where(ProductGroup.is_active.is_(True)))
    sales1_user = db_session.scalar(select(User).where(User.email == "sales1@vietdelta.com.vn"))
    assert dept_a1 and pg and sales1_user

    # Create a second sales rep in Department A1
    rep2_resp = client.post(
        "/api/v1/users",
        json={
            "email": "peer.a1.def01@vietdelta.com.vn",
            "full_name": "Peer A1 Sales",
            "role": "sales_rep",
            "department_id": str(dept_a1.id),
            "password": "Password@2026",
        },
        headers=it_admin,
    )
    assert rep2_resp.status_code == 201
    sales_peer = login_headers(client, "peer.a1.def01@vietdelta.com.vn", "Password@2026")

    # sales1 creates 1 Buyer in DE (alibaba), peer creates 1 Buyer in JP (google_search)
    b1 = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Sales1 Own Buyer GmbH",
            "country_code": "DE",
            "buyer_source": "alibaba",
            "product_group_ids": [str(pg.id)],
        },
        headers=sales_a1,
    ).json()
    b_peer = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Peer Own Buyer KK",
            "country_code": "JP",
            "buyer_source": "google_search",
            "product_group_ids": [str(pg.id)],
        },
        headers=sales_peer,
    ).json()

    today = business_today()
    old_churn_date = today - timedelta(days=220)

    # Create a confirmed order for peer's buyer dated 220 days ago (triggers churn risk) and one today
    for order_buyer_id, hdrs, conf_date, rev, pcost, ecost in [
        (b1["id"], sales_a1, today, "10000.0000", "7000.0000", "500.0000"),  # profit 2500
        (b_peer["id"], sales_peer, old_churn_date, "20000.0000", "10000.0000", "1000.0000"),  # profit 9000 (old)
        (b_peer["id"], sales_peer, today, "30000.0000", "20000.0000", "1000.0000"),  # profit 9000 (today)
    ]:
        ord_resp = client.post(
            "/api/v1/export-orders",
            json={
                "buyer_id": order_buyer_id,
                "is_direct_buyer_order": True,
                "confirmation_date": conf_date.isoformat(),
                "primary_product_group_id": str(pg.id),
                "actual_export_revenue": rev,
                "actual_purchasing_cost": pcost,
                "actual_export_cost": ecost,
            },
            headers=hdrs,
        )
        assert ord_resp.status_code == 201, ord_resp.text
        oid = ord_resp.json()["id"]
        assert client.post(f"/api/v1/export-orders/{oid}/submit-profit", json={}, headers=hdrs).status_code == 200
        assert (
            client.post(
                f"/api/v1/export-orders/{oid}/confirm-profit",
                json={"note": "Confirm for QA test"},
                headers=mgr_a1,
            ).status_code
            == 200
        )

    # Set Tier-1 KPI target for sales1 for this month
    period_str = f"{today.year:04d}-{today.month:02d}"
    kpi_put = client.put(
        "/api/v1/admin/kpi-targets",
        json={
            "period": period_str,
            "sales_reps": {str(sales1_user.id): "5000.0000"},
            "departments": {str(dept_a1.id): "20000.0000"},
            "groups": {},
            "company": "100000.0000",
            "reason": "Cấu hình KPI test DEF-03",
        },
        headers=director,
    )
    assert kpi_put.status_code == 200, kpi_put.text

    # 1. DEF-01: sales1 buyer_performance sees ONLY their own 1 order ($2500) & own KPI (50%), NOT peer's orders!
    perf_s1 = client.get(
        "/api/v1/reports/buyer_performance?period=this_month", headers=sales_a1
    )
    assert perf_s1.status_code == 200, perf_s1.text
    m1 = perf_s1.json()["metrics"]
    assert m1["total_orders"] == 1
    assert Decimal(m1["total_order_profit"]) == Decimal("2500.0000")
    assert m1["kpi_period"] == period_str
    assert Decimal(m1["kpi_target_usd"]) == Decimal("5000.0000")
    assert Decimal(m1["kpi_completion_pct"]) == Decimal("50.00")

    # 2. DEF-01: sales1 customer_retention sees churn_risk_count == 0 (peer's old order not leaked)
    #    and includes ever_transacted_buyers + conversion_rate_pct
    ret_s1 = client.get(
        "/api/v1/reports/customer_retention?period=this_month", headers=sales_a1
    ).json()["metrics"]
    assert ret_s1["churn_risk_count"] == 0
    assert ret_s1["transacted_buyer"] == 1
    assert ret_s1["ever_transacted_buyers"] == 1
    assert Decimal(ret_s1["conversion_rate_pct"]) == Decimal("100.00")

    # 3. DEF-03: Period date filtering on buyer_performance (custom range strictly excludes today's orders)
    past_from = (today - timedelta(days=250)).isoformat()
    past_to = (today - timedelta(days=190)).isoformat()
    perf_past = client.get(
        f"/api/v1/reports/buyer_performance?period=custom&date_from={past_from}&date_to={past_to}",
        headers=mgr_a1,
    ).json()
    assert perf_past["metrics"]["total_orders"] == 1
    assert Decimal(perf_past["metrics"]["total_order_profit"]) == Decimal("9000.0000")

    # 4. DEF-03: Multi-criteria filter (country_code=DE, buyer_source=alibaba)
    db_de = client.get(
        "/api/v1/reports/buyer_database?period=this_month&country_code=DE&buyer_source=alibaba",
        headers=mgr_a1,
    ).json()
    assert db_de["metrics"]["total_buyers"] == 1

    # 5. DEF-03: Verify >50 buyers are NOT truncated in buyer_performance rows
    for i in range(52):
        r = client.post(
            "/api/v1/buyers",
            json={
                "legal_name": f"Volume Buyer {i:02d} Corp",
                "country_code": "US",
                "buyer_source": "google_search",
            },
            headers=sales_a1,
        )
        assert r.status_code == 201
    perf_all_s1 = client.get(
        "/api/v1/reports/buyer_performance?period=this_month", headers=sales_a1
    ).json()
    assert len(perf_all_s1["rows"]) == 53  # 1 original + 52 new, no [:50] truncation!


def test_def02_vietnamese_accent_normalization_helper() -> None:
    """DEF-02: Vietnamese diacritics and đ/Đ normalize accurately for accent-insensitive search."""
    assert _strip_vietnamese_accents("Công ty Đại Đồng Hải Sản").lower() == "cong ty dai dong hai san"
    assert _strip_vietnamese_accents("Nguyễn Thị Ánh Điệp").lower() == "nguyen thi anh diep"


def test_def04_def05_migration_hardening_triggers_present() -> None:
    """DEF-04 & DEF-05: Consolidated Module 1 migration contains unaccent, buyer_code immutability & history triggers."""
    mig_path = (
        Path(__file__).resolve().parents[2]
        / "alembic"
        / "versions"
        / "20261222_0001_module1_core_and_buyer.py"
    )
    assert mig_path.is_file()
    content = mig_path.read_text(encoding="utf-8")
    assert "CREATE EXTENSION IF NOT EXISTS unaccent" in content
    assert "trg_buyers_immutable_code" in content
    assert "trg_buyer_masters_immutable_code" in content
    assert '"buyer_next_actions"' in content
    assert "CREATE TRIGGER trg_{no_del_tbl}_no_delete" in content
    assert "CREATE TRIGGER trg_{hist_tbl}_immutable" in content
    for tbl in (
        "buyer_assignment_history",
        "buyer_status_history",
        "buyer_potential_history",
        "buyer_primary_contact_history",
        "alert_history",
        "buyer_master_edit_history",
    ):
        assert tbl in content


def test_def06_buyer_360_order_history_populates_opportunity_id(
    client: TestClient, db_session: Session
) -> None:
    """DEF-06: Buyer 360° order_history includes linked opportunity_id via Public Service hook."""
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    pg = db_session.scalar(select(ProductGroup).where(ProductGroup.is_active.is_(True)))
    assert pg is not None

    buyer = client.post(
        "/api/v1/buyers",
        json={"legal_name": "Linked Order 360 GmbH", "country_code": "DE", "buyer_source": "alibaba"},
        headers=sales_a1,
    ).json()
    opp = client.post(
        "/api/v1/opportunities",
        json={
            "buyer_id": buyer["id"],
            "opportunity_name": "Linked 360 Deal",
            "line_items": [{"product_group_id": str(pg.id), "product_name": "Frozen Mango"}],
        },
        headers=sales_a1,
    ).json()
    order = client.post(
        "/api/v1/export-orders",
        json={
            "buyer_id": buyer["id"],
            "is_direct_buyer_order": False,
            "confirmation_date": business_today().isoformat(),
            "primary_product_group_id": str(pg.id),
            "actual_export_revenue": "15000.0000",
            "actual_purchasing_cost": "11000.0000",
            "actual_export_cost": "1000.0000",
        },
        headers=sales_a1,
    ).json()

    link_resp = client.post(
        f"/api/v1/opportunities/{opp['id']}/order-links",
        json={"order_id": order["id"], "allocated_profit_usd": "3000.0000"},
        headers=sales_a1,
    )
    assert link_resp.status_code == 201, link_resp.text

    p360 = client.get(f"/api/v1/buyers/{buyer['id']}/profile-360", headers=sales_a1)
    assert p360.status_code == 200
    orders = p360.json()["order_history"]["orders"]
    assert len(orders) == 1
    assert orders[0]["opportunity_id"] == opp["id"]


def test_def07_strict_website_phone_and_past_due_date_validation(
    client: TestClient,
) -> None:
    """DEF-07: Reject invalid website URLs, invalid phone/WhatsApp strings, and past Next Action due_date."""
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")

    # 1. Invalid website URLs rejected with 422
    for bad_url in ("not a valid url", "notavalidurl", "ftp://files.example.com", "http://bad"):
        resp = client.post(
            "/api/v1/buyers",
            json={
                "legal_name": "Bad URL Corp",
                "country_code": "DE",
                "buyer_source": "alibaba",
                "website": bad_url,
            },
            headers=sales_a1,
        )
        assert resp.status_code == 422, f"Expected 422 for website={bad_url!r}, got {resp.status_code}"

    # Valid buyer creation succeeds
    buyer = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Valid Input Corp",
            "country_code": "DE",
            "buyer_source": "alibaba",
            "website": "https://valid-input.de",
        },
        headers=sales_a1,
    ).json()

    # 2. Invalid phone & whatsapp rejected with 422
    for bad_phone in ("abc-not-a-phone!!!", "123", "phone: 12345678"):
        c_resp = client.post(
            f"/api/v1/buyers/{buyer['id']}/contacts",
            json={"contact_name": "Bad Phone Contact", "phone": bad_phone},
            headers=sales_a1,
        )
        assert c_resp.status_code == 422, f"Expected 422 for phone={bad_phone!r}"

    # Valid phone succeeds
    ok_c = client.post(
        f"/api/v1/buyers/{buyer['id']}/contacts",
        json={"contact_name": "Good Phone Contact", "phone": "+49 (40) 123-4567"},
        headers=sales_a1,
    )
    assert ok_c.status_code == 201

    # 3. Past due_date rejected on standalone Next Action, inline Activity Next Action, and Reschedule
    yesterday = (business_today() - timedelta(days=1)).isoformat()
    today = business_today().isoformat()

    assert (
        client.post(
            f"/api/v1/buyers/{buyer['id']}/next-actions",
            json={"action_description": "Past NA", "due_date": yesterday},
            headers=sales_a1,
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/buyers/{buyer['id']}/activities",
            json={
                "interaction_type": "email",
                "interaction_quality": "ordinary",
                "summary": "Activity with past inline NA",
                "next_action": {"action_description": "Past inline", "due_date": yesterday},
            },
            headers=sales_a1,
        ).status_code
        == 422
    )

    na_ok = client.post(
        f"/api/v1/buyers/{buyer['id']}/next-actions",
        json={"action_description": "Today NA", "due_date": today},
        headers=sales_a1,
    )
    assert na_ok.status_code == 201
    assert (
        client.post(
            f"/api/v1/next-actions/{na_ok.json()['id']}/reschedule",
            json={"new_due_date": yesterday, "reason": "Try moving to past"},
            headers=sales_a1,
        ).status_code
        == 422
    )


def test_def08_special_classification_auto_completes_alerts_and_excludes_priority_risk(
    client: TestClient, db_session: Session
) -> None:
    """DEF-08: Marking a Buyer Not Qualified/Inactive Business auto-closes unattended/priority/NA alerts & excludes from priority_risk_buyers."""
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")

    buyer = client.post(
        "/api/v1/buyers",
        json={"legal_name": "Exempt Alert Buyer GmbH", "country_code": "DE", "buyer_source": "alibaba"},
        headers=sales_a1,
    ).json()
    b_obj = db_session.get(Buyer, UUID(buyer["id"]))
    assert b_obj is not None
    b_obj.created_at = datetime.now(UTC) - timedelta(days=45)
    db_session.commit()

    na = client.post(
        f"/api/v1/buyers/{buyer['id']}/next-actions",
        json={"action_description": "Follow up", "due_date": business_today().isoformat()},
        headers=sales_a1,
    ).json()
    backdate_buyer_next_action(db_session, na["id"], business_today() - timedelta(days=2))
    AlertEscalationService.run_sweep(db_session)

    open_before = db_session.scalars(
        select(Alert).where(
            Alert.buyer_id == UUID(buyer["id"]),
            Alert.status.in_(["new", "accepted", "in_progress"]),
        )
    ).all()
    assert {a.alert_type for a in open_before} >= {
        "buyer_unattended",
        "priority_risk",
        "next_action_overdue",
    }

    # Dept Manager marks Buyer as not_qualified -> alerts auto-complete immediately & dashboard priority_risk_buyers == 0
    sc_resp = client.post(
        f"/api/v1/buyers/{buyer['id']}/special-classification",
        json={"special_classification": "not_qualified", "reason": "Không đủ điều kiện nhập khẩu"},
        headers=mgr_a1,
    )
    assert sc_resp.status_code == 200

    open_after = db_session.scalars(
        select(Alert).where(
            Alert.buyer_id == UUID(buyer["id"]),
            Alert.status.in_(["new", "accepted", "in_progress"]),
        )
    ).all()
    assert open_after == []

    dash = client.get("/api/v1/dashboard/unified", headers=mgr_a1).json()
    assert dash["buyer"]["governance_alerts"]["priority_risk_buyers"] == 0


def test_def09_it_admin_completely_blocked_from_all_business_logic(
    client: TestClient, db_session: Session
) -> None:
    """DEF-09: IT_ADMIN receives strict 403 across ALL business endpoints and business audit logs."""
    it_admin = login_headers(client, "it.admin@vietdelta.com.vn")
    dept_a1 = db_session.scalar(select(Department).where(Department.code == "A1"))
    assert dept_a1 is not None

    blocked_calls = [
        ("GET", "/api/v1/buyers", None),
        ("GET", "/api/v1/buyer-masters/search", None),
        ("GET", "/api/v1/buyer-masters/multi-department", None),
        ("POST", "/api/v1/buyers/export", {}),
        ("GET", "/api/v1/buyer-imports", None),
        ("GET", "/api/v1/export-logs", None),
        ("GET", "/api/v1/alerts", None),
        ("POST", "/api/v1/alerts/sweep", None),
        ("GET", "/api/v1/opportunity-alerts", None),
        ("POST", "/api/v1/opportunity-alerts/run-sweep", None),
        ("GET", f"/api/v1/department-alert-thresholds?department_id={dept_a1.id}", None),
        (
            "PUT",
            f"/api/v1/department-alert-thresholds?department_id={dept_a1.id}",
            {"setting_key": "opp.alert.stage_stalled_days", "value": 15, "reason": "IT test"},
        ),
        ("GET", "/api/v1/admin/export-policies", None),
        (
            "PUT",
            "/api/v1/admin/export-policies/sales_rep",
            {
                "can_export_buyer_excel": True,
                "can_export_opportunity_excel": False,
                "can_export_reports": False,
                "reason": "IT test",
            },
        ),
        ("GET", "/api/v1/admin/kpi-targets", None),
        (
            "PUT",
            "/api/v1/admin/settings/quotation.dept_mgr_min_margin_pct",
            {"value_json": {"value": 10}, "reason": "IT test commercial limit"},
        ),
        ("GET", "/api/v1/delegation-grants", None),
        ("GET", "/api/v1/dashboard/unified", None),
        ("GET", "/api/v1/reports/buyer_database", None),
        ("GET", "/api/v1/opportunities", None),
        ("GET", "/api/v1/export-orders", None),
        ("GET", "/api/v1/audit-logs?module_name=01-buyer", None),
        ("GET", "/api/v1/audit-logs?module_name=02-opportunity", None),
        ("GET", "/api/v1/audit-logs?module_name=05-export-order", None),
        ("GET", "/api/v1/audit-logs?module_name=shared-kpi", None),
        ("GET", "/api/v1/audit-logs?entity_type=delegation_grant", None),
        ("GET", "/api/v1/audit-logs?entity_type=role_export_policy", None),
    ]

    for method, url, body in blocked_calls:
        resp = client.request(method, url, json=body, headers=it_admin)
        assert resp.status_code == 403, f"Expected 403 for IT_ADMIN {method} {url}, got {resp.status_code}: {resp.text}"

    # Verify IT_ADMIN CAN still manage technical admin endpoints
    assert client.get("/api/v1/users", headers=it_admin).status_code == 200
    assert client.get("/api/v1/catalogs/departments", headers=it_admin).status_code == 200
    assert client.get("/api/v1/admin/settings", headers=it_admin).status_code == 200
    assert (
        client.put(
            "/api/v1/admin/settings/ui.default_page_size",
            json={"value_json": {"value": 25}, "reason": "Technical UI setting"},
            headers=it_admin,
        ).status_code
        == 200
    )
    tech_logs = client.get("/api/v1/audit-logs?module_name=shared-catalogs", headers=it_admin)
    assert tech_logs.status_code == 200
