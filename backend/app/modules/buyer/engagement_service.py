"""Phase 2 services: Buyer status approvals, Potential A/B/C, Activities, and Next Actions."""

from datetime import UTC, date, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationAppError,
)
from app.core.timezone import business_today
from app.modules.buyer.models import (
    Buyer,
    BuyerActivity,
    BuyerActivityEditHistory,
    BuyerContact,
    BuyerNextAction,
    BuyerPotentialHistory,
    BuyerPotentialProposal,
    BuyerStatusHistory,
    BuyerStatusRequest,
)
from app.modules.buyer.ports import get_opportunity_lifecycle_port
from app.modules.buyer.schemas import (
    ActivityAdjustmentRequestInput,
    ActivityQualityAdjustRequest,
    BuyerActivityCreateRequest,
    BuyerActivityEditHistoryOut,
    BuyerActivityOut,
    BuyerActivityUpdateRequest,
    BuyerNextActionOut,
    BuyerOut,
    BuyerPotentialDirectUpdateRequest,
    BuyerPotentialHistoryOut,
    BuyerPotentialProposalCreateRequest,
    BuyerPotentialProposalDecision,
    BuyerPotentialProposalOut,
    BuyerSpecialClassificationDirectRequest,
    BuyerStatusDirectUpdateRequest,
    BuyerStatusHistoryOut,
    BuyerStatusProposalCreateRequest,
    BuyerStatusRequestDecision,
    BuyerStatusRequestOut,
    NextActionCancelRequest,
    NextActionCompleteRequest,
    NextActionCreateRequest,
    NextActionRescheduleRequest,
    ProposalCancelRequest,
)
from app.modules.buyer.service import BuyerService
from app.shared.audit import AuditService
from app.shared.auth.context import AccessContext
from app.shared.enums import (
    BuyerSource,
    BuyerStatus,
    InteractionQuality,
    PotentialLevel,
    UserRole,
)
from app.shared.models import User

APPROVAL_REQUIRED_STATUSES = {BuyerStatus.PAUSED, BuyerStatus.STOPPED}
NO_AUTO_A_SOURCES = {BuyerSource.ALIBABA.value, BuyerSource.TRADESPARQ.value}


def _recalculate_buyer_activity_timestamps(db: Session, buyer: Buyer) -> None:
    buyer.last_interaction_at = db.scalar(
        select(func.max(BuyerActivity.occurred_at)).where(BuyerActivity.buyer_id == buyer.id)
    )
    buyer.last_substantive_interaction_at = db.scalar(
        select(func.max(BuyerActivity.occurred_at)).where(
            BuyerActivity.buyer_id == buyer.id,
            BuyerActivity.interaction_quality == InteractionQuality.SUBSTANTIVE.value,
        )
    )


def _sync_buyer_next_action_due_date(db: Session, buyer: Buyer) -> None:
    buyer.next_action_due_date = db.scalar(
        select(func.min(BuyerNextAction.due_date)).where(
            BuyerNextAction.buyer_id == buyer.id,
            BuyerNextAction.status == "pending",
        )
    )


def _to_next_action_out(
    na: BuyerNextAction,
    *,
    buyer_map: dict[UUID, Buyer] | None = None,
    user_map: dict[UUID, User] | None = None,
) -> BuyerNextActionOut:
    today_biz = business_today()
    is_pending = na.status == "pending"
    buyer = buyer_map.get(na.buyer_id) if buyer_map else None
    assignee = user_map.get(na.assigned_user_id) if user_map else None
    return BuyerNextActionOut(
        id=na.id,
        buyer_id=na.buyer_id,
        buyer_code=buyer.buyer_code if buyer else None,
        buyer_display_name=buyer.display_name if buyer else None,
        department_id=na.department_id,
        assigned_user_id=na.assigned_user_id,
        assigned_user_name=assignee.full_name if assignee else None,
        source_activity_id=na.source_activity_id,
        action_description=na.action_description,
        due_date=na.due_date,
        status=na.status,  # type: ignore[arg-type]
        is_overdue=is_pending and na.due_date < today_biz,
        is_due_today=is_pending and na.due_date == today_biz,
        completed_at=na.completed_at,
        completion_result=na.completion_result,
        reschedule_count=na.reschedule_count,
        last_reschedule_reason=na.last_reschedule_reason,
        previous_due_date=na.previous_due_date,
        created_by_user_id=na.created_by_user_id,
        created_at=na.created_at,
        updated_at=na.updated_at,
    )


class BuyerEngagementService:
    # ---------------- Status & Special Classification ----------------

    @staticmethod
    def _require_dept_manager_role(ctx: AccessContext) -> None:
        if ctx.role != UserRole.DEPT_MANAGER or ctx.department_id is None:
            raise ForbiddenError(
                code="FORBIDDEN_DEPT_MANAGER_APPROVAL_ONLY",
                message="Chỉ Trưởng phòng quản lý phòng này mới có thẩm quyền phê duyệt đề xuất.",
            )

    @classmethod
    def update_status_direct(
        cls,
        db: Session,
        buyer_id: UUID,
        ctx: AccessContext,
        payload: BuyerStatusDirectUpdateRequest,
    ) -> BuyerOut:
        buyer = BuyerService._get_scoped_buyer_or_404(db, buyer_id, ctx)
        BuyerService._ensure_can_mutate_buyer(buyer, ctx)

        is_dept_mgr_of_buyer = (
            ctx.role == UserRole.DEPT_MANAGER and ctx.department_id == buyer.department_id
        )
        if payload.status in APPROVAL_REQUIRED_STATUSES and not is_dept_mgr_of_buyer:
            raise ForbiddenError(
                code="STATUS_REQUIRES_DEPT_MANAGER_APPROVAL",
                message="Trạng thái Tạm ngưng theo đuổi / Ngừng khai thác bắt buộc tạo đề xuất lý do để Trưởng phòng phê duyệt.",
            )

        # Confirmed rule: Reopening a paused/stopped Buyer by Sales Rep requires Dept Manager approval
        if (
            buyer.status in {BuyerStatus.PAUSED.value, BuyerStatus.STOPPED.value}
            and payload.status not in APPROVAL_REQUIRED_STATUSES
            and not is_dept_mgr_of_buyer
            and not ctx.has_director_authority(buyer.department_id)
        ):
            raise ForbiddenError(
                code="REOPEN_REQUIRES_DEPT_MANAGER_APPROVAL",
                message="Buyer đang Tạm ngưng hoặc Ngừng khai thác. Nhân viên bắt buộc gửi đề xuất khôi phục để Trưởng phòng phê duyệt.",
            )

        if buyer.status == payload.status.value:
            raise ConflictError("STATUS_UNCHANGED", "Buyer hiện đã ở trạng thái này.")

        now = datetime.now(UTC)
        prev_status = buyer.status
        buyer.status = payload.status.value
        buyer.updated_by_user_id = ctx.user_id
        buyer.updated_at = now

        db.add(
            BuyerStatusHistory(
                buyer_id=buyer.id,
                department_id=buyer.department_id,
                field_changed="status",
                from_value=prev_status,
                to_value=buyer.status,
                reason=payload.reason.strip(),
                acted_by_user_id=ctx.user_id,
                acted_at=now,
            )
        )
        if buyer.status == BuyerStatus.STOPPED.value:
            get_opportunity_lifecycle_port().on_buyer_stopped(
                db,
                buyer_id=buyer.id,
                reason=payload.reason.strip(),
                actor=ctx,
            )
        if buyer.status in {BuyerStatus.PAUSED.value, BuyerStatus.STOPPED.value}:
            from app.modules.buyer.alerts_service import AlertEscalationService

            AlertEscalationService.auto_complete_exempt_buyer_alerts(db, buyer, now=now)

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=buyer.department_id,
            module_name="01-buyer",
            entity_type="buyer",
            entity_id=buyer.id,
            action="buyer.status_changed",
            before_data={"status": prev_status},
            after_data={"status": buyer.status},
            reason=payload.reason.strip(),
        )
        db.commit()
        return BuyerService.get_buyer(db, buyer.id, ctx)

    @classmethod
    def update_special_classification_direct(
        cls,
        db: Session,
        buyer_id: UUID,
        ctx: AccessContext,
        payload: BuyerSpecialClassificationDirectRequest,
    ) -> BuyerOut:
        """Section VII: Dept Manager may directly set or restore Not Qualified / Inactive Business (including self-managed Buyers)."""
        buyer = BuyerService._get_scoped_buyer_or_404(db, buyer_id, ctx)
        is_dept_mgr = (
            ctx.role == UserRole.DEPT_MANAGER and ctx.department_id == buyer.department_id
        )
        if not (is_dept_mgr or ctx.has_director_authority(buyer.department_id)):
            raise ForbiddenError(
                code="FORBIDDEN_SPECIAL_CLASSIFICATION_DIRECT",
                message="Chỉ Trưởng phòng quản lý phòng này mới có quyền xác nhận trực tiếp Not Qualified / Inactive Business.",
            )
        new_val = (
            payload.special_classification.value if payload.special_classification else None
        )
        if buyer.special_classification == new_val:
            raise ConflictError(
                "SPECIAL_CLASSIFICATION_UNCHANGED",
                "Buyer hiện đã có phân loại đặc biệt này.",
            )
        now = datetime.now(UTC)
        prev_val = buyer.special_classification
        buyer.special_classification = new_val
        buyer.updated_by_user_id = ctx.user_id
        buyer.updated_at = now
        db.add(
            BuyerStatusHistory(
                buyer_id=buyer.id,
                department_id=buyer.department_id,
                field_changed="special_classification",
                from_value=prev_val,
                to_value=new_val,
                reason=payload.reason.strip(),
                acted_by_user_id=ctx.user_id,
                acted_at=now,
            )
        )
        if buyer.special_classification is not None:
            from app.modules.buyer.alerts_service import AlertEscalationService

            AlertEscalationService.auto_complete_exempt_buyer_alerts(db, buyer, now=now)
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=buyer.department_id,
            module_name="01-buyer",
            entity_type="buyer",
            entity_id=buyer.id,
            action="buyer.special_classification_changed",
            before_data={"special_classification": prev_val},
            after_data={"special_classification": new_val},
            reason=payload.reason.strip(),
        )
        db.commit()
        return BuyerService.get_buyer(db, buyer.id, ctx)

    @classmethod
    def create_status_request(
        cls,
        db: Session,
        buyer_id: UUID,
        ctx: AccessContext,
        payload: BuyerStatusProposalCreateRequest,
    ) -> BuyerStatusRequestOut:
        buyer = BuyerService._get_scoped_buyer_or_404(db, buyer_id, ctx)
        BuyerService._ensure_can_mutate_buyer(buyer, ctx)

        if payload.request_kind == "restore_special_classification" and buyer.special_classification is None:
            raise ConflictError(
                "NO_SPECIAL_CLASSIFICATION_TO_RESTORE",
                "Buyer hiện không nằm trong danh sách Not Qualified hoặc Inactive Business để khôi phục.",
            )
        if payload.request_kind == "restore_status" and buyer.status not in {
            BuyerStatus.PAUSED.value,
            BuyerStatus.STOPPED.value,
        }:
            raise ConflictError(
                "BUYER_NOT_PAUSED_OR_STOPPED",
                "Chỉ có thể gửi đề xuất khôi phục trạng thái đối với Buyer đang Tạm ngưng theo đuổi hoặc Ngừng khai thác.",
            )

        existing_pending = db.scalar(
            select(BuyerStatusRequest).where(
                BuyerStatusRequest.buyer_id == buyer.id,
                BuyerStatusRequest.request_kind == payload.request_kind,
                BuyerStatusRequest.decision_status == "pending",
            )
        )
        if existing_pending is not None:
            raise ConflictError(
                "PENDING_STATUS_REQUEST_EXISTS",
                "Đã tồn tại một đề xuất cùng loại đang chờ Trưởng phòng phê duyệt cho Buyer này.",
            )

        now = datetime.now(UTC)
        req = BuyerStatusRequest(
            buyer_id=buyer.id,
            department_id=buyer.department_id,
            request_kind=payload.request_kind,
            target_status=payload.target_status.value if payload.target_status else None,
            target_special_classification=(
                payload.target_special_classification.value
                if payload.target_special_classification
                else None
            ),
            proposal_reason=payload.proposal_reason.strip(),
            proposed_by_user_id=ctx.user_id,
            proposed_at=now,
            decision_status="pending",
        )
        db.add(req)
        db.flush()

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=buyer.department_id,
            module_name="01-buyer",
            entity_type="buyer_status_request",
            entity_id=req.id,
            action="buyer.status_request_created",
            after_data={
                "buyer_id": str(buyer.id),
                "request_kind": req.request_kind,
                "target_status": req.target_status,
                "target_special_classification": req.target_special_classification,
            },
            reason=req.proposal_reason,
        )
        db.commit()
        db.refresh(req)
        return cls._to_status_request_out(db, req)

    @classmethod
    def list_status_requests(
        cls,
        db: Session,
        ctx: AccessContext,
        *,
        decision_status: str | None = None,
        buyer_id: UUID | None = None,
    ) -> list[BuyerStatusRequestOut]:
        BuyerService._ensure_business_read_allowed(ctx)
        stmt = select(BuyerStatusRequest)
        if ctx.role == UserRole.SALES_REP:
            if ctx.department_id is None:
                return []
            stmt = stmt.join(Buyer, Buyer.id == BuyerStatusRequest.buyer_id).where(
                Buyer.department_id == ctx.department_id,
                Buyer.owner_user_id == ctx.user_id,
                Buyer.is_merged.is_(False),
            )
        elif ctx.role == UserRole.DEPT_MANAGER:
            if ctx.department_id is None:
                return []
            stmt = stmt.where(BuyerStatusRequest.department_id == ctx.department_id)
        elif ctx.allowed_department_ids is not None:
            if not ctx.allowed_department_ids:
                return []
            stmt = stmt.where(BuyerStatusRequest.department_id.in_(ctx.allowed_department_ids))

        if decision_status:
            stmt = stmt.where(BuyerStatusRequest.decision_status == decision_status)
        if buyer_id:
            stmt = stmt.where(BuyerStatusRequest.buyer_id == buyer_id)

        rows = list(db.scalars(stmt.order_by(BuyerStatusRequest.proposed_at.desc())).all())
        return [cls._to_status_request_out(db, r) for r in rows]

    @classmethod
    def decide_status_request(
        cls,
        db: Session,
        request_id: UUID,
        ctx: AccessContext,
        payload: BuyerStatusRequestDecision,
    ) -> BuyerStatusRequestOut:
        # Check role before DB lookup; return identical 404 for missing or cross-dept UUID (no oracle)
        cls._require_dept_manager_role(ctx)
        req = db.get(BuyerStatusRequest, request_id)
        if req is None or req.department_id != ctx.department_id:
            raise NotFoundError("STATUS_REQUEST_NOT_FOUND", "Không tìm thấy đề xuất trạng thái.")

        if req.decision_status != "pending":
            raise ConflictError("REQUEST_ALREADY_DECIDED", "Đề xuất này đã được xử lý trước đó.")

        buyer = db.get(Buyer, req.buyer_id)
        if buyer is None:
            raise NotFoundError("BUYER_NOT_FOUND", "Không tìm thấy hồ sơ Buyer liên quan.")

        now = datetime.now(UTC)
        req.decision_status = payload.decision
        req.decided_by_user_id = ctx.user_id
        req.decided_at = now
        req.decision_note = payload.decision_note.strip() if payload.decision_note else None

        if payload.decision == "approved":
            if req.request_kind in {"status_change", "restore_status"} and req.target_status:
                prev_val = buyer.status
                buyer.status = req.target_status
                field_changed = "status"
                new_val: str | None = buyer.status
            elif req.request_kind == "special_classification" and req.target_special_classification:
                prev_val = buyer.special_classification
                buyer.special_classification = req.target_special_classification
                field_changed = "special_classification"
                new_val = buyer.special_classification
            else:
                prev_val = buyer.special_classification
                buyer.special_classification = None
                field_changed = "special_classification"
                new_val = None

            buyer.updated_by_user_id = ctx.user_id
            buyer.updated_at = now

            db.add(
                BuyerStatusHistory(
                    buyer_id=buyer.id,
                    department_id=buyer.department_id,
                    field_changed=field_changed,
                    from_value=prev_val,
                    to_value=new_val,
                    reason=req.decision_note or req.proposal_reason,
                    request_id=req.id,
                    acted_by_user_id=ctx.user_id,
                    acted_at=now,
                )
            )
            if field_changed == "status" and new_val == BuyerStatus.STOPPED.value:
                get_opportunity_lifecycle_port().on_buyer_stopped(
                    db,
                    buyer_id=buyer.id,
                    reason=req.decision_note or req.proposal_reason,
                    actor=ctx,
                )
            if buyer.status in {BuyerStatus.PAUSED.value, BuyerStatus.STOPPED.value} or buyer.special_classification is not None:
                from app.modules.buyer.alerts_service import AlertEscalationService

                AlertEscalationService.auto_complete_exempt_buyer_alerts(db, buyer, now=now)

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            department_id=buyer.department_id,
            module_name="01-buyer",
            entity_type="buyer_status_request",
            entity_id=req.id,
            action=f"buyer.status_request_{payload.decision}",
            after_data={
                "buyer_id": str(buyer.id),
                "request_kind": req.request_kind,
                "decision": payload.decision,
                "buyer_status": buyer.status,
                "special_classification": buyer.special_classification,
            },
            reason=req.decision_note or req.proposal_reason,
        )
        db.commit()
        db.refresh(req)
        return cls._to_status_request_out(db, req)

    @classmethod
    def cancel_status_request(
        cls,
        db: Session,
        request_id: UUID,
        ctx: AccessContext,
        payload: ProposalCancelRequest | None = None,
    ) -> BuyerStatusRequestOut:
        """Allow proposer (or Dept Manager of that department) to cancel a pending status request."""
        BuyerService._ensure_business_read_allowed(ctx)
        req = db.get(BuyerStatusRequest, request_id)
        if req is None or not ctx.can_read_department(req.department_id):
            raise NotFoundError("STATUS_REQUEST_NOT_FOUND", "Không tìm thấy đề xuất trạng thái.")
        is_proposer = req.proposed_by_user_id == ctx.user_id
        is_dept_mgr = ctx.role == UserRole.DEPT_MANAGER and ctx.department_id == req.department_id
        if not (is_proposer or is_dept_mgr):
            raise ForbiddenError(
                "FORBIDDEN_CANCEL_STATUS_REQUEST",
                "Chỉ người tạo đề xuất (hoặc Trưởng phòng quản lý) mới được hủy đề xuất đang chờ duyệt.",
            )
        if req.decision_status != "pending":
            raise ConflictError("REQUEST_NOT_PENDING", "Chỉ có thể hủy đề xuất đang ở trạng thái chờ duyệt.")
        now = datetime.now(UTC)
        cancel_reason = (payload.reason.strip() if payload and payload.reason else None) or "Người đề xuất chủ động hủy yêu cầu chờ duyệt"
        req.decision_status = "cancelled"
        req.decided_by_user_id = ctx.user_id
        req.decided_at = now
        req.decision_note = cancel_reason
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=req.department_id,
            module_name="01-buyer",
            entity_type="buyer_status_request",
            entity_id=req.id,
            action="buyer.status_request_cancelled",
            after_data={"buyer_id": str(req.buyer_id), "decision_status": "cancelled"},
            reason=cancel_reason,
        )
        db.commit()
        db.refresh(req)
        return cls._to_status_request_out(db, req)

    @classmethod
    def list_status_history(
        cls, db: Session, buyer_id: UUID, ctx: AccessContext
    ) -> list[BuyerStatusHistoryOut]:
        buyer = BuyerService._get_scoped_buyer_or_404(db, buyer_id, ctx)
        rows = db.scalars(
            select(BuyerStatusHistory)
            .where(BuyerStatusHistory.buyer_id == buyer.id)
            .order_by(BuyerStatusHistory.acted_at.desc())
        ).all()
        return [BuyerStatusHistoryOut.model_validate(r) for r in rows]

    @staticmethod
    def _to_status_request_out(db: Session, req: BuyerStatusRequest) -> BuyerStatusRequestOut:
        buyer = db.get(Buyer, req.buyer_id)
        proposer = db.get(User, req.proposed_by_user_id)
        return BuyerStatusRequestOut(
            id=req.id,
            buyer_id=req.buyer_id,
            buyer_code=buyer.buyer_code if buyer else None,
            buyer_display_name=buyer.display_name if buyer else None,
            department_id=req.department_id,
            request_kind=req.request_kind,  # type: ignore[arg-type]
            target_status=req.target_status,  # type: ignore[arg-type]
            target_special_classification=req.target_special_classification,  # type: ignore[arg-type]
            proposal_reason=req.proposal_reason,
            proposed_by_user_id=req.proposed_by_user_id,
            proposed_by_name=proposer.full_name if proposer else None,
            proposed_at=req.proposed_at,
            decision_status=req.decision_status,  # type: ignore[arg-type]
            decided_by_user_id=req.decided_by_user_id,
            decided_at=req.decided_at,
            decision_note=req.decision_note,
        )

    # ---------------- Potential A/B/C Proposals & Approval ----------------

    @classmethod
    def create_potential_proposal(
        cls,
        db: Session,
        buyer_id: UUID,
        ctx: AccessContext,
        payload: BuyerPotentialProposalCreateRequest,
    ) -> BuyerPotentialProposalOut:
        buyer = BuyerService._get_scoped_buyer_or_404(db, buyer_id, ctx)
        BuyerService._ensure_can_mutate_buyer(buyer, ctx)

        # Rule VIII: Never auto-rank Alibaba / Tradesparq Buyers as A without concrete demand evidence
        if (
            payload.proposed_level == PotentialLevel.A
            and buyer.buyer_source in NO_AUTO_A_SOURCES
            and not (payload.criteria_real_demand_evidence or "").strip()
        ):
            raise ValidationAppError(
                code="EVIDENCE_REQUIRED_FOR_POTENTIAL_A",
                message="Không xếp Buyer từ Alibaba hoặc Tradesparq vào nhóm A khi chưa cung cấp bằng chứng nhu cầu mua hàng thực tế.",
            )

        # BUG-17: Prevent duplicate pending potential proposals on the same Buyer
        existing_pending = db.scalar(
            select(BuyerPotentialProposal).where(
                BuyerPotentialProposal.buyer_id == buyer.id,
                BuyerPotentialProposal.decision_status == "pending",
            )
        )
        if existing_pending is not None:
            raise ConflictError(
                "PENDING_POTENTIAL_PROPOSAL_EXISTS",
                "Đã tồn tại một đề xuất phân loại tiềm năng đang chờ Trưởng phòng phê duyệt cho Buyer này.",
            )

        now = datetime.now(UTC)
        proposal = BuyerPotentialProposal(
            buyer_id=buyer.id,
            department_id=buyer.department_id,
            proposed_level=payload.proposed_level.value,
            criteria_product_fit=payload.criteria_product_fit,
            criteria_buying_scale=payload.criteria_buying_scale,
            criteria_decision_maker_access=payload.criteria_decision_maker_access,
            criteria_real_demand_evidence=payload.criteria_real_demand_evidence,
            proposal_reason=payload.proposal_reason.strip(),
            proposed_by_user_id=ctx.user_id,
            proposed_at=now,
            decision_status="pending",
        )
        db.add(proposal)
        db.flush()

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=buyer.department_id,
            module_name="01-buyer",
            entity_type="buyer_potential_proposal",
            entity_id=proposal.id,
            action="buyer.potential_proposed",
            after_data={"buyer_id": str(buyer.id), "proposed_level": proposal.proposed_level},
            reason=proposal.proposal_reason,
        )
        db.commit()
        db.refresh(proposal)
        return cls._to_potential_proposal_out(db, proposal)

    @classmethod
    def update_potential_direct(
        cls,
        db: Session,
        buyer_id: UUID,
        ctx: AccessContext,
        payload: BuyerPotentialDirectUpdateRequest,
    ) -> BuyerOut:
        """Section VIII: Dept Manager may directly assign or adjust Potential A/B/C in 1 step (mandatory reason & history)."""
        buyer = BuyerService._get_scoped_buyer_or_404(db, buyer_id, ctx)
        is_dept_mgr = (
            ctx.role == UserRole.DEPT_MANAGER and ctx.department_id == buyer.department_id
        )
        if not (is_dept_mgr or ctx.has_director_authority(buyer.department_id)):
            raise ForbiddenError(
                code="FORBIDDEN_POTENTIAL_DIRECT_UPDATE",
                message="Chỉ Trưởng phòng quản lý phòng này mới có quyền gán hoặc điều chỉnh trực tiếp mức tiềm năng A/B/C.",
            )
        if (
            payload.potential_level == PotentialLevel.A
            and buyer.buyer_source in NO_AUTO_A_SOURCES
            and not (payload.criteria_real_demand_evidence or "").strip()
        ):
            raise ValidationAppError(
                code="EVIDENCE_REQUIRED_FOR_POTENTIAL_A",
                message="Không xếp Buyer từ Alibaba hoặc Tradesparq vào nhóm A khi chưa cung cấp bằng chứng nhu cầu mua hàng thực tế.",
            )
        if buyer.potential_level == payload.potential_level.value:
            raise ConflictError("POTENTIAL_UNCHANGED", "Buyer hiện đã ở mức tiềm năng này.")
        now = datetime.now(UTC)
        prev_level = buyer.potential_level
        buyer.potential_level = payload.potential_level.value
        buyer.updated_by_user_id = ctx.user_id
        buyer.updated_at = now
        db.add(
            BuyerPotentialHistory(
                buyer_id=buyer.id,
                department_id=buyer.department_id,
                from_level=prev_level,
                to_level=buyer.potential_level,
                proposed_by_user_id=ctx.user_id,
                approved_by_user_id=ctx.user_id,
                reason=payload.reason.strip(),
                acted_at=now,
            )
        )
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=buyer.department_id,
            module_name="01-buyer",
            entity_type="buyer",
            entity_id=buyer.id,
            action="buyer.potential_direct_updated",
            before_data={"potential_level": prev_level},
            after_data={"potential_level": buyer.potential_level},
            reason=payload.reason.strip(),
        )
        db.commit()
        return BuyerService.get_buyer(db, buyer.id, ctx)

    @classmethod
    def cancel_potential_proposal(
        cls,
        db: Session,
        proposal_id: UUID,
        ctx: AccessContext,
        payload: ProposalCancelRequest | None = None,
    ) -> BuyerPotentialProposalOut:
        BuyerService._ensure_business_read_allowed(ctx)
        proposal = db.get(BuyerPotentialProposal, proposal_id)
        if proposal is None or not ctx.can_read_department(proposal.department_id):
            raise NotFoundError("POTENTIAL_PROPOSAL_NOT_FOUND", "Không tìm thấy đề xuất phân loại tiềm năng.")
        is_proposer = proposal.proposed_by_user_id == ctx.user_id
        is_dept_mgr = (
            ctx.role == UserRole.DEPT_MANAGER and ctx.department_id == proposal.department_id
        )
        if not (is_proposer or is_dept_mgr):
            raise ForbiddenError(
                "FORBIDDEN_CANCEL_POTENTIAL_PROPOSAL",
                "Chỉ người tạo đề xuất (hoặc Trưởng phòng quản lý) mới được hủy đề xuất đang chờ duyệt.",
            )
        if proposal.decision_status != "pending":
            raise ConflictError("PROPOSAL_NOT_PENDING", "Chỉ có thể hủy đề xuất đang ở trạng thái chờ duyệt.")
        now = datetime.now(UTC)
        cancel_reason = (payload.reason.strip() if payload and payload.reason else None) or "Người đề xuất chủ động hủy yêu cầu chờ duyệt"
        proposal.decision_status = "cancelled"
        proposal.decided_by_user_id = ctx.user_id
        proposal.decided_at = now
        proposal.decision_reason = cancel_reason
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=proposal.department_id,
            module_name="01-buyer",
            entity_type="buyer_potential_proposal",
            entity_id=proposal.id,
            action="buyer.potential_proposal_cancelled",
            after_data={"buyer_id": str(proposal.buyer_id), "decision_status": "cancelled"},
            reason=cancel_reason,
        )
        db.commit()
        db.refresh(proposal)
        return cls._to_potential_proposal_out(db, proposal)

    @classmethod
    def list_potential_proposals(
        cls,
        db: Session,
        ctx: AccessContext,
        *,
        decision_status: str | None = None,
        buyer_id: UUID | None = None,
    ) -> list[BuyerPotentialProposalOut]:
        BuyerService._ensure_business_read_allowed(ctx)
        stmt = select(BuyerPotentialProposal)
        if ctx.role == UserRole.SALES_REP:
            if ctx.department_id is None:
                return []
            stmt = stmt.join(Buyer, Buyer.id == BuyerPotentialProposal.buyer_id).where(
                Buyer.department_id == ctx.department_id,
                Buyer.owner_user_id == ctx.user_id,
                Buyer.is_merged.is_(False),
            )
        elif ctx.role == UserRole.DEPT_MANAGER:
            if ctx.department_id is None:
                return []
            stmt = stmt.where(BuyerPotentialProposal.department_id == ctx.department_id)
        elif ctx.allowed_department_ids is not None:
            if not ctx.allowed_department_ids:
                return []
            stmt = stmt.where(BuyerPotentialProposal.department_id.in_(ctx.allowed_department_ids))

        if decision_status:
            stmt = stmt.where(BuyerPotentialProposal.decision_status == decision_status)
        if buyer_id:
            stmt = stmt.where(BuyerPotentialProposal.buyer_id == buyer_id)

        rows = list(db.scalars(stmt.order_by(BuyerPotentialProposal.proposed_at.desc())).all())
        return [cls._to_potential_proposal_out(db, r) for r in rows]

    @classmethod
    def decide_potential_proposal(
        cls,
        db: Session,
        proposal_id: UUID,
        ctx: AccessContext,
        payload: BuyerPotentialProposalDecision,
    ) -> BuyerPotentialProposalOut:
        cls._require_dept_manager_role(ctx)
        proposal = db.get(BuyerPotentialProposal, proposal_id)
        if proposal is None or proposal.department_id != ctx.department_id:
            raise NotFoundError("POTENTIAL_PROPOSAL_NOT_FOUND", "Không tìm thấy đề xuất phân loại tiềm năng.")

        if proposal.decision_status != "pending":
            raise ConflictError("PROPOSAL_ALREADY_DECIDED", "Đề xuất này đã được xử lý trước đó.")

        buyer = db.get(Buyer, proposal.buyer_id)
        if buyer is None:
            raise NotFoundError("BUYER_NOT_FOUND", "Không tìm thấy hồ sơ Buyer.")

        now = datetime.now(UTC)
        proposal.decision_status = payload.decision
        proposal.decided_by_user_id = ctx.user_id
        proposal.decided_at = now
        proposal.decision_reason = payload.decision_reason.strip()

        if payload.decision in {"approved", "adjusted"}:
            final_level = (
                payload.approved_level.value
                if payload.decision == "adjusted" and payload.approved_level is not None
                else proposal.proposed_level
            )
            proposal.approved_level = final_level
            prev_level = buyer.potential_level
            buyer.potential_level = final_level
            buyer.updated_by_user_id = ctx.user_id
            buyer.updated_at = now

            db.add(
                BuyerPotentialHistory(
                    buyer_id=buyer.id,
                    department_id=buyer.department_id,
                    from_level=prev_level,
                    to_level=final_level,
                    proposed_by_user_id=proposal.proposed_by_user_id,
                    approved_by_user_id=ctx.user_id,
                    reason=proposal.decision_reason,
                    acted_at=now,
                )
            )

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            department_id=buyer.department_id,
            module_name="01-buyer",
            entity_type="buyer_potential_proposal",
            entity_id=proposal.id,
            action=f"buyer.potential_{payload.decision}",
            after_data={
                "buyer_id": str(buyer.id),
                "proposed_level": proposal.proposed_level,
                "approved_level": proposal.approved_level,
            },
            reason=proposal.decision_reason,
        )
        db.commit()
        db.refresh(proposal)
        return cls._to_potential_proposal_out(db, proposal)

    @classmethod
    def list_potential_history(
        cls, db: Session, buyer_id: UUID, ctx: AccessContext
    ) -> list[BuyerPotentialHistoryOut]:
        buyer = BuyerService._get_scoped_buyer_or_404(db, buyer_id, ctx)
        rows = db.scalars(
            select(BuyerPotentialHistory)
            .where(BuyerPotentialHistory.buyer_id == buyer.id)
            .order_by(BuyerPotentialHistory.acted_at.desc())
        ).all()
        return [BuyerPotentialHistoryOut.model_validate(r) for r in rows]

    @staticmethod
    def _to_potential_proposal_out(
        db: Session, p: BuyerPotentialProposal
    ) -> BuyerPotentialProposalOut:
        buyer = db.get(Buyer, p.buyer_id)
        proposer = db.get(User, p.proposed_by_user_id)
        return BuyerPotentialProposalOut(
            id=p.id,
            buyer_id=p.buyer_id,
            buyer_code=buyer.buyer_code if buyer else None,
            buyer_display_name=buyer.display_name if buyer else None,
            department_id=p.department_id,
            proposed_level=p.proposed_level,  # type: ignore[arg-type]
            criteria_product_fit=p.criteria_product_fit,
            criteria_buying_scale=p.criteria_buying_scale,
            criteria_decision_maker_access=p.criteria_decision_maker_access,
            criteria_real_demand_evidence=p.criteria_real_demand_evidence,
            proposal_reason=p.proposal_reason,
            proposed_by_user_id=p.proposed_by_user_id,
            proposed_by_name=proposer.full_name if proposer else None,
            proposed_at=p.proposed_at,
            decision_status=p.decision_status,  # type: ignore[arg-type]
            approved_level=p.approved_level,  # type: ignore[arg-type]
            decided_by_user_id=p.decided_by_user_id,
            decided_at=p.decided_at,
            decision_reason=p.decision_reason,
        )

    # ---------------- Activities (Ordinary vs Substantive) ----------------

    @classmethod
    def create_activity(
        cls,
        db: Session,
        buyer_id: UUID,
        ctx: AccessContext,
        payload: BuyerActivityCreateRequest,
    ) -> BuyerActivityOut:
        buyer = BuyerService._get_scoped_buyer_or_404(db, buyer_id, ctx)
        BuyerService._ensure_can_mutate_buyer(buyer, ctx)

        if payload.contact_id is not None:
            contact = db.get(BuyerContact, payload.contact_id)
            if contact is None or contact.buyer_id != buyer.id:
                raise ValidationAppError("INVALID_CONTACT", "Người liên hệ không thuộc khách hàng này.")
            if not contact.is_active:
                raise ValidationAppError(
                    "INACTIVE_CONTACT",
                    "Người liên hệ đã ngừng hoạt động; vui lòng chọn người liên hệ đang hoạt động.",
                )

        now = datetime.now(UTC)
        occurred_at = payload.occurred_at or now
        activity = BuyerActivity(
            buyer_id=buyer.id,
            department_id=buyer.department_id,
            contact_id=payload.contact_id,
            activity_scope=payload.activity_scope.value,
            opportunity_id=payload.opportunity_id,
            interaction_type=payload.interaction_type.value,
            interaction_quality=payload.interaction_quality.value,
            quality_proposed_by_user_id=ctx.user_id,
            occurred_at=occurred_at,
            summary=payload.summary.strip(),
            result=payload.result.strip() if payload.result else None,
            source="manual",
            created_by_user_id=ctx.user_id,
            created_at=now,
            updated_at=now,
        )
        db.add(activity)
        db.flush()

        if payload.next_action is not None:
            assigned_to = buyer.owner_user_id or ctx.user_id
            created_na = BuyerNextAction(
                buyer_id=buyer.id,
                department_id=buyer.department_id,
                assigned_user_id=assigned_to,
                source_activity_id=activity.id,
                action_description=payload.next_action.action_description.strip(),
                due_date=payload.next_action.due_date,
                status="pending",
                created_by_user_id=ctx.user_id,
                created_at=now,
                updated_at=now,
            )
            db.add(created_na)
            db.flush()
            from app.modules.buyer.alerts_service import AlertEscalationService

            AlertEscalationService.sync_alert_for_next_action(db, created_na, now=now)

        _recalculate_buyer_activity_timestamps(db, buyer)
        _sync_buyer_next_action_due_date(db, buyer)
        buyer.updated_by_user_id = ctx.user_id
        buyer.updated_at = now

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=buyer.department_id,
            module_name="01-buyer",
            entity_type="buyer_activity",
            entity_id=activity.id,
            action="buyer_activity.created",
            after_data={
                "buyer_id": str(buyer.id),
                "activity_scope": activity.activity_scope,
                "interaction_type": activity.interaction_type,
                "interaction_quality": activity.interaction_quality,
            },
        )
        db.commit()
        db.refresh(activity)
        return cls._to_activity_out(db, activity)

    @classmethod
    def list_activities(
        cls, db: Session, buyer_id: UUID, ctx: AccessContext
    ) -> list[BuyerActivityOut]:
        buyer = BuyerService._get_scoped_buyer_or_404(db, buyer_id, ctx)
        rows = list(
            db.scalars(
                select(BuyerActivity)
                .where(BuyerActivity.buyer_id == buyer.id)
                .order_by(BuyerActivity.occurred_at.desc())
            ).all()
        )
        return [cls._to_activity_out(db, a) for a in rows]

    @classmethod
    def adjust_activity_quality(
        cls,
        db: Session,
        activity_id: UUID,
        ctx: AccessContext,
        payload: ActivityQualityAdjustRequest,
    ) -> BuyerActivityOut:
        cls._require_dept_manager_role(ctx)
        activity = db.get(BuyerActivity, activity_id)
        if activity is None or activity.department_id != ctx.department_id:
            raise NotFoundError("ACTIVITY_NOT_FOUND", "Không tìm thấy hoạt động chăm sóc.")

        buyer = db.get(Buyer, activity.buyer_id)
        if buyer is None:
            raise NotFoundError("BUYER_NOT_FOUND", "Không tìm thấy hồ sơ Buyer.")

        prev_quality = activity.interaction_quality
        now = datetime.now(UTC)
        activity.interaction_quality = payload.interaction_quality.value
        activity.quality_adjusted_by_user_id = ctx.user_id
        activity.quality_adjusted_at = now
        activity.quality_adjustment_reason = payload.reason.strip()
        activity.updated_at = now
        db.flush()

        _recalculate_buyer_activity_timestamps(db, buyer)
        buyer.updated_by_user_id = ctx.user_id
        buyer.updated_at = now

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            department_id=buyer.department_id,
            module_name="01-buyer",
            entity_type="buyer_activity",
            entity_id=activity.id,
            action="buyer_activity.quality_adjusted",
            before_data={"interaction_quality": prev_quality},
            after_data={"interaction_quality": activity.interaction_quality},
            reason=payload.reason.strip(),
        )
        db.commit()
        db.refresh(activity)
        return cls._to_activity_out(db, activity)

    @classmethod
    def update_activity(
        cls,
        db: Session,
        activity_id: UUID,
        ctx: AccessContext,
        payload: BuyerActivityUpdateRequest,
    ) -> BuyerActivityOut:
        """Section 25: Sales Rep can edit Activity they created (never hard-delete), saving old/new history."""
        if ctx.role == UserRole.IT_ADMIN:
            raise ForbiddenError("FORBIDDEN_IT_MUTATION", "IT không chỉnh sửa hoạt động kinh doanh.")
        activity = db.get(BuyerActivity, activity_id)
        if activity is None:
            raise NotFoundError("ACTIVITY_NOT_FOUND", "Không tìm thấy hoạt động chăm sóc.")
        buyer = BuyerService._get_scoped_buyer_or_404(db, activity.buyer_id, ctx)
        BuyerService._ensure_can_mutate_buyer(buyer, ctx)

        is_creator = activity.created_by_user_id == ctx.user_id
        is_dept_mgr = (
            ctx.role == UserRole.DEPT_MANAGER and ctx.department_id == activity.department_id
        )
        if not (is_creator or is_dept_mgr or ctx.has_director_authority(activity.department_id)):
            raise ForbiddenError(
                "FORBIDDEN_EDIT_ACTIVITY",
                "Chỉ người tạo hoạt động (hoặc Trưởng phòng quản lý) mới được chỉnh sửa hoạt động này.",
            )

        if payload.contact_id is not None:
            contact = db.get(BuyerContact, payload.contact_id)
            if contact is None or contact.buyer_id != buyer.id:
                raise ValidationAppError("INVALID_CONTACT", "Người liên hệ không thuộc khách hàng này.")
            if not contact.is_active:
                raise ValidationAppError(
                    "INACTIVE_CONTACT",
                    "Người liên hệ đã ngừng hoạt động; vui lòng chọn người liên hệ đang hoạt động.",
                )

        before_payload = {
            "contact_id": str(activity.contact_id) if activity.contact_id else None,
            "interaction_type": activity.interaction_type,
            "occurred_at": activity.occurred_at.isoformat(),
            "summary": activity.summary,
            "result": activity.result,
        }
        now = datetime.now(UTC)
        if payload.contact_id is not None:
            activity.contact_id = payload.contact_id
        if payload.interaction_type is not None:
            activity.interaction_type = payload.interaction_type.value
        if payload.occurred_at is not None:
            activity.occurred_at = payload.occurred_at
        if payload.summary is not None:
            activity.summary = payload.summary.strip()
        if payload.result is not None:
            activity.result = payload.result.strip() or None
        # Clear pending adjustment flag once edited
        activity.adjustment_requested = False
        activity.updated_at = now

        after_payload = {
            "contact_id": str(activity.contact_id) if activity.contact_id else None,
            "interaction_type": activity.interaction_type,
            "occurred_at": activity.occurred_at.isoformat(),
            "summary": activity.summary,
            "result": activity.result,
        }
        db.add(
            BuyerActivityEditHistory(
                activity_id=activity.id,
                department_id=activity.department_id,
                previous_payload=before_payload,
                new_payload=after_payload,
                edit_reason=payload.edit_reason.strip(),
                edited_by_user_id=ctx.user_id,
                edited_at=now,
            )
        )
        db.flush()
        _recalculate_buyer_activity_timestamps(db, buyer)
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=buyer.department_id,
            module_name="01-buyer",
            entity_type="buyer_activity",
            entity_id=activity.id,
            action="buyer_activity.edited",
            before_data=before_payload,
            after_data=after_payload,
            reason=payload.edit_reason.strip(),
        )
        db.commit()
        db.refresh(activity)
        return cls._to_activity_out(db, activity)

    @classmethod
    def list_activity_edit_history(
        cls, db: Session, activity_id: UUID, ctx: AccessContext
    ) -> list[BuyerActivityEditHistoryOut]:
        activity = db.get(BuyerActivity, activity_id)
        if activity is None:
            raise NotFoundError("ACTIVITY_NOT_FOUND", "Không tìm thấy hoạt động chăm sóc.")
        BuyerService._get_scoped_buyer_or_404(db, activity.buyer_id, ctx)
        rows = list(
            db.scalars(
                select(BuyerActivityEditHistory)
                .where(BuyerActivityEditHistory.activity_id == activity.id)
                .order_by(BuyerActivityEditHistory.edited_at.desc())
            ).all()
        )
        user_ids = {r.edited_by_user_id for r in rows}
        users = (
            {u.id: u for u in db.scalars(select(User).where(User.id.in_(user_ids))).all()}
            if user_ids
            else {}
        )
        return [
            BuyerActivityEditHistoryOut(
                id=r.id,
                activity_id=r.activity_id,
                department_id=r.department_id,
                previous_payload=r.previous_payload,
                new_payload=r.new_payload,
                edit_reason=r.edit_reason,
                edited_by_user_id=r.edited_by_user_id,
                edited_by_name=users[r.edited_by_user_id].full_name
                if r.edited_by_user_id in users
                else None,
                edited_at=r.edited_at,
            )
            for r in rows
        ]

    @classmethod
    def request_activity_adjustment(
        cls,
        db: Session,
        activity_id: UUID,
        ctx: AccessContext,
        payload: ActivityAdjustmentRequestInput,
    ) -> BuyerActivityOut:
        """Section 25: Dept Manager can request correction of inaccurate Activity."""
        cls._require_dept_manager_role(ctx)
        activity = db.get(BuyerActivity, activity_id)
        if activity is None or activity.department_id != ctx.department_id:
            raise NotFoundError("ACTIVITY_NOT_FOUND", "Không tìm thấy hoạt động chăm sóc.")
        now = datetime.now(UTC)
        activity.adjustment_requested = True
        activity.adjustment_request_note = payload.note.strip()
        activity.adjustment_requested_by_user_id = ctx.user_id
        activity.adjustment_requested_at = now
        activity.updated_at = now
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            department_id=activity.department_id,
            module_name="01-buyer",
            entity_type="buyer_activity",
            entity_id=activity.id,
            action="buyer_activity.adjustment_requested",
            after_data={"adjustment_requested": True},
            reason=activity.adjustment_request_note,
        )
        db.commit()
        db.refresh(activity)
        return cls._to_activity_out(db, activity)

    @staticmethod
    def _to_activity_out(db: Session, a: BuyerActivity) -> BuyerActivityOut:
        contact = db.get(BuyerContact, a.contact_id) if a.contact_id else None
        creator = db.get(User, a.created_by_user_id)
        return BuyerActivityOut(
            id=a.id,
            buyer_id=a.buyer_id,
            department_id=a.department_id,
            contact_id=a.contact_id,
            contact_name=contact.contact_name if contact else None,
            activity_scope=a.activity_scope,  # type: ignore[arg-type]
            opportunity_id=a.opportunity_id,
            interaction_type=a.interaction_type,  # type: ignore[arg-type]
            interaction_quality=a.interaction_quality,  # type: ignore[arg-type]
            quality_proposed_by_user_id=a.quality_proposed_by_user_id,
            quality_adjusted_by_user_id=a.quality_adjusted_by_user_id,
            quality_adjusted_at=a.quality_adjusted_at,
            quality_adjustment_reason=a.quality_adjustment_reason,
            occurred_at=a.occurred_at,
            summary=a.summary,
            result=a.result,
            source=a.source,
            email_direction=a.email_direction,
            email_sender=a.email_sender,
            email_recipients=a.email_recipients,
            email_subject=a.email_subject,
            email_body_preview=a.email_body_preview,
            email_body_text=a.email_body_text,
            adjustment_requested=a.adjustment_requested,
            adjustment_request_note=a.adjustment_request_note,
            adjustment_requested_by_user_id=a.adjustment_requested_by_user_id,
            adjustment_requested_at=a.adjustment_requested_at,
            created_by_user_id=a.created_by_user_id,
            created_by_name=creator.full_name if creator else None,
            created_at=a.created_at,
            updated_at=a.updated_at,
        )

    # ---------------- Next Actions ----------------

    @classmethod
    def create_next_action(
        cls,
        db: Session,
        buyer_id: UUID,
        ctx: AccessContext,
        payload: NextActionCreateRequest,
    ) -> BuyerNextActionOut:
        buyer = BuyerService._get_scoped_buyer_or_404(db, buyer_id, ctx)
        BuyerService._ensure_can_mutate_buyer(buyer, ctx)

        if payload.source_activity_id is not None:
            src_act = db.get(BuyerActivity, payload.source_activity_id)
            if src_act is None or src_act.buyer_id != buyer.id:
                raise ValidationAppError(
                    "INVALID_SOURCE_ACTIVITY",
                    "Hoạt động nguồn không tồn tại hoặc không thuộc Buyer này.",
                )

        now = datetime.now(UTC)
        na = BuyerNextAction(
            buyer_id=buyer.id,
            department_id=buyer.department_id,
            assigned_user_id=buyer.owner_user_id or ctx.user_id,
            source_activity_id=payload.source_activity_id,
            action_description=payload.action_description.strip(),
            due_date=payload.due_date,
            status="pending",
            created_by_user_id=ctx.user_id,
            created_at=now,
            updated_at=now,
        )
        db.add(na)
        db.flush()

        _sync_buyer_next_action_due_date(db, buyer)
        buyer.updated_by_user_id = ctx.user_id
        buyer.updated_at = now

        from app.modules.buyer.alerts_service import AlertEscalationService

        AlertEscalationService.sync_alert_for_next_action(db, na, now=now)

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=buyer.department_id,
            module_name="01-buyer",
            entity_type="buyer_next_action",
            entity_id=na.id,
            action="next_action.created",
            after_data={"buyer_id": str(buyer.id), "due_date": na.due_date.isoformat()},
        )
        db.commit()
        db.refresh(na)
        return _to_next_action_out(na, buyer_map={buyer.id: buyer})

    @classmethod
    def list_buyer_next_actions(
        cls, db: Session, buyer_id: UUID, ctx: AccessContext
    ) -> list[BuyerNextActionOut]:
        buyer = BuyerService._get_scoped_buyer_or_404(db, buyer_id, ctx)
        rows = list(
            db.scalars(
                select(BuyerNextAction)
                .where(BuyerNextAction.buyer_id == buyer.id)
                .order_by(BuyerNextAction.due_date.asc(), BuyerNextAction.created_at.desc())
            ).all()
        )
        user_ids = {r.assigned_user_id for r in rows}
        user_map = (
            {u.id: u for u in db.scalars(select(User).where(User.id.in_(user_ids))).all()}
            if user_ids
            else {}
        )
        return [_to_next_action_out(r, buyer_map={buyer.id: buyer}, user_map=user_map) for r in rows]

    @classmethod
    def list_overdue_or_upcoming_next_actions(
        cls,
        db: Session,
        ctx: AccessContext,
        *,
        overdue_only: bool = False,
        due_on_or_before: date | None = None,
        assigned_to_me: bool = False,
    ) -> list[BuyerNextActionOut]:
        BuyerService._ensure_business_read_allowed(ctx)
        stmt = (
            select(BuyerNextAction)
            .join(Buyer, Buyer.id == BuyerNextAction.buyer_id)
            .where(
                BuyerNextAction.status == "pending",
                Buyer.is_merged.is_(False),
                Buyer.status.not_in(["paused", "stopped"]),
                Buyer.special_classification.is_(None),
            )
        )
        if ctx.role == UserRole.SALES_REP:
            if ctx.department_id is None:
                return []
            stmt = stmt.where(
                BuyerNextAction.department_id == ctx.department_id,
                BuyerNextAction.assigned_user_id == ctx.user_id,
                Buyer.department_id == ctx.department_id,
                Buyer.owner_user_id == ctx.user_id,
            )
        elif assigned_to_me:
            stmt = stmt.where(BuyerNextAction.assigned_user_id == ctx.user_id)
            if ctx.allowed_department_ids is not None:
                if not ctx.allowed_department_ids:
                    return []
                stmt = stmt.where(BuyerNextAction.department_id.in_(ctx.allowed_department_ids))
        elif ctx.role == UserRole.DEPT_MANAGER:
            if ctx.department_id is None:
                return []
            stmt = stmt.where(BuyerNextAction.department_id == ctx.department_id)
        elif ctx.allowed_department_ids is not None:
            if not ctx.allowed_department_ids:
                return []
            stmt = stmt.where(BuyerNextAction.department_id.in_(ctx.allowed_department_ids))

        today_biz = business_today()
        if overdue_only:
            stmt = stmt.where(BuyerNextAction.due_date < today_biz)
        elif due_on_or_before is not None:
            stmt = stmt.where(BuyerNextAction.due_date <= due_on_or_before)

        rows = list(db.scalars(stmt.order_by(BuyerNextAction.due_date.asc())).all())
        buyer_ids = {r.buyer_id for r in rows}
        user_ids = {r.assigned_user_id for r in rows}
        buyer_map = (
            {b.id: b for b in db.scalars(select(Buyer).where(Buyer.id.in_(buyer_ids))).all()}
            if buyer_ids
            else {}
        )
        user_map = (
            {u.id: u for u in db.scalars(select(User).where(User.id.in_(user_ids))).all()}
            if user_ids
            else {}
        )
        return [_to_next_action_out(r, buyer_map=buyer_map, user_map=user_map) for r in rows]

    @classmethod
    def complete_next_action(
        cls,
        db: Session,
        next_action_id: UUID,
        ctx: AccessContext,
        payload: NextActionCompleteRequest,
    ) -> BuyerNextActionOut:
        na = db.get(BuyerNextAction, next_action_id)
        if na is None:
            raise NotFoundError("NEXT_ACTION_NOT_FOUND", "Không tìm thấy Next Action.")
        buyer = BuyerService._get_scoped_buyer_or_404(db, na.buyer_id, ctx)
        BuyerService._ensure_can_mutate_buyer(buyer, ctx)

        if na.status != "pending":
            raise ConflictError("NEXT_ACTION_NOT_PENDING", "Next Action không ở trạng thái chờ thực hiện.")

        now = datetime.now(UTC)
        na.status = "completed"
        na.completed_at = now
        na.completion_result = payload.completion_result.strip()
        na.updated_at = now

        follow_up_na: BuyerNextAction | None = None
        if payload.follow_up_next_action is not None:
            follow_up_na = BuyerNextAction(
                buyer_id=buyer.id,
                department_id=buyer.department_id,
                assigned_user_id=buyer.owner_user_id or ctx.user_id,
                action_description=payload.follow_up_next_action.action_description.strip(),
                due_date=payload.follow_up_next_action.due_date,
                status="pending",
                created_by_user_id=ctx.user_id,
                created_at=now,
                updated_at=now,
            )
            db.add(follow_up_na)
        db.flush()
        _sync_buyer_next_action_due_date(db, buyer)

        from app.modules.buyer.alerts_service import AlertEscalationService

        AlertEscalationService.sync_alert_for_next_action(db, na, now=now)
        if follow_up_na is not None:
            AlertEscalationService.sync_alert_for_next_action(db, follow_up_na, now=now)

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=buyer.department_id,
            module_name="01-buyer",
            entity_type="buyer_next_action",
            entity_id=na.id,
            action="next_action.completed",
            after_data={"completion_result": na.completion_result},
        )
        db.commit()
        db.refresh(na)
        return _to_next_action_out(na, buyer_map={buyer.id: buyer})

    @classmethod
    def reschedule_next_action(
        cls,
        db: Session,
        next_action_id: UUID,
        ctx: AccessContext,
        payload: NextActionRescheduleRequest,
    ) -> BuyerNextActionOut:
        na = db.get(BuyerNextAction, next_action_id)
        if na is None:
            raise NotFoundError("NEXT_ACTION_NOT_FOUND", "Không tìm thấy Next Action.")
        buyer = BuyerService._get_scoped_buyer_or_404(db, na.buyer_id, ctx)
        BuyerService._ensure_can_mutate_buyer(buyer, ctx)

        if na.status != "pending":
            raise ConflictError("NEXT_ACTION_NOT_PENDING", "Chỉ có thể dời lịch Next Action đang chờ thực hiện.")

        prev_due = na.due_date
        now = datetime.now(UTC)
        na.previous_due_date = prev_due
        na.due_date = payload.new_due_date
        na.reschedule_count += 1
        na.last_reschedule_reason = payload.reason.strip()
        na.updated_at = now
        db.flush()

        _sync_buyer_next_action_due_date(db, buyer)

        from app.modules.buyer.alerts_service import AlertEscalationService

        AlertEscalationService.sync_alert_for_next_action(db, na, now=now)

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=buyer.department_id,
            module_name="01-buyer",
            entity_type="buyer_next_action",
            entity_id=na.id,
            action="next_action.rescheduled",
            before_data={"due_date": prev_due.isoformat()},
            after_data={"due_date": na.due_date.isoformat(), "reschedule_count": na.reschedule_count},
            reason=na.last_reschedule_reason,
        )
        db.commit()
        db.refresh(na)
        return _to_next_action_out(na, buyer_map={buyer.id: buyer})

    @classmethod
    def cancel_next_action(
        cls,
        db: Session,
        next_action_id: UUID,
        ctx: AccessContext,
        payload: NextActionCancelRequest,
    ) -> BuyerNextActionOut:
        """Cancel a pending Buyer Next Action (never hard-delete; mandatory reason)."""
        na = db.get(BuyerNextAction, next_action_id)
        if na is None:
            raise NotFoundError("NEXT_ACTION_NOT_FOUND", "Không tìm thấy Next Action.")
        buyer = BuyerService._get_scoped_buyer_or_404(db, na.buyer_id, ctx)
        BuyerService._ensure_can_mutate_buyer(buyer, ctx)

        if na.status != "pending":
            raise ConflictError(
                "NEXT_ACTION_NOT_PENDING",
                "Chỉ có thể hủy Next Action đang ở trạng thái chờ thực hiện.",
            )

        now = datetime.now(UTC)
        na.status = "cancelled"
        na.completion_result = payload.reason.strip()
        na.updated_at = now
        db.flush()

        _sync_buyer_next_action_due_date(db, buyer)

        from app.modules.buyer.alerts_service import AlertEscalationService

        AlertEscalationService.sync_alert_for_next_action(db, na, now=now)

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=buyer.department_id,
            module_name="01-buyer",
            entity_type="buyer_next_action",
            entity_id=na.id,
            action="next_action.cancelled",
            after_data={"status": "cancelled"},
            reason=payload.reason.strip(),
        )
        db.commit()
        db.refresh(na)
        return _to_next_action_out(na, buyer_map={buyer.id: buyer})
