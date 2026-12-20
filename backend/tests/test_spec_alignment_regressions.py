"""Comprehensive regression suite covering all finalized Viet Delta spec rules (SA-04..SA-24)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.celery_app import celery_app
from app.core.timezone import BUSINESS_TIMEZONE_NAME, business_today
from app.shared.models import AuditLog, Department, ProductGroup, SalesGroup, SystemSetting, User
from tests.conftest import login_headers


def test_sa04_sa05_it_isolation_and_director_delegation_update_dual_audit(
    client: TestClient, db_session: Session
) -> None:
    director = login_headers(client, "director@vietdelta.com.vn")
    it_admin = login_headers(client, "it.admin@vietdelta.com.vn")
    assistant = login_headers(client, "assistant@vietdelta.com.vn")

    asst_user = db_session.scalar(select(User).where(User.email == "assistant@vietdelta.com.vn"))
    assert asst_user is not None

    # SA-04: IT strictly blocked from all business endpoints, Buyer imports, KPI targets, and delegation management
    assert client.get("/api/v1/buyers", headers=it_admin).status_code == 403
    assert client.get("/api/v1/buyers/module-info", headers=it_admin).status_code == 403
    assert client.get("/api/v1/buyer-imports/template", headers=it_admin).status_code == 403
    assert client.get("/api/v1/opportunities", headers=it_admin).status_code == 403
    assert client.get("/api/v1/delegation-grants", headers=it_admin).status_code == 403
    assert client.get("/api/v1/admin/kpi-targets", headers=it_admin).status_code == 403

    # Director creates, updates (PATCH), and verifies delegation grant
    now = datetime.now(UTC)
    created = client.post(
        "/api/v1/delegation-grants",
        json={
            "grantee_user_id": str(asst_user.id),
            "access_level": "read_only",
            "scope_type": "company",
            "scope_ids": [],
            "allowed_report_types": ["ALL"],
            "purpose": "Xem báo cáo tháng",
            "starts_at": (now - timedelta(minutes=1)).isoformat(),
            "expires_at": (now + timedelta(hours=2)).isoformat(),
        },
        headers=director,
    )
    assert created.status_code == 201, created.text
    grant_id = created.json()["id"]

    # IT cannot PATCH or revoke delegation grant
    assert (
        client.patch(
            f"/api/v1/delegation-grants/{grant_id}",
            json={"access_level": "full_director_authority", "reason": "IT thử sửa"},
            headers=it_admin,
        ).status_code
        == 403
    )

    # Director upgrades grant to full_director_authority via PATCH
    updated = client.patch(
        f"/api/v1/delegation-grants/{grant_id}",
        json={
            "access_level": "full_director_authority",
            "purpose": "Ủy quyền toàn quyền Giám đốc trong chuyến công tác",
            "reason": "Giám đốc điều chỉnh mức ủy quyền",
        },
        headers=director,
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["access_level"] == "full_director_authority"

    # SA-05: Assistant with full_director_authority can configure 3-tier KPI targets with dual audit trail
    kpi_put = client.put(
        "/api/v1/admin/kpi-targets",
        json={
            "period": business_today().strftime("%Y-%m"),
            "sales_reps": {},
            "departments": {},
            "groups": {},
            "reason": "Trợ lý được ủy quyền cập nhật KPI",
        },
        headers=assistant,
    )
    assert kpi_put.status_code == 200, kpi_put.text
    audit = db_session.scalar(
        select(AuditLog)
        .where(AuditLog.action == "kpi_targets.updated")
        .order_by(AuditLog.occurred_at.desc())
    )
    assert audit is not None
    assert audit.actor_user_id == asst_user.id
    assert str(audit.delegation_grant_id) == grant_id


def test_sa09_three_tier_usd_profit_kpi_rollup_and_dashboards(
    client: TestClient, db_session: Session
) -> None:
    director = login_headers(client, "director@vietdelta.com.vn")
    grp_a = login_headers(client, "group.a@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    it_admin = login_headers(client, "it.admin@vietdelta.com.vn")

    dept_a1 = db_session.scalar(select(Department).where(Department.code == "A1"))
    group_a = db_session.scalar(select(SalesGroup).where(SalesGroup.code == "GROUP_A"))
    sales1_user = db_session.scalar(
        select(User).where(User.email == "sales1@vietdelta.com.vn", User.is_active.is_(True))
    )
    assert dept_a1 and group_a and sales1_user

    # Add a second sales rep in A1 to verify Tier 1 -> Tier 2 -> Tier 3 roll-up
    rep2 = client.post(
        "/api/v1/users",
        json={
            "email": "sales1_kpi2@vietdelta.com.vn",
            "full_name": "Sales A1 KPI 2",
            "role": "sales_rep",
            "department_id": str(dept_a1.id),
            "password": "Password@2026",
        },
        headers=it_admin,
    ).json()

    period = business_today().strftime("%Y-%m")
    kpi_resp = client.put(
        "/api/v1/admin/kpi-targets",
        json={
            "period": period,
            "sales_reps": {
                str(sales1_user.id): "10000.00",
                rep2["id"]: "20000.00",
            },
            "reason": "Ban hành KPI tháng lợi nhuận USD",
        },
        headers=director,
    )
    assert kpi_resp.status_code == 200, kpi_resp.text
    kpi_data = kpi_resp.json()
    assert Decimal(kpi_data["company"]) == Decimal("30000.0000")
    assert Decimal(kpi_data["departments"][str(dept_a1.id)]) == Decimal("30000.0000")
    assert Decimal(kpi_data["groups"][str(group_a.id)]) == Decimal("30000.0000")
    dept_a1_row = next(d for d in kpi_data["department_rows"] if d["department_id"] == str(dept_a1.id))
    assert Decimal(dept_a1_row["effective_target_usd"]) == Decimal("30000.0000")
    group_a_row = next(g for g in kpi_data["group_rows"] if g["group_id"] == str(group_a.id))
    assert Decimal(group_a_row["effective_target_usd"]) == Decimal("30000.0000")

    # Create a confirmed Export Order in current month for sales1 with Actual Profit = 5,000 USD
    pg = db_session.scalar(select(ProductGroup).where(ProductGroup.is_active.is_(True)))
    assert pg is not None
    buyer = client.post(
        "/api/v1/buyers",
        json={"legal_name": "KPI Order Corp", "country_code": "DE", "buyer_source": "alibaba"},
        headers=sales_a1,
    ).json()
    order_resp = client.post(
        "/api/v1/export-orders",
        json={
            "buyer_id": buyer["id"],
            "is_direct_buyer_order": True,
            "primary_product_group_id": str(pg.id),
            "confirmation_date": business_today().isoformat(),
            "currency_code": "USD",
            "actual_export_revenue": "50000.0000",
            "actual_purchasing_cost": "40000.0000",
            "actual_export_cost": "5000.0000",
        },
        headers=sales_a1,
    )
    assert order_resp.status_code == 201, order_resp.text
    order = order_resp.json()
    assert client.post(f"/api/v1/export-orders/{order['id']}/submit-profit", headers=sales_a1).status_code == 200
    assert (
        client.post(
            f"/api/v1/export-orders/{order['id']}/confirm-profit",
            json={"note": "Xác nhận lợi nhuận thực tế"},
            headers=mgr_a1,
        ).status_code
        == 200
    )

    # Verify KPI % across all 4 dashboard views (Sales Rep = 50%, Dept A1 = 16.67%, Group A = 16.67%, Director = 16.67%)
    d_rep = client.get("/api/v1/dashboard/unified", headers=sales_a1).json()["opportunity"]["kpis"]
    assert d_rep["kpi_period"] == period
    assert Decimal(d_rep["kpi_target_usd"]) == Decimal("10000.0000")
    assert Decimal(d_rep["kpi_completion_pct"]) == Decimal("50.00")

    d_mgr_full = client.get("/api/v1/dashboard/unified", headers=mgr_a1).json()
    d_mgr = d_mgr_full["opportunity"]["kpis"]
    assert Decimal(d_mgr["kpi_target_usd"]) == Decimal("30000.0000")
    assert Decimal(d_mgr["kpi_completion_pct"]) == Decimal("16.67")
    assert Decimal(d_mgr_full["buyer"]["business_results"]["kpi_completion_pct"]) == Decimal("16.67")

    d_grp = client.get("/api/v1/dashboard/unified", headers=grp_a).json()["opportunity"]["kpis"]
    assert Decimal(d_grp["kpi_target_usd"]) == Decimal("30000.0000")
    assert Decimal(d_grp["kpi_completion_pct"]) == Decimal("16.67")

    d_dir = client.get("/api/v1/dashboard/unified", headers=director).json()["opportunity"]["kpis"]
    assert Decimal(d_dir["kpi_target_usd"]) == Decimal("30000.0000")
    assert Decimal(d_dir["kpi_completion_pct"]) == Decimal("16.67")


def test_sa13_manager_handover_required_on_offboard_and_emergency_fallback(
    client: TestClient, db_session: Session
) -> None:
    director = login_headers(client, "director@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    mgr_a3 = login_headers(client, "manager.a3@vietdelta.com.vn")
    grp_a = login_headers(client, "group.a@vietdelta.com.vn")

    dept_a1 = db_session.scalar(select(Department).where(Department.code == "A1"))
    mgr_a1_user = db_session.scalar(select(User).where(User.email == "manager.a1@vietdelta.com.vn"))
    mgr_a3_user = db_session.scalar(select(User).where(User.email == "manager.a3@vietdelta.com.vn"))
    assert dept_a1 and mgr_a1_user and mgr_a3_user

    # Manager A1 owns a Buyer directly
    b_mgr = client.post(
        "/api/v1/buyers",
        json={"legal_name": "Manager Handover GmbH", "country_code": "DE", "buyer_source": "alibaba"},
        headers=mgr_a1,
    ).json()

    # 1. Offboarding Dept Manager WITHOUT successor or emergency flag -> blocked 409 MANAGER_HANDOVER_REQUIRED
    blocked = client.post(
        f"/api/v1/users/{mgr_a1_user.id}/offboard",
        json={"reason": "Trưởng phòng A1 nghỉ việc"},
        headers=director,
    )
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "MANAGER_HANDOVER_REQUIRED"

    # 2. Create successor in Dept A1 and offboard WITH handover -> Buyer & Department.manager_user_id transfer!
    successor = client.post(
        "/api/v1/users",
        json={
            "email": "manager.a1.new@vietdelta.com.vn",
            "full_name": "New Manager A1",
            "role": "dept_manager",
            "department_id": str(dept_a1.id),
            "password": "Password@2026",
        },
        headers=director,
    ).json()
    ok_handover = client.post(
        f"/api/v1/users/{mgr_a1_user.id}/offboard",
        json={
            "reason": "Bàn giao cho Trưởng phòng A1 kế nhiệm",
            "successor_user_id": successor["id"],
        },
        headers=director,
    )
    assert ok_handover.status_code == 200, ok_handover.text

    db_session.refresh(dept_a1)
    assert str(dept_a1.manager_user_id) == successor["id"]
    new_mgr_headers = login_headers(client, "manager.a1.new@vietdelta.com.vn", "Password@2026")
    b_after = client.get(f"/api/v1/buyers/{b_mgr['id']}", headers=new_mgr_headers).json()
    assert b_after["owner_user_id"] == successor["id"]
    assert b_after["assignment_status"] == "assigned"

    # 3. Emergency offboard of Dept A3 Manager WITHOUT successor (force_emergency_without_handover=True)
    b_a3 = client.post(
        "/api/v1/buyers",
        json={"legal_name": "Emergency Handover A3", "country_code": "DE", "buyer_source": "alibaba"},
        headers=mgr_a3,
    ).json()
    emerg = client.post(
        f"/api/v1/users/{mgr_a3_user.id}/offboard",
        json={
            "reason": "Nghỉ đột xuất không kịp bàn giao",
            "force_emergency_without_handover": True,
        },
        headers=director,
    )
    assert emerg.status_code == 200, emerg.text
    assert client.get(f"/api/v1/buyers/{b_a3['id']}", headers=grp_a).json()["assignment_status"] == "pending_reassignment"
    # Group Manager received escalation alert
    gm_alerts = client.get("/api/v1/alerts?alert_type=buyer_pending_reassignment", headers=grp_a).json()
    assert len(gm_alerts) >= 1


def test_buyer_and_opportunity_validations_proposals_search_locking_and_timezone(
    client: TestClient, db_session: Session
) -> None:
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")

    # 1. Seeded ui.default_page_size is 20 and Outlook beat task is removed
    page_setting = db_session.get(SystemSetting, "ui.default_page_size")
    assert page_setting is not None and page_setting.value_json.get("value") == 20
    assert "outlook-delta-sync-every-10m" not in celery_app.conf.beat_schedule
    assert BUSINESS_TIMEZONE_NAME == "Asia/Ho_Chi_Minh"

    # 2. Contact requires >= 1 channel (Email/Phone/WhatsApp)
    b = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Nordic Spec Validation AB",
            "country_code": "DE",
            "buyer_source": "alibaba",
            "initial_contact": {
                "contact_name": "Sven Lindqvist",
                "email": "sven@nordicspec.se",
                "phone": "+46701234567",
            },
        },
        headers=sales_a1,
    ).json()
    bid = b["id"]

    assert (
        client.post(
            f"/api/v1/buyers/{bid}/contacts",
            json={"contact_name": "No Channel Person"},
            headers=sales_a1,
        ).status_code
        == 422
    )

    # 3. Duplicate active Contact email inside SAME Buyer blocked (409 DUPLICATE_CONTACT_EMAIL_IN_BUYER)
    dup_c = client.post(
        f"/api/v1/buyers/{bid}/contacts",
        json={"contact_name": "Sven Duplicate", "email": "SVEN@nordicspec.se"},
        headers=sales_a1,
    )
    assert dup_c.status_code == 409
    assert dup_c.json()["error"]["code"] == "DUPLICATE_CONTACT_EMAIL_IN_BUYER"

    # 4. Buyer search finds Buyer by Contact name, Contact email, and Contact phone
    for term in ("Sven Lindqvist", "sven@nordicspec.se", "46701234567"):
        res = client.get(f"/api/v1/buyers?q={term}", headers=sales_a1)
        assert res.status_code == 200
        assert any(item["id"] == bid for item in res.json()["items"])

    # 5. Optimistic locking on Buyer PATCH (409 CONCURRENT_MODIFICATION)
    stale_ts = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
    stale_patch = client.patch(
        f"/api/v1/buyers/{bid}",
        json={"trading_name": "Stale Edit", "expected_updated_at": stale_ts},
        headers=sales_a1,
    )
    assert stale_patch.status_code == 409
    assert stale_patch.json()["error"]["code"] == "CONCURRENT_MODIFICATION"

    # 6. Rejecting status request requires decision_note (>= 3 chars); proposer can self-cancel pending requests
    req1 = client.post(
        f"/api/v1/buyers/{bid}/status-requests",
        json={
            "request_kind": "status_change",
            "target_status": "paused",
            "proposal_reason": "Tạm ngưng theo dõi 30 ngày",
        },
        headers=sales_a1,
    ).json()
    assert (
        client.post(
            f"/api/v1/buyer-status-requests/{req1['id']}/decide",
            json={"decision": "rejected", "decision_note": ""},
            headers=mgr_a1,
        ).status_code
        == 422
    )
    cancel_req = client.post(
        f"/api/v1/buyer-status-requests/{req1['id']}/cancel",
        json={"reason": "Nhân viên hủy yêu cầu do khách vừa phản hồi"},
        headers=sales_a1,
    )
    assert cancel_req.status_code == 200
    assert cancel_req.json()["decision_status"] == "cancelled"

    # Pending potential proposal self-cancel + Dept Manager 1-step direct potential & special classification
    pprop = client.post(
        f"/api/v1/buyers/{bid}/potential-proposals",
        json={"proposed_level": "B", "proposal_reason": "Có trao đổi sơ bộ"},
        headers=sales_a1,
    ).json()
    assert (
        client.post(
            f"/api/v1/buyer-potential-proposals/{pprop['id']}/cancel",
            json={"reason": "Hủy để cập nhật thêm bằng chứng"},
            headers=sales_a1,
        ).json()["decision_status"]
        == "cancelled"
    )
    direct_pot = client.post(
        f"/api/v1/buyers/{bid}/potential",
        json={
            "potential_level": "A",
            "criteria_real_demand_evidence": "Khách đã gửi RFQ 2 cont 40ft",
            "reason": "Trưởng phòng gán trực tiếp nhóm A",
        },
        headers=mgr_a1,
    )
    assert direct_pot.status_code == 200
    assert direct_pot.json()["potential_level"] == "A"

    direct_sc = client.post(
        f"/api/v1/buyers/{bid}/special-classification",
        json={
            "special_classification": "not_qualified",
            "reason": "Trưởng phòng xác nhận không phù hợp năng lực cung ứng",
        },
        headers=mgr_a1,
    )
    assert direct_sc.status_code == 200
    assert direct_sc.json()["special_classification"] == "not_qualified"
    assert direct_sc.json()["requires_next_action"] is False

    # 7. Future occurred_at rejected (422) on Buyer Activity, Opportunity Activity, and Negotiation Note
    future_ts = (datetime.now(UTC) + timedelta(hours=3)).isoformat()
    assert (
        client.post(
            f"/api/v1/buyers/{bid}/activities",
            json={
                "interaction_type": "email",
                "interaction_quality": "ordinary",
                "occurred_at": future_ts,
                "summary": "Future email attempt",
            },
            headers=sales_a1,
        ).status_code
        == 422
    )

    pg = db_session.scalar(select(ProductGroup).where(ProductGroup.is_active.is_(True)))
    assert pg is not None
    opp = client.post(
        "/api/v1/opportunities",
        json={"buyer_id": bid, "line_items": [{"product_group_id": str(pg.id), "product_name": "Coconut Water"}]},
        headers=sales_a1,
    ).json()
    assert (
        client.patch(
            f"/api/v1/opportunities/{opp['id']}",
            json={"incoterms": "FOB", "expected_updated_at": stale_ts},
            headers=sales_a1,
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/api/v1/opportunities/{opp['id']}/activities",
            json={
                "interaction_type": "email",
                "interaction_quality": "ordinary",
                "occurred_at": future_ts,
                "summary": "Future opp activity",
            },
            headers=sales_a1,
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/opportunities/{opp['id']}/negotiation-notes",
            json={
                "topic": "selling_price",
                "occurred_at": future_ts,
                "summary": "Future negotiation note",
            },
            headers=sales_a1,
        ).status_code
        == 422
    )

    # 8. Next Action cancel endpoint works cleanly
    na = client.post(
        f"/api/v1/buyers/{bid}/next-actions",
        json={
            "action_description": "Kiểm tra lại mẫu",
            "due_date": (business_today() + timedelta(days=2)).isoformat(),
        },
        headers=sales_a1,
    ).json()
    cancelled_na = client.post(
        f"/api/v1/next-actions/{na['id']}/cancel",
        json={"reason": "Không còn cần thực hiện bước này"},
        headers=sales_a1,
    )
    assert cancelled_na.status_code == 200
    assert cancelled_na.json()["status"] == "cancelled"
