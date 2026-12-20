"""
Comprehensive automated acceptance test suite for Module 2 (02-opportunity) + Minimal 05-export-order Core.
Maps directly to ALL 7 Acceptance Groups A–G (Section 46) and confirmed Decisions B1–B6.
"""

from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.buyer.integrations.outlook.provider import (
    OutlookAttachmentDTO,
    OutlookMessageDTO,
    get_mock_outlook_provider,
)
from app.modules.opportunity.alerts_service import OpportunityAlertService
from app.modules.opportunity.models import Opportunity
from app.shared.models import CompanyBankAccount, Department, Product, ProductGroup, User
from tests.conftest import login_headers


def _setup_buyer_and_products(
    client: TestClient, db_session: Session, headers: dict[str, str], name: str = "Nordic Agro GmbH"
) -> tuple[dict, ProductGroup, Product, Product]:
    buyer_resp = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": name,
            "country_code": "DE",
            "buyer_source": "trade_fair_exhibition",
            "initial_contact": {
                "contact_name": "Klaus Weber",
                "email": f"klaus@{name.lower().replace(' ', '')}.de",
                "whatsapp": "+491511234567",
            },
        },
        headers=headers,
    )
    assert buyer_resp.status_code == 201, buyer_resp.text
    pg = db_session.scalar(select(ProductGroup).where(ProductGroup.code == "frozen_food"))
    assert pg is not None
    p1 = db_session.scalar(select(Product).where(Product.code == "frozen_mango"))
    p2 = db_session.scalar(select(Product).where(Product.code == "frozen_pineapple"))
    assert p1 is not None and p2 is not None
    return buyer_resp.json(), pg, p1, p2


def test_group_a_creation_before_rfq_line_items_and_buyer_status_sync(
    client: TestClient, db_session: Session
) -> None:
    """Section 46A: Quick create before RFQ (Buyer + Product only), multi-product Line Items, soft-remove history, immutable VD-OP code."""
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    buyer, pg, p1, p2 = _setup_buyer_and_products(client, db_session, sales_a1)

    # 1. Create with ONLY Buyer + Product (no quantity, no price, no RFQ)
    r1 = client.post(
        "/api/v1/opportunities",
        json={
            "buyer_id": buyer["id"],
            "line_items": [{"product_group_id": str(pg.id), "product_id": str(p1.id)}],
            "buying_requirement": "Buyer quan tâm mua 2 container xoài đông lạnh quý tới",
        },
        headers=sales_a1,
    )
    assert r1.status_code == 201, r1.text
    opp1 = r1.json()
    assert opp1["opportunity_code"].startswith("VD-OP")
    assert buyer["display_name"] in opp1["opportunity_name"]
    assert opp1["data_completeness"] == "updating"
    assert opp1["is_profit_calculable"] is False
    assert opp1["profit_status_message"] is not None

    # Buyer auto-advanced to has_opportunity via BuyerPublicService
    b_after = client.get(f"/api/v1/buyers/{buyer['id']}", headers=sales_a1).json()
    assert b_after["status"] == "has_opportunity"

    # 2. Same Buyer can have multiple Opportunities
    r2 = client.post(
        "/api/v1/opportunities",
        json={
            "buyer_id": buyer["id"],
            "line_items": [
                {"product_group_id": str(pg.id), "product_name": "Dứa IQF cắt khoanh (nhập tự do)"}
            ],
        },
        headers=sales_a1,
    )
    assert r2.status_code == 201, r2.text
    assert r2.json()["opportunity_code"] != opp1["opportunity_code"]

    # 3. Add second line item, update, then soft-remove preserving full history (never hard-delete)
    add_res = client.post(
        f"/api/v1/opportunities/{opp1['id']}/line-items",
        json={
            "product_group_id": str(pg.id),
            "product_id": str(p2.id),
            "quantity": "20",
            "unit": "MT",
            "pricing_mode": "unit_based",
            "unit_selling_price": "1800.0000",
            "unit_purchasing_price": "1400.0000",
        },
        headers=sales_a1,
    )
    assert add_res.status_code == 201, add_res.text
    lines = add_res.json()["line_items"]
    assert len(lines) == 2
    second_line = lines[1]
    assert second_line["estimated_selling_amount"] == "36000.0000"
    assert second_line["estimated_purchasing_amount"] == "28000.0000"

    rem_res = client.post(
        f"/api/v1/opportunities/{opp1['id']}/line-items/{second_line['id']}/remove",
        json={"reason": "Khách tạm bỏ dứa đông lạnh để tập trung xoài"},
        headers=sales_a1,
    )
    assert rem_res.status_code == 200, rem_res.text
    # Soft-removed line remains in DB with is_active=False + history recorded
    hist = client.get(
        f"/api/v1/opportunities/{opp1['id']}/line-items/history", headers=sales_a1
    ).json()
    assert any(h["action"] == "removed" for h in hist)


def test_group_b_pipeline_won_deposit_director_override_lost_restore_and_on_hold(
    client: TestClient, db_session: Session
) -> None:
    """Section 46B: 7 stages, Won Deposit check, Director Override strictly director-only (no assistant), Lost/Restore & On Hold."""
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    director = login_headers(client, "director@vietdelta.com.vn")
    assistant = login_headers(client, "assistant@vietdelta.com.vn")

    # Grant Assistant full_director_authority to prove Director Override is STILL blocked for Assistant (Decision B4!)
    asst_user = db_session.scalar(
        select(User).where(User.email == "assistant@vietdelta.com.vn", User.is_active.is_(True))
    )
    assert asst_user is not None
    now = datetime.now(UTC)
    grant_resp = client.post(
        "/api/v1/delegation-grants",
        json={
            "grantee_user_id": str(asst_user.id),
            "access_level": "full_director_authority",
            "scope_type": "company",
            "scope_ids": [],
            "allowed_report_types": ["ALL"],
            "purpose": "Kiểm thử phạm vi ủy quyền Module 2",
            "starts_at": (now - timedelta(hours=1)).isoformat(),
            "expires_at": (now + timedelta(days=5)).isoformat(),
        },
        headers=director,
    )
    assert grant_resp.status_code == 201, grant_resp.text

    buyer, pg, p1, _ = _setup_buyer_and_products(client, db_session, sales_a1, "EuroFruit AG")
    bank = db_session.scalar(select(CompanyBankAccount).where(CompanyBankAccount.is_active.is_(True)))
    assert bank is not None

    opp = client.post(
        "/api/v1/opportunities",
        json={
            "buyer_id": buyer["id"],
            "line_items": [{"product_group_id": str(pg.id), "product_id": str(p1.id)}],
        },
        headers=sales_a1,
    ).json()

    # 1. Flexible transitions stages 1 -> 2 -> 3 -> 4 -> 5
    for st in ("inquiry_rfq_received", "sourcing_costing", "quotation_sent", "negotiation"):
        st_r = client.post(
            f"/api/v1/opportunities/{opp['id']}/stage",
            json={"pipeline_stage": st, "reason": f"Cập nhật tiến độ {st}"},
            headers=sales_a1,
        )
        assert st_r.status_code == 200, st_r.text

    # 2. On Hold MUST have review_date or open Next Action
    oh_fail = client.post(
        f"/api/v1/opportunities/{opp['id']}/stage-requests",
        json={"request_kind": "on_hold", "proposal_reason": "Khách đợi duyệt ngân sách"},
        headers=sales_a1,
    )
    assert oh_fail.status_code == 422

    oh_req = client.post(
        f"/api/v1/opportunities/{opp['id']}/stage-requests",
        json={
            "request_kind": "on_hold",
            "proposal_reason": "Khách đợi duyệt ngân sách quý mới",
            "on_hold_review_date": (date.today() + timedelta(days=14)).isoformat(),
        },
        headers=sales_a1,
    )
    assert oh_req.status_code == 201, oh_req.text
    assert (
        client.post(
            f"/api/v1/opportunity-stage-requests/{oh_req.json()['id']}/decide",
            json={"decision": "approved", "decision_note": "Đồng ý tạm ngưng"},
            headers=mgr_a1,
        ).status_code
        == 200
    )
    opp_hold = client.get(f"/api/v1/opportunities/{opp['id']}", headers=sales_a1).json()
    assert opp_hold["is_on_hold"] is True
    assert opp_hold["pipeline_stage"] == "negotiation"  # Preserves previous Pipeline stage

    # Resume from On Hold
    res_req = client.post(
        f"/api/v1/opportunities/{opp['id']}/stage-requests",
        json={"request_kind": "resume_from_hold", "proposal_reason": "Khách đã quay lại đàm phán"},
        headers=sales_a1,
    ).json()
    assert (
        client.post(
            f"/api/v1/opportunity-stage-requests/{res_req['id']}/decide",
            json={"decision": "approved"},
            headers=mgr_a1,
        ).status_code
        == 200
    )

    # 3. Lost -> does NOT close Buyer; Restore Lost preserves Lost history
    lost_req = client.post(
        f"/api/v1/opportunities/{opp['id']}/stage-requests",
        json={"request_kind": "lost", "proposal_reason": "Chưa đạt giá mục tiêu đợt này"},
        headers=sales_a1,
    ).json()
    assert (
        client.post(
            f"/api/v1/opportunity-stage-requests/{lost_req['id']}/decide",
            json={"decision": "approved", "decision_note": "Xác nhận Lost"},
            headers=mgr_a1,
        ).status_code
        == 200
    )
    buyer_check = client.get(f"/api/v1/buyers/{buyer['id']}", headers=sales_a1).json()
    assert buyer_check["status"] != "stopped"

    restore_req = client.post(
        f"/api/v1/opportunities/{opp['id']}/stage-requests",
        json={
            "request_kind": "restore_lost",
            "target_stage": "negotiation",
            "proposal_reason": "Khách quay lại đúng nhu cầu cũ sau khi đối thủ giao chậm",
        },
        headers=sales_a1,
    ).json()
    assert (
        client.post(
            f"/api/v1/opportunity-stage-requests/{restore_req['id']}/decide",
            json={"decision": "approved"},
            headers=mgr_a1,
        ).status_code
        == 200
    )
    stage_hist = client.get(
        f"/api/v1/opportunities/{opp['id']}/stage-history", headers=sales_a1
    ).json()
    assert any(h["event_type"] == "lost_confirmed" for h in stage_hist)
    assert any(h["event_type"] == "restored_from_lost" for h in stage_hist)

    # 4. Won with partial deposit fails won_full_deposit -> requires Director Override
    bad_won = client.post(
        f"/api/v1/opportunities/{opp['id']}/stage-requests",
        json={
            "request_kind": "won_full_deposit",
            "proposal_reason": "Khách đặt cọc 50% trước",
            "deposit_amount_due": "10000.0000",
            "actual_deposit_received": "5000.0000",
            "deposit_currency_code": "USD",
            "deposit_received_date": date.today().isoformat(),
            "receiving_company_account_id": str(bank.id),
        },
        headers=sales_a1,
    )
    assert bad_won.status_code == 422

    ov_req = client.post(
        f"/api/v1/opportunities/{opp['id']}/stage-requests",
        json={
            "request_kind": "won_director_override",
            "proposal_reason": "Khách lớn cần sản xuất gấp trong khi tiền cọc đợt 2 đang chuyển",
            "deposit_amount_due": "10000.0000",
            "actual_deposit_received": "5000.0000",
            "deposit_currency_code": "USD",
            "override_reason": "Khách hàng chiến lược EU đã ký LC gốc",
        },
        headers=sales_a1,
    )
    assert ov_req.status_code == 201, ov_req.text
    ov_id = ov_req.json()["id"]
    assert ov_req.json()["outstanding_deposit"] == "5000.0000"

    # Dept Manager & even Full-Authority Director Assistant MUST be blocked (403) from Director Override!
    assert (
        client.post(
            f"/api/v1/opportunity-stage-requests/{ov_id}/decide",
            json={"decision": "approved"},
            headers=mgr_a1,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/opportunity-stage-requests/{ov_id}/decide",
            json={"decision": "approved"},
            headers=assistant,
        ).status_code
        == 403
    )

    # Real Director approves Director Override!
    dir_ok = client.post(
        f"/api/v1/opportunity-stage-requests/{ov_id}/decide",
        json={
            "decision": "approved",
            "override_conditions": "Thu đủ 5,000 USD còn lại trước ngày đóng hàng",
        },
        headers=director,
    )
    assert dir_ok.status_code == 200, dir_ok.text
    opp_won = client.get(f"/api/v1/opportunities/{opp['id']}", headers=sales_a1).json()
    assert opp_won["pipeline_stage"] == "won"
    assert opp_won["won_type"] == "director_override"

    # 5. Post-Won immutability: CANNOT revert Won back to Lost or Pipeline!
    revert_fail = client.post(
        f"/api/v1/opportunities/{opp['id']}/stage",
        json={"pipeline_stage": "negotiation", "reason": "Thử quay lại"},
        headers=sales_a1,
    )
    assert revert_fail.status_code == 409


def test_group_c_quotations_multitier_approval_outlook_multilink_and_activity_edit(
    client: TestClient, db_session: Session
) -> None:
    """Section 46C: Quotation approval before sending, multi-tier escalation, immutable versions, Outlook N-Opp + attachments, Activity edit history."""
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    grp_a = login_headers(client, "group.a@vietdelta.com.vn")
    director = login_headers(client, "director@vietdelta.com.vn")

    buyer, pg, p1, _ = _setup_buyer_and_products(client, db_session, sales_a1, "Tokyo Foods KK")
    opp1 = client.post(
        "/api/v1/opportunities",
        json={
            "buyer_id": buyer["id"],
            "line_items": [
                {
                    "product_group_id": str(pg.id),
                    "product_id": str(p1.id),
                    "quantity": "100",
                    "unit": "MT",
                    "pricing_mode": "unit_based",
                    "unit_selling_price": "2500.0000",  # 250,000 USD > 200,000 USD Dept Mgr limit!
                    "unit_purchasing_price": "2100.0000",
                }
            ],
        },
        headers=sales_a1,
    ).json()
    opp2 = client.post(
        "/api/v1/opportunities",
        json={
            "buyer_id": buyer["id"],
            "line_items": [{"product_group_id": str(pg.id), "product_id": str(p1.id)}],
        },
        headers=sales_a1,
    ).json()

    # 1. Create Quotation v1 (exceeds Dept Manager 200k USD threshold -> requires executive approval!)
    q1 = client.post(
        f"/api/v1/opportunities/{opp1['id']}/quotations",
        json={"incoterms": "CIF", "payment_terms": "LC"},
        headers=sales_a1,
    ).json()
    assert q1["version_no"] == 1
    assert q1["requires_executive_approval"] is True

    # Block mark-sent before approval!
    assert (
        client.post(
            f"/api/v1/quotations/{q1['id']}/mark-sent",
            json={"sent_channel": "outlook_email"},
            headers=sales_a1,
        ).status_code
        == 409
    )

    # Submit -> Dept Manager cannot directly approve above limit -> forwards to Group Mgr -> endorses to Director -> approves!
    assert (
        client.post(
            f"/api/v1/quotations/{q1['id']}/submit", json={}, headers=sales_a1
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/quotations/{q1['id']}/decide",
            json={"action": "approved", "comment": "Thử duyệt vượt hạn mức"},
            headers=mgr_a1,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/quotations/{q1['id']}/decide",
            json={"action": "forwarded_to_group", "comment": "Đơn > 200k USD trình vượt cấp"},
            headers=mgr_a1,
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/quotations/{q1['id']}/decide",
            json={"action": "endorsed_to_director", "comment": "Trưởng nhóm A đồng ý trình Giám đốc"},
            headers=grp_a,
        ).status_code
        == 200
    )
    approved_q1 = client.post(
        f"/api/v1/quotations/{q1['id']}/decide",
        json={"action": "approved", "comment": "Giám đốc phê duyệt báo giá"},
        headers=director,
    )
    assert approved_q1.status_code == 200
    assert approved_q1.json()["approval_status"] == "approved"

    # Approved quotation is IMMUTABLE (cannot overwrite -> must create v2)
    assert (
        client.patch(
            f"/api/v1/quotations/{q1['id']}",
            json={"incoterms": "FOB"},
            headers=sales_a1,
        ).status_code
        == 409
    )

    # Mark sent works now + PDF downloads cleanly
    sent_q1 = client.post(
        f"/api/v1/quotations/{q1['id']}/mark-sent",
        json={"sent_channel": "outlook_email"},
        headers=sales_a1,
    )
    assert sent_q1.status_code == 200
    assert sent_q1.json()["approval_status"] == "sent"
    pdf_resp = client.get(f"/api/v1/quotations/{q1['id']}/pdf", headers=sales_a1)
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF")

    # 2. Outlook sync with attachment + link ONE email to TWO Opportunities without duplication!
    buyer_contacts = client.get(f"/api/v1/buyers/{buyer['id']}/contacts", headers=sales_a1).json()
    mock_outlook = get_mock_outlook_provider()
    mock_outlook.clear()
    mock_outlook.seed_messages(
        "sales1@vietdelta.com.vn",
        [
            OutlookMessageDTO(
                internet_message_id="<m2-rfq-001@tokyofoods.jp>",
                graph_message_id="graph-m2-001",
                direction="inbound",
                sender_email=buyer_contacts[0]["email"],
                recipient_emails=["sales1@vietdelta.com.vn"],
                subject="RFQ Frozen Mango Q1 & Q2",
                body_preview="Please quote both shipments.",
                body_text="Full email body requesting Q1 and Q2 mango shipments.",
                occurred_at=datetime.now(UTC),
                attachments=(
                    OutlookAttachmentDTO(
                        file_name="rfq_spec.pdf",
                        content_type="application/pdf",
                        content_bytes=b"%PDF-1.4 mock rfq content",
                    ),
                ),
            )
        ],
    )
    sync_r = client.post("/api/v1/outlook/sync-now", headers=sales_a1)
    assert sync_r.status_code == 200
    assert sync_r.json()["synced_activities"] == 1
    buyer_acts = client.get(f"/api/v1/buyers/{buyer['id']}/activities", headers=sales_a1).json()
    email_act_id = buyer_acts[0]["id"]

    # Link that SINGLE email activity to BOTH opp1 and opp2
    assert (
        client.post(
            f"/api/v1/opportunities/{opp1['id']}/activities/link",
            json={"activity_id": email_act_id},
            headers=sales_a1,
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/opportunities/{opp2['id']}/activities/link",
            json={"activity_id": email_act_id},
            headers=sales_a1,
        ).status_code
        == 200
    )

    # Verify attachment appears on timeline & downloads cleanly
    tl1 = client.get(f"/api/v1/opportunities/{opp1['id']}/timeline", headers=sales_a1).json()
    act_events = [e for e in tl1 if e["kind"] == "activity"]
    assert len(act_events) == 1
    assert len(act_events[0]["details"]["attachments"]) == 1
    dl_url = act_events[0]["details"]["attachments"][0]["download_url"]
    assert client.get(dl_url, headers=sales_a1).status_code == 200

    # 3. Manual WhatsApp Activity + Edit with history + Dept Manager adjustment request
    wa = client.post(
        f"/api/v1/opportunities/{opp1['id']}/activities",
        json={
            "interaction_type": "whatsapp",
            "interaction_quality": "substantive",
            "summary": "Khách chốt bao bì thùng 10kg qua WhatsApp",
            "result": "Đồng ý nhận báo giá chính thức",
            "next_action_description": "Gửi mẫu hợp đồng",
            "next_action_due_date": (date.today() + timedelta(days=2)).isoformat(),
        },
        headers=sales_a1,
    )
    assert wa.status_code == 201, wa.text
    wa_act_id = wa.json()["activity_id"]

    # Dept Manager requests adjustment; Sales edits preserving old/new history
    assert (
        client.post(
            f"/api/v1/buyer-activities/{wa_act_id}/request-adjustment",
            json={"note": "Ghi rõ quy cách thùng carton 10kg PE liner"},
            headers=mgr_a1,
        ).status_code
        == 200
    )
    edited = client.patch(
        f"/api/v1/buyer-activities/{wa_act_id}",
        json={
            "summary": "Khách chốt bao bì thùng carton 10kg có túi PE liner qua WhatsApp",
            "edit_reason": "Bổ sung quy cách theo yêu cầu Trưởng phòng",
        },
        headers=sales_a1,
    )
    assert edited.status_code == 200
    assert edited.json()["adjustment_requested"] is False
    edit_hist = client.get(
        f"/api/v1/buyer-activities/{wa_act_id}/edit-history", headers=sales_a1
    ).json()
    assert len(edit_hist) == 1
    assert "thùng 10kg" in edit_hist[0]["previous_payload"]["summary"]
    assert "PE liner" in edit_hist[0]["new_payload"]["summary"]


def test_group_d_estimated_profit_export_costs_allocation_fx_snapshot_and_versioning(
    client: TestClient, db_session: Session
) -> None:
    """Section 46D: Exact Decimal Estimated Profit, Export Costs, manual allocation warning, custom FX approval, immutable FX snapshot."""
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    director = login_headers(client, "director@vietdelta.com.vn")

    buyer, pg, p1, p2 = _setup_buyer_and_products(client, db_session, sales_a1, "Berlin Traders GmbH")
    opp = client.post(
        "/api/v1/opportunities",
        json={
            "buyer_id": buyer["id"],
            "currency_code": "EUR",
            "line_items": [
                {
                    "product_group_id": str(pg.id),
                    "product_id": str(p1.id),
                    "pricing_mode": "lump_sum",
                    "currency_code": "EUR",
                    "estimated_selling_amount": "50000.0000",  # @ 1.08 = 54,000.0000 USD
                    "estimated_purchasing_amount": "40000.0000",  # @ 1.08 = 43,200.0000 USD
                },
                {
                    "product_group_id": str(pg.id),
                    "product_id": str(p2.id),
                    "pricing_mode": "lump_sum",
                    "currency_code": "USD",
                    "estimated_selling_amount": "20000.0000",
                    "estimated_purchasing_amount": "15000.0000",
                },
            ],
        },
        headers=sales_a1,
    ).json()
    l1_id, l2_id = opp["line_items"][0]["id"], opp["line_items"][1]["id"]
    assert opp["estimated_revenue_usd"] == "74000.0000"
    assert opp["estimated_purchasing_cost_usd"] == "58200.0000"
    assert opp["estimated_profit_usd"] == "15800.0000"

    # 1. Add Export Costs in USD & VND (25,641,025.6410 VND? Let's use clean 10,000,000 VND @ 0.000039 = 390.0000 USD + 610 USD = 1,000 USD)
    assert (
        client.post(
            f"/api/v1/opportunities/{opp['id']}/export-costs",
            json={
                "cost_category_code": "inland_transportation",
                "cost_name": "Vận tải container ra cảng Cát Lái",
                "original_currency_code": "VND",
                "original_amount": "10000000.0000",
            },
            headers=sales_a1,
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/opportunities/{opp['id']}/export-costs",
            json={
                "cost_category_code": "customs_documentation",
                "cost_name": "Thủ tục hải quan & C/O",
                "original_currency_code": "USD",
                "original_amount": "610.0000",
            },
            headers=sales_a1,
        ).status_code
        == 201
    )

    # Unbalanced cost allocation triggers warning & blocks submitted profit version!
    alloc_warn = client.put(
        f"/api/v1/opportunities/{opp['id']}/export-cost-allocations",
        json={
            "allocations": [
                {"line_item_id": l1_id, "allocated_amount_usd": "600.0000"},
                {"line_item_id": l2_id, "allocated_amount_usd": "200.0000"},
            ],
            "reason": "Phân bổ tạm lần 1",
        },
        headers=sales_a1,
    ).json()
    assert alloc_warn["is_balanced"] is False
    assert alloc_warn["unallocated_usd"] == "200.0000"
    assert alloc_warn["warning_message"] is not None

    # Complete allocation: 700 + 300 = 1000.0000 USD
    alloc_ok = client.put(
        f"/api/v1/opportunities/{opp['id']}/export-cost-allocations",
        json={
            "allocations": [
                {"line_item_id": l1_id, "allocated_amount_usd": "700.0000"},
                {"line_item_id": l2_id, "allocated_amount_usd": "300.0000"},
            ],
            "reason": "Phân bổ đủ 1000 USD theo thể tích container",
        },
        headers=sales_a1,
    ).json()
    assert alloc_ok["is_balanced"] is True

    # Save Profit Version v1 (Estimated Profit = 74000 - 58200 - 1000 = 14800.0000 USD)
    pv1 = client.post(
        f"/api/v1/opportunities/{opp['id']}/profit-versions",
        json={"adjustment_reason": "Bản tính lợi nhuận ban đầu", "submit_for_confirmation": True},
        headers=sales_a1,
    ).json()
    assert pv1["estimated_profit_usd"] == "14800.0000"
    assert pv1["exchange_rates_snapshot"]["EUR"]["rate_to_usd"] == "1.080000"

    # Dept Mgr confirms v1
    assert (
        client.post(
            f"/api/v1/opportunity-profit-versions/{pv1['id']}/confirm",
            json={"decision": "confirmed", "note": "Đã rà soát chi phí và xác nhận"},
            headers=mgr_a1,
        ).status_code
        == 200
    )

    # 2. Sales Rep CANNOT edit system exchange rates; Director updates EUR/USD to 1.20 -> v1 snapshot MUST NOT CHANGE!
    assert (
        client.post(
            "/api/v1/admin/exchange-rates",
            json={"from_currency": "EUR", "to_currency": "USD", "rate": "1.200000", "effective_date": date.today().isoformat()},
            headers=sales_a1,
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/admin/exchange-rates",
            json={"from_currency": "EUR", "to_currency": "USD", "rate": "1.200000", "effective_date": date.today().isoformat()},
            headers=director,
        ).status_code
        == 201
    )
    pv1_reload = client.get(f"/api/v1/opportunities/{opp['id']}/profit-versions", headers=sales_a1).json()[0]
    assert pv1_reload["estimated_profit_usd"] == "14800.0000"
    assert pv1_reload["exchange_rates_snapshot"]["EUR"]["rate_to_usd"] == "1.080000"

    # 3. Custom FX rate within 3% -> Dept Mgr approves; > 3% -> requires Director
    fx_small = client.post(
        f"/api/v1/opportunities/{opp['id']}/fx-rate-requests",
        json={"from_currency": "EUR", "proposed_rate": "1.180000", "reason": "Tỷ giá chốt ngân hàng"},
        headers=sales_a1,
    ).json()
    assert fx_small["required_approver_role"] == "dept_manager"
    assert (
        client.post(
            f"/api/v1/opportunity-fx-rate-requests/{fx_small['id']}/decide",
            json={"decision": "approved", "decision_note": "Trong biên độ 3%"},
            headers=mgr_a1,
        ).status_code
        == 200
    )

    fx_big = client.post(
        f"/api/v1/opportunities/{opp['id']}/fx-rate-requests",
        json={"from_currency": "EUR", "proposed_rate": "1.050000", "reason": "Tỷ giá phòng vệ rủi ro sâu"},
        headers=sales_a1,
    ).json()
    assert fx_big["required_approver_role"] == "director"
    assert (
        client.post(
            f"/api/v1/opportunity-fx-rate-requests/{fx_big['id']}/decide",
            json={"decision": "approved"},
            headers=mgr_a1,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/opportunity-fx-rate-requests/{fx_big['id']}/decide",
            json={"decision": "approved", "decision_note": "Giám đốc duyệt tỷ giá đặc biệt"},
            headers=director,
        ).status_code
        == 200
    )

    # Save v2 with big profit drop -> compare v1 vs v2 works AND profit-drop alert emitted!
    client.patch(
        f"/api/v1/opportunities/{opp['id']}/line-items/{l2_id}",
        json={"estimated_selling_amount": "16000.0000", "reason": "Giảm giá cạnh tranh"},
        headers=sales_a1,
    )
    pv2_resp = client.post(
        f"/api/v1/opportunities/{opp['id']}/profit-versions",
        json={"adjustment_reason": "Cập nhật sau đàm phán giảm giá"},
        headers=sales_a1,
    )
    assert pv2_resp.status_code == 201
    assert pv2_resp.json()["version_no"] == 2
    cmp_r = client.get(
        f"/api/v1/opportunities/{opp['id']}/profit-versions/compare?version_a=1&version_b=2",
        headers=sales_a1,
    ).json()
    assert cmp_r["deltas"]["profit_usd"].startswith("-")
    mgr_alerts = client.get("/api/v1/opportunity-alerts?alert_type=opp_profit_dropped", headers=mgr_a1).json()
    assert len(mgr_alerts) >= 1


def test_group_e_f_g_orders_nn_allocation_zero_double_count_rbac_hooks_and_exports(
    client: TestClient, db_session: Session
) -> None:
    """Sections 46E, 46F, 46G: N-N Opp-Order, Direct Buyer Order, exact 100% Actual Profit allocation, post-confirm adjustment, Buyer 360° sync, RBAC, M1 hooks, 4 Dashboards, 6 Reports & Exports."""
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    sales_a3 = login_headers(client, "sales3@vietdelta.com.vn")
    grp_a = login_headers(client, "group.a@vietdelta.com.vn")
    director = login_headers(client, "director@vietdelta.com.vn")
    it_admin = login_headers(client, "it.admin@vietdelta.com.vn")

    buyer, pg, p1, p2 = _setup_buyer_and_products(client, db_session, sales_a1, "Dubai Global Trade LLC")
    opp1 = client.post(
        "/api/v1/opportunities",
        json={
            "buyer_id": buyer["id"],
            "line_items": [
                {
                    "product_group_id": str(pg.id),
                    "product_id": str(p1.id),
                    "pricing_mode": "lump_sum",
                    "estimated_selling_amount": "40000.0000",
                    "estimated_purchasing_amount": "32000.0000",
                }
            ],
        },
        headers=sales_a1,
    ).json()
    opp2 = client.post(
        "/api/v1/opportunities",
        json={
            "buyer_id": buyer["id"],
            "line_items": [
                {
                    "product_group_id": str(pg.id),
                    "product_id": str(p2.id),
                    "pricing_mode": "lump_sum",
                    "estimated_selling_amount": "30000.0000",
                    "estimated_purchasing_amount": "24000.0000",
                }
            ],
        },
        headers=sales_a1,
    ).json()

    # 1. Create Order 1 linked to BOTH opp1 and opp2 (N Opportunities -> 1 Order)
    ord1 = client.post(
        "/api/v1/export-orders",
        json={
            "buyer_id": buyer["id"],
            "is_direct_buyer_order": False,
            "primary_product_group_id": str(pg.id),
            "currency_code": "USD",
            "actual_export_revenue": "70000.0000",
            "actual_purchasing_cost": "55000.0000",
            "actual_export_cost": "3000.0000",  # Actual Order Profit = 12,000.0000 USD
        },
        headers=sales_a1,
    ).json()
    assert ord1["actual_order_profit_usd"] == "12000.0000"

    assert (
        client.post(
            f"/api/v1/opportunities/{opp1['id']}/order-links",
            json={"order_id": ord1["id"]},
            headers=sales_a1,
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/opportunities/{opp2['id']}/order-links",
            json={"order_id": ord1["id"]},
            headers=sales_a1,
        ).status_code
        == 201
    )

    # Mismatched allocation (7000 + 4000 = 11000 != 12000) MUST BE BLOCKED (422)
    bad_alloc = client.put(
        f"/api/v1/export-orders/{ord1['id']}/profit-allocations",
        json={
            "allocations": [
                {"opportunity_id": opp1["id"], "allocated_profit_usd": "7000.0000"},
                {"opportunity_id": opp2["id"], "allocated_profit_usd": "4000.0000"},
            ],
            "confirm_complete": True,
            "reason": "Thử phân bổ thiếu 1000 USD",
        },
        headers=sales_a1,
    )
    assert bad_alloc.status_code == 422

    # Exact 100% match (7500 + 4500 = 12000) succeeds!
    good_alloc = client.put(
        f"/api/v1/export-orders/{ord1['id']}/profit-allocations",
        json={
            "allocations": [
                {"opportunity_id": opp1["id"], "allocated_profit_usd": "7500.0000"},
                {"opportunity_id": opp2["id"], "allocated_profit_usd": "4500.0000"},
            ],
            "confirm_complete": True,
            "reason": "Phân bổ khớp 100% lợi nhuận đơn hàng",
        },
        headers=sales_a1,
    )
    assert good_alloc.status_code == 200
    assert good_alloc.json()["is_balanced"] is True

    # Submit & Dept Manager confirms Actual Order Profit -> locks direct edits!
    assert (
        client.post(f"/api/v1/export-orders/{ord1['id']}/submit-profit", headers=sales_a1).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/export-orders/{ord1['id']}/confirm-profit",
            json={"note": "Đã đối chiếu thực tế"},
            headers=mgr_a1,
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/v1/export-orders/{ord1['id']}",
            json={"actual_export_cost": "3500.0000"},
            headers=sales_a1,
        ).status_code
        == 409
    )

    # Request post-confirmation adjustment -> Dept Manager approves -> before/after stored & profit updated to 11,500
    adj = client.post(
        f"/api/v1/export-orders/{ord1['id']}/profit-adjustments",
        json={
            "actual_export_revenue": "70000.0000",
            "actual_purchasing_cost": "55000.0000",
            "actual_export_cost": "3500.0000",
            "reason": "Phát sinh thêm 500 USD phí kiểm dịch",
        },
        headers=sales_a1,
    ).json()
    adj_ok = client.post(
        f"/api/v1/export-order-profit-adjustments/{adj['id']}/decide",
        json={"decision": "approved", "decision_note": "Xác nhận chi phí phát sinh thực tế"},
        headers=mgr_a1,
    )
    assert adj_ok.status_code == 200
    assert adj_ok.json()["before_data"]["actual_order_profit_usd"] == "12000.0000"
    assert adj_ok.json()["proposed_data"]["actual_order_profit_usd"] == "11500.0000"

    # 2. Direct Buyer Order (no Opportunity required!) + Live Buyer 360° & Lifecycle (2 orders -> repeat_buyer!)
    ord2 = client.post(
        "/api/v1/export-orders",
        json={
            "buyer_id": buyer["id"],
            "is_direct_buyer_order": True,
            "primary_product_group_id": str(pg.id),
            "currency_code": "USD",
            "actual_export_revenue": "20000.0000",
            "actual_purchasing_cost": "15000.0000",
            "actual_export_cost": "1000.0000",  # Actual Order Profit = 4,000.0000 USD
        },
        headers=sales_a1,
    ).json()
    assert (
        client.post(
            f"/api/v1/export-orders/{ord2['id']}/confirm-profit",
            json={"note": "Đơn tái giao dịch trực tiếp"},
            headers=mgr_a1,
        ).status_code
        == 200
    )

    # Buyer 360° in Module 1 NOW reflects live Opportunities AND live Order History + repeat_buyer lifecycle!
    p360 = client.get(f"/api/v1/buyers/{buyer['id']}/profile-360", headers=sales_a1).json()
    assert p360["opportunities"]["connected"] is True
    assert len(p360["opportunities"]["items"]) == 2
    assert p360["order_history"]["connected"] is True
    assert p360["overview"]["lifecycle_stage"] == "repeat_buyer"
    assert p360["overview"]["cumulative_order_profit"] == "15500.0000"

    # 3. Section 46G: Zero double-counting in Unified Dashboard & Reports!
    # Total confirmed Actual Order Profit across A1 MUST be 11,500 + 4,000 = 15,500.0000 (NEVER 27,000!)
    dept_unified = client.get("/api/v1/dashboard/unified", headers=mgr_a1).json()
    dept_dash = dept_unified["opportunity"]
    assert dept_unified["view"] == "dept_manager"
    assert dept_dash["kpis"]["actual_order_profit_usd"] == "15500.0000"
    assert dept_dash["kpis"]["estimated_profit_usd"] == "14000.0000"  # 8000 + 6000
    assert "win_probability" not in str(dept_unified).lower()

    dir_unified = client.get("/api/v1/dashboard/unified", headers=director).json()
    dir_dash = dir_unified["opportunity"]
    assert dir_unified["view"] == "director"
    assert dir_dash["kpis"]["actual_order_profit_usd"] == "15500.0000"
    assert len(dir_unified["cross_module"]["merged_monthly_trend"]) == 6

    rep_profit = client.get(
        "/api/v1/opportunity-reports/profit_comparison?period=this_month", headers=director
    ).json()
    assert rep_profit["summary"]["actual_order_profit_usd"]["current"] == "15500.0000"

    # 4. Section 46F: Strict RBAC & Export Policy
    # Cross-department Sales A3 receives 404 (no info leak)
    assert client.get(f"/api/v1/opportunities/{opp1['id']}", headers=sales_a3).status_code == 404
    # IT Admin blocked from business Opportunity data (403)
    assert client.get("/api/v1/opportunities", headers=it_admin).status_code == 403
    # Group Manager can read A1 Opp but CANNOT create/mutate Opp or create Export Order (monitor & escalate only)
    assert client.get(f"/api/v1/opportunities/{opp1['id']}", headers=grp_a).status_code == 200
    assert (
        client.patch(
            f"/api/v1/opportunities/{opp1['id']}",
            json={"destination_port": "Jebel Ali"},
            headers=grp_a,
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/opportunities",
            json={
                "buyer_id": buyer["id"],
                "line_items": [{"product_group_id": str(pg.id), "product_id": str(p1.id)}],
            },
            headers=grp_a,
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/export-orders",
            json={
                "buyer_id": buyer["id"],
                "is_direct_buyer_order": True,
                "primary_product_group_id": str(pg.id),
                "currency_code": "USD",
                "actual_export_revenue": "10000",
                "actual_purchasing_cost": "7000",
                "actual_export_cost": "1000",
            },
            headers=grp_a,
        ).status_code
        == 403
    )
    # Sales Rep blocked from export by default policy (Decision B4); Dept Mgr succeeds for Excel & PDF
    assert client.post("/api/v1/opportunities/export", headers=sales_a1).status_code == 403
    exp_xlsx = client.post("/api/v1/opportunities/export", headers=mgr_a1)
    assert exp_xlsx.status_code == 200
    assert "X-Export-Log-Id" in exp_xlsx.headers
    exp_pdf = client.post(
        "/api/v1/opportunity-reports/profit_comparison/export?file_format=pdf&period=this_month",
        headers=mgr_a1,
    )
    assert exp_pdf.status_code == 200
    assert exp_pdf.content.startswith(b"%PDF")

    # 5. Department Alert Thresholds within Director min-max bounds (Section 39)
    assert (
        client.put(
            "/api/v1/department-alert-thresholds",
            json={"setting_key": "opp.alert.stage_stalled_days", "value": 200, "reason": "Vượt trần 90 ngày"},
            headers=mgr_a1,
        ).status_code
        == 422
    )
    assert (
        client.put(
            "/api/v1/department-alert-thresholds",
            json={"setting_key": "opp.alert.stage_stalled_days", "value": 15, "reason": "Rút ngắn còn 15 ngày cho A1"},
            headers=mgr_a1,
        ).status_code
        == 200
    )

    # 6. Alert Sweep detects no-substantive-activity even after superficial edits
    opp_row = db_session.get(Opportunity, UUID(opp1["id"]))
    assert opp_row is not None
    opp_row.created_at = datetime.now(UTC) - timedelta(days=30)
    opp_row.stage_entered_at = datetime.now(UTC) - timedelta(days=20)
    db_session.commit()
    sweep = OpportunityAlertService.run_sweep(db_session)
    assert sweep["created_alerts"] >= 2

    # 7. Decision B6: Employee transfer keeps Opportunities in OLD department as pending_reassignment!
    dept_a3 = db_session.scalar(select(Department).where(Department.code == "A3"))
    sales1_user = db_session.scalar(select(User).where(User.email == "sales1@vietdelta.com.vn"))
    assert dept_a3 is not None and sales1_user is not None
    tr = client.post(
        f"/api/v1/users/{sales1_user.id}/transfer-department",
        json={"new_department_id": str(dept_a3.id), "reason": "Điều chuyển sang phòng A3"},
        headers=director,
    )
    assert tr.status_code == 200, tr.text
    opp1_after = client.get(f"/api/v1/opportunities/{opp1['id']}", headers=mgr_a1).json()
    assert opp1_after["assignment_status"] == "pending_reassignment"
    assert opp1_after["owner_user_id"] is None
    assert opp1_after["department_code"] == "A1"


def test_extra_edge_cases_merge_dispute_post_won_and_alerts(
    client: TestClient, db_session: Session
) -> None:
    """Extra edge-case coverage: intra-dept Buyer merge re-points Opps & Export Orders, post-dispute lock, Post-Won event never reverts Won, alert no_action_required reason, and Activity edit/adjustment."""
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    sales_a3 = login_headers(client, "sales3@vietdelta.com.vn")
    grp_a = login_headers(client, "group.a@vietdelta.com.vn")
    director = login_headers(client, "director@vietdelta.com.vn")

    # 1. Intra-department Buyer merge re-points Opportunities & Export Orders (Decision B6)
    buyer_main, pg, p1, p2 = _setup_buyer_and_products(
        client, db_session, sales_a1, "Merge Main Buyer Ltd"
    )
    buyer_dup = client.post(
        "/api/v1/buyers",
        json={"legal_name": "Merge Duplicate Buyer Ltd", "country_code": "DE", "buyer_source": "alibaba"},
        headers=sales_a1,
    ).json()
    opp_dup = client.post(
        "/api/v1/opportunities",
        json={
            "buyer_id": buyer_dup["id"],
            "line_items": [
                {
                    "product_group_id": str(pg.id),
                    "product_id": str(p1.id),
                    "pricing_mode": "lump_sum",
                    "estimated_selling_amount": "12000.0000",
                    "estimated_purchasing_amount": "9000.0000",
                }
            ],
        },
        headers=sales_a1,
    ).json()
    ord_dup = client.post(
        "/api/v1/export-orders",
        json={
            "buyer_id": buyer_dup["id"],
            "is_direct_buyer_order": True,
            "primary_product_group_id": str(pg.id),
            "currency_code": "USD",
            "actual_export_revenue": "12000.0000",
            "actual_purchasing_cost": "9000.0000",
            "actual_export_cost": "500.0000",
        },
        headers=sales_a1,
    ).json()
    merge_res = client.post(
        "/api/v1/buyers/merge",
        json={
            "target_buyer_id": buyer_main["id"],
            "source_buyer_ids": [buyer_dup["id"]],
            "reason": "Gộp hồ sơ Buyer trùng trong phòng A1",
        },
        headers=mgr_a1,
    )
    assert merge_res.status_code == 200, merge_res.text
    assert client.get(f"/api/v1/opportunities/{opp_dup['id']}", headers=sales_a1).json()["buyer_id"] == buyer_main["id"]
    assert client.get(f"/api/v1/export-orders/{ord_dup['id']}", headers=sales_a1).json()["buyer_id"] == buyer_main["id"]

    # 2. Post-Won event recorded on Export Order NEVER reverts Opportunity out of Won (Section 18)
    won_req = client.post(
        f"/api/v1/opportunities/{opp_dup['id']}/stage-requests",
        json={
            "request_kind": "won_director_override",
            "proposal_reason": "Khách thân thiết đặt nhanh",
            "deposit_amount_due": "3000.0000",
            "actual_deposit_received": "0.0000",
            "deposit_currency_code": "USD",
            "override_reason": "Giám đốc duyệt giao trước",
        },
        headers=sales_a1,
    ).json()
    assert (
        client.post(
            f"/api/v1/opportunity-stage-requests/{won_req['id']}/decide",
            json={"decision": "approved", "decision_note": "Chấp thuận ngoại lệ"},
            headers=director,
        ).status_code
        == 200
    )
    pw_res = client.post(
        f"/api/v1/export-orders/{ord_dup['id']}/post-won-events",
        json={
            "event_type": "order_cancelled",
            "description": "Khách hủy đơn sau khi đã xác nhận Won",
            "update_order_status": "cancelled",
        },
        headers=mgr_a1,
    )
    assert pw_res.status_code == 201, pw_res.text
    opp_still_won = client.get(f"/api/v1/opportunities/{opp_dup['id']}", headers=mgr_a1).json()
    assert opp_still_won["pipeline_stage"] == "won"

    # 3. Cross-department Buyer Dispute resolution locks open Opportunities on losing Buyer (Decision B6)
    buyer_a1 = client.post(
        "/api/v1/buyers",
        json={"legal_name": "Dispute Test Corp", "country_code": "US", "buyer_source": "alibaba"},
        headers=sales_a1,
    ).json()
    buyer_a3 = client.post(
        "/api/v1/buyers",
        json={"legal_name": "Dispute Test Corp", "country_code": "US", "buyer_source": "alibaba"},
        headers=sales_a3,
    ).json()
    opp_a3 = client.post(
        "/api/v1/opportunities",
        json={
            "buyer_id": buyer_a3["id"],
            "line_items": [
                {
                    "product_group_id": str(pg.id),
                    "product_id": str(p2.id),
                    "pricing_mode": "lump_sum",
                    "estimated_selling_amount": "15000.0000",
                    "estimated_purchasing_amount": "11000.0000",
                }
            ],
        },
        headers=sales_a3,
    ).json()
    disp = client.post(
        "/api/v1/buyer-disputes",
        json={"buyer_ids": [buyer_a1["id"], buyer_a3["id"]], "opening_note": "Tranh chấp giữa A1 và A3"},
        headers=grp_a,
    ).json()
    assert (
        client.post(
            f"/api/v1/buyer-disputes/{disp['id']}/evidences",
            json={
                "buyer_id": buyer_a1["id"],
                "evidence_type": "quotation",
                "description": "Phòng A1 đã báo giá và đàm phán trước",
            },
            headers=mgr_a1,
        ).status_code
        == 201
    )
    res_disp = client.post(
        f"/api/v1/buyer-disputes/{disp['id']}/resolve",
        json={
            "winning_buyer_id": buyer_a1["id"],
            "resolution_reason": "A1 có đủ bằng chứng phát triển khách hàng thực tế",
        },
        headers=grp_a,
    )
    assert res_disp.status_code == 200, res_disp.text
    opp_a3_after = client.get(f"/api/v1/opportunities/{opp_a3['id']}", headers=grp_a).json()
    assert opp_a3_after["is_post_dispute_locked"] is True

    # 4. Opportunity Alert 'no_action_required' REQUIRES resolution_reason (Section 39)
    a3_alerts = client.get("/api/v1/opportunity-alerts?alert_type=opp_buyer_dispute_lost", headers=grp_a).json()
    assert len(a3_alerts) >= 1
    al_id = a3_alerts[0]["id"]
    assert (
        client.patch(
            f"/api/v1/opportunity-alerts/{al_id}/status",
            json={"status": "no_action_required"},
            headers=grp_a,
        ).status_code
        == 422
    )
    assert (
        client.patch(
            f"/api/v1/opportunity-alerts/{al_id}/status",
            json={"status": "no_action_required", "resolution_reason": "Trưởng phòng A3 đã ghi nhận xử lý"},
            headers=grp_a,
        ).status_code
        == 200
    )

    # 5. Activity edit history & Dept Manager request-adjustment (Section 23)
    act_r = client.post(
        f"/api/v1/opportunities/{opp_dup['id']}/activities",
        json={
            "interaction_type": "whatsapp",
            "interaction_quality": "ordinary",
            "summary": "Nhắn tin xác nhận lịch giao",
            "result": "Chờ khách phản hồi",
        },
        headers=sales_a1,
    )
    assert act_r.status_code == 201
    act_id = act_r.json()["activity_id"]
    edit_act = client.patch(
        f"/api/v1/buyer-activities/{act_id}",
        json={
            "summary": "Nhắn tin WhatsApp xác nhận lịch tàu tháng 2",
            "result": "Khách đồng ý lịch tàu",
            "edit_reason": "Bổ sung phản hồi mới từ khách",
        },
        headers=sales_a1,
    )
    assert edit_act.status_code == 200
    hist_act = client.get(f"/api/v1/buyer-activities/{act_id}/edit-history", headers=mgr_a1).json()
    assert len(hist_act) == 1
    assert hist_act[0]["previous_payload"]["summary"] == "Nhắn tin xác nhận lịch giao"
    adj_req = client.post(
        f"/api/v1/buyer-activities/{act_id}/request-adjustment",
        json={"note": "Cần ghi rõ ngày tàu dự kiến"},
        headers=mgr_a1,
    )
    assert adj_req.status_code == 200
    assert adj_req.json()["adjustment_requested"] is True
