"""Regression tests for LOW-severity bugs & UX fixes (BUG-17, UX-02, UX-04)."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.buyer.models import Alert, Buyer
from app.modules.opportunity.models import Opportunity
from app.shared.models import Product, ProductGroup, User
from tests.conftest import login_headers


def _setup_buyer_and_opp(
    client: TestClient, db_session: Session, headers: dict[str, str], name: str = "Baltic Food GmbH"
) -> tuple[dict, dict, ProductGroup]:
    buyer_resp = client.post(
        "/api/v1/buyers",
        json={"legal_name": name, "country_code": "DE", "buyer_source": "alibaba"},
        headers=headers,
    )
    assert buyer_resp.status_code == 201, buyer_resp.text
    buyer = buyer_resp.json()

    pg = db_session.scalar(select(ProductGroup).where(ProductGroup.code == "frozen_food"))
    prod = db_session.scalar(select(Product).where(Product.code == "frozen_mango"))
    assert pg is not None and prod is not None

    opp_resp = client.post(
        "/api/v1/opportunities",
        json={
            "buyer_id": buyer["id"],
            "line_items": [
                {
                    "product_group_id": str(pg.id),
                    "product_id": str(prod.id),
                    "product_name": prod.name,
                    "pricing_mode": "unit_based",
                    "currency_code": "USD",
                    "quantity": "10",
                    "unit": "MT",
                    "unit_selling_price": "2000",
                    "unit_purchasing_price": "1500",
                }
            ],
        },
        headers=headers,
    )
    assert opp_resp.status_code == 201, opp_resp.text
    return buyer, opp_resp.json(), pg


def test_bug17_opportunity_alert_history_and_vietnamese_no_action_error(
    client: TestClient, db_session: Session
) -> None:
    """BUG-17: Opportunity alert history endpoint works with strict scoping & 422 message is Vietnamese."""
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    mgr_a3 = login_headers(client, "manager.a3@vietdelta.com.vn")
    it_admin = login_headers(client, "it.admin@vietdelta.com.vn")

    buyer, opp, _ = _setup_buyer_and_opp(client, db_session, sales_a1)

    # Backdate Opportunity & Buyer so both M2 and M1 alerts fire on sweep
    old_ts = datetime.now(UTC) - timedelta(days=35)
    opp_row = db_session.get(Opportunity, UUID(opp["id"]))
    buyer_row = db_session.get(Buyer, UUID(buyer["id"]))
    assert opp_row is not None and buyer_row is not None
    opp_row.created_at = old_ts
    opp_row.stage_entered_at = old_ts
    buyer_row.created_at = old_ts
    db_session.commit()

    sweep = client.post("/api/v1/opportunity-alerts/run-sweep", headers=mgr_a1)
    assert sweep.status_code == 200, sweep.text
    assert sweep.json()["created_alerts"] >= 1

    alerts = client.get("/api/v1/opportunity-alerts", headers=mgr_a1)
    assert alerts.status_code == 200
    assert len(alerts.json()) >= 1
    alert_id = alerts.json()[0]["id"]
    # Alert is currently at sales_rep level -> Dept Manager only has read-only supervision (403 on PATCH)
    assert alerts.json()[0]["can_update_status"] is False
    mgr_blocked = client.patch(
        f"/api/v1/opportunity-alerts/{alert_id}/status",
        json={"status": "accepted", "resolution_reason": "Thử cập nhật thay nhân viên"},
        headers=mgr_a1,
    )
    assert mgr_blocked.status_code == 403
    assert mgr_blocked.json()["error"]["code"] == "FORBIDDEN_ALERT_NOT_ASSIGNED_TO_YOU"

    # Sales Rep is strictly blocked (403) from setting 'no_action_required' (Dept Manager+ only)
    rep_no_action = client.patch(
        f"/api/v1/opportunity-alerts/{alert_id}/status",
        json={"status": "no_action_required", "resolution_reason": "Thử tự đóng"},
        headers=sales_a1,
    )
    assert rep_no_action.status_code == 403
    assert rep_no_action.json()["error"]["code"] == "FORBIDDEN_NO_ACTION_REQUIRED_ROLE"

    # Update status by assigned sales_rep and inspect inline history endpoint as Dept Manager
    ok_status = client.patch(
        f"/api/v1/opportunity-alerts/{alert_id}/status",
        json={"status": "accepted", "resolution_reason": "Đã tiếp nhận kiểm tra tiến độ"},
        headers=sales_a1,
    )
    assert ok_status.status_code == 200, ok_status.text

    hist = client.get(f"/api/v1/opportunity-alerts/{alert_id}/history", headers=mgr_a1)
    assert hist.status_code == 200, hist.text
    entries = hist.json()
    assert len(entries) >= 2
    assert any(
        e["event_type"] == "status_changed"
        and e["from_status"] == "new"
        and e["to_status"] == "accepted"
        and e["acted_by_name"]
        for e in entries
    )
    assert any(e["event_type"] == "created" for e in entries)

    # Cross-department isolation (404) & IT admin blocked (403)
    cross_hist = client.get(f"/api/v1/opportunity-alerts/{alert_id}/history", headers=mgr_a3)
    assert cross_hist.status_code == 404
    it_hist = client.get(f"/api/v1/opportunity-alerts/{alert_id}/history", headers=it_admin)
    assert it_hist.status_code == 403

    # Verify M1 Buyer alert: sales_rep blocked (403) on no_action_required,
    # and Dept Manager (after escalation) gets Vietnamese 422 when omitting reason!
    b_sweep = client.post("/api/v1/alerts/sweep", headers=mgr_a1)
    assert b_sweep.status_code == 200
    b_alert = db_session.scalar(select(Alert).where(Alert.buyer_id == UUID(buyer["id"])))
    assert b_alert is not None
    b_rep_forbidden = client.patch(
        f"/api/v1/alerts/{b_alert.id}/status",
        json={"status": "no_action_required", "resolution_reason": "Thử tự đóng"},
        headers=sales_a1,
    )
    assert b_rep_forbidden.status_code == 403
    assert b_rep_forbidden.json()["error"]["code"] == "FORBIDDEN_NO_ACTION_REQUIRED_ROLE"

    # Reassign Buyer alert to Dept Manager to verify 422 Vietnamese wording when reason is empty
    mgr_a1_user = db_session.scalar(select(User).where(User.email == "manager.a1@vietdelta.com.vn"))
    assert mgr_a1_user is not None
    b_alert.assigned_to_user_id = mgr_a1_user.id
    b_alert.current_level = "dept_manager"
    db_session.commit()
    b_bad = client.patch(
        f"/api/v1/alerts/{b_alert.id}/status",
        json={"status": "no_action_required", "resolution_reason": ""},
        headers=mgr_a1,
    )
    assert b_bad.status_code == 422
    assert "Không cần xử lý" in b_bad.json()["error"]["message"]
    assert "No Action Required" not in b_bad.json()["error"]["message"]


def test_ux02_unified_dashboard_aggregates_pending_approvals_across_modules(
    client: TestClient, db_session: Session
) -> None:
    """UX-02: Dept Manager Unified Dashboard counts pending Opportunity & Export Order approvals via Public Services."""
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    mgr_a3 = login_headers(client, "manager.a3@vietdelta.com.vn")

    buyer, opp, pg = _setup_buyer_and_opp(client, db_session, sales_a1, name="Pending Approval Co")

    # 1. Pending Opportunity Priority Proposal
    p_resp = client.post(
        f"/api/v1/opportunities/{opp['id']}/priority-proposals",
        json={"proposed_priority": "A", "proposal_reason": "Khách hàng nhập khẩu định kỳ lớn"},
        headers=sales_a1,
    )
    assert p_resp.status_code == 201, p_resp.text

    # 2. Pending Opportunity Stage Request (On Hold)
    review_date = (datetime.now(UTC) + timedelta(days=30)).date().isoformat()
    s_resp = client.post(
        f"/api/v1/opportunities/{opp['id']}/stage-requests",
        json={
            "request_kind": "on_hold",
            "proposal_reason": "Khách hẹn lại tháng sau",
            "on_hold_review_date": review_date,
        },
        headers=sales_a1,
    )
    assert s_resp.status_code == 201, s_resp.text

    # 3. Export Order confirmed + pending Actual Order Profit adjustment
    ord_resp = client.post(
        "/api/v1/export-orders",
        json={
            "buyer_id": buyer["id"],
            "is_direct_buyer_order": False,
            "primary_product_group_id": str(pg.id),
            "currency_code": "USD",
            "actual_export_revenue": "10000",
            "actual_purchasing_cost": "6500",
            "actual_export_cost": "500",
        },
        headers=sales_a1,
    )
    assert ord_resp.status_code == 201, ord_resp.text
    order_id = ord_resp.json()["id"]

    conf_resp = client.post(
        f"/api/v1/export-orders/{order_id}/confirm-profit",
        json={"note": "Xác nhận LN thực ban đầu"},
        headers=mgr_a1,
    )
    assert conf_resp.status_code == 200, conf_resp.text

    adj_resp = client.post(
        f"/api/v1/export-orders/{order_id}/profit-adjustments",
        json={
            "actual_export_revenue": "10000",
            "actual_purchasing_cost": "6500",
            "actual_export_cost": "700",
            "reason": "Phát sinh thêm phí kiểm dịch thực vật tại cảng",
        },
        headers=sales_a1,
    )
    assert adj_resp.status_code == 201, adj_resp.text

    # Dept Manager A1 unified dashboard must reflect 2 Opportunity + 1 Export Order pending approvals
    dash_a1 = client.get("/api/v1/dashboard/unified", headers=mgr_a1)
    assert dash_a1.status_code == 200, dash_a1.text
    cm = dash_a1.json()["cross_module"]
    assert cm["opportunity_pending_approvals"] == 2
    assert cm["export_order_pending_approvals"] == 1
    assert cm["total_pending_approvals"] == cm["buyer_pending_approvals"] + 3

    # Dept Manager A3 (different department) must see 0
    dash_a3 = client.get("/api/v1/dashboard/unified", headers=mgr_a3)
    assert dash_a3.status_code == 200
    assert dash_a3.json()["cross_module"]["total_pending_approvals"] == 0


def test_ux04_negotiation_timeline_titles_localized_in_vietnamese(
    client: TestClient, db_session: Session
) -> None:
    """UX-04: Unified timeline renders Vietnamese negotiation topic labels instead of raw snake_case enum keys."""
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    _, opp, _ = _setup_buyer_and_opp(client, db_session, sales_a1, name="Negotiation Vi GmbH")

    expected_titles = {
        "selling_price": "Đàm phán (Giá bán)",
        "incoterms": "Đàm phán (Điều kiện giao hàng (Incoterms))",
        "packaging_label": "Đàm phán (Đóng gói / Nhãn mác)",
        "delivery_time": "Đàm phán (Thời gian giao hàng)",
        "spec_quality": "Đàm phán (Quy cách / Chất lượng)",
        "special_agreements": "Đàm phán (Thỏa thuận đặc biệt)",
    }

    for topic in expected_titles:
        r = client.post(
            f"/api/v1/opportunities/{opp['id']}/negotiation-notes",
            json={"topic": topic, "summary": f"Trao đổi nội dung {topic}"},
            headers=sales_a1,
        )
        assert r.status_code == 201, r.text

    tl = client.get(
        f"/api/v1/opportunities/{opp['id']}/timeline?event_kind=negotiation",
        headers=sales_a1,
    )
    assert tl.status_code == 200, tl.text
    titles = {ev["sub_type"]: ev["title"] for ev in tl.json()}
    for topic, expected in expected_titles.items():
        assert titles.get(topic) == expected
