from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.buyer.integrations.outlook.provider import (
    OutlookMessageDTO,
    get_mock_outlook_provider,
)
from app.modules.buyer.models import OutlookUnmatchedEmail
from app.shared.models import Department, User
from tests.conftest import login_headers


def test_outlook_auto_match_privacy_filter_unmatched_queue_and_handover_dedup(
    client: TestClient, db_session: Session
) -> None:
    provider = get_mock_outlook_provider()
    provider.clear()

    sales1_headers = login_headers(client, "sales1@vietdelta.com.vn")
    mgr_a1_headers = login_headers(client, "manager.a1@vietdelta.com.vn")
    it_headers = login_headers(client, "it.admin@vietdelta.com.vn")

    dept_a1 = db_session.scalar(select(Department).where(Department.code == "A1"))
    sales1_old = db_session.scalar(
        select(User).where(User.email == "sales1@vietdelta.com.vn", User.is_active.is_(True))
    )
    assert dept_a1 is not None and sales1_old is not None

    # Established employee owned this mailbox prior to today's emails
    now = datetime.now(UTC)
    sales1_old.mailbox_assigned_at = now - timedelta(days=1)
    db_session.commit()

    # Create Buyer with Contact email hans@abcfoods.de
    buyer = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "ABC Foods Germany GmbH",
            "country_code": "DE",
            "buyer_source": "alibaba",
            "initial_contact": {
                "contact_name": "Hans Weber",
                "email": "Hans@ABCFoods.de",
            },
        },
        headers=sales1_headers,
    ).json()
    buyer_id = buyer["id"]

    provider.seed_messages(
        "sales1@vietdelta.com.vn",
        [
            # 1. Outbound to known Contact -> auto-linked as ordinary
            OutlookMessageDTO(
                internet_message_id="<msg-out-1@vietdelta.com.vn>",
                graph_message_id="g-out-1",
                direction="outbound",
                sender_email="sales1@vietdelta.com.vn",
                recipient_emails=["hans@abcfoods.de"],
                subject="Viet Delta Coconut Products Catalogue",
                body_preview="Dear Hans, please find attached our catalogue.",
                occurred_at=now - timedelta(hours=4),
            ),
            # 2. Inbound reply from known Contact -> auto-linked as substantive
            OutlookMessageDTO(
                internet_message_id="<msg-in-1@abcfoods.de>",
                graph_message_id="g-in-1",
                direction="inbound",
                sender_email="hans@abcfoods.de",
                recipient_emails=["sales1@vietdelta.com.vn"],
                subject="Re: Viet Delta Coconut Products Catalogue",
                body_preview="Thanks, please quote 20ft FCL FOB Ho Chi Minh.",
                occurred_at=now - timedelta(hours=3),
            ),
            # 3. Pure internal email -> skipped completely
            OutlookMessageDTO(
                internet_message_id="<msg-internal-1@vietdelta.com.vn>",
                graph_message_id="g-int-1",
                direction="inbound",
                sender_email="manager.a1@vietdelta.com.vn",
                recipient_emails=["sales1@vietdelta.com.vn"],
                subject="Họp giao ban phòng A1",
                body_preview="Nội bộ phòng họp lúc 9h.",
                occurred_at=now - timedelta(hours=2),
            ),
            # 4. Unknown external email -> queued for manual confirmation
            OutlookMessageDTO(
                internet_message_id="<msg-unknown-1@newclient.de>",
                graph_message_id="g-unk-1",
                direction="inbound",
                sender_email="buyer@newclient.de",
                recipient_emails=["sales1@vietdelta.com.vn"],
                subject="Inquiry for Sea Moss",
                body_preview="We found your company via ABC Foods referral.",
                occurred_at=now - timedelta(hours=1),
            ),
            # 5. Personal email -> queued then ignored & scrubbed
            OutlookMessageDTO(
                internet_message_id="<msg-personal-1@bank.vn>",
                graph_message_id="g-per-1",
                direction="inbound",
                sender_email="notify@bank.vn",
                recipient_emails=["sales1@vietdelta.com.vn"],
                subject="Sao kê thẻ tín dụng cá nhân",
                body_preview="Thông tin tài khoản cá nhân nhạy cảm.",
                occurred_at=now - timedelta(minutes=30),
            ),
        ],
    )

    # First sync
    sync1 = client.post("/api/v1/outlook/sync-now", headers=sales1_headers)
    assert sync1.status_code == 200, sync1.text
    s1 = sync1.json()
    assert s1["synced_activities"] == 2
    assert s1["queued_unmatched"] == 2
    assert s1["skipped_internal"] == 1
    assert s1["skipped_duplicates"] == 0

    # Verify auto-linked activities and quality defaults
    acts = client.get(f"/api/v1/buyers/{buyer_id}/activities", headers=sales1_headers).json()
    assert len(acts) == 2
    by_dir = {a["email_direction"]: a for a in acts}
    assert by_dir["outbound"]["interaction_quality"] == "ordinary"
    assert by_dir["inbound"]["interaction_quality"] == "substantive"
    assert by_dir["inbound"]["created_by_user_id"] == str(sales1_old.id)

    # Second sync immediately -> zero duplicates
    sync2 = client.post("/api/v1/outlook/sync-now", headers=sales1_headers).json()
    assert sync2["synced_activities"] == 0
    assert sync2["queued_unmatched"] == 0
    assert sync2["skipped_duplicates"] == 4

    # Handle unmatched queue: link business email with opportunity_id; ignore & scrub personal email
    queue = client.get("/api/v1/outlook/unmatched-emails", headers=sales1_headers).json()
    assert len(queue) == 2
    by_msgid = {q["internet_message_id"]: q for q in queue}

    opp_id = str(uuid4())
    link_resp = client.post(
        f"/api/v1/outlook/unmatched-emails/{by_msgid['<msg-unknown-1@newclient.de>']['id']}/link",
        json={
            "buyer_id": buyer_id,
            "opportunity_id": opp_id,
            "interaction_quality": "substantive",
        },
        headers=sales1_headers,
    )
    assert link_resp.status_code == 200
    assert link_resp.json()["activity_scope"] == "opportunity_level"
    assert link_resp.json()["opportunity_id"] == opp_id

    personal_id = by_msgid["<msg-personal-1@bank.vn>"]["id"]
    ign_resp = client.post(
        f"/api/v1/outlook/unmatched-emails/{personal_id}/ignore",
        headers=sales1_headers,
    )
    assert ign_resp.status_code == 204

    # Confirm personal email subject & body preview were scrubbed from DB
    scrubbed = db_session.scalar(
        select(OutlookUnmatchedEmail).where(
            OutlookUnmatchedEmail.internet_message_id == "<msg-personal-1@bank.vn>"
        )
    )
    assert scrubbed is not None
    assert scrubbed.queue_status == "ignored_personal"
    assert scrubbed.email_subject is None
    assert scrubbed.email_body_preview is None

    # ---- Corporate Mailbox Handover Scenario (A1 continuity + zero duplicate) ----
    # 1. Old employee offboards -> Buyers pending_reassignment in Dept A1
    assert (
        client.post(
            f"/api/v1/users/{sales1_old.id}/offboard",
            json={"reason": "Nghỉ việc bàn giao hộp thư sales1@vietdelta.com.vn"},
            headers=it_headers,
        ).status_code
        == 200
    )

    # 2. New employee takes over sales1@vietdelta.com.vn with brand-new user_id
    new_emp = client.post(
        "/api/v1/users",
        json={
            "email": "sales1@vietdelta.com.vn",
            "full_name": "Nhân viên mới tiếp nhận sales1",
            "role": "sales_rep",
            "department_id": str(dept_a1.id),
            "password": "Handover@2026",
        },
        headers=it_headers,
    ).json()
    assert new_emp["id"] != str(sales1_old.id)

    # 3. Dept A1 manager assigns Buyer to new employee
    assert (
        client.post(
            f"/api/v1/buyers/{buyer_id}/assign",
            json={"owner_user_id": new_emp["id"], "reason": "Bàn giao khách hàng"},
            headers=mgr_a1_headers,
        ).status_code
        == 200
    )

    # 4. A new email arrives in sales1@vietdelta.com.vn after handover
    provider.seed_messages(
        "sales1@vietdelta.com.vn",
        [
            OutlookMessageDTO(
                internet_message_id="<msg-in-2-after-handover@abcfoods.de>",
                graph_message_id="g-in-2",
                direction="inbound",
                sender_email="hans@abcfoods.de",
                recipient_emails=["sales1@vietdelta.com.vn"],
                subject="Re: Confirmed trial order details",
                body_preview="We accept the quote and will issue PO tomorrow.",
                occurred_at=now + timedelta(minutes=10),
            )
        ],
    )

    new_emp_headers = login_headers(client, "sales1@vietdelta.com.vn", "Handover@2026")
    handover_sync = client.post("/api/v1/outlook/sync-now", headers=new_emp_headers).json()
    # H-02: Only the 1 new email after mailbox_assigned_at is synced; old employee's
    # pre-handover personal/unmatched emails are filtered out and NEVER leak to new_emp!
    assert handover_sync["synced_activities"] == 1
    assert handover_sync["queued_unmatched"] == 0
    assert client.get("/api/v1/outlook/unmatched-emails", headers=new_emp_headers).json() == []

    # Second sync for new employee -> zero duplicates
    handover_sync_2 = client.post("/api/v1/outlook/sync-now", headers=new_emp_headers).json()
    assert handover_sync_2["synced_activities"] == 0
    assert handover_sync_2["skipped_duplicates"] >= 1

    # New employee sees full continuous thread: old employee's 3 emails + their 1 new email
    full_thread = client.get(
        f"/api/v1/buyers/{buyer_id}/activities", headers=new_emp_headers
    ).json()
    assert len(full_thread) == 4
    newest = full_thread[0]
    assert newest["created_by_user_id"] == new_emp["id"]
    # Old email still cleanly attributed to old employee's user_id!
    old_in = next(a for a in full_thread if a["email_subject"] == "Re: Viet Delta Coconut Products Catalogue")
    assert old_in["created_by_user_id"] == str(sales1_old.id)

    provider.clear()
