from datetime import timedelta
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.timezone import business_today
from tests.conftest import backdate_buyer_next_action, login_headers


def _create_sample_buyer(client: TestClient, headers: dict[str, str], source: str = "alibaba") -> dict:
    resp = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Rhine Valley Foods GmbH",
            "country_code": "DE",
            "buyer_source": source,
            "initial_contact": {
                "contact_name": "Lukas Bauer",
                "email": "lukas@rhinevalley.de",
                "whatsapp": "+49171111222",
            },
        },
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_status_approvals_special_classification_and_restore(client: TestClient) -> None:
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    mgr_a3 = login_headers(client, "manager.a3@vietdelta.com.vn")

    buyer = _create_sample_buyer(client, sales_a1)
    buyer_id = buyer["id"]
    assert buyer["requires_next_action"] is True

    # 1. Sales can directly move across standard 4 statuses
    ok_direct = client.post(
        f"/api/v1/buyers/{buyer_id}/status",
        json={"status": "approaching", "reason": "Đã gửi email giới thiệu và catalogue"},
        headers=sales_a1,
    )
    assert ok_direct.status_code == 200
    assert ok_direct.json()["status"] == "approaching"

    # 2. Sales CANNOT directly set paused or stopped (requires Dept Manager approval)
    denied_paused = client.post(
        f"/api/v1/buyers/{buyer_id}/status",
        json={"status": "paused", "reason": "Khách chưa có kế hoạch nhập quý này"},
        headers=sales_a1,
    )
    assert denied_paused.status_code == 403

    # 3. Sales submits approval proposal for paused
    req_resp = client.post(
        f"/api/v1/buyers/{buyer_id}/status-requests",
        json={
            "request_kind": "status_change",
            "target_status": "paused",
            "proposal_reason": "Khách tạm dừng nhập khẩu đến Q3",
        },
        headers=sales_a1,
    )
    assert req_resp.status_code == 201
    req_id = req_resp.json()["id"]

    # Sales and other department manager (A3) cannot decide A1's request
    assert (
        client.post(
            f"/api/v1/buyer-status-requests/{req_id}/decide",
            json={"decision": "approved"},
            headers=sales_a1,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/buyer-status-requests/{req_id}/decide",
            json={"decision": "approved"},
            headers=mgr_a3,
        ).status_code
        == 404
    )

    # Dept A1 Manager approves -> Buyer becomes paused & exempt from mandatory Next Action
    approved = client.post(
        f"/api/v1/buyer-status-requests/{req_id}/decide",
        json={"decision": "approved", "decision_note": "Đồng ý tạm ngưng đến Q3"},
        headers=mgr_a1,
    )
    assert approved.status_code == 200
    b_paused = client.get(f"/api/v1/buyers/{buyer_id}", headers=sales_a1).json()
    assert b_paused["status"] == "paused"
    assert b_paused["requires_next_action"] is False

    # Move back to developing_relationship via manager to test Not Qualified + Restore
    assert (
        client.post(
            f"/api/v1/buyers/{buyer_id}/status",
            json={"status": "developing_relationship", "reason": "Mở lại theo đuổi"},
            headers=mgr_a1,
        ).status_code
        == 200
    )

    # 4. Propose Not Qualified -> Dept Manager approves -> Restore -> Dept Manager approves
    nq_req = client.post(
        f"/api/v1/buyers/{buyer_id}/status-requests",
        json={
            "request_kind": "special_classification",
            "target_special_classification": "not_qualified",
            "proposal_reason": "Chỉ mua hàng tiêu dùng nội địa, không nhập khẩu",
        },
        headers=sales_a1,
    ).json()
    assert (
        client.post(
            f"/api/v1/buyer-status-requests/{nq_req['id']}/decide",
            json={"decision": "approved", "decision_note": "Xác nhận Not Qualified"},
            headers=mgr_a1,
        ).status_code
        == 200
    )
    b_nq = client.get(f"/api/v1/buyers/{buyer_id}", headers=sales_a1).json()
    assert b_nq["special_classification"] == "not_qualified"
    assert b_nq["requires_next_action"] is False

    restore_req = client.post(
        f"/api/v1/buyers/{buyer_id}/status-requests",
        json={
            "request_kind": "restore_special_classification",
            "proposal_reason": "Khách mở mảng nhập khẩu thực phẩm đông lạnh mới",
        },
        headers=sales_a1,
    ).json()
    assert (
        client.post(
            f"/api/v1/buyer-status-requests/{restore_req['id']}/decide",
            json={"decision": "approved", "decision_note": "Khôi phục theo đuổi"},
            headers=mgr_a1,
        ).status_code
        == 200
    )
    b_restored = client.get(f"/api/v1/buyers/{buyer_id}", headers=sales_a1).json()
    assert b_restored["special_classification"] is None
    assert b_restored["requires_next_action"] is True

    history = client.get(f"/api/v1/buyers/{buyer_id}/status-history", headers=sales_a1).json()
    assert len(history) == 5


def test_potential_abc_anti_auto_a_and_manager_adjustment(client: TestClient) -> None:
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")

    buyer = _create_sample_buyer(client, sales_a1, source="alibaba")
    buyer_id = buyer["id"]

    # Alibaba Buyer proposed as A WITHOUT real demand evidence -> 422
    blocked = client.post(
        f"/api/v1/buyers/{buyer_id}/potential-proposals",
        json={
            "proposed_level": "A",
            "criteria_product_fit": "Phù hợp Frozen Food",
            "proposal_reason": "Mới tìm trên Alibaba",
        },
        headers=sales_a1,
    )
    assert blocked.status_code == 422
    assert blocked.json()["error"]["code"] == "EVIDENCE_REQUIRED_FOR_POTENTIAL_A"

    # With concrete demand evidence -> accepted for Dept Manager review
    prop = client.post(
        f"/api/v1/buyers/{buyer_id}/potential-proposals",
        json={
            "proposed_level": "A",
            "criteria_product_fit": "Phù hợp Frozen Food",
            "criteria_buying_scale": "2 container/tháng",
            "criteria_decision_maker_access": "Đang trao đổi trực tiếp Giám đốc mua hàng",
            "criteria_real_demand_evidence": "Đã gửi RFQ chính thức 40ft container ngày 14/12",
            "proposal_reason": "Có nhu cầu thực tế rõ ràng",
        },
        headers=sales_a1,
    )
    assert prop.status_code == 201
    prop_id = prop.json()["id"]

    # Dept Manager adjusts A -> B with reason
    decided = client.post(
        f"/api/v1/buyer-potential-proposals/{prop_id}/decide",
        json={
            "decision": "adjusted",
            "approved_level": "B",
            "decision_reason": "Chờ xác nhận thêm năng lực tài chính trước khi lên A",
        },
        headers=mgr_a1,
    )
    assert decided.status_code == 200
    assert decided.json()["decision_status"] == "adjusted"
    assert decided.json()["approved_level"] == "B"

    updated_buyer = client.get(f"/api/v1/buyers/{buyer_id}", headers=sales_a1).json()
    assert updated_buyer["potential_level"] == "B"

    pot_history = client.get(
        f"/api/v1/buyers/{buyer_id}/potential-history", headers=sales_a1
    ).json()
    assert len(pot_history) == 1
    assert pot_history[0]["to_level"] == "B"


def test_activities_quality_guardrail_manager_adjust_and_next_actions(
    client: TestClient, db_session: Session
) -> None:
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    mgr_a3 = login_headers(client, "manager.a3@vietdelta.com.vn")

    buyer = _create_sample_buyer(client, sales_a1, source="referral_relationship")
    buyer_id = buyer["id"]
    contact_id = buyer["primary_contact"]["id"]

    # 1. Unanswered outreach CANNOT be marked substantive (Rule X.3)
    bad_act = client.post(
        f"/api/v1/buyers/{buyer_id}/activities",
        json={
            "interaction_type": "email",
            "interaction_quality": "substantive",
            "is_unanswered_outreach": True,
            "summary": "Gửi email chào hàng lần 1, chưa phản hồi",
        },
        headers=sales_a1,
    )
    assert bad_act.status_code == 422

    # 2. Opportunity-level activity without opportunity_id -> 422
    bad_opp_act = client.post(
        f"/api/v1/buyers/{buyer_id}/activities",
        json={
            "activity_scope": "opportunity_level",
            "interaction_type": "phone_call",
            "interaction_quality": "ordinary",
            "summary": "Gọi trao đổi báo giá",
        },
        headers=sales_a1,
    )
    assert bad_opp_act.status_code == 422

    # 3. Log manual WhatsApp substantive interaction + inline Next Action (then backdate to simulate overdue)
    yesterday_date = business_today() - timedelta(days=1)
    tomorrow = (business_today() + timedelta(days=1)).isoformat()
    next_week = (business_today() + timedelta(days=7)).isoformat()

    wa_act = client.post(
        f"/api/v1/buyers/{buyer_id}/activities",
        json={
            "contact_id": contact_id,
            "interaction_type": "whatsapp",
            "interaction_quality": "substantive",
            "summary": "Khách phản hồi qua WhatsApp yêu cầu gửi báo giá CIF Hamburg cho Frozen Food",
            "next_action": {
                "action_description": "Gửi bảng giá CIF Hamburg kèm thông số đóng gói",
                "due_date": business_today().isoformat(),
            },
        },
        headers=sales_a1,
    )
    assert wa_act.status_code == 201
    act_id = wa_act.json()["id"]
    created_nas = client.get(f"/api/v1/buyers/{buyer_id}/next-actions", headers=sales_a1).json()
    assert len(created_nas) == 1
    backdate_buyer_next_action(db_session, created_nas[0]["id"], yesterday_date)

    # Also log a valid Opportunity-level activity (recorded once linked to Buyer + Opportunity)
    opp_act = client.post(
        f"/api/v1/buyers/{buyer_id}/activities",
        json={
            "activity_scope": "opportunity_level",
            "opportunity_id": str(uuid4()),
            "interaction_type": "meeting",
            "interaction_quality": "ordinary",
            "summary": "Họp online xác nhận quy cách container",
        },
        headers=sales_a1,
    )
    assert opp_act.status_code == 201

    # Buyer now reflects last_substantive_interaction_at and overdue Next Action
    b_now = client.get(f"/api/v1/buyers/{buyer_id}", headers=sales_a1).json()
    assert b_now["last_substantive_interaction_at"] is not None
    assert b_now["has_overdue_next_action"] is True

    # Overdue Next Action visible to Sales A1 and Dept Manager A1, NOT Dept Manager A3
    overdue_m1 = client.get("/api/v1/next-actions?overdue_only=true", headers=mgr_a1).json()
    overdue_m3 = client.get("/api/v1/next-actions?overdue_only=true", headers=mgr_a3).json()
    assert len(overdue_m1) == 1
    assert overdue_m1[0]["is_overdue"] is True
    assert len(overdue_m3) == 0

    na_id = overdue_m1[0]["id"]

    # 4. Dept Manager adjusts WhatsApp activity substantive -> ordinary -> timestamp recalculates
    adj = client.patch(
        f"/api/v1/buyer-activities/{act_id}/quality",
        json={
            "interaction_quality": "ordinary",
            "reason": "Khách mới hỏi sơ bộ, chưa cung cấp số lượng cụ thể",
        },
        headers=mgr_a1,
    )
    assert adj.status_code == 200
    assert adj.json()["interaction_quality"] == "ordinary"
    b_after_adj = client.get(f"/api/v1/buyers/{buyer_id}", headers=sales_a1).json()
    assert b_after_adj["last_substantive_interaction_at"] is None

    # 5. Reschedule Next Action requires reason
    bad_resched = client.post(
        f"/api/v1/next-actions/{na_id}/reschedule",
        json={"new_due_date": tomorrow, "reason": ""},
        headers=sales_a1,
    )
    assert bad_resched.status_code == 422

    ok_resched = client.post(
        f"/api/v1/next-actions/{na_id}/reschedule",
        json={"new_due_date": tomorrow, "reason": "Chờ bộ phận sản xuất xác nhận giá nguyên liệu"},
        headers=sales_a1,
    )
    assert ok_resched.status_code == 200
    assert ok_resched.json()["reschedule_count"] == 1
    assert ok_resched.json()["is_overdue"] is False

    # 6. Complete Next Action with atomic follow-up Next Action
    completed = client.post(
        f"/api/v1/next-actions/{na_id}/complete",
        json={
            "completion_result": "Đã gửi bảng giá CIF Hamburg qua email và WhatsApp",
            "follow_up_next_action": {
                "action_description": "Gọi xác nhận phản hồi báo giá với Lukas",
                "due_date": next_week,
            },
        },
        headers=sales_a1,
    )
    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"

    all_nas = client.get(f"/api/v1/buyers/{buyer_id}/next-actions", headers=sales_a1).json()
    assert len(all_nas) == 2
    assert sum(1 for n in all_nas if n["status"] == "pending") == 1
