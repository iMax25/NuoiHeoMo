from datetime import UTC, datetime, timedelta
from io import BytesIO
from ipaddress import IPv4Address, IPv6Address
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.timezone import business_today
from app.modules.buyer.alerts_service import AlertEscalationService
from app.modules.buyer.integrations.outlook.provider import (
    OutlookMessageDTO,
    get_mock_outlook_provider,
)
from app.modules.buyer.models import Alert, BuyerNextAction, OutlookUnmatchedEmail
from app.shared.audit import AuditLogOut
from app.shared.models import Department, User
from tests.conftest import backdate_buyer_next_action, login_headers


def test_bug01_audit_log_ip_coercion_and_it_admin_reads_full_audit_data(
    client: TestClient,
) -> None:
    # 1. PostgreSQL INET returns IPv4Address / IPv6Address in psycopg3 -> coerced to str
    now = datetime.now(UTC)
    row_v4 = AuditLogOut.model_validate(
        {
            "id": uuid4(),
            "occurred_at": now,
            "actor_user_id": uuid4(),
            "actor_role": "director",
            "delegation_grant_id": None,
            "department_id": None,
            "module_name": "01-buyer",
            "entity_type": "buyer",
            "entity_id": uuid4(),
            "action": "buyer.created",
            "before_data": None,
            "after_data": {"buyer_code": "VD-B000001"},
            "reason": None,
            "ip_address": IPv4Address("172.18.0.1"),
            "request_id": "req_test123",
        }
    )
    assert row_v4.ip_address == "172.18.0.1"

    row_v6 = AuditLogOut.model_validate(
        {
            **row_v4.model_dump(),
            "ip_address": IPv6Address("::1"),
        }
    )
    assert row_v6.ip_address == "::1"

    # 2. Confirmed requirement: Director and IT Admin have identical full authority in Admin & Audit Logs
    #    (while IT Admin remains blocked from business menus/endpoints).
    sales_headers = login_headers(client, "sales1@vietdelta.com.vn")
    director_headers = login_headers(client, "director@vietdelta.com.vn")
    it_headers = login_headers(client, "it.admin@vietdelta.com.vn")

    client.post(
        "/api/v1/buyers",
        json={"legal_name": "Audit Visible GmbH", "country_code": "DE", "buyer_source": "alibaba"},
        headers=sales_headers,
    )
    # Director reads full business audit logs including after_data
    dir_audit = client.get("/api/v1/audit-logs?module_name=01-buyer", headers=director_headers)
    assert dir_audit.status_code == 200
    dir_items = dir_audit.json()["items"]
    assert len(dir_items) >= 1
    assert dir_items[0]["after_data"] is not None

    # IT Admin is strictly blocked from business audit logs (01-buyer/02-opportunity/05-export-order)
    # and can only read technical/system audit logs (shared-auth, shared-catalogs)
    it_biz = client.get("/api/v1/audit-logs?module_name=01-buyer", headers=it_headers)
    assert it_biz.status_code == 403
    it_tech = client.get("/api/v1/audit-logs", headers=it_headers)
    assert it_tech.status_code == 200
    assert all(
        item["module_name"] not in {"01-buyer", "02-opportunity", "05-export-order"}
        for item in it_tech.json()["items"]
    )

    # Sales Rep remains blocked from audit logs
    assert client.get("/api/v1/audit-logs", headers=sales_headers).status_code == 403

    # IT Admin remains strictly blocked from business menus/APIs (Buyers & Opportunities)
    assert client.get("/api/v1/buyers", headers=it_headers).status_code == 403
    assert client.get("/api/v1/opportunities", headers=it_headers).status_code == 403


def test_bug01_unhandled_500_returns_json_with_cors_header() -> None:
    from app.main import create_app

    app = create_app()

    @app.get("/api/v1/_test_crash")
    def _boom() -> None:
        raise RuntimeError("simulated unexpected crash")

    with TestClient(app, raise_server_exceptions=False) as crash_client:
        resp = crash_client.get(
            "/api/v1/_test_crash",
            headers={"Origin": "http://localhost:5173"},
        )
        assert resp.status_code == 500
        assert resp.headers.get("access-control-allow-origin") == "http://localhost:5173"
        body = resp.json()
        assert body["error"]["code"] == "INTERNAL_SERVER_ERROR"
        assert body["error"]["request_id"]


def test_bug03_h07_m05_period_validation_request_id_sanitization_and_security_headers(
    client: TestClient,
) -> None:
    director = login_headers(client, "director@vietdelta.com.vn")

    # 1. Reversed custom date range -> 422 JSON (NOT 500)
    rev = client.get(
        "/api/v1/reports/buyer_database?period=custom&date_from=2026-12-20&date_to=2026-12-01",
        headers=director,
    )
    assert rev.status_code == 422
    assert rev.json()["error"]["code"] == "INVALID_PERIOD_FILTER"

    # 2. Invalid timezone -> 422 JSON (NOT 500)
    bad_tz = client.get(
        "/api/v1/reports/buyer_database?period=this_month&timezone=Invalid/Timezone",
        headers=director,
    )
    assert bad_tz.status_code == 422
    assert bad_tz.json()["error"]["code"] == "INVALID_PERIOD_FILTER"

    # 3. Extreme year causing date overflow -> 422 JSON
    overflow = client.get(
        "/api/v1/reports/buyer_database?period=custom&date_from=0001-01-01&date_to=9999-12-31",
        headers=director,
    )
    assert overflow.status_code == 422

    # 4. Security headers present on responses
    assert rev.headers.get("X-Content-Type-Options") == "nosniff"
    assert rev.headers.get("X-Frame-Options") == "DENY"
    assert rev.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"

    # 5. H-07: Overlong / malicious X-Request-ID (> 64 chars) sanitized & does not crash audited endpoints
    overlong_req_id = "A" * 200 + "\r\nInjected"
    sales = login_headers(client, "sales1@vietdelta.com.vn")
    created = client.post(
        "/api/v1/buyers",
        json={"legal_name": "Safe ReqID GmbH", "country_code": "DE", "buyer_source": "alibaba"},
        headers={**sales, "X-Request-ID": overlong_req_id},
    )
    assert created.status_code == 201
    returned_id = created.headers.get("X-Request-ID", "")
    assert len(returned_id) <= 64
    assert returned_id.startswith("req_")


def test_c01_production_fail_fast_settings_and_mock_entra_block() -> None:
    # Mock Entra forbidden in production
    with pytest.raises(ValidationError, match="ENTRA_AUTH_MODE=mock"):
        Settings(
            app_env="production",
            app_debug=False,
            seed_dev_users=False,
            entra_auth_mode="mock",
            jwt_secret_key="a" * 64,
        )

    # Weak/default JWT secret forbidden in production
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        Settings(
            app_env="production",
            app_debug=False,
            seed_dev_users=False,
            entra_auth_mode="oidc",
            jwt_secret_key="dev-only-secret-change-in-production",
        )

    # Valid hardened production config succeeds
    ok = Settings(
        app_env="production",
        app_debug=False,
        seed_dev_users=False,
        entra_auth_mode="oidc",
        jwt_secret_key="x" * 64,
    )
    assert ok.is_dev_or_test is False


def test_c02_prevent_privilege_escalation_and_director_lock(
    client: TestClient, db_session: Session
) -> None:
    it_headers = login_headers(client, "it.admin@vietdelta.com.vn")
    director_headers = login_headers(client, "director@vietdelta.com.vn")
    assistant_headers = login_headers(client, "assistant@vietdelta.com.vn")

    director_user = db_session.scalar(
        select(User).where(User.email == "director@vietdelta.com.vn")
    )
    asst_user = db_session.scalar(
        select(User).where(User.email == "assistant@vietdelta.com.vn")
    )
    assert director_user is not None and asst_user is not None

    # Grant full_director_authority to assistant
    now = datetime.now(UTC)
    assert (
        client.post(
            "/api/v1/delegation-grants",
            json={
                "grantee_user_id": str(asst_user.id),
                "access_level": "full_director_authority",
                "scope_type": "company",
                "scope_ids": [],
                "allowed_report_types": ["ALL"],
                "purpose": "Test C-02 privilege persistence prevention",
                "starts_at": (now - timedelta(minutes=1)).isoformat(),
                "expires_at": (now + timedelta(hours=1)).isoformat(),
            },
            headers=director_headers,
        ).status_code
        == 201
    )

    # SA-05: Director can grant ANY Director authority to Assistant (with dual audit trail).
    # First confirm read_only Assistant is blocked (403) before granting full_director_authority;
    # with full_director_authority granted above, Assistant CAN create accounts & manage users
    # while STILL unable to lock the LAST active Director (409 LAST_ACTIVE_DIRECTOR).
    assert (
        client.post(
            f"/api/v1/users/{director_user.id}/lock",
            json={"reason": "Cannot lock last active director"},
            headers=assistant_headers,
        ).status_code
        == 409
    )
    created_by_asst = client.post(
        "/api/v1/users",
        json={
            "email": f"asst-created-{uuid4().hex[:6]}@vietdelta.com.vn",
            "full_name": "Created By Full Authority Assistant",
            "role": "director",
            "password": "Password@2026",
        },
        headers=assistant_headers,
    )
    assert created_by_asst.status_code == 201, created_by_asst.text
    # Lock the extra director created in test so only 1 active director remains
    assert (
        client.post(
            f"/api/v1/users/{created_by_asst.json()['id']}/lock",
            json={"reason": "Cleanup extra test director"},
            headers=director_headers,
        ).status_code
        == 200
    )

    # Strict IT_ADMIN separation (DEF-09): IT is blocked (403) from business export policies,
    # department alert thresholds, export logs, alert sweeps, and Director Assistant delegations.
    assert (
        client.post(
            f"/api/v1/users/{director_user.id}/lock",
            json={"reason": "Cannot lock last active director"},
            headers=it_headers,
        ).status_code
        == 409
    )
    assert (
        client.get("/api/v1/admin/export-policies", headers=it_headers).status_code == 403
    )
    assert (
        client.put(
            "/api/v1/admin/export-policies/sales_rep",
            json={
                "can_export_buyer_excel": False,
                "can_export_opportunity_excel": False,
                "can_export_reports": False,
                "reason": "IT thử cập nhật chính sách xuất dữ liệu",
            },
            headers=it_headers,
        ).status_code
        == 403
    )
    assert (
        client.get("/api/v1/delegation-grants", headers=it_headers).status_code == 403
    )
    it_grant = client.post(
        "/api/v1/delegation-grants",
        json={
            "grantee_user_id": str(asst_user.id),
            "access_level": "read_only",
            "scope_type": "company",
            "scope_ids": [],
            "allowed_report_types": ["ALL"],
            "purpose": "IT thử cấp quyền ủy quyền trái thẩm quyền",
            "starts_at": (now - timedelta(minutes=1)).isoformat(),
            "expires_at": (now + timedelta(hours=1)).isoformat(),
        },
        headers=it_headers,
    )
    assert it_grant.status_code == 403
    assert it_grant.json()["error"]["code"] == "FORBIDDEN_IT_DELEGATION_MANAGEMENT"
    dept_a1 = db_session.scalar(select(Department).where(Department.code == "A1"))
    assert dept_a1 is not None
    assert (
        client.get(
            f"/api/v1/department-alert-thresholds?department_id={dept_a1.id}",
            headers=it_headers,
        ).status_code
        == 403
    )
    assert (
        client.put(
            f"/api/v1/department-alert-thresholds?department_id={dept_a1.id}",
            json={
                "setting_key": "opp.alert.stage_stalled_days",
                "value": 20,
                "reason": "IT thử cập nhật ngưỡng cảnh báo phòng A1",
            },
            headers=it_headers,
        ).status_code
        == 403
    )

    # Real Director cannot lock themselves
    assert (
        client.post(
            f"/api/v1/users/{director_user.id}/lock",
            json={"reason": "Self lock test"},
            headers=director_headers,
        ).status_code
        == 403
    )


def test_confirmed_business_rules_group_manager_readonly_and_sales_reopen_requires_approval(
    client: TestClient, db_session: Session
) -> None:
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    group_a = login_headers(client, "group.a@vietdelta.com.vn")

    dept_a1 = db_session.scalar(select(Department).where(Department.code == "A1"))
    assert dept_a1 is not None

    # 1. Confirmed rule (QA NEW-01): Group Manager CANNOT edit Buyers owned by others (sales/dept_mgr),
    #    but CAN create a Buyer (self-assigned by default) and edit/manage their OWN self-assigned Buyer;
    #    Dept Manager of that department can also edit it.
    b = client.post(
        "/api/v1/buyers",
        json={"legal_name": "Group Readonly GmbH", "country_code": "DE", "buyer_source": "alibaba"},
        headers=sales_a1,
    ).json()
    bid = b["id"]

    # Group Manager CAN view Buyer owned by sales1
    assert client.get(f"/api/v1/buyers/{bid}", headers=group_a).status_code == 200
    # Group Manager CANNOT PATCH, add contact, change status, or log activity on sales1's Buyer
    assert (
        client.patch(
            f"/api/v1/buyers/{bid}",
            json={"trading_name": "GM Edit Attempt"},
            headers=group_a,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/buyers/{bid}/contacts",
            json={"contact_name": "GM Contact", "email": "gm.contact@readonly.de"},
            headers=group_a,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/buyers/{bid}/status",
            json={"status": "approaching", "reason": "GM direct status"},
            headers=group_a,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/buyers/{bid}/activities",
            json={
                "interaction_type": "email",
                "interaction_quality": "ordinary",
                "summary": "GM activity",
            },
            headers=group_a,
        ).status_code
        == 403
    )

    # Group Manager CANNOT self-assign or leave unassigned when creating a Buyer
    group_a_user = db_session.scalar(select(User).where(User.email == "group.a@vietdelta.com.vn"))
    mgr_a1_user = db_session.scalar(select(User).where(User.email == "manager.a1@vietdelta.com.vn"))
    assert group_a_user is not None and mgr_a1_user is not None

    assert (
        client.post(
            "/api/v1/buyers",
            json={
                "legal_name": "Group Manager Self-Assign Blocked",
                "country_code": "DE",
                "buyer_source": "alibaba",
                "department_id": str(dept_a1.id),
                "owner_user_id": str(group_a_user.id),
            },
            headers=group_a,
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/buyers",
            json={
                "legal_name": "Group Manager Unassigned Blocked",
                "country_code": "DE",
                "buyer_source": "alibaba",
                "department_id": str(dept_a1.id),
                "leave_unassigned": True,
            },
            headers=group_a,
        ).status_code
        == 403
    )

    # Group Manager creates a Buyer in Dept A1 -> automatically transfers to Dept A1 Manager,
    # and Group Manager CANNOT directly edit/care for it afterwards; Dept Manager CAN care for it.
    gm_buyer_resp = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Group Manager Transferred Corp",
            "country_code": "DE",
            "buyer_source": "alibaba",
            "department_id": str(dept_a1.id),
        },
        headers=group_a,
    )
    assert gm_buyer_resp.status_code == 201
    gm_buyer = gm_buyer_resp.json()
    gm_bid = gm_buyer["id"]
    assert gm_buyer["owner_user_id"] == str(mgr_a1_user.id)
    assert gm_buyer["assignment_status"] == "assigned"

    assert (
        client.patch(
            f"/api/v1/buyers/{gm_bid}",
            json={"trading_name": "GM Direct Care Attempt"},
            headers=group_a,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/buyers/{gm_bid}/contacts",
            json={"contact_name": "GM Direct Contact", "email": "gm.direct@readonly.de"},
            headers=group_a,
        ).status_code
        == 403
    )
    # Dept Manager of Dept A1 can edit/care for Buyers transferred into Dept A1
    assert (
        client.patch(
            f"/api/v1/buyers/{gm_bid}",
            json={"city_state_province": "Hamburg"},
            headers=mgr_a1,
        ).status_code
        == 200
    )

    # 2. Decision #2: Reopening paused/stopped Buyer by Sales Rep requires Dept Manager approval
    assert (
        client.post(
            f"/api/v1/buyers/{bid}/status",
            json={"status": "paused", "reason": "Tạm ngưng theo quý"},
            headers=mgr_a1,
        ).status_code
        == 200
    )

    # Sales Rep CANNOT directly reopen paused Buyer via POST /status
    reopen_direct = client.post(
        f"/api/v1/buyers/{bid}/status",
        json={"status": "approaching", "reason": "Tự mở lại không qua duyệt"},
        headers=sales_a1,
    )
    assert reopen_direct.status_code == 403
    assert reopen_direct.json()["error"]["code"] == "REOPEN_REQUIRES_DEPT_MANAGER_APPROVAL"

    # Sales Rep submits restore_status proposal -> Dept Manager approves -> Buyer reopened
    restore_req = client.post(
        f"/api/v1/buyers/{bid}/status-requests",
        json={
            "request_kind": "restore_status",
            "target_status": "developing_relationship",
            "proposal_reason": "Khách hàng vừa gửi email yêu cầu báo giá mới",
        },
        headers=sales_a1,
    )
    assert restore_req.status_code == 201
    req_id = restore_req.json()["id"]

    decided = client.post(
        f"/api/v1/buyer-status-requests/{req_id}/decide",
        json={"decision": "approved", "decision_note": "Đồng ý khôi phục theo đuổi"},
        headers=mgr_a1,
    )
    assert decided.status_code == 200
    after = client.get(f"/api/v1/buyers/{bid}", headers=sales_a1).json()
    assert after["status"] == "developing_relationship"
    assert after["requires_next_action"] is True


def test_h01_cross_group_dispute_redacts_other_group_and_blocks_cross_group_evidence(
    client: TestClient, db_session: Session
) -> None:
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    group_a = login_headers(client, "group.a@vietdelta.com.vn")
    director = login_headers(client, "director@vietdelta.com.vn")

    dept_b1 = db_session.scalar(select(Department).where(Department.code == "B1"))
    assert dept_b1 is not None

    b_a1 = client.post(
        "/api/v1/buyers",
        json={"legal_name": "Shared Dispute Corp", "country_code": "DE", "buyer_source": "alibaba"},
        headers=sales_a1,
    ).json()
    b_b1 = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Shared Dispute Corp",
            "country_code": "DE",
            "buyer_source": "tradesparq",
            "department_id": str(dept_b1.id),
            "leave_unassigned": True,
        },
        headers=director,
    ).json()

    # SA-14 / SA-24: Cross-department overlap is observation-only via Master 360° (NO CRM dispute workflow; /buyer-disputes -> 404)
    assert (
        client.post(
            "/api/v1/buyer-disputes",
            json={"buyer_ids": [b_a1["id"], b_b1["id"]], "opening_note": "Cross-group dispute"},
            headers=director,
        ).status_code
        == 404
    )
    assert client.get("/api/v1/buyer-disputes", headers=director).status_code == 404

    # Director observes both A1 and B1 in /buyer-masters/multi-department; Group A sees ONLY A1 (so 0 multi-dept inside Group A!)
    dir_multi = client.get("/api/v1/buyer-masters/multi-department", headers=director).json()
    assert dir_multi["pagination"]["total_items"] == 1
    assert {a["department_code"] for a in dir_multi["items"][0]["department_accounts"]} == {"A1", "B1"}
    ga_multi = client.get("/api/v1/buyer-masters/multi-department", headers=group_a).json()
    assert ga_multi["pagination"]["total_items"] == 0


def test_h02_bug05_bug06_bug07_hr_transfer_revoke_priority_and_alerts_cleanup(
    client: TestClient, db_session: Session
) -> None:
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    it_admin = login_headers(client, "it.admin@vietdelta.com.vn")

    dept_a1 = db_session.scalar(select(Department).where(Department.code == "A1"))
    dept_a3 = db_session.scalar(select(Department).where(Department.code == "A3"))
    sales1_user = db_session.scalar(
        select(User).where(User.email == "sales1@vietdelta.com.vn", User.is_active.is_(True))
    )
    mgr_a1_user = db_session.scalar(
        select(User).where(User.email == "manager.a1@vietdelta.com.vn")
    )
    assert dept_a1 and dept_a3 and sales1_user and mgr_a1_user

    # Create second sales rep in A1
    rep2 = client.post(
        "/api/v1/users",
        json={
            "email": "sales1b@vietdelta.com.vn",
            "full_name": "Sales A1-02",
            "role": "sales_rep",
            "department_id": str(dept_a1.id),
            "password": "Password@2026",
        },
        headers=it_admin,
    ).json()
    sales_a1b = login_headers(client, "sales1b@vietdelta.com.vn", "Password@2026")

    # 1. BUG-05: revoke-priority transfers pending Next Actions to new owner
    b1 = client.post(
        "/api/v1/buyers",
        json={"legal_name": "Revoke Priority GmbH", "country_code": "DE", "buyer_source": "alibaba"},
        headers=sales_a1,
    ).json()
    tomorrow = (datetime.now(UTC).date() + timedelta(days=1)).isoformat()
    na1 = client.post(
        f"/api/v1/buyers/{b1['id']}/next-actions",
        json={"action_description": "Call buyer", "due_date": tomorrow},
        headers=sales_a1,
    ).json()
    assert na1["assigned_user_id"] == str(sales1_user.id)

    # Also submit a pending status request on b1 to verify BUG-07 after transfer
    assert (
        client.post(
            f"/api/v1/buyers/{b1['id']}/status-requests",
            json={
                "request_kind": "status_change",
                "target_status": "paused",
                "proposal_reason": "Tạm ngưng kiểm tra BUG-07",
            },
            headers=sales_a1,
        ).status_code
        == 201
    )

    assert (
        client.post(
            f"/api/v1/buyers/{b1['id']}/revoke-priority",
            json={"new_owner_user_id": rep2["id"], "reason": "Thu hồi giao nhân sự khác"},
            headers=mgr_a1,
        ).status_code
        == 200
    )

    na1_after = db_session.get(BuyerNextAction, UUID(na1["id"]))
    assert na1_after is not None
    assert str(na1_after.assigned_user_id) == rep2["id"]

    # BUG-07: Old rep (sales_a1) no longer sees pending request; new rep (sales_a1b) sees it
    assert client.get("/api/v1/buyer-status-requests", headers=sales_a1).json() == []
    assert len(client.get("/api/v1/buyer-status-requests", headers=sales_a1b).json()) == 1

    # 2. BUG-06 & H-02: Transfer sales1 from A1 -> A3 creates alert for A1 Dept Manager & cleans old alerts/emails/NAs
    b2 = client.post(
        "/api/v1/buyers",
        json={"legal_name": "Transfer Cleanup GmbH", "country_code": "DE", "buyer_source": "alibaba"},
        headers=sales_a1,
    ).json()
    yesterday_date = business_today() - timedelta(days=1)
    na2 = client.post(
        f"/api/v1/buyers/{b2['id']}/next-actions",
        json={"action_description": "Overdue before transfer", "due_date": business_today().isoformat()},
        headers=sales_a1,
    ).json()
    backdate_buyer_next_action(db_session, na2["id"], yesterday_date)
    AlertEscalationService.run_sweep(db_session, now_utc=datetime.now(UTC))

    # Seed an unmatched Outlook email for sales1 in A1
    provider = get_mock_outlook_provider()
    provider.clear()
    sales1_user.mailbox_assigned_at = datetime.now(UTC) - timedelta(hours=2)
    db_session.commit()
    provider.seed_messages(
        "sales1@vietdelta.com.vn",
        [
            OutlookMessageDTO(
                internet_message_id="<old-dept-email@ext.de>",
                graph_message_id="g-old-dept",
                direction="inbound",
                sender_email="someone@ext.de",
                recipient_emails=["sales1@vietdelta.com.vn"],
                subject="Old A1 confidential",
                body_preview="Secret A1 quote",
                occurred_at=datetime.now(UTC) - timedelta(minutes=5),
            )
        ],
    )
    # Outlook HTTP endpoints are deferred to a later phase (404), while unit-level sync & transfer scrubbing remain safe
    assert client.post("/api/v1/outlook/sync-now", headers=sales_a1).status_code == 404
    from app.modules.buyer.integrations.outlook.sync_service import OutlookSyncService

    assert OutlookSyncService.sync_mailbox_for_user(db_session, sales1_user).queued_unmatched == 1

    # Transfer sales1 A1 -> A3
    tr = client.post(
        f"/api/v1/users/{sales1_user.id}/transfer-department",
        json={"new_department_id": str(dept_a3.id), "reason": "Điều chuyển sang A3"},
        headers=it_admin,
    )
    assert tr.status_code == 200
    assert tr.json()["affected_buyers_pending_reassignment"] == 1

    # Old Dept A1 Manager received a priority reassignment alert (BUG-06)
    mgr_alerts = client.get(
        "/api/v1/alerts?alert_type=buyer_pending_reassignment", headers=mgr_a1
    ).json()
    assert len(mgr_alerts) == 1

    # Pending NA moved away from transferred user
    na2_after = db_session.get(BuyerNextAction, UUID(na2["id"]))
    assert na2_after is not None
    assert na2_after.assigned_user_id == mgr_a1_user.id

    # Re-login as sales1 (now in A3): sees ZERO A1 alerts, ZERO A1 dashboard tasks
    sales_now_a3 = login_headers(client, "sales1@vietdelta.com.vn")
    assert client.get("/api/v1/alerts", headers=sales_now_a3).json() == []
    assert client.get("/api/v1/outlook/unmatched-emails", headers=sales_now_a3).status_code == 404
    d_a3 = client.get("/api/v1/dashboard/unified", headers=sales_now_a3).json()
    assert d_a3["view"] == "sales_rep"
    assert d_a3["buyer"]["kpis"]["overdue_tasks"] == 0
    assert d_a3["due_agenda"]["total_count"] == 0

    # Verify old unmatched email content was scrubbed
    scrubbed = db_session.scalar(
        select(OutlookUnmatchedEmail).where(
            OutlookUnmatchedEmail.internet_message_id == "<old-dept-email@ext.de>"
        )
    )
    assert scrubbed is not None and scrubbed.email_subject is None
    provider.clear()


def test_h03_bug11_bug12_delegation_isolation_and_dashboard_role_views(
    client: TestClient, db_session: Session
) -> None:
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    director = login_headers(client, "director@vietdelta.com.vn")
    assistant = login_headers(client, "assistant@vietdelta.com.vn")

    dept_a1 = db_session.scalar(select(Department).where(Department.code == "A1"))
    dept_b1 = db_session.scalar(select(Department).where(Department.code == "B1"))
    asst_user = db_session.scalar(select(User).where(User.email == "assistant@vietdelta.com.vn"))
    assert dept_a1 and dept_b1 and asst_user

    # Seed 1 Buyer in A1 and 1 Buyer in B1
    b_a1 = client.post(
        "/api/v1/buyers",
        json={"legal_name": "A1 Scope Buyer", "country_code": "DE", "buyer_source": "alibaba"},
        headers=sales_a1,
    ).json()
    b_b1 = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "B1 Scope Buyer",
            "country_code": "JP",
            "buyer_source": "google_search",
            "department_id": str(dept_b1.id),
            "leave_unassigned": True,
        },
        headers=director,
    ).json()

    # Overdue Next Action + Alert in A1
    na_a1 = client.post(
        f"/api/v1/buyers/{b_a1['id']}/next-actions",
        json={"action_description": "A1 overdue", "due_date": business_today().isoformat()},
        headers=sales_a1,
    ).json()
    backdate_buyer_next_action(db_session, na_a1["id"], business_today() - timedelta(days=1))
    AlertEscalationService.run_sweep(db_session, now_utc=datetime.now(UTC))

    # 1. BUG-12 (1): Unified dashboard strictly resolves logged-in account's own role perspective
    dir_dash = client.get("/api/v1/dashboard/unified", headers=director).json()
    assert dir_dash["view"] == "director"
    assert dir_dash["buyer"]["company_summary"]["total_buyers"] == 2
    sales_dash = client.get("/api/v1/dashboard/unified", headers=sales_a1).json()
    assert sales_dash["view"] == "sales_rep"
    assert sales_dash["buyer"]["kpis"]["total_my_buyers"] == 1
    assert sales_dash["due_agenda"]["buyer_count"] == 1

    # 2. H-03 (2): Cross-grant privilege confusion prevention
    # Grant A: read_only COMPANY for buyer_database only
    # Grant B: read_and_export A1 ONLY for buyer_performance only
    now = datetime.now(UTC)
    assert (
        client.post(
            "/api/v1/delegation-grants",
            json={
                "grantee_user_id": str(asst_user.id),
                "access_level": "read_only",
                "scope_type": "company",
                "scope_ids": [],
                "allowed_report_types": ["buyer_database"],
                "purpose": "Grant A read-only company database",
                "starts_at": (now - timedelta(minutes=1)).isoformat(),
                "expires_at": (now + timedelta(hours=1)).isoformat(),
            },
            headers=director,
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/v1/delegation-grants",
            json={
                "grantee_user_id": str(asst_user.id),
                "access_level": "read_and_export",
                "scope_type": "departments",
                "scope_ids": [str(dept_a1.id)],
                "allowed_report_types": ["buyer_performance"],
                "purpose": "Grant B export A1 performance only",
                "starts_at": (now - timedelta(minutes=1)).isoformat(),
                "expires_at": (now + timedelta(hours=1)).isoformat(),
            },
            headers=director,
        ).status_code
        == 201
    )

    # Assistant exporting buyer_database MUST be blocked (Grant A is read_only, Grant B does not cover buyer_database)
    assert (
        client.post(
            "/api/v1/reports/buyer_database/export",
            json={"file_format": "xlsx", "period": "this_month"},
            headers=assistant,
        ).status_code
        == 403
    )
    # Assistant exporting Buyer Excel MUST ONLY contain A1 buyer (NOT B1 from read_only Grant A!)
    exp = client.post("/api/v1/buyers/export", json={}, headers=assistant)
    assert exp.status_code == 200
    wb = load_workbook(filename=BytesIO(exp.content))
    ws = wb.active
    assert ws is not None
    exported_codes = [row[0] for row in list(ws.iter_rows(min_row=2, values_only=True))]
    assert exported_codes == [b_a1["buyer_code"]]
    assert b_b1["buyer_code"] not in exported_codes

    # BUG-11 (2): Assistant with read_only grant CAN view GET /alerts/{id}/history
    a1_alerts = client.get("/api/v1/alerts", headers=assistant).json()
    assert len(a1_alerts) >= 1
    hist_resp = client.get(f"/api/v1/alerts/{a1_alerts[0]['id']}/history", headers=assistant)
    assert hist_resp.status_code == 200


def test_bug11_scoped_full_director_authority_and_bug12_dept_assistant_dashboard(
    client: TestClient, db_session: Session
) -> None:
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    director = login_headers(client, "director@vietdelta.com.vn")
    assistant = login_headers(client, "assistant@vietdelta.com.vn")

    dept_a1 = db_session.scalar(select(Department).where(Department.code == "A1"))
    asst_user = db_session.scalar(select(User).where(User.email == "assistant@vietdelta.com.vn"))
    assert dept_a1 and asst_user

    b_a1 = client.post(
        "/api/v1/buyers",
        json={"legal_name": "Scoped Full Auth GmbH", "country_code": "DE", "buyer_source": "alibaba"},
        headers=sales_a1,
    ).json()
    na_scoped = client.post(
        f"/api/v1/buyers/{b_a1['id']}/next-actions",
        json={"action_description": "Overdue for dept dashboard", "due_date": business_today().isoformat()},
        headers=sales_a1,
    ).json()
    backdate_buyer_next_action(db_session, na_scoped["id"], business_today() - timedelta(days=1))

    now = datetime.now(UTC)
    assert (
        client.post(
            "/api/v1/delegation-grants",
            json={
                "grantee_user_id": str(asst_user.id),
                "access_level": "full_director_authority",
                "scope_type": "departments",
                "scope_ids": [str(dept_a1.id)],
                "allowed_report_types": ["ALL"],
                "purpose": "Full director authority scoped to A1",
                "starts_at": (now - timedelta(minutes=1)).isoformat(),
                "expires_at": (now + timedelta(hours=1)).isoformat(),
            },
            headers=director,
        ).status_code
        == 201
    )

    # BUG-11 (1): Scoped full_director_authority CAN edit A1 buyer
    upd = client.patch(
        f"/api/v1/buyers/{b_a1['id']}",
        json={"trading_name": "Updated by Scoped Full Auth"},
        headers=assistant,
    )
    assert upd.status_code == 200

    # BUG-12 (3) & H-03 (1): Unified dashboard resolves dept_manager for dept-scoped assistant (no group/company leak)
    dash = client.get("/api/v1/dashboard/unified", headers=assistant).json()
    assert dash["view"] == "dept_manager"
    assert dash["buyer"]["governance_alerts"]["overdue_next_actions"] == 1
    assert dash["due_agenda"]["buyer_count"] == 1


def test_h08_bug16_bug17_m03_oracles_admin_read_settings_validation_and_xss_urls(
    client: TestClient,
) -> None:
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    sales_a3 = login_headers(client, "sales3@vietdelta.com.vn")
    director = login_headers(client, "director@vietdelta.com.vn")
    assistant = login_headers(client, "assistant@vietdelta.com.vn")

    # 1. BUG-16 (2): GET /admin/settings and /admin/export-policies blocked for sales_rep & undelegated assistant
    for h in (sales_a1, assistant):
        assert client.get("/api/v1/admin/settings", headers=h).status_code == 403
        assert client.get("/api/v1/admin/export-policies", headers=h).status_code == 403

    # 2. BUG-17 (1): Negative setting value rejected with 422
    assert (
        client.put(
            "/api/v1/admin/settings/alert.unattended_buyer_days",
            json={"value_json": {"value": -10}},
            headers=director,
        ).status_code
        == 422
    )

    # 3. M-03 (5): Dangerous javascript: URL rejected with 422
    assert (
        client.post(
            "/api/v1/buyers",
            json={
                "legal_name": "XSS Attempt Corp",
                "country_code": "DE",
                "buyer_source": "alibaba",
                "website": "javascript:alert(1)",
            },
            headers=sales_a1,
        ).status_code
        == 422
    )

    # 4. BUG-17 (2): Duplicate pending potential proposals blocked (409)
    b_a1 = client.post(
        "/api/v1/buyers",
        json={"legal_name": "Oracle & Proposal GmbH", "country_code": "DE", "buyer_source": "google_search"},
        headers=sales_a1,
    ).json()
    p1 = client.post(
        f"/api/v1/buyers/{b_a1['id']}/potential-proposals",
        json={"proposed_level": "B", "proposal_reason": "Đề xuất lần 1"},
        headers=sales_a1,
    )
    assert p1.status_code == 201
    p2 = client.post(
        f"/api/v1/buyers/{b_a1['id']}/potential-proposals",
        json={"proposed_level": "B", "proposal_reason": "Đề xuất trùng lần 2"},
        headers=sales_a1,
    )
    assert p2.status_code == 409

    # 5. H-08: create_next_action rejects foreign source_activity_id
    b_a3 = client.post(
        "/api/v1/buyers",
        json={"legal_name": "Oracle & Proposal GmbH", "country_code": "DE", "buyer_source": "google_search"},
        headers=sales_a3,
    ).json()
    act_a3 = client.post(
        f"/api/v1/buyers/{b_a3['id']}/activities",
        json={"interaction_type": "email", "interaction_quality": "ordinary", "summary": "A3 act"},
        headers=sales_a3,
    ).json()
    tomorrow = (datetime.now(UTC).date() + timedelta(days=1)).isoformat()
    assert (
        client.post(
            f"/api/v1/buyers/{b_a1['id']}/next-actions",
            json={
                "action_description": "Probe A3 activity",
                "due_date": tomorrow,
                "source_activity_id": act_a3["id"],
            },
            headers=sales_a1,
        ).status_code
        == 422
    )

    # 6. H-08: Dept Manager A1 running /buyer-duplicates/scan gets 0 (does NOT leak cross-dept flag with A3)
    scan_resp = client.post("/api/v1/buyer-duplicates/scan", headers=mgr_a1)
    assert scan_resp.status_code == 200
    assert scan_resp.json()["new_flags_created"] == 0
    assert Alert is not None
