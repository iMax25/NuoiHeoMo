"""
Public cross-module interface owned by 02-opportunity:
- LiveOpportunityReadPort: implements 01-buyer's OpportunityReadPort (Buyer 360° Opportunities tab & M1 Dashboards).
- LiveOpportunityLifecyclePort: implements 01-buyer's OpportunityLifecyclePort (merge, offboard/transfer, dispute_lost, Outlook multi-Opp link).
- Order profit change hook: invalidates multi-Opportunity allocations when Order Actual Profit is adjusted.
"""

from collections import Counter
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal, get_active_db_session
from app.modules.buyer.ports import OpportunitySummaryDTO, PipelineMetricsDTO
from app.modules.export_order.public_service import ExportOrderPublicService
from app.modules.opportunity.models import (
    Opportunity,
    OpportunityActivityLink,
    OpportunityAlert,
    OpportunityAlertHistory,
    OpportunityAssignmentHistory,
    OpportunityFxRateRequest,
    OpportunityNextAction,
    OpportunityOrderLink,
    OpportunityPriorityProposal,
    OpportunityQuotation,
    OpportunityStageRequest,
)
from app.modules.opportunity.service import OpportunityService, _q4
from app.shared.audit import AuditService
from app.shared.auth.context import AccessContext, _as_utc
from app.shared.enums import (
    AlertStatus,
    OpportunityNextActionStatus,
    OpportunityStage,
    QuotationStatus,
    UserRole,
)
from app.shared.models import Department, SystemSetting, User

CLOSED_STAGES = {OpportunityStage.WON.value, OpportunityStage.LOST.value}
OPEN_ALERT_STATUSES = {
    AlertStatus.NEW.value,
    AlertStatus.ACCEPTED.value,
    AlertStatus.IN_PROGRESS.value,
}


def on_export_order_profit_changed(
    db: Session, order_id: UUID, new_profit_usd: Decimal
) -> None:
    """When confirmed Actual Order Profit is adjusted, auto-update 1-to-1 link or mark multi-link for rebalance."""
    links = list(
        db.scalars(
            select(OpportunityOrderLink).where(
                OpportunityOrderLink.order_id == order_id,
                OpportunityOrderLink.is_active.is_(True),
            )
        ).all()
    )
    if not links:
        return
    now = datetime.now(UTC)
    if len(links) == 1:
        links[0].allocated_profit_usd = _q4(new_profit_usd)
        links[0].allocation_status = "balanced_confirmed"
        links[0].updated_at = now
    else:
        for lk in links:
            lk.allocation_status = "pending"
            lk.updated_at = now


class LiveOpportunityReadPort:
    """Implements 01-buyer's OpportunityReadPort (wired at app startup)."""

    @staticmethod
    def _with_session(fn):
        active = get_active_db_session()
        if active is not None:
            return fn(active)
        with SessionLocal() as db:
            return fn(db)

    def get_buyer_opportunities(
        self, buyer_id: UUID, ctx: AccessContext
    ) -> tuple[bool, list[OpportunitySummaryDTO]]:
        def _run(db: Session) -> tuple[bool, list[OpportunitySummaryDTO]]:
            stmt = OpportunityService.apply_visibility_scope(
                select(Opportunity).where(Opportunity.buyer_id == buyer_id), ctx
            ).order_by(Opportunity.updated_at.desc())
            rows = list(db.scalars(stmt).all())
            dtos = [
                OpportunitySummaryDTO(
                    opportunity_id=o.id,
                    opportunity_code=o.opportunity_code,
                    title=o.opportunity_name,
                    stage=o.pipeline_stage,
                    expected_value=_q4(Decimal(str(o.estimated_revenue_usd or 0))),
                    expected_profit=_q4(Decimal(str(o.estimated_profit_usd or 0))),
                    currency_code="USD",
                    is_active=(o.pipeline_stage not in CLOSED_STAGES and not o.is_on_hold),
                )
                for o in rows
            ]
            return (True, dtos)

        return self._with_session(_run)

    def get_pipeline_metrics(
        self, allowed_department_ids: frozenset[UUID] | None
    ) -> PipelineMetricsDTO:
        def _run(db: Session) -> PipelineMetricsDTO:
            stmt = select(Opportunity)
            if allowed_department_ids is not None:
                if not allowed_department_ids:
                    return PipelineMetricsDTO(connected=True)
                stmt = stmt.where(Opportunity.department_id.in_(allowed_department_ids))
            rows = list(db.scalars(stmt).all())
            counts = Counter(o.pipeline_stage for o in rows)
            active_rows = [o for o in rows if o.pipeline_stage not in CLOSED_STAGES]
            total_val = _q4(
                sum((Decimal(str(o.estimated_revenue_usd or 0)) for o in active_rows), Decimal("0.0000"))
            )
            total_prof = _q4(
                sum((Decimal(str(o.estimated_profit_usd or 0)) for o in active_rows), Decimal("0.0000"))
            )
            stalled_setting = db.get(SystemSetting, "opp.alert.stage_stalled_days")
            stalled_days = 21
            if stalled_setting and isinstance(stalled_setting.value_json, dict):
                try:
                    stalled_days = int(stalled_setting.value_json.get("value", 21))
                except (TypeError, ValueError):
                    stalled_days = 21
            now = datetime.now(UTC)
            stalled_count = sum(
                1
                for o in active_rows
                if not o.is_on_hold
                and (now - _as_utc(o.stage_entered_at)) >= timedelta(days=stalled_days)
            )
            return PipelineMetricsDTO(
                connected=True,
                stage_counts=dict(counts),
                total_expected_value=total_val,
                total_expected_profit=total_prof,
                stalled_count=stalled_count,
                currency_code="USD",
            )

        return self._with_session(_run)


class LiveOpportunityLifecyclePort:
    """Implements 01-buyer's OpportunityLifecyclePort (Decisions B5 & B6)."""

    def on_buyers_merged(
        self,
        db: Session,
        *,
        target_buyer_id: UUID,
        source_buyer_ids: list[UUID],
        actor: AccessContext,
    ) -> int:
        if not source_buyer_ids:
            return 0
        now = datetime.now(UTC)
        opps = list(
            db.scalars(
                select(Opportunity).where(Opportunity.buyer_id.in_(source_buyer_ids))
            ).all()
        )
        for opp in opps:
            prev_bid = opp.buyer_id
            opp.buyer_id = target_buyer_id
            opp.updated_by_user_id = actor.user_id
            opp.updated_at = now
            AuditService.record(
                db,
                actor_user_id=actor.user_id,
                actor_role=actor.role,
                delegation_grant_id=actor.primary_delegation_grant_id,
                department_id=opp.department_id,
                module_name="02-opportunity",
                entity_type="opportunity",
                entity_id=opp.id,
                action="opportunity.buyer_repointed_on_merge",
                before_data={"buyer_id": str(prev_bid)},
                after_data={"buyer_id": str(target_buyer_id)},
            )
        # Also re-point Export Orders of merged source Buyers via ExportOrderPublicService
        ExportOrderPublicService.repoint_orders_on_buyer_merge(
            db, target_buyer_id=target_buyer_id, source_buyer_ids=source_buyer_ids
        )
        return len(opps)

    def on_employee_offboarded_or_transferred(
        self,
        db: Session,
        *,
        user_id: UUID,
        old_department_id: UUID | None,
        event_type: str,
        reason: str,
        actor: AccessContext,
    ) -> int:
        """Decision B6: Keep open Opportunities in old department as pending_reassignment & handoff to old Dept Mgr."""
        stmt = select(Opportunity).where(
            Opportunity.owner_user_id == user_id,
            Opportunity.pipeline_stage.not_in(list(CLOSED_STAGES)),
        )
        if old_department_id is not None:
            stmt = stmt.where(Opportunity.department_id == old_department_id)
        opps = list(db.scalars(stmt).all())
        now = datetime.now(UTC)

        old_dept = db.get(Department, old_department_id) if old_department_id else None
        handoff_id: UUID | None = None
        if old_dept is not None:
            handoff_id = db.scalar(
                select(User.id).where(
                    User.department_id == old_dept.id,
                    User.role == UserRole.DEPT_MANAGER.value,
                    User.is_active.is_(True),
                    User.id != user_id,
                )
            )
            if handoff_id is None:
                handoff_id = db.scalar(
                    select(User.id).where(
                        User.group_id == old_dept.group_id,
                        User.role == UserRole.GROUP_MANAGER.value,
                        User.is_active.is_(True),
                        User.id != user_id,
                    )
                )
        if handoff_id is None:
            handoff_id = actor.user_id

        for opp in opps:
            prev_status = opp.assignment_status
            opp.owner_user_id = None
            opp.assignment_status = "pending_reassignment"
            opp.updated_by_user_id = actor.user_id
            opp.updated_at = now
            db.add(
                OpportunityAssignmentHistory(
                    opportunity_id=opp.id,
                    department_id=opp.department_id,
                    previous_owner_user_id=user_id,
                    new_owner_user_id=None,
                    previous_assignment_status=prev_status,
                    new_assignment_status="pending_reassignment",
                    event_type=event_type,
                    reason=reason,
                    acted_by_user_id=actor.user_id,
                    acted_at=now,
                )
            )
            AuditService.record(
                db,
                actor_user_id=actor.user_id,
                actor_role=actor.role,
                delegation_grant_id=actor.primary_delegation_grant_id,
                department_id=opp.department_id,
                module_name="02-opportunity",
                entity_type="opportunity",
                entity_id=opp.id,
                action=f"opportunity.{event_type}",
                before_data={"owner_user_id": str(user_id), "department_id": str(opp.department_id)},
                after_data={"owner_user_id": None, "assignment_status": "pending_reassignment"},
                reason=reason,
            )

        # Handoff open Opportunity Next Actions & Alerts in old department
        na_stmt = select(OpportunityNextAction).where(
            OpportunityNextAction.responsible_user_id == user_id,
            OpportunityNextAction.status.in_(
                [
                    OpportunityNextActionStatus.NOT_STARTED.value,
                    OpportunityNextActionStatus.IN_PROGRESS.value,
                ]
            ),
        )
        if old_department_id is not None:
            na_stmt = na_stmt.where(OpportunityNextAction.department_id == old_department_id)
        for na in db.scalars(na_stmt).all():
            na.responsible_user_id = handoff_id
            na.updated_at = now

        al_stmt = select(OpportunityAlert).where(
            OpportunityAlert.assigned_to_user_id == user_id,
            OpportunityAlert.status.in_(OPEN_ALERT_STATUSES),
        )
        if old_department_id is not None:
            al_stmt = al_stmt.where(OpportunityAlert.department_id == old_department_id)
        for al in db.scalars(al_stmt).all():
            prev_lvl = al.current_level
            al.assigned_to_user_id = handoff_id
            if prev_lvl == UserRole.SALES_REP.value:
                al.current_level = UserRole.DEPT_MANAGER.value
            al.updated_at = now
            db.add(
                OpportunityAlertHistory(
                    alert_id=al.id,
                    event_type="reassigned_hr_event",
                    from_status=al.status,
                    to_status=al.status,
                    from_level=prev_lvl,
                    to_level=al.current_level,
                    assigned_to_user_id=handoff_id,
                    acted_by_user_id=actor.user_id,
                    note=f"Bàn giao cảnh báo Opportunity do sự kiện nhân sự ({event_type}): {reason}",
                    acted_at=now,
                )
            )

        if opps and old_dept is not None:
            notif = OpportunityAlert(
                alert_type="opp_pending_reassignment",
                dedup_key=f"opp_hr_reassign:{old_dept.id}:{user_id}:{int(now.timestamp())}",
                department_id=old_dept.id,
                group_id=old_dept.group_id,
                opportunity_id=opps[0].id if len(opps) == 1 else None,
                target_entity_id=user_id,
                title=f"Cần phân công lại {len(opps)} Opportunity tại phòng {old_dept.code}",
                message=f"Nhân sự đã thay đổi ({reason}). {len(opps)} Opportunity đang mở được giữ nguyên tại phòng {old_dept.code} chờ phân công lại.",
                current_level=UserRole.DEPT_MANAGER.value,
                assigned_to_user_id=handoff_id,
                status=AlertStatus.NEW.value,
                escalation_count=0,
                due_at=now,
                created_at=now,
                updated_at=now,
            )
            db.add(notif)
            db.flush()
            db.add(
                OpportunityAlertHistory(
                    alert_id=notif.id,
                    event_type="created",
                    to_status=AlertStatus.NEW.value,
                    to_level=UserRole.DEPT_MANAGER.value,
                    assigned_to_user_id=handoff_id,
                    acted_by_user_id=actor.user_id,
                    note=notif.message,
                    acted_at=now,
                )
            )

        return len(opps)

    def on_manager_handover(
        self,
        db: Session,
        *,
        from_user_id: UUID,
        to_user_id: UUID,
        department_id: UUID | None,
        reason: str,
        actor: AccessContext,
    ) -> int:
        stmt = select(Opportunity).where(
            Opportunity.owner_user_id == from_user_id,
            Opportunity.pipeline_stage.not_in(list(CLOSED_STAGES)),
        )
        if department_id is not None:
            stmt = stmt.where(Opportunity.department_id == department_id)
        opps = list(db.scalars(stmt).all())
        now = datetime.now(UTC)
        for opp in opps:
            prev_status = opp.assignment_status
            opp.owner_user_id = to_user_id
            opp.assignment_status = "assigned"
            opp.updated_by_user_id = actor.user_id
            opp.updated_at = now
            db.add(
                OpportunityAssignmentHistory(
                    opportunity_id=opp.id,
                    department_id=opp.department_id,
                    previous_owner_user_id=from_user_id,
                    new_owner_user_id=to_user_id,
                    previous_assignment_status=prev_status,
                    new_assignment_status="assigned",
                    event_type="manager_handover",
                    reason=reason,
                    acted_by_user_id=actor.user_id,
                    acted_at=now,
                )
            )
            AuditService.record(
                db,
                actor_user_id=actor.user_id,
                actor_role=actor.role,
                delegation_grant_id=actor.primary_delegation_grant_id,
                department_id=opp.department_id,
                module_name="02-opportunity",
                entity_type="opportunity",
                entity_id=opp.id,
                action="opportunity.manager_handover",
                before_data={"owner_user_id": str(from_user_id)},
                after_data={"owner_user_id": str(to_user_id)},
                reason=reason,
            )

        na_stmt = select(OpportunityNextAction).where(
            OpportunityNextAction.responsible_user_id == from_user_id,
            OpportunityNextAction.status.in_(
                [
                    OpportunityNextActionStatus.NOT_STARTED.value,
                    OpportunityNextActionStatus.IN_PROGRESS.value,
                ]
            ),
        )
        if department_id is not None:
            na_stmt = na_stmt.where(OpportunityNextAction.department_id == department_id)
        for na in db.scalars(na_stmt).all():
            na.responsible_user_id = to_user_id
            na.updated_at = now

        al_stmt = select(OpportunityAlert).where(
            OpportunityAlert.assigned_to_user_id == from_user_id,
            OpportunityAlert.status.in_(OPEN_ALERT_STATUSES),
        )
        if department_id is not None:
            al_stmt = al_stmt.where(OpportunityAlert.department_id == department_id)
        for al in db.scalars(al_stmt).all():
            al.assigned_to_user_id = to_user_id
            al.updated_at = now
            db.add(
                OpportunityAlertHistory(
                    alert_id=al.id,
                    event_type="reassigned_hr_event",
                    from_status=al.status,
                    to_status=al.status,
                    from_level=al.current_level,
                    to_level=al.current_level,
                    assigned_to_user_id=to_user_id,
                    acted_by_user_id=actor.user_id,
                    note=f"Bàn giao cảnh báo Opportunity cho người kế nhiệm: {reason}",
                    acted_at=now,
                )
            )
        return len(opps)

    def on_buyer_stopped(
        self,
        db: Session,
        *,
        buyer_id: UUID,
        reason: str,
        actor: AccessContext,
    ) -> int:
        """Notify Dept Manager to review/close open Opportunities when a Buyer moves to status='stopped'."""
        opps = list(
            db.scalars(
                select(Opportunity).where(
                    Opportunity.buyer_id == buyer_id,
                    Opportunity.pipeline_stage.not_in(list(CLOSED_STAGES)),
                )
            ).all()
        )
        now = datetime.now(UTC)
        for opp in opps:
            opp.is_post_dispute_locked = True
            opp.updated_by_user_id = actor.user_id
            opp.updated_at = now
            dept = db.get(Department, opp.department_id)
            mgr_id = db.scalar(
                select(User.id).where(
                    User.department_id == opp.department_id,
                    User.role == UserRole.DEPT_MANAGER.value,
                    User.is_active.is_(True),
                )
            )
            assignee = mgr_id or opp.owner_user_id or actor.user_id
            alert = OpportunityAlert(
                alert_type="opp_buyer_stopped",
                dedup_key=f"opp_buyer_stopped:{opp.id}:{int(now.timestamp())}",
                department_id=opp.department_id,
                group_id=dept.group_id if dept else None,
                opportunity_id=opp.id,
                target_entity_id=opp.id,
                title=f"Rà soát đóng Opportunity do Buyer ngừng khai thác — {opp.opportunity_code}",
                message=f"Hồ sơ Buyer đã chuyển trạng thái Ngừng khai thác ({reason}). Vui lòng Trưởng phòng xem xét xác nhận đóng Lost cho Opportunity này nếu không tiếp tục theo đuổi.",
                current_level=UserRole.DEPT_MANAGER.value,
                assigned_to_user_id=assignee,
                status=AlertStatus.NEW.value,
                escalation_count=0,
                due_at=now + timedelta(days=2),
                created_at=now,
                updated_at=now,
            )
            db.add(alert)
            db.flush()
            db.add(
                OpportunityAlertHistory(
                    alert_id=alert.id,
                    event_type="created",
                    to_status=AlertStatus.NEW.value,
                    to_level=UserRole.DEPT_MANAGER.value,
                    assigned_to_user_id=assignee,
                    acted_by_user_id=actor.user_id,
                    note=alert.message,
                    acted_at=now,
                )
            )
            AuditService.record(
                db,
                actor_user_id=actor.user_id,
                actor_role=actor.role,
                delegation_grant_id=actor.primary_delegation_grant_id,
                department_id=opp.department_id,
                module_name="02-opportunity",
                entity_type="opportunity",
                entity_id=opp.id,
                action="opportunity.locked_by_buyer_stopped",
                after_data={"is_post_dispute_locked": True},
                reason=reason,
            )
        return len(opps)

    def link_activity_to_opportunities(
        self,
        db: Session,
        *,
        activity_id: UUID,
        buyer_id: UUID,
        opportunity_ids: list[UUID],
        actor: AccessContext,
    ) -> int:
        """Decision B5: Link one Outlook email/Activity to 1 or multiple Opportunities of the same Buyer."""
        now = datetime.now(UTC)
        linked = 0
        for opp_id in dict.fromkeys(opportunity_ids):
            opp = db.get(Opportunity, opp_id)
            if opp is None or opp.buyer_id != buyer_id:
                continue
            if not actor.can_read_department(opp.department_id):
                continue
            existing = db.scalar(
                select(OpportunityActivityLink).where(
                    OpportunityActivityLink.opportunity_id == opp.id,
                    OpportunityActivityLink.activity_id == activity_id,
                )
            )
            if existing is None:
                db.add(
                    OpportunityActivityLink(
                        opportunity_id=opp.id,
                        activity_id=activity_id,
                        department_id=opp.department_id,
                        linked_by_user_id=actor.user_id,
                        linked_at=now,
                    )
                )
                opp.last_activity_at = now
                linked += 1
        return linked


class OpportunityPublicService:
    """Public read facade owned by 02-opportunity for cross-module composition (e.g. unified dashboard)."""

    @staticmethod
    def get_dashboard_snapshot(
        db: Session, ctx: AccessContext, role_view: str = "auto"
    ) -> dict:
        from app.modules.opportunity.analytics_service import OpportunityAnalyticsService

        return OpportunityAnalyticsService.get_dashboard(db, ctx, role_view)

    @staticmethod
    def list_due_next_actions(
        db: Session,
        ctx: AccessContext,
        *,
        due_on_or_before,
        assigned_to_me: bool = False,
    ) -> list[dict]:
        from app.modules.opportunity.engagement_service import OpportunityEngagementService

        rows = OpportunityEngagementService.list_next_actions_global(
            db,
            ctx,
            overdue_only=False,
            due_on_or_before=due_on_or_before,
            assigned_to_me=assigned_to_me,
        )
        return [r.model_dump(mode="json") for r in rows]

    @staticmethod
    def count_pending_approvals(db: Session, ctx: AccessContext) -> dict[str, int]:
        """Count pending Opportunity approvals visible to the actor (no cross-module JOINs)."""
        zero = {
            "stage_requests": 0,
            "quotations": 0,
            "priority_proposals": 0,
            "fx_rate_requests": 0,
            "total": 0,
        }
        if ctx.role in {UserRole.SALES_REP, UserRole.IT_ADMIN}:
            return zero
        if ctx.role == UserRole.DIRECTOR_ASSISTANT and not ctx.active_delegations:
            return zero

        dept_ids: frozenset[UUID] | None
        if ctx.role == UserRole.DEPT_MANAGER:
            if ctx.department_id is None:
                return zero
            dept_ids = frozenset([ctx.department_id])
        else:
            dept_ids = ctx.allowed_department_ids
            if dept_ids is not None and not dept_ids:
                return zero

        stage_stmt = select(func.count(OpportunityStageRequest.id)).where(
            OpportunityStageRequest.decision_status == "pending"
        )
        quot_stmt = select(func.count(OpportunityQuotation.id)).where(
            OpportunityQuotation.approval_status.in_(
                [
                    QuotationStatus.PENDING_DEPT_APPROVAL.value,
                    QuotationStatus.PENDING_GROUP_REVIEW.value,
                    QuotationStatus.PENDING_DIRECTOR_APPROVAL.value,
                ]
            )
        )
        prio_stmt = select(func.count(OpportunityPriorityProposal.id)).where(
            OpportunityPriorityProposal.decision_status == "pending"
        )
        fx_stmt = select(func.count(OpportunityFxRateRequest.id)).where(
            OpportunityFxRateRequest.decision_status == "pending"
        )

        if dept_ids is not None:
            stage_stmt = stage_stmt.where(OpportunityStageRequest.department_id.in_(dept_ids))
            quot_stmt = quot_stmt.where(OpportunityQuotation.department_id.in_(dept_ids))
            prio_stmt = prio_stmt.where(OpportunityPriorityProposal.department_id.in_(dept_ids))
            fx_stmt = fx_stmt.where(OpportunityFxRateRequest.department_id.in_(dept_ids))

        stage_cnt = int(db.scalar(stage_stmt) or 0)
        quot_cnt = int(db.scalar(quot_stmt) or 0)
        prio_cnt = int(db.scalar(prio_stmt) or 0)
        fx_cnt = int(db.scalar(fx_stmt) or 0)
        return {
            "stage_requests": stage_cnt,
            "quotations": quot_cnt,
            "priority_proposals": prio_cnt,
            "fx_rate_requests": fx_cnt,
            "total": stage_cnt + quot_cnt + prio_cnt + fx_cnt,
        }

    @staticmethod
    def count_open_alerts(db: Session, ctx: AccessContext) -> int:
        """Exact count of open Opportunity alerts visible to ctx (matches GET /api/v1/opportunity-alerts 1-to-1)."""
        from app.modules.opportunity.alerts_service import OpportunityAlertService

        return OpportunityAlertService.count_open_alerts(db, ctx)

    @staticmethod
    def get_primary_opportunity_ids_for_orders(
        db: Session, order_ids: list[UUID]
    ) -> dict[UUID, UUID]:
        """Return primary linked opportunity_id per order_id via OpportunityOrderLink (no cross-module JOINs)."""
        unique_ids = list(dict.fromkeys(order_ids))
        if not unique_ids:
            return {}
        rows = db.scalars(
            select(OpportunityOrderLink)
            .where(
                OpportunityOrderLink.order_id.in_(unique_ids),
                OpportunityOrderLink.is_active.is_(True),
            )
            .order_by(OpportunityOrderLink.created_at.asc())
        ).all()
        mapping: dict[UUID, UUID] = {}
        for link in rows:
            if link.order_id not in mapping:
                mapping[link.order_id] = link.opportunity_id
        return mapping
