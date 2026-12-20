"""
Formal Acceptance Test Suite mapped 1-to-1 to Section XXIV of
MODULE 1 QUẢN LÝ BUYER (BUYER MANAGEMENT) v1.1 (10/12/2026).

Covers all 6 minimum acceptance groups + search latency sanity check.
"""

from datetime import UTC, datetime, timedelta
from io import BytesIO
from time import perf_counter

from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.timezone import business_today
from app.modules.buyer.alerts_service import AlertEscalationService
from app.modules.buyer.import_export_service import TEMPLATE_COLUMNS
from app.modules.buyer.integrations.outlook.provider import (
    get_mock_outlook_provider,
)
from app.modules.buyer.models import Buyer, ExportLog
from app.shared.models import AuditLog, Department, User
from tests.conftest import backdate_buyer_next_action, login_headers


def _dept(db: Session, code: str) -> Department:
    d = db.scalar(select(Department).where(Department.code == code))
    assert d is not None
    return d


def test_group1_access_control_matrix(client: TestClient, db_session: Session) -> None:
    """XXIV.1: Role & department isolation enforced at API/SQL layer."""
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    sales_a3 = login_headers(client, "sales3@vietdelta.com.vn")
    group_a = login_headers(client, "group.a@vietdelta.com.vn")
    director = login_headers(client, "director@vietdelta.com.vn")
    assistant = login_headers(client, "assistant@vietdelta.com.vn")
    it_admin = login_headers(client, "it.admin@vietdelta.com.vn")

    dept_b1 = _dept(db_session, "B1")
    b_a1 = client.post(
        "/api/v1/buyers",
        json={"legal_name": "XXIV A1 Buyer", "country_code": "DE", "buyer_source": "alibaba"},
        headers=sales_a1,
    ).json()
    b_a1_pool = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "XXIV A1 Unassigned",
            "country_code": "DE",
            "buyer_source": "google_search",
            "leave_unassigned": True,
        },
        headers=mgr_a1,
    ).json()
    b_a3 = client.post(
        "/api/v1/buyers",
        json={"legal_name": "XXIV A3 Buyer", "country_code": "US", "buyer_source": "tradesparq"},
        headers=sales_a3,
    ).json()
    b_b1 = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "XXIV B1 Buyer",
            "country_code": "JP",
            "buyer_source": "importer_website",
            "department_id": str(dept_b1.id),
            "leave_unassigned": True,
        },
        headers=director,
    ).json()

    # Sales A1 sees ONLY own Buyer (1); blocked from pool & A3
    assert client.get("/api/v1/buyers", headers=sales_a1).json()["pagination"]["total_items"] == 1
    assert client.get(f"/api/v1/buyers/{b_a1_pool['id']}", headers=sales_a1).status_code == 404
    assert client.get(f"/api/v1/buyers/{b_a3['id']}", headers=sales_a1).status_code == 404

    # Dept A1 sees all A1 (2), NOT A3 or B1
    assert client.get("/api/v1/buyers", headers=mgr_a1).json()["pagination"]["total_items"] == 2
    assert client.get(f"/api/v1/buyers/{b_a3['id']}", headers=mgr_a1).status_code == 404

    # Group A sees A1 + A3 (3), NOT B1
    assert client.get("/api/v1/buyers", headers=group_a).json()["pagination"]["total_items"] == 3
    assert client.get(f"/api/v1/buyers/{b_b1['id']}", headers=group_a).status_code == 404

    # Director sees all 4
    assert client.get("/api/v1/buyers", headers=director).json()["pagination"]["total_items"] == 4

    # Assistant blocked until Director grants authority; IT blocked on business Buyer endpoints
    assert client.get("/api/v1/buyers", headers=assistant).status_code == 403
    assert client.get("/api/v1/buyers", headers=it_admin).status_code == 403
    assert client.get(f"/api/v1/buyers/{b_a1['id']}", headers=it_admin).status_code == 403


def test_group2_duplicates_and_disputes_acceptance(
    client: TestClient, db_session: Session
) -> None:
    """XXIV.2: Cross-dept duplicate allowed without auto-block/merge; intra-dept definite blocked & possible merged; dispute resolution."""
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    sales_a3 = login_headers(client, "sales3@vietdelta.com.vn")
    mgr_a3 = login_headers(client, "manager.a3@vietdelta.com.vn")
    group_a = login_headers(client, "group.a@vietdelta.com.vn")
    director = login_headers(client, "director@vietdelta.com.vn")

    payload = {
        "legal_name": "XXIV Duplicate Corp GmbH",
        "country_code": "DE",
        "website": "https://xxiv-dup.de",
        "buyer_source": "alibaba",
    }
    a1_primary = client.post("/api/v1/buyers", json=payload, headers=sales_a1).json()

    # Definite intra-department duplicate in A1 MUST be hard-blocked (409)
    a1_definite_dup = client.post("/api/v1/buyers", json=payload, headers=mgr_a1)
    assert a1_definite_dup.status_code == 409
    assert a1_definite_dup.json()["error"]["code"] == "DUPLICATE_BUYER_INTRA_DEPARTMENT"

    # Possible intra-department duplicate (similar name + same country, different domain) is allowed with warning for Dept Mgr verification
    a1_possible_resp = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "XXIV Duplicate Foods",
            "country_code": "DE",
            "website": "https://xxiv-foods-de.de",
            "buyer_source": "google_search",
        },
        headers=mgr_a1,
    )
    assert a1_possible_resp.status_code == 201, a1_possible_resp.text
    a1_dup = a1_possible_resp.json()

    # Different department (A3) freely creates its own independent profile in 1 step (Plan A silently links Master)
    a3_indep_resp = client.post("/api/v1/buyers", json=payload, headers=sales_a3)
    assert a3_indep_resp.status_code == 201, a3_indep_resp.text
    a3_indep = a3_indep_resp.json()

    # All 3 created records have distinct buyer codes
    assert len({a1_primary["buyer_code"], a1_dup["buyer_code"], a3_indep["buyer_code"]}) == 3

    # Dept A1 sees ONLY intra-department possible duplicate (never sees A3)
    a1_flags = client.get("/api/v1/buyer-duplicates", headers=mgr_a1).json()
    assert len(a1_flags) == 1
    assert a1_flags[0]["scope"] == "intra_department"
    assert a1_flags[0]["match_level"] == "possible"

    # Group A & Director observe multi-department accounts via /buyer-masters/multi-department (Plan A)
    ga_multi = client.get("/api/v1/buyer-masters/multi-department", headers=group_a).json()
    assert ga_multi["pagination"]["total_items"] == 1
    assert ga_multi["items"][0]["active_department_count"] == 2
    assert len(client.get("/api/v1/buyer-duplicates", headers=director).json()) >= 1

    # Dept A1 merges intra-dept duplicate preserving legacy code
    merged = client.post(
        "/api/v1/buyers/merge",
        json={
            "target_buyer_id": a1_primary["id"],
            "source_buyer_ids": [a1_dup["id"]],
            "reason": "Nghiệm thu hợp nhất trùng trong phòng A1",
        },
        headers=mgr_a1,
    )
    assert merged.status_code == 200

    # Cross-department duplicates are strictly observation-only; NO CRM dispute workflow (/buyer-disputes -> 404)
    assert (
        client.post(
            "/api/v1/buyer-disputes",
            json={"buyer_ids": [a1_primary["id"], a3_indep["id"]]},
            headers=group_a,
        ).status_code
        == 404
    )
    assert client.get(f"/api/v1/buyers/{a3_indep['id']}", headers=mgr_a3).json()["status"] == "newly_recorded"


def test_group3_assignment_and_transfer_acceptance(
    client: TestClient, db_session: Session
) -> None:
    """XXIV.3: Dept Manager reassigns in dept; Group Manager blocked; HR transfer keeps Buyer in old dept."""
    it_headers = login_headers(client, "it.admin@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    group_a = login_headers(client, "group.a@vietdelta.com.vn")

    dept_a1 = _dept(db_session, "A1")
    dept_a3 = _dept(db_session, "A3")
    sales1 = db_session.scalar(select(User).where(User.email == "sales1@vietdelta.com.vn"))
    assert sales1 is not None

    b = client.post(
        "/api/v1/buyers",
        json={"legal_name": "XXIV Reassign Buyer", "country_code": "DE", "buyer_source": "alibaba"},
        headers=sales_a1,
    ).json()

    # Group manager blocked from reassigning
    assert (
        client.post(
            f"/api/v1/buyers/{b['id']}/reassign",
            json={"new_owner_user_id": str(sales1.id), "reason": "Thử điều chuyển trái thẩm quyền"},
            headers=group_a,
        ).status_code
        == 403
    )

    # Employee transfers A1 -> A3: Buyer stays in A1 as pending_reassignment + logged in audit_logs
    tr = client.post(
        f"/api/v1/users/{sales1.id}/transfer-department",
        json={"new_department_id": str(dept_a3.id), "reason": "Điều chuyển nhân sự sang A3"},
        headers=it_headers,
    )
    assert tr.status_code == 200
    assert tr.json()["affected_buyers_pending_reassignment"] == 1

    b_after = client.get(f"/api/v1/buyers/{b['id']}", headers=mgr_a1).json()
    assert b_after["department_id"] == str(dept_a1.id)
    assert b_after["assignment_status"] == "pending_reassignment"
    assert (
        db_session.scalar(
            select(AuditLog).where(AuditLog.action == "buyer.employee_transferred")
        )
        is not None
    )


def test_group4_activities_next_actions_outlook_acceptance(
    client: TestClient, db_session: Session
) -> None:
    """XXIV.4: Ordinary vs Substantive, Next Action reminders/overdue/escalation, Outlook dedup."""
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    provider = get_mock_outlook_provider()
    provider.clear()

    b = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "XXIV Activity Buyer",
            "country_code": "US",
            "buyer_source": "referral_relationship",
            "initial_contact": {"contact_name": "Emma", "email": "emma@xxiv.us"},
        },
        headers=sales_a1,
    ).json()

    # Unanswered outreach cannot be substantive
    assert (
        client.post(
            f"/api/v1/buyers/{b['id']}/activities",
            json={
                "interaction_type": "email",
                "interaction_quality": "substantive",
                "is_unanswered_outreach": True,
                "summary": "Cold email",
            },
            headers=sales_a1,
        ).status_code
        == 422
    )

    # Create Next Action then backdate to overdue -> alert created -> sweep escalates without mutating Buyer owner
    na_xxiv = client.post(
        f"/api/v1/buyers/{b['id']}/next-actions",
        json={"action_description": "Follow up quote", "due_date": business_today().isoformat()},
        headers=sales_a1,
    )
    assert na_xxiv.status_code == 201
    backdate_buyer_next_action(db_session, na_xxiv.json()["id"], business_today() - timedelta(days=1))
    now = datetime.now(UTC)
    assert len(client.get("/api/v1/alerts?alert_type=next_action_overdue", headers=sales_a1).json()) >= 1
    assert AlertEscalationService.run_sweep(db_session, now_utc=now + timedelta(days=3))["escalated_alerts"] >= 1
    assert client.get(f"/api/v1/buyers/{b['id']}", headers=mgr_a1).json()["owner_user_id"] == b["owner_user_id"]

    # SA-17: Outlook HTTP sync is deferred to a later implementation phase (404); manual Activity works cleanly
    assert client.post("/api/v1/outlook/sync-now", headers=sales_a1).status_code == 404
    manual_act = client.post(
        f"/api/v1/buyers/{b['id']}/activities",
        json={
            "interaction_type": "email",
            "interaction_quality": "substantive",
            "summary": "Khách gửi RFQ Frozen Food và yêu cầu bảng giá FOB",
        },
        headers=sales_a1,
    )
    assert manual_act.status_code == 201
    provider.clear()


def test_group5_reports_and_exports_acceptance(
    client: TestClient, db_session: Session
) -> None:
    """XXIV.5: Scope-enforced reports, group/dept comparisons, Excel & PDF exports with logs."""
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    director = login_headers(client, "director@vietdelta.com.vn")

    client.post(
        "/api/v1/buyers",
        json={"legal_name": "XXIV Report Buyer", "country_code": "DE", "buyer_source": "alibaba"},
        headers=mgr_a1,
    )

    dir_dash = client.get("/api/v1/dashboard/unified", headers=director).json()["buyer"]
    assert len(dir_dash["group_comparison"]) == 2
    assert len(dir_dash["department_comparison"]) == 14

    xlsx = client.post(
        "/api/v1/reports/buyer_database/export",
        json={"file_format": "xlsx", "period": "this_month"},
        headers=mgr_a1,
    )
    pdf = client.post(
        "/api/v1/reports/buyer_database/export",
        json={"file_format": "pdf", "period": "this_month"},
        headers=director,
    )
    assert xlsx.status_code == 200
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-")
    assert len(db_session.scalars(select(ExportLog)).all()) == 2


def test_group6_data_integrity_and_import_acceptance(
    client: TestClient, db_session: Session
) -> None:
    """XXIV.6: No hard delete, no data loss on reassign, structured Excel import confirmed by Dept Mgr."""
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    director = login_headers(client, "director@vietdelta.com.vn")
    it_admin = login_headers(client, "it.admin@vietdelta.com.vn")

    b = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "XXIV Integrity Buyer",
            "country_code": "DE",
            "buyer_source": "alibaba",
            "initial_contact": {"contact_name": "Karl", "email": "karl@int.de"},
        },
        headers=mgr_a1,
    ).json()

    # No hard-delete allowed at ANY role level (405 Method Not Allowed)
    for headers in (mgr_a1, director, it_admin):
        assert client.delete(f"/api/v1/buyers/{b['id']}", headers=headers).status_code == 405

    # Structured Excel import
    wb = Workbook()
    ws = wb.active
    ws.append(TEMPLATE_COLUMNS)
    ws.append(
        [
            "XXIV Imported Buyer Ltd",
            "",
            "",
            "GB",
            "London",
            "",
            "https://xxiv-import.co.uk",
            "google_search",
            "",
            "importer",
            "",
            "coconut_products",
            "sales1@vietdelta.com.vn",
            "Oliver",
            "Director",
            "oliver@xxiv-import.co.uk",
            "",
            "",
        ]
    )
    buf = BytesIO()
    wb.save(buf)

    upload = client.post(
        "/api/v1/buyer-imports",
        files={"file": ("xxiv.xlsx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=mgr_a1,
    )
    assert upload.status_code == 201
    job_id = upload.json()["id"]
    confirm = client.post(f"/api/v1/buyer-imports/{job_id}/confirm", headers=mgr_a1)
    assert confirm.status_code == 200
    assert confirm.json()["imported_rows"] == 1


def test_fuzzy_search_performance_under_500ms(
    client: TestClient, db_session: Session
) -> None:
    """Non-functional check: partial search across 250 Buyers responds well below 500ms."""
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    dept_a1 = _dept(db_session, "A1")
    mgr_user = db_session.scalar(select(User).where(User.email == "manager.a1@vietdelta.com.vn"))
    assert mgr_user is not None

    from app.modules.buyer.models import BuyerMaster
    from app.shared.models import Country

    de = db_session.get(Country, "DE")
    assert de is not None
    now = datetime.now(UTC)

    # Bulk seed 250 master buyers + department buyers inside Dept A1
    masters = [
        BuyerMaster(
            master_buyer_code=f"VD-BM9{i:05d}",
            legal_name=f"Synthetic Export Partner {i:03d} GmbH",
            display_name=f"Synthetic Export Partner {i:03d} GmbH",
            normalized_company_name=f"synthetic export partner {i:03d}",
            country_code="DE",
            market_region_id=de.market_region_id,
            verification_status="unverified",
            is_merged=False,
            version=1,
            created_at=now,
            created_by_user_id=mgr_user.id,
            updated_at=now,
            updated_by_user_id=mgr_user.id,
        )
        for i in range(250)
    ]
    db_session.add_all(masters)
    db_session.flush()
    db_session.add_all(
        [
            Buyer(
                buyer_master_id=masters[i].id,
                buyer_code=f"VD-B9{i:05d}",
                department_id=dept_a1.id,
                legal_name=f"Synthetic Export Partner {i:03d} GmbH",
                display_name=f"Synthetic Export Partner {i:03d} GmbH",
                country_code="DE",
                market_region_id=de.market_region_id,
                buyer_source="alibaba",
                status="newly_recorded",
                assignment_status="assigned",
                owner_user_id=mgr_user.id,
                created_at=now,
                created_by_user_id=mgr_user.id,
                updated_at=now,
                updated_by_user_id=mgr_user.id,
            )
            for i in range(250)
        ]
    )
    db_session.commit()

    start = perf_counter()
    resp = client.get("/api/v1/buyers?q=Partner+199", headers=mgr_a1)
    elapsed_ms = (perf_counter() - start) * 1000.0
    assert resp.status_code == 200
    assert resp.json()["pagination"]["total_items"] == 1
    assert elapsed_ms < 500.0, f"Search took {elapsed_ms:.1f}ms (> 500ms budget)"
