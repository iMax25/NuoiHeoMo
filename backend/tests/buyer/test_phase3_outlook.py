from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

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

    # SA-17: Microsoft 365 Outlook HTTP routes are deferred to a later implementation phase (not mounted -> 404)
    assert client.get("/api/v1/outlook/status", headers=sales1_headers).status_code == 404
    assert client.post("/api/v1/outlook/sync-now", headers=sales1_headers).status_code == 404
    assert client.get("/api/v1/outlook/unmatched-emails", headers=sales1_headers).status_code == 404

    # Verify the internal OutlookSyncService core remains intact & idempotent for the future phase
    from app.modules.buyer.integrations.outlook.sync_service import OutlookSyncService
    from app.shared.auth.context import AccessContext
    from app.shared.enums import InteractionQuality, UserRole

    sales1_ctx = AccessContext(
        user_id=sales1_old.id,
        email=sales1_old.email,
        full_name=sales1_old.full_name,
        role=UserRole.SALES_REP,
        group_id=sales1_old.group_id,
        department_id=sales1_old.department_id,
        allowed_department_ids={sales1_old.department_id} if sales1_old.department_id else set(),
    )

    s1 = OutlookSyncService.sync_mailbox_for_user(db_session, sales1_old)
    assert s1.synced_activities == 2
    assert s1.queued_unmatched == 2
    assert s1.skipped_internal == 1
    assert s1.skipped_duplicates == 0

    acts = client.get(f"/api/v1/buyers/{buyer_id}/activities", headers=sales1_headers).json()
    assert len(acts) == 2
    by_dir = {a["email_direction"]: a for a in acts}
    assert by_dir["outbound"]["interaction_quality"] == "ordinary"
    assert by_dir["inbound"]["interaction_quality"] == "substantive"
    assert by_dir["inbound"]["created_by_user_id"] == str(sales1_old.id)

    s2 = OutlookSyncService.sync_mailbox_for_user(db_session, sales1_old)
    assert s2.synced_activities == 0
    assert s2.queued_unmatched == 0
    assert s2.skipped_duplicates == 4

    queue = OutlookSyncService.list_unmatched_emails(db_session, sales1_ctx)
    assert len(queue) == 2
    by_msgid = {q.internet_message_id: q for q in queue}

    opp_id = uuid4()
    linked = OutlookSyncService.link_unmatched_email(
        db_session,
        email_id=by_msgid["<msg-unknown-1@newclient.de>"].id,
        ctx=sales1_ctx,
        buyer_id=UUID(buyer_id),
        contact_id=None,
        opportunity_id=opp_id,
        interaction_quality=InteractionQuality.SUBSTANTIVE,
    )
    assert linked.activity_scope == "opportunity_level"
    assert linked.opportunity_id == opp_id

    personal_id = by_msgid["<msg-personal-1@bank.vn>"].id
    OutlookSyncService.ignore_unmatched_email(db_session, personal_id, sales1_ctx)

    scrubbed = db_session.scalar(
        select(OutlookUnmatchedEmail).where(
            OutlookUnmatchedEmail.internet_message_id == "<msg-personal-1@bank.vn>"
        )
    )
    assert scrubbed is not None
    assert scrubbed.queue_status == "ignored_personal"
    assert scrubbed.email_subject is None
    assert scrubbed.email_body_preview is None

    # ---- Corporate Mailbox Handover Scenario ----
    assert (
        client.post(
            f"/api/v1/users/{sales1_old.id}/offboard",
            json={"reason": "Nghỉ việc bàn giao hộp thư sales1@vietdelta.com.vn"},
            headers=it_headers,
        ).status_code
        == 200
    )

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

    assert (
        client.post(
            f"/api/v1/buyers/{buyer_id}/assign",
            json={"owner_user_id": new_emp["id"], "reason": "Bàn giao khách hàng"},
            headers=mgr_a1_headers,
        ).status_code
        == 200
    )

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

    new_emp_user = db_session.get(User, UUID(new_emp["id"]))
    assert new_emp_user is not None
    handover_sync = OutlookSyncService.sync_mailbox_for_user(db_session, new_emp_user)
    assert handover_sync.synced_activities == 1
    assert handover_sync.queued_unmatched == 0

    handover_sync_2 = OutlookSyncService.sync_mailbox_for_user(db_session, new_emp_user)
    assert handover_sync_2.synced_activities == 0
    assert handover_sync_2.skipped_duplicates >= 1

    new_emp_headers = login_headers(client, "sales1@vietdelta.com.vn", "Handover@2026")
    full_thread = client.get(
        f"/api/v1/buyers/{buyer_id}/activities", headers=new_emp_headers
    ).json()
    assert len(full_thread) == 4
    newest = full_thread[0]
    assert newest["created_by_user_id"] == new_emp["id"]
    old_in = next(a for a in full_thread if a["email_subject"] == "Re: Viet Delta Coconut Products Catalogue")
    assert old_in["created_by_user_id"] == str(sales1_old.id)

    provider.clear()
