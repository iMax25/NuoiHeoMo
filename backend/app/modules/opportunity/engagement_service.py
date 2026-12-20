"""Phase M2-5: Negotiation Notes, Opportunity Activities (N-N via BuyerPublicService), Unified Timeline & Next Actions."""

from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import (
    ConflictError,
    NotFoundError,
    ValidationAppError,
)
from app.core.timezone import business_today
from app.modules.buyer.public_service import BuyerPublicService
from app.modules.opportunity.models import (
    Opportunity,
    OpportunityActivityLink,
    OpportunityNegotiationNote,
    OpportunityNextAction,
    OpportunityProfitVersion,
    OpportunityQuotation,
    OpportunityStageHistory,
)
from app.modules.opportunity.schemas import (
    LinkExistingActivityRequest,
    NegotiationNoteCreate,
    NegotiationNoteOut,
    NegotiationNoteUpdate,
    OpportunityActivityCreate,
    OpportunityNextActionComplete,
    OpportunityNextActionCreate,
    OpportunityNextActionOut,
    OpportunityNextActionReschedule,
    OpportunityNextActionUpdateStatus,
)
from app.modules.opportunity.service import OpportunityService
from app.shared.audit import AuditService
from app.shared.auth.context import AccessContext, _as_utc
from app.shared.enums import (
    InteractionQuality,
    NegotiationTopic,
    OpportunityNextActionStatus,
    OpportunityPriority,
    UserRole,
)
from app.shared.models import Attachment, User


def _sync_opp_next_action_due_date(db: Session, opp: Opportunity) -> None:
    opp.next_action_due_date = db.scalar(
        select(func.min(OpportunityNextAction.due_date)).where(
            OpportunityNextAction.opportunity_id == opp.id,
            OpportunityNextAction.status.in_(
                [
                    OpportunityNextActionStatus.NOT_STARTED.value,
                    OpportunityNextActionStatus.IN_PROGRESS.value,
                ]
            ),
        )
    )


def _to_next_action_out(
    na: OpportunityNextAction,
    *,
    opp_map: dict[UUID, Opportunity] | None = None,
    user_map: dict[UUID, User] | None = None,
) -> OpportunityNextActionOut:
    today_biz = business_today()
    is_open = na.status in {
        OpportunityNextActionStatus.NOT_STARTED.value,
        OpportunityNextActionStatus.IN_PROGRESS.value,
    }
    is_overdue = is_open and na.due_date < today_biz
    is_due_today = is_open and na.due_date == today_biz
    display_status = "overdue" if is_overdue else na.status
    opp = opp_map.get(na.opportunity_id) if opp_map else None
    resp = user_map.get(na.responsible_user_id) if user_map else None
    return OpportunityNextActionOut(
        id=na.id,
        opportunity_id=na.opportunity_id,
        opportunity_code=opp.opportunity_code if opp else None,
        opportunity_name=opp.opportunity_name if opp else None,
        department_id=na.department_id,
        source_activity_id=na.source_activity_id,
        action_description=na.action_description,
        responsible_user_id=na.responsible_user_id,
        responsible_user_name=resp.full_name if resp else None,
        due_date=na.due_date,
        priority=OpportunityPriority(na.priority),
        status=OpportunityNextActionStatus(na.status),
        display_status=display_status,
        is_overdue=is_overdue,
        is_due_today=is_due_today,
        result=na.result,
        completed_at=na.completed_at,
        reschedule_count=na.reschedule_count,
        previous_due_date=na.previous_due_date,
        last_reschedule_reason=na.last_reschedule_reason,
        created_at=na.created_at,
        updated_at=na.updated_at,
    )


class OpportunityEngagementService:
    # ---------------- Negotiation Notes (Section 20) ----------------

    @classmethod
    def list_negotiation_notes(
        cls, db: Session, opp_id: UUID, ctx: AccessContext
    ) -> list[NegotiationNoteOut]:
        opp = OpportunityService.get_scoped_opportunity_or_404(db, opp_id, ctx)
        rows = list(
            db.scalars(
                select(OpportunityNegotiationNote)
                .where(OpportunityNegotiationNote.opportunity_id == opp.id)
                .order_by(OpportunityNegotiationNote.occurred_at.desc())
            ).all()
        )
        user_ids = {r.created_by_user_id for r in rows}
        users = (
            {u.id: u.full_name for u in db.scalars(select(User).where(User.id.in_(user_ids))).all()}
            if user_ids
            else {}
        )
        return [
            NegotiationNoteOut(
                id=r.id,
                opportunity_id=r.opportunity_id,
                topic=NegotiationTopic(r.topic),
                summary=r.summary,
                previous_terms=r.previous_terms,
                agreed_or_proposed_terms=r.agreed_or_proposed_terms,
                occurred_at=r.occurred_at,
                edit_history=r.edit_history or [],
                created_by_user_id=r.created_by_user_id,
                created_by_name=users.get(r.created_by_user_id),
                created_at=r.created_at,
                updated_at=r.updated_at,
            )
            for r in rows
        ]

    @classmethod
    def create_negotiation_note(
        cls,
        db: Session,
        opp_id: UUID,
        ctx: AccessContext,
        payload: NegotiationNoteCreate,
    ) -> NegotiationNoteOut:
        opp = OpportunityService.get_scoped_opportunity_or_404(db, opp_id, ctx)
        OpportunityService.ensure_can_mutate_opportunity(opp, ctx)
        now = datetime.now(UTC)
        note = OpportunityNegotiationNote(
            opportunity_id=opp.id,
            department_id=opp.department_id,
            topic=payload.topic.value,
            summary=payload.summary.strip(),
            previous_terms=payload.previous_terms.strip() if payload.previous_terms else None,
            agreed_or_proposed_terms=(
                payload.agreed_or_proposed_terms.strip()
                if payload.agreed_or_proposed_terms
                else None
            ),
            occurred_at=payload.occurred_at or now,
            edit_history=[],
            created_by_user_id=ctx.user_id,
            created_at=now,
            updated_at=now,
        )
        db.add(note)
        db.flush()
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=opp.department_id,
            module_name="02-opportunity",
            entity_type="opportunity_negotiation_note",
            entity_id=note.id,
            action="opportunity_negotiation.created",
            after_data={"opportunity_id": str(opp.id), "topic": note.topic},
        )
        db.commit()
        db.refresh(note)
        creator = db.get(User, note.created_by_user_id)
        return NegotiationNoteOut(
            id=note.id,
            opportunity_id=note.opportunity_id,
            topic=NegotiationTopic(note.topic),
            summary=note.summary,
            previous_terms=note.previous_terms,
            agreed_or_proposed_terms=note.agreed_or_proposed_terms,
            occurred_at=note.occurred_at,
            edit_history=note.edit_history or [],
            created_by_user_id=note.created_by_user_id,
            created_by_name=creator.full_name if creator else None,
            created_at=note.created_at,
            updated_at=note.updated_at,
        )

    @classmethod
    def update_negotiation_note(
        cls,
        db: Session,
        opp_id: UUID,
        note_id: UUID,
        ctx: AccessContext,
        payload: NegotiationNoteUpdate,
    ) -> NegotiationNoteOut:
        opp = OpportunityService.get_scoped_opportunity_or_404(db, opp_id, ctx)
        OpportunityService.ensure_can_mutate_opportunity(opp, ctx)
        note = db.get(OpportunityNegotiationNote, note_id)
        if note is None or note.opportunity_id != opp.id:
            raise NotFoundError("NEGOTIATION_NOTE_NOT_FOUND", "Không tìm thấy ghi nhận đàm phán.")
        now = datetime.now(UTC)
        before = {
            "summary": note.summary,
            "previous_terms": note.previous_terms,
            "agreed_or_proposed_terms": note.agreed_or_proposed_terms,
        }
        if payload.summary is not None:
            note.summary = payload.summary.strip()
        if payload.previous_terms is not None:
            note.previous_terms = payload.previous_terms.strip() or None
        if payload.agreed_or_proposed_terms is not None:
            note.agreed_or_proposed_terms = payload.agreed_or_proposed_terms.strip() or None

        history = list(note.edit_history or [])
        history.append(
            {
                "before": before,
                "after": {
                    "summary": note.summary,
                    "previous_terms": note.previous_terms,
                    "agreed_or_proposed_terms": note.agreed_or_proposed_terms,
                },
                "reason": payload.edit_reason.strip(),
                "edited_by_user_id": str(ctx.user_id),
                "edited_at": now.isoformat().replace("+00:00", "Z"),
            }
        )
        note.edit_history = history
        note.updated_at = now
        db.commit()
        db.refresh(note)
        creator = db.get(User, note.created_by_user_id)
        return NegotiationNoteOut(
            id=note.id,
            opportunity_id=note.opportunity_id,
            topic=NegotiationTopic(note.topic),
            summary=note.summary,
            previous_terms=note.previous_terms,
            agreed_or_proposed_terms=note.agreed_or_proposed_terms,
            occurred_at=note.occurred_at,
            edit_history=note.edit_history or [],
            created_by_user_id=note.created_by_user_id,
            created_by_name=creator.full_name if creator else None,
            created_at=note.created_at,
            updated_at=note.updated_at,
        )

    # ---------------- Opportunity Activities via BuyerPublicService (Decision B5) ----------------

    @classmethod
    def create_opportunity_activity(
        cls,
        db: Session,
        opp_id: UUID,
        ctx: AccessContext,
        payload: OpportunityActivityCreate,
    ) -> dict[str, Any]:
        """Record Activity once in 01-buyer via BuyerPublicService and link N-N to 1 or multiple Opportunities."""
        opp = OpportunityService.get_scoped_opportunity_or_404(db, opp_id, ctx)
        OpportunityService.ensure_can_mutate_opportunity(opp, ctx)

        extra_opps: list[Opportunity] = []
        for extra_id in dict.fromkeys(payload.additional_opportunity_ids):
            if extra_id == opp.id:
                continue
            extra = OpportunityService.get_scoped_opportunity_or_404(db, extra_id, ctx)
            if extra.department_id != opp.department_id or extra.buyer_id != opp.buyer_id:
                raise ValidationAppError(
                    "OPP_BUYER_MISMATCH",
                    "Các Opportunity cùng liên kết 1 hoạt động phải thuộc cùng phòng và cùng Buyer.",
                )
            extra_opps.append(extra)

        now = datetime.now(UTC)
        act_time = payload.occurred_at or now
        activity_id = BuyerPublicService.record_opportunity_activity(
            db,
            buyer_id=opp.buyer_id,
            opportunity_id=opp.id,
            interaction_type=payload.interaction_type.value,
            interaction_quality=payload.interaction_quality.value,
            summary=payload.summary.strip(),
            result=payload.result.strip() if payload.result else None,
            contact_id=payload.contact_id,
            occurred_at=act_time,
            actor=ctx,
        )

        target_opps = [opp, *extra_opps]
        for target in target_opps:
            db.add(
                OpportunityActivityLink(
                    opportunity_id=target.id,
                    activity_id=activity_id,
                    department_id=target.department_id,
                    linked_by_user_id=ctx.user_id,
                    linked_at=now,
                )
            )
            if target.last_activity_at is None or _as_utc(act_time) > _as_utc(target.last_activity_at):
                target.last_activity_at = act_time
            if payload.interaction_quality == InteractionQuality.SUBSTANTIVE and (
                target.last_substantive_activity_at is None
                or _as_utc(act_time) > _as_utc(target.last_substantive_activity_at)
            ):
                target.last_substantive_activity_at = act_time

        created_na_id: UUID | None = None
        if payload.next_action_description and payload.next_action_due_date:
            na = OpportunityNextAction(
                opportunity_id=opp.id,
                department_id=opp.department_id,
                source_activity_id=activity_id,
                action_description=payload.next_action_description.strip(),
                responsible_user_id=opp.owner_user_id or ctx.user_id,
                due_date=payload.next_action_due_date,
                priority=payload.next_action_priority.value,
                status=OpportunityNextActionStatus.NOT_STARTED.value,
                created_by_user_id=ctx.user_id,
                created_at=now,
                updated_at=now,
            )
            db.add(na)
            db.flush()
            created_na_id = na.id
            _sync_opp_next_action_due_date(db, opp)
            from app.modules.opportunity.alerts_service import OpportunityAlertService

            OpportunityAlertService.sync_alert_for_next_action(db, na, now=now)

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=opp.department_id,
            module_name="02-opportunity",
            entity_type="opportunity_activity_link",
            entity_id=activity_id,
            action="opportunity_activity.created",
            after_data={
                "activity_id": str(activity_id),
                "linked_opportunity_ids": [str(t.id) for t in target_opps],
                "interaction_type": payload.interaction_type.value,
                "interaction_quality": payload.interaction_quality.value,
            },
        )
        db.commit()
        return {
            "activity_id": str(activity_id),
            "linked_opportunity_ids": [str(t.id) for t in target_opps],
            "next_action_id": str(created_na_id) if created_na_id else None,
        }

    @classmethod
    def link_existing_activity(
        cls,
        db: Session,
        opp_id: UUID,
        ctx: AccessContext,
        payload: LinkExistingActivityRequest,
    ) -> dict[str, Any]:
        """Link an existing Buyer Activity (e.g., synced Outlook email) to an Opportunity without duplicating it (Section 22)."""
        opp = OpportunityService.get_scoped_opportunity_or_404(db, opp_id, ctx)
        OpportunityService.ensure_can_mutate_opportunity(opp, ctx)

        act_dto = BuyerPublicService.get_activity_for_linking(
            db, payload.activity_id, opp.buyer_id, ctx
        )
        existing = db.scalar(
            select(OpportunityActivityLink).where(
                OpportunityActivityLink.opportunity_id == opp.id,
                OpportunityActivityLink.activity_id == act_dto.id,
            )
        )
        if existing is not None:
            raise ConflictError(
                "ACTIVITY_ALREADY_LINKED", "Hoạt động/email này đã được liên kết với Opportunity."
            )

        now = datetime.now(UTC)
        db.add(
            OpportunityActivityLink(
                opportunity_id=opp.id,
                activity_id=act_dto.id,
                department_id=opp.department_id,
                linked_by_user_id=ctx.user_id,
                linked_at=now,
            )
        )
        if opp.last_activity_at is None or _as_utc(act_dto.occurred_at) > _as_utc(opp.last_activity_at):
            opp.last_activity_at = act_dto.occurred_at
        if act_dto.interaction_quality == InteractionQuality.SUBSTANTIVE.value and (
            opp.last_substantive_activity_at is None
            or _as_utc(act_dto.occurred_at) > _as_utc(opp.last_substantive_activity_at)
        ):
            opp.last_substantive_activity_at = act_dto.occurred_at

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=opp.department_id,
            module_name="02-opportunity",
            entity_type="opportunity_activity_link",
            entity_id=act_dto.id,
            action="opportunity_activity.linked",
            after_data={"opportunity_id": str(opp.id), "activity_id": str(act_dto.id)},
        )
        db.commit()
        return {"opportunity_id": str(opp.id), "activity_id": str(act_dto.id), "status": "linked"}

    # ---------------- Unified Activity Timeline (Section 24) ----------------

    @classmethod
    def get_unified_timeline(
        cls,
        db: Session,
        opp_id: UUID,
        ctx: AccessContext,
        *,
        event_kind: str | None = None,
    ) -> list[dict[str, Any]]:
        """Chronological timeline merging Activities (Outlook/WhatsApp/Calls/Meetings), Quotations, Negotiations, Stage Changes, Profit Versions & Next Actions."""
        opp = OpportunityService.get_scoped_opportunity_or_404(db, opp_id, ctx)
        events: list[dict[str, Any]] = []

        # 1. Linked Activities via BuyerPublicService (plus their shared attachments)
        links = list(
            db.scalars(
                select(OpportunityActivityLink).where(
                    OpportunityActivityLink.opportunity_id == opp.id
                )
            ).all()
        )
        act_ids = [lk.activity_id for lk in links]
        activities = BuyerPublicService.list_activities_by_ids(db, act_ids, ctx)
        att_map: dict[UUID, list[dict[str, Any]]] = {}
        if act_ids:
            atts = db.scalars(
                select(Attachment).where(
                    Attachment.entity_id.in_(act_ids),
                    Attachment.is_active.is_(True),
                )
            ).all()
            for a in atts:
                att_map.setdefault(a.entity_id, []).append(
                    {
                        "id": str(a.id),
                        "file_name": a.file_name,
                        "content_type": a.content_type,
                        "file_size_bytes": a.file_size_bytes,
                        "download_url": f"/api/v1/attachments/{a.id}/download",
                    }
                )

        stage_labels = {
            "identified_need": "Xác định nhu cầu",
            "inquiry_rfq_received": "Nhận RFQ",
            "sourcing_costing": "Tìm nguồn & Tính giá",
            "quotation_sent": "Đã gửi báo giá",
            "negotiation": "Đàm phán",
            "won": "Thành công (Won)",
            "lost": "Thất bại (Lost)",
        }
        interaction_labels = {
            "email": "Thư điện tử",
            "whatsapp": "WhatsApp",
            "phone_call": "Cuộc gọi",
            "online_meeting": "Họp trực tuyến",
            "in_person_meeting": "Gặp trực tiếp",
            "quotation_sent": "Gửi báo giá",
            "document_sent": "Gửi tài liệu",
            "meeting": "Cuộc họp",
            "other": "Khác",
        }
        quotation_status_labels = {
            "draft": "Bản nháp",
            "pending_dept_approval": "Chờ Trưởng phòng duyệt",
            "pending_group_review": "Chờ Trưởng nhóm xem xét",
            "pending_director_approval": "Chờ Giám đốc duyệt",
            "revision_requested": "Yêu cầu chỉnh sửa",
            "approved": "Đã phê duyệt",
            "rejected": "Từ chối",
            "sent": "Đã gửi khách hàng",
            "superseded": "Đã thay thế",
        }
        topic_labels = {
            "selling_price": "Giá bán",
            "spec_quality": "Quy cách / Chất lượng",
            "quantity": "Số lượng",
            "packaging_label": "Đóng gói / Nhãn mác",
            "delivery_time": "Thời gian giao hàng",
            "incoterms": "Điều kiện giao hàng (Incoterms)",
            "payment_terms": "Điều khoản thanh toán",
            "special_agreements": "Thỏa thuận đặc biệt",
        }

        for act in activities:
            int_label = interaction_labels.get(act.interaction_type, act.interaction_type)
            events.append(
                {
                    "kind": "activity",
                    "sub_type": act.interaction_type,
                    "id": str(act.id),
                    "occurred_at": act.occurred_at.isoformat().replace("+00:00", "Z"),
                    "actor_name": act.created_by_name,
                    "title": act.email_subject or f"Tương tác ({int_label})",
                    "summary": act.summary,
                    "details": {
                        "interaction_quality": act.interaction_quality,
                        "result": act.result,
                        "contact_name": act.contact_name,
                        "source": act.source,
                        "email_direction": act.email_direction,
                        "email_sender": act.email_sender,
                        "email_recipients": act.email_recipients,
                        "email_body_text": act.email_body_text,
                        "adjustment_requested": act.adjustment_requested,
                        "adjustment_request_note": act.adjustment_request_note,
                        "attachments": att_map.get(act.id, []),
                    },
                }
            )

        # 2. Quotations
        quots = db.scalars(
            select(OpportunityQuotation).where(OpportunityQuotation.opportunity_id == opp.id)
        ).all()
        for q in quots:
            q_st_label = quotation_status_labels.get(q.approval_status, q.approval_status)
            events.append(
                {
                    "kind": "quotation",
                    "sub_type": q.approval_status,
                    "id": str(q.id),
                    "occurred_at": q.created_at.isoformat().replace("+00:00", "Z"),
                    "actor_name": None,
                    "title": f"Báo giá {q.quotation_code} (v{q.version_no})",
                    "summary": f"Tổng {format(q.total_selling_amount, 'f')} {q.currency_code} — Trạng thái: {q_st_label}",
                    "details": {
                        "quotation_code": q.quotation_code,
                        "version_no": q.version_no,
                        "approval_status": q.approval_status,
                        "total_selling_usd": format(q.total_selling_usd, "f"),
                        "sent_at": q.sent_at.isoformat().replace("+00:00", "Z") if q.sent_at else None,
                    },
                }
            )

        # 3. Negotiation Notes
        notes = db.scalars(
            select(OpportunityNegotiationNote).where(
                OpportunityNegotiationNote.opportunity_id == opp.id
            )
        ).all()
        for n in notes:
            events.append(
                {
                    "kind": "negotiation",
                    "sub_type": n.topic,
                    "id": str(n.id),
                    "occurred_at": n.occurred_at.isoformat().replace("+00:00", "Z"),
                    "actor_name": None,
                    "title": f"Đàm phán ({topic_labels.get(n.topic, n.topic)})",
                    "summary": n.summary,
                    "details": {
                        "previous_terms": n.previous_terms,
                        "agreed_or_proposed_terms": n.agreed_or_proposed_terms,
                    },
                }
            )

        # 4. Pipeline Stage & Commercial Changes
        stages = db.scalars(
            select(OpportunityStageHistory).where(OpportunityStageHistory.opportunity_id == opp.id)
        ).all()
        for st in stages:
            from_lbl = stage_labels.get(st.from_stage, st.from_stage) if st.from_stage else "Khởi tạo"
            to_lbl = stage_labels.get(st.to_stage, st.to_stage)
            events.append(
                {
                    "kind": "stage_change",
                    "sub_type": st.event_type,
                    "id": str(st.id),
                    "occurred_at": st.acted_at.isoformat().replace("+00:00", "Z"),
                    "actor_name": None,
                    "title": f"Chuyển Pipeline: {from_lbl} → {to_lbl}",
                    "summary": st.reason,
                    "details": {"won_type": st.won_type, "event_type": st.event_type},
                }
            )

        # 5. Profit Versions
        pvs = db.scalars(
            select(OpportunityProfitVersion).where(
                OpportunityProfitVersion.opportunity_id == opp.id
            )
        ).all()
        for pv in pvs:
            events.append(
                {
                    "kind": "profit_version",
                    "sub_type": pv.confirmation_status,
                    "id": str(pv.id),
                    "occurred_at": pv.created_at.isoformat().replace("+00:00", "Z"),
                    "actor_name": None,
                    "title": f"Phiên bản Lợi nhuận dự kiến v{pv.version_no}",
                    "summary": f"Lợi nhuận dự kiến: {format(pv.estimated_profit_usd, 'f')} USD ({pv.adjustment_reason})",
                    "details": {
                        "version_no": pv.version_no,
                        "estimated_profit_usd": format(pv.estimated_profit_usd, "f"),
                        "confirmation_status": pv.confirmation_status,
                    },
                }
            )

        # 6. Next Actions
        nas = db.scalars(
            select(OpportunityNextAction).where(OpportunityNextAction.opportunity_id == opp.id)
        ).all()
        for na in nas:
            events.append(
                {
                    "kind": "next_action",
                    "sub_type": na.status,
                    "id": str(na.id),
                    "occurred_at": (na.completed_at or na.created_at).isoformat().replace("+00:00", "Z"),
                    "actor_name": None,
                    "title": f"Next Action (Hạn {na.due_date.strftime('%d/%m/%Y')})",
                    "summary": na.action_description,
                    "details": {
                        "status": na.status,
                        "priority": na.priority,
                        "result": na.result,
                    },
                }
            )

        if event_kind:
            events = [e for e in events if e["kind"] == event_kind]

        events.sort(key=lambda e: e["occurred_at"], reverse=True)
        return events

    # ---------------- Opportunity Next Actions (Section 26) ----------------

    @classmethod
    def create_next_action(
        cls,
        db: Session,
        opp_id: UUID,
        ctx: AccessContext,
        payload: OpportunityNextActionCreate,
    ) -> OpportunityNextActionOut:
        opp = OpportunityService.get_scoped_opportunity_or_404(db, opp_id, ctx)
        OpportunityService.ensure_can_mutate_opportunity(opp, ctx)

        resp_id = payload.responsible_user_id or opp.owner_user_id or ctx.user_id
        resp_user = db.get(User, resp_id)
        if resp_user is None or not resp_user.is_active:
            raise ValidationAppError("INVALID_RESPONSIBLE_USER", "Người phụ trách Next Action không hợp lệ.")
        if (
            resp_user.department_id is not None
            and resp_user.department_id != opp.department_id
            and resp_user.role in {UserRole.SALES_REP.value, UserRole.DEPT_MANAGER.value}
        ):
            raise ValidationAppError(
                "CROSS_DEPARTMENT_RESPONSIBLE",
                "Người thực hiện Next Action phải thuộc cùng phòng kinh doanh.",
            )

        now = datetime.now(UTC)
        na = OpportunityNextAction(
            opportunity_id=opp.id,
            department_id=opp.department_id,
            source_activity_id=payload.source_activity_id,
            action_description=payload.action_description.strip(),
            responsible_user_id=resp_id,
            due_date=payload.due_date,
            priority=payload.priority.value,
            status=OpportunityNextActionStatus.NOT_STARTED.value,
            created_by_user_id=ctx.user_id,
            created_at=now,
            updated_at=now,
        )
        db.add(na)
        db.flush()
        _sync_opp_next_action_due_date(db, opp)
        from app.modules.opportunity.alerts_service import OpportunityAlertService

        OpportunityAlertService.sync_alert_for_next_action(db, na, now=now)
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=opp.department_id,
            module_name="02-opportunity",
            entity_type="opportunity_next_action",
            entity_id=na.id,
            action="opportunity_next_action.created",
            after_data={"due_date": na.due_date.isoformat(), "priority": na.priority},
        )
        db.commit()
        db.refresh(na)
        return _to_next_action_out(na, opp_map={opp.id: opp}, user_map={resp_user.id: resp_user})

    @classmethod
    def list_opportunity_next_actions(
        cls, db: Session, opp_id: UUID, ctx: AccessContext
    ) -> list[OpportunityNextActionOut]:
        opp = OpportunityService.get_scoped_opportunity_or_404(db, opp_id, ctx)
        rows = list(
            db.scalars(
                select(OpportunityNextAction)
                .where(OpportunityNextAction.opportunity_id == opp.id)
                .order_by(OpportunityNextAction.due_date.asc())
            ).all()
        )
        user_ids = {r.responsible_user_id for r in rows}
        users = (
            {u.id: u for u in db.scalars(select(User).where(User.id.in_(user_ids))).all()}
            if user_ids
            else {}
        )
        return [_to_next_action_out(r, opp_map={opp.id: opp}, user_map=users) for r in rows]

    @classmethod
    def list_next_actions_global(
        cls,
        db: Session,
        ctx: AccessContext,
        *,
        overdue_only: bool = False,
        due_on_or_before: date | None = None,
        assigned_to_me: bool = False,
    ) -> list[OpportunityNextActionOut]:
        OpportunityService.ensure_business_read_allowed(ctx)
        stmt = (
            select(OpportunityNextAction)
            .join(Opportunity, Opportunity.id == OpportunityNextAction.opportunity_id)
            .where(
                OpportunityNextAction.status.in_(
                    [
                        OpportunityNextActionStatus.NOT_STARTED.value,
                        OpportunityNextActionStatus.IN_PROGRESS.value,
                    ]
                ),
                Opportunity.pipeline_stage.not_in(["won", "lost"]),
                Opportunity.is_on_hold.is_(False),
            )
        )
        if ctx.role == UserRole.SALES_REP or assigned_to_me:
            stmt = stmt.where(OpportunityNextAction.responsible_user_id == ctx.user_id)
        if ctx.allowed_department_ids is not None:
            if not ctx.allowed_department_ids:
                return []
            stmt = stmt.where(
                OpportunityNextAction.department_id.in_(ctx.allowed_department_ids)
            )
        today = business_today()
        if overdue_only:
            stmt = stmt.where(OpportunityNextAction.due_date < today)
        if due_on_or_before is not None:
            stmt = stmt.where(OpportunityNextAction.due_date <= due_on_or_before)
        rows = list(db.scalars(stmt.order_by(OpportunityNextAction.due_date.asc())).all())
        opp_ids = {r.opportunity_id for r in rows}
        opps = (
            {o.id: o for o in db.scalars(select(Opportunity).where(Opportunity.id.in_(opp_ids))).all()}
            if opp_ids
            else {}
        )
        user_ids = {r.responsible_user_id for r in rows}
        users = (
            {u.id: u for u in db.scalars(select(User).where(User.id.in_(user_ids))).all()}
            if user_ids
            else {}
        )
        return [_to_next_action_out(r, opp_map=opps, user_map=users) for r in rows]

    @classmethod
    def update_next_action_status(
        cls,
        db: Session,
        na_id: UUID,
        ctx: AccessContext,
        payload: OpportunityNextActionUpdateStatus,
    ) -> OpportunityNextActionOut:
        na = db.get(OpportunityNextAction, na_id)
        if na is None:
            raise NotFoundError("NEXT_ACTION_NOT_FOUND", "Không tìm thấy Next Action.")
        opp = OpportunityService.get_scoped_opportunity_or_404(db, na.opportunity_id, ctx)
        OpportunityService.ensure_can_mutate_opportunity(opp, ctx)
        if na.status in {
            OpportunityNextActionStatus.COMPLETED.value,
            OpportunityNextActionStatus.CANCELLED.value,
        }:
            raise ConflictError("NEXT_ACTION_CLOSED", "Next Action này đã đóng.")
        now = datetime.now(UTC)
        na.status = payload.status
        na.updated_at = now
        db.flush()
        _sync_opp_next_action_due_date(db, opp)
        from app.modules.opportunity.alerts_service import OpportunityAlertService

        OpportunityAlertService.sync_alert_for_next_action(db, na, now=now)
        db.commit()
        db.refresh(na)
        resp = db.get(User, na.responsible_user_id)
        return _to_next_action_out(na, opp_map={opp.id: opp}, user_map={resp.id: resp} if resp else {})

    @classmethod
    def complete_next_action(
        cls,
        db: Session,
        na_id: UUID,
        ctx: AccessContext,
        payload: OpportunityNextActionComplete,
    ) -> OpportunityNextActionOut:
        na = db.get(OpportunityNextAction, na_id)
        if na is None:
            raise NotFoundError("NEXT_ACTION_NOT_FOUND", "Không tìm thấy Next Action.")
        opp = OpportunityService.get_scoped_opportunity_or_404(db, na.opportunity_id, ctx)
        OpportunityService.ensure_can_mutate_opportunity(opp, ctx)
        if na.status == OpportunityNextActionStatus.COMPLETED.value:
            raise ConflictError("NEXT_ACTION_ALREADY_COMPLETED", "Next Action đã được hoàn thành.")

        now = datetime.now(UTC)
        na.status = OpportunityNextActionStatus.COMPLETED.value
        na.result = payload.result.strip()
        na.completed_at = now
        na.updated_at = now

        follow_up_na: OpportunityNextAction | None = None
        if payload.follow_up_action_description and payload.follow_up_due_date:
            follow_up_na = OpportunityNextAction(
                opportunity_id=opp.id,
                department_id=opp.department_id,
                action_description=payload.follow_up_action_description.strip(),
                responsible_user_id=opp.owner_user_id or ctx.user_id,
                due_date=payload.follow_up_due_date,
                priority=na.priority,
                status=OpportunityNextActionStatus.NOT_STARTED.value,
                created_by_user_id=ctx.user_id,
                created_at=now,
                updated_at=now,
            )
            db.add(follow_up_na)
        db.flush()
        _sync_opp_next_action_due_date(db, opp)
        from app.modules.opportunity.alerts_service import OpportunityAlertService

        OpportunityAlertService.sync_alert_for_next_action(db, na, now=now)
        if follow_up_na is not None:
            OpportunityAlertService.sync_alert_for_next_action(db, follow_up_na, now=now)
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=opp.department_id,
            module_name="02-opportunity",
            entity_type="opportunity_next_action",
            entity_id=na.id,
            action="opportunity_next_action.completed",
            after_data={"result": na.result},
        )
        db.commit()
        db.refresh(na)
        resp = db.get(User, na.responsible_user_id)
        return _to_next_action_out(na, opp_map={opp.id: opp}, user_map={resp.id: resp} if resp else {})

    @classmethod
    def reschedule_next_action(
        cls,
        db: Session,
        na_id: UUID,
        ctx: AccessContext,
        payload: OpportunityNextActionReschedule,
    ) -> OpportunityNextActionOut:
        na = db.get(OpportunityNextAction, na_id)
        if na is None:
            raise NotFoundError("NEXT_ACTION_NOT_FOUND", "Không tìm thấy Next Action.")
        opp = OpportunityService.get_scoped_opportunity_or_404(db, na.opportunity_id, ctx)
        OpportunityService.ensure_can_mutate_opportunity(opp, ctx)
        if na.status in {
            OpportunityNextActionStatus.COMPLETED.value,
            OpportunityNextActionStatus.CANCELLED.value,
        }:
            raise ConflictError("NEXT_ACTION_CLOSED", "Không thể dời lịch Next Action đã hoàn thành/hủy.")

        now = datetime.now(UTC)
        prev_due = na.due_date
        na.previous_due_date = prev_due
        na.due_date = payload.new_due_date
        na.reschedule_count += 1
        na.last_reschedule_reason = payload.reason.strip()
        na.updated_at = now
        db.flush()
        _sync_opp_next_action_due_date(db, opp)
        from app.modules.opportunity.alerts_service import OpportunityAlertService

        OpportunityAlertService.sync_alert_for_next_action(db, na, now=now)
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=opp.department_id,
            module_name="02-opportunity",
            entity_type="opportunity_next_action",
            entity_id=na.id,
            action="opportunity_next_action.rescheduled",
            before_data={"due_date": prev_due.isoformat()},
            after_data={"due_date": na.due_date.isoformat()},
            reason=na.last_reschedule_reason,
        )
        db.commit()
        db.refresh(na)
        resp = db.get(User, na.responsible_user_id)
        return _to_next_action_out(na, opp_map={opp.id: opp}, user_map={resp.id: resp} if resp else {})
