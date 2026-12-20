import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationAppError,
)
from app.modules.buyer.engagement_service import _recalculate_buyer_activity_timestamps
from app.modules.buyer.integrations.outlook.provider import (
    OutlookMailProvider,
    OutlookMessageDTO,
    get_outlook_provider,
)
from app.modules.buyer.models import (
    Buyer,
    BuyerActivity,
    BuyerContact,
    OutlookSyncState,
    OutlookUnmatchedEmail,
)
from app.modules.buyer.ports import get_opportunity_lifecycle_port
from app.modules.buyer.service import BuyerService
from app.shared.attachments.service import AttachmentService
from app.shared.audit import AuditService
from app.shared.auth.context import AccessContext, build_access_context
from app.shared.enums import ActivityScope, InteractionQuality, InteractionType, UserRole
from app.shared.models import User

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class MailboxSyncSummary:
    synced_activities: int
    queued_unmatched: int
    skipped_duplicates: int
    skipped_internal: int
    provider_name: str


def _domain_of(email: str) -> str:
    parts = email.strip().lower().split("@")
    return parts[1] if len(parts) == 2 else ""


def _extract_external_counterparties(
    msg: OutlookMessageDTO, mailbox_email: str, company_domains: set[str]
) -> list[str]:
    own = mailbox_email.strip().lower()
    raw = [msg.sender_email] if msg.direction == "inbound" else list(msg.recipient_emails)
    external: list[str] = []
    for addr in raw:
        norm = addr.strip().lower()
        if not norm or norm == own:
            continue
        if _domain_of(norm) in company_domains:
            continue
        if norm not in external:
            external.append(norm)
    return external


class OutlookSyncService:
    @staticmethod
    def _ensure_sync_role(ctx: AccessContext) -> None:
        if ctx.role not in {UserRole.SALES_REP, UserRole.DEPT_MANAGER}:
            raise ForbiddenError(
                code="FORBIDDEN_OUTLOOK_SYNC_ROLE",
                message="Đồng bộ hộp thư Microsoft 365 Outlook chỉ áp dụng cho tài khoản Nhân viên kinh doanh và Trưởng phòng.",
            )
        if ctx.department_id is None:
            raise ForbiddenError(
                code="NO_DEPARTMENT",
                message="Tài khoản chưa gắn phòng kinh doanh nên không thể đồng bộ Outlook.",
            )

    @classmethod
    def _build_dev_sandbox_messages(
        cls,
        db: Session,
        user: User,
        mailbox_email: str,
        since_utc: datetime | None,
    ) -> list[OutlookMessageDTO]:
        """Generate deterministic sandbox emails in dev/staging mock_sandbox mode for E2E UAT."""
        now = datetime.now(UTC)
        base_ts = now - timedelta(minutes=25)
        if since_utc is not None:
            cutoff = since_utc.astimezone(UTC) if since_utc.tzinfo else since_utc.replace(tzinfo=UTC)
            if base_ts < cutoff:
                base_ts = min(now, cutoff + timedelta(seconds=10))

        contact_stmt = (
            select(BuyerContact, Buyer)
            .join(Buyer, Buyer.id == BuyerContact.buyer_id)
            .where(
                BuyerContact.department_id == user.department_id,
                BuyerContact.is_active.is_(True),
                BuyerContact.email_normalized.is_not(None),
                Buyer.department_id == user.department_id,
                Buyer.is_merged.is_(False),
            )
            .order_by(BuyerContact.created_at.asc())
        )
        if user.role == UserRole.SALES_REP.value:
            contact_stmt = contact_stmt.where(Buyer.owner_user_id == user.id)
        matched_row = db.execute(contact_stmt.limit(1)).first()

        samples: list[OutlookMessageDTO] = []
        if matched_row is not None:
            contact, buyer = matched_row
            contact_email = (contact.email_normalized or "").strip().lower()
            if contact_email:
                samples.extend(
                    [
                        OutlookMessageDTO(
                            internet_message_id=f"<sandbox-out-{contact.id}@vietdelta.com.vn>",
                            graph_message_id=f"sandbox-g-out-{contact.id}",
                            direction="outbound",
                            sender_email=mailbox_email,
                            recipient_emails=[contact_email],
                            subject=f"Hồ sơ năng lực & Bảng chào hàng Viet Delta — {buyer.display_name}",
                            body_preview=(
                                f"Kính gửi {contact.contact_name}, Viet Delta gửi thông tin sản phẩm "
                                "xuất khẩu và quy cách đóng gói tiêu chuẩn để quý công ty tham khảo."
                            ),
                            occurred_at=base_ts,
                        ),
                        OutlookMessageDTO(
                            internet_message_id=f"<sandbox-in-{contact.id}@external.vietdelta-sandbox.test>",
                            graph_message_id=f"sandbox-g-in-{contact.id}",
                            direction="inbound",
                            sender_email=contact_email,
                            recipient_emails=[mailbox_email],
                            subject=f"Re: Hồ sơ năng lực & Bảng chào hàng Viet Delta — {buyer.display_name}",
                            body_preview=(
                                "Cảm ơn Viet Delta, vui lòng gửi báo giá CIF cho lô thử nghiệm 1 container 20ft "
                                "kèm thời gian giao hàng dự kiến."
                            ),
                            occurred_at=min(now, base_ts + timedelta(minutes=5)),
                        ),
                    ]
                )

        internal_sender = (
            "director@vietdelta.com.vn"
            if mailbox_email != "director@vietdelta.com.vn"
            else "it.admin@vietdelta.com.vn"
        )
        samples.extend(
            [
                OutlookMessageDTO(
                    internet_message_id=f"<sandbox-internal-{user.id}@vietdelta.com.vn>",
                    graph_message_id=f"sandbox-g-int-{user.id}",
                    direction="inbound",
                    sender_email=internal_sender,
                    recipient_emails=[mailbox_email],
                    subject="Thông báo họp giao ban kinh doanh nội bộ tuần này",
                    body_preview="Lịch họp nội bộ Viet Delta lúc 09:00 sáng thứ Hai.",
                    occurred_at=min(now, base_ts + timedelta(minutes=8)),
                ),
                OutlookMessageDTO(
                    internet_message_id=f"<sandbox-unmatched-biz-{user.id}@eurofresh-import.eu>",
                    graph_message_id=f"sandbox-g-unk-{user.id}",
                    direction="inbound",
                    sender_email="purchasing@eurofresh-import.eu",
                    recipient_emails=[mailbox_email],
                    subject="Inquiry: Frozen Mango IQF & Desiccated Coconut CIF Hamburg",
                    body_preview=(
                        "Xin chào Viet Delta, chúng tôi cần hỏi giá 20 MT xoài đông lạnh IQF "
                        "và cơm dừa nạo sấy giao cảng Hamburg."
                    ),
                    occurred_at=min(now, base_ts + timedelta(minutes=12)),
                ),
                OutlookMessageDTO(
                    internet_message_id=f"<sandbox-unmatched-personal-{user.id}@mybank-personal.vn>",
                    graph_message_id=f"sandbox-g-per-{user.id}",
                    direction="inbound",
                    sender_email="alerts@mybank-personal.vn",
                    recipient_emails=[mailbox_email],
                    subject="Thông báo sao kê thẻ cá nhân tháng 12",
                    body_preview="Thông báo giao dịch ngân hàng cá nhân — không liên quan nghiệp vụ CRM.",
                    occurred_at=min(now, base_ts + timedelta(minutes=15)),
                ),
            ]
        )
        return samples

    @classmethod
    def sync_mailbox_for_user(
        cls,
        db: Session,
        user: User,
        provider: OutlookMailProvider | None = None,
        *,
        force_dev_sandbox_samples: bool = False,
    ) -> MailboxSyncSummary:
        if not user.is_active or user.department_id is None:
            return MailboxSyncSummary(0, 0, 0, 0, "none")

        mail_provider = provider or get_outlook_provider()
        now = datetime.now(UTC)

        state = db.get(OutlookSyncState, user.id)
        if state is None:
            state = OutlookSyncState(
                user_id=user.id,
                department_id=user.department_id,
                mailbox_email=user.email.strip().lower(),
                mailbox_assigned_at=user.mailbox_assigned_at,
                sync_status="syncing",
                updated_at=now,
            )
            db.add(state)
            db.flush()
        else:
            state.department_id = user.department_id
            state.sync_status = "syncing"
            state.last_error = None
            state.updated_at = now
            db.flush()

        company_domain = _domain_of(user.email)
        allowed_domains = get_settings().allowed_company_domain_list
        if allowed_domains and company_domain not in allowed_domains:
            raise ForbiddenError(
                "FORBIDDEN_MAILBOX_DOMAIN",
                "Chỉ cho phép đồng bộ hộp thư thuộc tên miền công ty đã cấu hình.",
            )
        company_domains = allowed_domains or ({company_domain} if company_domain else {"vietdelta.com.vn"})

        try:
            delta = mail_provider.fetch_delta(
                mailbox_email=state.mailbox_email,
                delta_link_inbox=state.delta_link_inbox,
                delta_link_sent=state.delta_link_sent,
                since_utc=state.mailbox_assigned_at,
            )
        except Exception:
            logger.exception("Outlook sync failed for user_id=%s", user.id)
            state.sync_status = "error"
            state.last_error = (
                "Đồng bộ hộp thư Microsoft 365 thất bại. Vui lòng thử lại hoặc liên hệ Bộ phận IT."
            )
            state.updated_at = datetime.now(UTC)
            db.commit()
            raise

        messages = list(delta.messages)
        if (
            not messages
            and mail_provider.provider_name == "mock_sandbox"
            and (
                force_dev_sandbox_samples
                or get_settings().app_env.strip().lower() not in {"test", "testing"}
            )
        ):
            messages = cls._build_dev_sandbox_messages(
                db, user, state.mailbox_email, state.mailbox_assigned_at
            )

        synced_activities = 0
        queued_unmatched = 0
        skipped_duplicates = 0
        skipped_internal = 0

        for msg in messages:
            msgid = msg.internet_message_id.strip()
            if not msgid:
                continue

            # 1. Privacy filter: skip pure internal Viet Delta emails
            counterparties = _extract_external_counterparties(
                msg, state.mailbox_email, company_domains
            )
            if not counterparties:
                skipped_internal += 1
                continue

            # 2. Cross-handover dedup: skip if already recorded in this department
            existing_act = db.scalar(
                select(BuyerActivity.id).where(
                    BuyerActivity.department_id == user.department_id,
                    BuyerActivity.internet_message_id == msgid,
                )
            )
            if existing_act is not None:
                skipped_duplicates += 1
                continue

            # 3. Skip if already queued or marked personal/ignored for this user
            existing_q = db.scalar(
                select(OutlookUnmatchedEmail.id).where(
                    OutlookUnmatchedEmail.user_id == user.id,
                    OutlookUnmatchedEmail.internet_message_id == msgid,
                )
            )
            if existing_q is not None:
                skipped_duplicates += 1
                continue

            # 4. Scoped Contact lookup strictly within this user's authorized Buyers
            contact_stmt = (
                select(BuyerContact, Buyer)
                .join(Buyer, Buyer.id == BuyerContact.buyer_id)
                .where(
                    BuyerContact.department_id == user.department_id,
                    BuyerContact.is_active.is_(True),
                    BuyerContact.email_normalized.in_(counterparties),
                    Buyer.department_id == user.department_id,
                    Buyer.is_merged.is_(False),
                )
            )
            if user.role == UserRole.SALES_REP.value:
                contact_stmt = contact_stmt.where(Buyer.owner_user_id == user.id)

            matches = db.execute(contact_stmt).all()
            unique_buyers: dict[UUID, tuple[Buyer, BuyerContact]] = {}
            for contact, buyer in matches:
                if buyer.id not in unique_buyers:
                    unique_buyers[buyer.id] = (buyer, contact)

            if len(unique_buyers) == 1:
                buyer, contact = next(iter(unique_buyers.values()))
                # Rule X.3: Outbound email defaults to ordinary; inbound reply defaults to substantive
                quality = (
                    InteractionQuality.SUBSTANTIVE.value
                    if msg.direction == "inbound"
                    else InteractionQuality.ORDINARY.value
                )
                summary_text = (msg.subject or "(Không tiêu đề)").strip()
                if msg.body_preview:
                    summary_text = f"{summary_text} — {msg.body_preview.strip()[:300]}"

                act = BuyerActivity(
                    buyer_id=buyer.id,
                    department_id=user.department_id,
                    contact_id=contact.id,
                    activity_scope=ActivityScope.BUYER_LEVEL.value,
                    interaction_type=InteractionType.EMAIL.value,
                    interaction_quality=quality,
                    quality_proposed_by_user_id=user.id,
                    occurred_at=msg.occurred_at,
                    summary=summary_text,
                    source="outlook_sync",
                    internet_message_id=msgid,
                    outlook_graph_message_id=msg.graph_message_id,
                    email_direction=msg.direction,
                    email_sender=msg.sender_email,
                    email_recipients=msg.recipient_emails,
                    email_subject=msg.subject,
                    email_body_preview=msg.body_preview,
                    email_body_text=msg.body_text,
                    created_by_user_id=user.id,
                    created_at=now,
                    updated_at=now,
                )
                db.add(act)
                db.flush()
                if msg.attachments:
                    user_ctx = build_access_context(db, user)
                    for att in msg.attachments:
                        try:
                            AttachmentService.store_bytes(
                                db,
                                user_ctx,
                                module_name="01-buyer",
                                entity_type="buyer_activity",
                                entity_id=act.id,
                                department_id=buyer.department_id,
                                file_name=att.file_name,
                                content_type=att.content_type,
                                data=att.content_bytes,
                                auto_commit=False,
                            )
                        except Exception:
                            logger.warning(
                                "Skipped unsafe/unsupported Outlook attachment %s on message %s",
                                att.file_name,
                                msgid,
                            )
                _recalculate_buyer_activity_timestamps(db, buyer)
                synced_activities += 1
            else:
                reason = (
                    "ambiguous_multiple_buyers"
                    if len(unique_buyers) > 1
                    else "no_contact_match"
                )
                db.add(
                    OutlookUnmatchedEmail(
                        user_id=user.id,
                        department_id=user.department_id,
                        internet_message_id=msgid,
                        outlook_graph_message_id=msg.graph_message_id,
                        email_direction=msg.direction,
                        email_sender=msg.sender_email,
                        email_recipients=msg.recipient_emails,
                        counterparty_emails=counterparties,
                        email_subject=msg.subject,
                        email_body_preview=msg.body_preview,
                        occurred_at=msg.occurred_at,
                        candidate_buyer_ids=[str(bid) for bid in unique_buyers],
                        match_reason=reason,
                        queue_status="pending",
                        created_at=now,
                    )
                )
                queued_unmatched += 1

        state.delta_link_inbox = delta.next_delta_link_inbox
        state.delta_link_sent = delta.next_delta_link_sent
        state.last_synced_at = datetime.now(UTC)
        state.sync_status = "ok"
        state.last_error = None
        state.updated_at = state.last_synced_at
        db.commit()

        return MailboxSyncSummary(
            synced_activities=synced_activities,
            queued_unmatched=queued_unmatched,
            skipped_duplicates=skipped_duplicates,
            skipped_internal=skipped_internal,
            provider_name=mail_provider.provider_name,
        )

    @classmethod
    def get_user_sync_status(cls, db: Session, ctx: AccessContext) -> dict[str, object]:
        cls._ensure_sync_role(ctx)
        state = db.get(OutlookSyncState, ctx.user_id)
        pending_stmt = select(func.count()).where(
            OutlookUnmatchedEmail.user_id == ctx.user_id,
            OutlookUnmatchedEmail.queue_status == "pending",
        )
        if ctx.department_id is not None:
            pending_stmt = pending_stmt.where(
                OutlookUnmatchedEmail.department_id == ctx.department_id
            )
        pending_count = db.scalar(pending_stmt) or 0
        provider = get_outlook_provider()
        return {
            "mailbox_email": state.mailbox_email if state else ctx.email,
            "provider_mode": provider.provider_name,
            "sync_status": state.sync_status if state else "idle",
            "last_synced_at": state.last_synced_at if state else None,
            "last_error": state.last_error if state else None,
            "pending_unmatched_count": pending_count,
        }

    @classmethod
    def list_unmatched_emails(
        cls, db: Session, ctx: AccessContext
    ) -> list[OutlookUnmatchedEmail]:
        cls._ensure_sync_role(ctx)
        stmt = select(OutlookUnmatchedEmail).where(
            OutlookUnmatchedEmail.user_id == ctx.user_id,
            OutlookUnmatchedEmail.queue_status == "pending",
        )
        if ctx.department_id is not None:
            stmt = stmt.where(OutlookUnmatchedEmail.department_id == ctx.department_id)
        return list(db.scalars(stmt.order_by(OutlookUnmatchedEmail.occurred_at.desc())).all())

    @classmethod
    def link_unmatched_email(
        cls,
        db: Session,
        email_id: UUID,
        ctx: AccessContext,
        *,
        buyer_id: UUID,
        contact_id: UUID | None,
        opportunity_id: UUID | None,
        opportunity_ids: list[UUID] | None = None,
        interaction_quality: InteractionQuality,
    ) -> BuyerActivity:
        cls._ensure_sync_role(ctx)
        queued = db.get(OutlookUnmatchedEmail, email_id)
        if (
            queued is None
            or queued.user_id != ctx.user_id
            or (ctx.department_id is not None and queued.department_id != ctx.department_id)
        ):
            raise NotFoundError("UNMATCHED_EMAIL_NOT_FOUND", "Không tìm thấy email trong hàng đợi xác nhận của bạn.")
        if queued.queue_status != "pending":
            raise ConflictError("EMAIL_ALREADY_RESOLVED", "Email này đã được xử lý trước đó.")

        # Validate Buyer strictly in user's own authorized scope
        buyer = BuyerService._get_scoped_buyer_or_404(db, buyer_id, ctx)
        BuyerService._ensure_can_mutate_buyer(buyer, ctx)

        if contact_id is not None:
            contact = db.get(BuyerContact, contact_id)
            if contact is None or contact.buyer_id != buyer.id:
                raise ValidationAppError("INVALID_CONTACT", "Contact không thuộc Buyer đã chọn.")

        # Anti-duplicate check inside department before inserting
        existing_act = db.scalar(
            select(BuyerActivity.id).where(
                BuyerActivity.department_id == buyer.department_id,
                BuyerActivity.internet_message_id == queued.internet_message_id,
            )
        )
        if existing_act is not None:
            raise ConflictError(
                "EMAIL_ALREADY_LOGGED",
                "Email này đã được ghi nhận trong lịch sử tương tác của phòng.",
            )

        all_opp_ids = list(dict.fromkeys(([opportunity_id] if opportunity_id else []) + (opportunity_ids or [])))
        primary_opp_id = all_opp_ids[0] if all_opp_ids else None
        now = datetime.now(UTC)
        scope = (
            ActivityScope.OPPORTUNITY_LEVEL.value
            if primary_opp_id is not None
            else ActivityScope.BUYER_LEVEL.value
        )
        summary_text = (queued.email_subject or "(Không tiêu đề)").strip()
        if queued.email_body_preview:
            summary_text = f"{summary_text} — {queued.email_body_preview.strip()[:300]}"

        act = BuyerActivity(
            buyer_id=buyer.id,
            department_id=buyer.department_id,
            contact_id=contact_id,
            activity_scope=scope,
            opportunity_id=primary_opp_id,
            interaction_type=InteractionType.EMAIL.value,
            interaction_quality=interaction_quality.value,
            quality_proposed_by_user_id=ctx.user_id,
            occurred_at=queued.occurred_at,
            summary=summary_text,
            source="outlook_sync",
            internet_message_id=queued.internet_message_id,
            outlook_graph_message_id=queued.outlook_graph_message_id,
            email_direction=queued.email_direction,
            email_sender=queued.email_sender,
            email_recipients=queued.email_recipients,
            email_subject=queued.email_subject,
            email_body_preview=queued.email_body_preview,
            created_by_user_id=ctx.user_id,
            created_at=now,
            updated_at=now,
        )
        db.add(act)
        db.flush()

        if all_opp_ids:
            get_opportunity_lifecycle_port().link_activity_to_opportunities(
                db,
                activity_id=act.id,
                buyer_id=buyer.id,
                opportunity_ids=all_opp_ids,
                actor=ctx,
            )

        queued.queue_status = "linked"
        queued.linked_activity_id = act.id
        queued.resolved_at = now
        _recalculate_buyer_activity_timestamps(db, buyer)

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            department_id=buyer.department_id,
            module_name="01-buyer",
            entity_type="buyer_activity",
            entity_id=act.id,
            action="outlook_email.linked",
            after_data={
                "buyer_id": str(buyer.id),
                "opportunity_ids": [str(oid) for oid in all_opp_ids],
                "internet_message_id": queued.internet_message_id,
            },
        )
        db.commit()
        db.refresh(act)
        return act

    @classmethod
    def ignore_unmatched_email(cls, db: Session, email_id: UUID, ctx: AccessContext) -> None:
        """Marks email as personal/irrelevant and scrubs content so private emails are never retained."""
        cls._ensure_sync_role(ctx)
        queued = db.get(OutlookUnmatchedEmail, email_id)
        if (
            queued is None
            or queued.user_id != ctx.user_id
            or (ctx.department_id is not None and queued.department_id != ctx.department_id)
        ):
            raise NotFoundError("UNMATCHED_EMAIL_NOT_FOUND", "Không tìm thấy email trong hàng đợi của bạn.")
        if queued.queue_status != "pending":
            raise ConflictError("EMAIL_ALREADY_RESOLVED", "Email này đã được xử lý trước đó.")

        queued.queue_status = "ignored_personal"
        queued.email_subject = None
        queued.email_body_preview = None
        queued.resolved_at = datetime.now(UTC)

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            department_id=ctx.department_id,
            module_name="01-buyer",
            entity_type="outlook_unmatched_email",
            entity_id=queued.id,
            action="outlook_email.ignored_personal",
        )
        db.commit()
