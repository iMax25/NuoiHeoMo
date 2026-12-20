"""Phase M2-2: 7-stage Pipeline, Won (Full Deposit & Director Override), Lost/Restore & On Hold."""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationAppError,
)
from app.modules.opportunity.models import (
    Opportunity,
    OpportunityNextAction,
    OpportunityStageHistory,
    OpportunityStageRequest,
)
from app.modules.opportunity.schemas import (
    OpportunityDirectStageUpdate,
    OpportunityOut,
    OpportunityStageHistoryOut,
    OpportunityStageRequestCreate,
    OpportunityStageRequestDecide,
    OpportunityStageRequestOut,
)
from app.modules.opportunity.service import OpportunityService
from app.shared.audit import AuditService
from app.shared.auth.context import AccessContext
from app.shared.enums import (
    OpportunityNextActionStatus,
    OpportunityStage,
    OpportunityWonType,
    UserRole,
)
from app.shared.models import CompanyBankAccount, User


class OpportunityPipelineService:
    @classmethod
    def update_stage_direct(
        cls,
        db: Session,
        opp_id: UUID,
        ctx: AccessContext,
        payload: OpportunityDirectStageUpdate,
    ) -> OpportunityOut:
        """Flexible transitions among active development stages 1–5 (Section 12)."""
        opp = OpportunityService.get_scoped_opportunity_or_404(db, opp_id, ctx)
        OpportunityService.ensure_can_mutate_opportunity(opp, ctx)

        if opp.pipeline_stage == OpportunityStage.WON.value:
            raise ConflictError(
                "WON_IS_IMMUTABLE",
                "Opportunity đã xác nhận Won là kết quả lịch sử; không được chuyển ngược về Lost hoặc Pipeline (Mục 17). Mọi biến động hậu Won vui lòng ghi nhận trên Order.",
            )
        if opp.pipeline_stage == OpportunityStage.LOST.value:
            raise ConflictError(
                "LOST_REQUIRES_RESTORE_APPROVAL",
                "Opportunity đang ở trạng thái Lost. Vui lòng gửi đề xuất khôi phục Lost để Trưởng phòng xác nhận.",
            )
        if opp.is_on_hold:
            raise ConflictError(
                "OPPORTUNITY_ON_HOLD",
                "Opportunity đang ở trạng thái On Hold. Vui lòng mở lại (Resume) trước khi thay đổi giai đoạn Pipeline.",
            )
        if opp.pipeline_stage == payload.pipeline_stage:
            raise ConflictError("STAGE_UNCHANGED", "Opportunity hiện đã ở giai đoạn Pipeline này.")

        now = datetime.now(UTC)
        prev_stage = opp.pipeline_stage
        opp.pipeline_stage = payload.pipeline_stage
        opp.stage_entered_at = now
        opp.updated_by_user_id = ctx.user_id
        opp.updated_at = now

        db.add(
            OpportunityStageHistory(
                opportunity_id=opp.id,
                department_id=opp.department_id,
                from_stage=prev_stage,
                to_stage=opp.pipeline_stage,
                event_type="stage_changed",
                reason=payload.reason.strip(),
                acted_by_user_id=ctx.user_id,
                acted_at=now,
            )
        )
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=opp.department_id,
            module_name="02-opportunity",
            entity_type="opportunity",
            entity_id=opp.id,
            action="opportunity.stage_changed",
            before_data={"pipeline_stage": prev_stage},
            after_data={"pipeline_stage": opp.pipeline_stage},
            reason=payload.reason.strip(),
        )
        db.commit()
        return OpportunityService.get_opportunity(db, opp.id, ctx)

    @classmethod
    def create_stage_request(
        cls,
        db: Session,
        opp_id: UUID,
        ctx: AccessContext,
        payload: OpportunityStageRequestCreate,
    ) -> OpportunityStageRequestOut:
        opp = OpportunityService.get_scoped_opportunity_or_404(db, opp_id, ctx)
        # Allow creating a Lost request even if Buyer lost a cross-department dispute (Decision B6)
        allow_dispute_locked = payload.request_kind == "lost"
        OpportunityService.ensure_can_mutate_opportunity(
            opp, ctx, allow_when_dispute_locked=allow_dispute_locked
        )

        kind = payload.request_kind
        if opp.pipeline_stage == OpportunityStage.WON.value:
            raise ConflictError(
                "WON_IS_IMMUTABLE",
                "Opportunity đã xác nhận Won; không thể chuyển sang Lost, On Hold hoặc quay lại Pipeline (Mục 17).",
            )
        if kind in {"won_full_deposit", "won_director_override", "lost", "on_hold"}:
            if opp.pipeline_stage == OpportunityStage.LOST.value:
                raise ConflictError(
                    "OPPORTUNITY_ALREADY_LOST",
                    "Opportunity đang ở trạng thái Lost; hãy khôi phục trước khi thực hiện yêu cầu này.",
                )
        if kind == "on_hold":
            if opp.is_on_hold:
                raise ConflictError("ALREADY_ON_HOLD", "Opportunity hiện đã ở trạng thái On Hold.")
            # Section 16: Must have review date OR at least one open Next Action
            open_na_count = (
                db.scalar(
                    select(func.count()).where(
                        OpportunityNextAction.opportunity_id == opp.id,
                        OpportunityNextAction.status.in_(
                            [
                                OpportunityNextActionStatus.NOT_STARTED.value,
                                OpportunityNextActionStatus.IN_PROGRESS.value,
                            ]
                        ),
                    )
                )
                or 0
            )
            if payload.on_hold_review_date is None and open_na_count == 0:
                raise ValidationAppError(
                    "ON_HOLD_REQUIRES_REVIEW_DATE_OR_NEXT_ACTION",
                    "Trạng thái On Hold bắt buộc có ngày xem xét lại (on_hold_review_date) hoặc ít nhất 1 Next Action đang mở (Mục 16).",
                )
        elif kind == "resume_from_hold":
            if not opp.is_on_hold:
                raise ConflictError("NOT_ON_HOLD", "Opportunity hiện không ở trạng thái On Hold.")
        elif kind == "restore_lost":
            if opp.pipeline_stage != OpportunityStage.LOST.value:
                raise ConflictError(
                    "NOT_LOST", "Chỉ có thể khôi phục Lost đối với Opportunity đang ở trạng thái Lost."
                )

        if payload.receiving_company_account_id is not None:
            bank_acc = db.get(CompanyBankAccount, payload.receiving_company_account_id)
            if bank_acc is None or not bank_acc.is_active:
                raise ValidationAppError(
                    "INVALID_COMPANY_BANK_ACCOUNT",
                    "Tài khoản ngân hàng công ty nhận tiền Deposit không hợp lệ.",
                )

        existing_pending = db.scalar(
            select(OpportunityStageRequest).where(
                OpportunityStageRequest.opportunity_id == opp.id,
                OpportunityStageRequest.request_kind == kind,
                OpportunityStageRequest.decision_status == "pending",
            )
        )
        if existing_pending is not None:
            raise ConflictError(
                "PENDING_STAGE_REQUEST_EXISTS",
                "Đã có một yêu cầu cùng loại đang chờ phê duyệt cho Opportunity này.",
            )

        outstanding: Decimal | None = None
        if payload.deposit_amount_due is not None and payload.actual_deposit_received is not None:
            diff = payload.deposit_amount_due - payload.actual_deposit_received
            outstanding = diff if diff > Decimal("0") else Decimal("0.0000")

        target_stage = payload.target_stage.value if payload.target_stage else None
        if kind in {"won_full_deposit", "won_director_override"}:
            target_stage = OpportunityStage.WON.value
        elif kind == "lost":
            target_stage = OpportunityStage.LOST.value
        elif kind in {"on_hold", "resume_from_hold"}:
            target_stage = opp.pipeline_stage

        now = datetime.now(UTC)
        req = OpportunityStageRequest(
            opportunity_id=opp.id,
            department_id=opp.department_id,
            request_kind=kind,
            from_stage=opp.pipeline_stage,
            target_stage=target_stage,
            proposal_reason=payload.proposal_reason.strip(),
            deposit_amount_due=payload.deposit_amount_due,
            actual_deposit_received=payload.actual_deposit_received,
            outstanding_deposit=outstanding,
            deposit_currency_code=(
                payload.deposit_currency_code.strip().upper()
                if payload.deposit_currency_code
                else None
            ),
            deposit_received_date=payload.deposit_received_date,
            receiving_company_account_id=payload.receiving_company_account_id,
            accounting_verification_note=(
                payload.accounting_verification_note.strip()
                if payload.accounting_verification_note
                else None
            ),
            override_reason=payload.override_reason.strip() if payload.override_reason else None,
            override_conditions=(
                payload.override_conditions.strip() if payload.override_conditions else None
            ),
            on_hold_review_date=payload.on_hold_review_date,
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
            department_id=opp.department_id,
            module_name="02-opportunity",
            entity_type="opportunity_stage_request",
            entity_id=req.id,
            action="opportunity.stage_request_created",
            after_data={
                "opportunity_id": str(opp.id),
                "request_kind": req.request_kind,
                "target_stage": req.target_stage,
                "outstanding_deposit": (
                    format(req.outstanding_deposit, "f")
                    if req.outstanding_deposit is not None
                    else None
                ),
            },
            reason=req.proposal_reason,
        )
        db.commit()
        db.refresh(req)
        return cls._to_stage_request_out(db, req)

    @classmethod
    def list_stage_requests(
        cls,
        db: Session,
        ctx: AccessContext,
        *,
        decision_status: str | None = None,
        request_kind: str | None = None,
        opportunity_id: UUID | None = None,
    ) -> list[OpportunityStageRequestOut]:
        OpportunityService.ensure_business_read_allowed(ctx)
        stmt = select(OpportunityStageRequest)
        if ctx.role == UserRole.SALES_REP:
            opp_sub = select(Opportunity.id).where(
                Opportunity.department_id == ctx.department_id,
                Opportunity.owner_user_id == ctx.user_id,
            )
            stmt = stmt.where(OpportunityStageRequest.opportunity_id.in_(opp_sub))
        elif ctx.role == UserRole.DEPT_MANAGER:
            stmt = stmt.where(OpportunityStageRequest.department_id == ctx.department_id)
        elif ctx.allowed_department_ids is not None:
            if not ctx.allowed_department_ids:
                return []
            stmt = stmt.where(
                OpportunityStageRequest.department_id.in_(ctx.allowed_department_ids)
            )

        if decision_status:
            stmt = stmt.where(OpportunityStageRequest.decision_status == decision_status)
        if request_kind:
            stmt = stmt.where(OpportunityStageRequest.request_kind == request_kind)
        if opportunity_id:
            stmt = stmt.where(OpportunityStageRequest.opportunity_id == opportunity_id)

        rows = list(
            db.scalars(stmt.order_by(OpportunityStageRequest.proposed_at.desc())).all()
        )
        return [cls._to_stage_request_out(db, r) for r in rows]

    @classmethod
    def decide_stage_request(
        cls,
        db: Session,
        request_id: UUID,
        ctx: AccessContext,
        payload: OpportunityStageRequestDecide,
    ) -> OpportunityStageRequestOut:
        req = db.get(OpportunityStageRequest, request_id)
        if req is None:
            raise NotFoundError("STAGE_REQUEST_NOT_FOUND", "Không tìm thấy yêu cầu chuyển trạng thái.")

        # Strict authority check (Section 13):
        # Director Override Won is allowed for Director, or Director Assistant when explicitly
        # delegated full_director_authority covering this department/company (dual audit trail).
        if req.request_kind == "won_director_override":
            if not (ctx.role == UserRole.DIRECTOR or ctx.has_director_authority(req.department_id)):
                raise ForbiddenError(
                    "FORBIDDEN_DIRECTOR_OVERRIDE_ONLY",
                    "Quyền phê duyệt Director Override (xác nhận Won khi chưa nhận đủ Deposit) chỉ dành cho Giám đốc hoặc Trợ lý Giám đốc được Giám đốc ủy quyền toàn quyền.",
                )
        else:
            is_dept_mgr = (
                ctx.role == UserRole.DEPT_MANAGER and ctx.department_id == req.department_id
            )
            is_director_auth = ctx.has_director_authority(req.department_id)
            if not (is_dept_mgr or is_director_auth):
                if ctx.role == UserRole.DEPT_MANAGER:
                    raise NotFoundError("STAGE_REQUEST_NOT_FOUND", "Không tìm thấy yêu cầu chuyển trạng thái.")
                raise ForbiddenError(
                    "FORBIDDEN_STAGE_APPROVAL",
                    "Chỉ Trưởng phòng quản lý phòng này (hoặc Giám đốc với trường hợp đặc biệt) có quyền xác nhận yêu cầu này.",
                )

        if req.decision_status != "pending":
            raise ConflictError("REQUEST_ALREADY_DECIDED", "Yêu cầu này đã được xử lý trước đó.")

        opp = db.get(Opportunity, req.opportunity_id)
        if opp is None:
            raise NotFoundError("OPPORTUNITY_NOT_FOUND", "Không tìm thấy Opportunity liên quan.")

        now = datetime.now(UTC)
        req.decision_status = payload.decision
        req.decided_by_user_id = ctx.user_id
        req.decided_at = now
        req.decision_note = payload.decision_note.strip() if payload.decision_note else None
        if payload.accounting_verification_note:
            req.accounting_verification_note = payload.accounting_verification_note.strip()
        if payload.override_conditions:
            req.override_conditions = payload.override_conditions.strip()

        if payload.decision == "approved":
            prev_stage = opp.pipeline_stage
            if req.request_kind == "won_full_deposit":
                if (
                    req.deposit_amount_due is None
                    or req.actual_deposit_received is None
                    or req.actual_deposit_received < req.deposit_amount_due
                ):
                    raise ValidationAppError(
                        "DEPOSIT_NOT_FULL",
                        "Chưa nhận đủ tiền Deposit; không thể xác nhận Won đủ Deposit.",
                    )
                opp.pipeline_stage = OpportunityStage.WON.value
                opp.won_type = OpportunityWonType.FULL_DEPOSIT.value
                opp.won_at = now
                opp.is_on_hold = False
                opp.stage_entered_at = now
                event_type = "won_confirmed_full_deposit"
            elif req.request_kind == "won_director_override":
                opp.pipeline_stage = OpportunityStage.WON.value
                opp.won_type = OpportunityWonType.DIRECTOR_OVERRIDE.value
                opp.won_at = now
                opp.is_on_hold = False
                opp.stage_entered_at = now
                event_type = "won_confirmed_director_override"
            elif req.request_kind == "lost":
                opp.pipeline_stage = OpportunityStage.LOST.value
                opp.lost_at = now
                opp.lost_reason = req.proposal_reason
                opp.is_on_hold = False
                opp.stage_entered_at = now
                event_type = "lost_confirmed"
            elif req.request_kind == "restore_lost":
                # Preserve Lost history in opportunity_stage_history; restore to active stage
                opp.pipeline_stage = req.target_stage or OpportunityStage.IDENTIFIED_NEED.value
                opp.is_on_hold = False
                opp.stage_entered_at = now
                event_type = "restored_from_lost"
            elif req.request_kind == "on_hold":
                opp.is_on_hold = True
                opp.on_hold_reason = req.proposal_reason
                opp.on_hold_review_date = req.on_hold_review_date
                opp.on_hold_since = now
                event_type = "on_hold_confirmed"
            else:  # resume_from_hold
                opp.is_on_hold = False
                opp.on_hold_reason = None
                opp.on_hold_review_date = None
                opp.on_hold_since = None
                event_type = "resumed_from_hold"

            opp.updated_by_user_id = ctx.user_id
            opp.updated_at = now

            db.add(
                OpportunityStageHistory(
                    opportunity_id=opp.id,
                    department_id=opp.department_id,
                    from_stage=prev_stage,
                    to_stage=opp.pipeline_stage,
                    event_type=event_type,
                    won_type=opp.won_type if event_type.startswith("won_") else None,
                    reason=req.decision_note or req.override_reason or req.proposal_reason,
                    request_id=req.id,
                    acted_by_user_id=ctx.user_id,
                    acted_at=now,
                )
            )

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=opp.department_id,
            module_name="02-opportunity",
            entity_type="opportunity_stage_request",
            entity_id=req.id,
            action=f"opportunity.stage_request_{payload.decision}",
            after_data={
                "opportunity_id": str(opp.id),
                "request_kind": req.request_kind,
                "pipeline_stage": opp.pipeline_stage,
                "won_type": opp.won_type,
                "is_on_hold": opp.is_on_hold,
            },
            reason=req.decision_note or req.proposal_reason,
        )
        db.commit()
        db.refresh(req)
        return cls._to_stage_request_out(db, req)

    @classmethod
    def list_stage_history(
        cls, db: Session, opp_id: UUID, ctx: AccessContext
    ) -> list[OpportunityStageHistoryOut]:
        opp = OpportunityService.get_scoped_opportunity_or_404(db, opp_id, ctx)
        rows = list(
            db.scalars(
                select(OpportunityStageHistory)
                .where(OpportunityStageHistory.opportunity_id == opp.id)
                .order_by(OpportunityStageHistory.acted_at.desc())
            ).all()
        )
        user_ids = {r.acted_by_user_id for r in rows}
        users = (
            {u.id: u.full_name for u in db.scalars(select(User).where(User.id.in_(user_ids))).all()}
            if user_ids
            else {}
        )
        return [
            OpportunityStageHistoryOut(
                id=r.id,
                opportunity_id=r.opportunity_id,
                from_stage=r.from_stage,
                to_stage=r.to_stage,
                event_type=r.event_type,
                won_type=r.won_type,
                reason=r.reason,
                request_id=r.request_id,
                acted_by_user_id=r.acted_by_user_id,
                acted_by_name=users.get(r.acted_by_user_id),
                acted_at=r.acted_at,
            )
            for r in rows
        ]

    @staticmethod
    def _to_stage_request_out(
        db: Session, req: OpportunityStageRequest
    ) -> OpportunityStageRequestOut:
        opp = db.get(Opportunity, req.opportunity_id)
        proposer = db.get(User, req.proposed_by_user_id)
        decider = db.get(User, req.decided_by_user_id) if req.decided_by_user_id else None
        return OpportunityStageRequestOut(
            id=req.id,
            opportunity_id=req.opportunity_id,
            opportunity_code=opp.opportunity_code if opp else None,
            opportunity_name=opp.opportunity_name if opp else None,
            department_id=req.department_id,
            request_kind=req.request_kind,
            from_stage=req.from_stage,
            target_stage=req.target_stage,
            proposal_reason=req.proposal_reason,
            deposit_amount_due=req.deposit_amount_due,
            actual_deposit_received=req.actual_deposit_received,
            outstanding_deposit=req.outstanding_deposit,
            deposit_currency_code=req.deposit_currency_code,
            deposit_received_date=req.deposit_received_date,
            receiving_company_account_id=req.receiving_company_account_id,
            accounting_verification_note=req.accounting_verification_note,
            override_reason=req.override_reason,
            override_conditions=req.override_conditions,
            on_hold_review_date=req.on_hold_review_date,
            proposed_by_user_id=req.proposed_by_user_id,
            proposed_by_name=proposer.full_name if proposer else None,
            proposed_at=req.proposed_at,
            decision_status=req.decision_status,
            decided_by_user_id=req.decided_by_user_id,
            decided_by_name=decider.full_name if decider else None,
            decided_at=req.decided_at,
            decision_note=req.decision_note,
        )
