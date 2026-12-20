"""Phase M2-7: 5 Opportunity Alert Groups, 4-Level Escalation & Department Thresholds (Section 39)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.celery_app import celery_app
from app.core.database import SessionLocal
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationAppError,
)
from app.core.timezone import business_today
from app.modules.opportunity.models import (
    Opportunity,
    OpportunityAlert,
    OpportunityAlertHistory,
    OpportunityNextAction,
    OpportunityQuotation,
    OpportunityStageRequest,
)
from app.modules.opportunity.schemas import (
    DepartmentAlertThresholdUpsert,
    OpportunityAlertStatusUpdate,
)
from app.shared.audit import AuditService
from app.shared.auth.context import AccessContext, _as_utc
from app.shared.enums import (
    AlertStatus,
    OpportunityNextActionStatus,
    OpportunityStage,
    QuotationStatus,
    UserRole,
)
from app.shared.models import Department, DepartmentAlertThreshold, SystemSetting, User

OPEN_ALERT_STATUSES = {
    AlertStatus.NEW.value,
    AlertStatus.ACCEPTED.value,
    AlertStatus.IN_PROGRESS.value,
}
ESCALATION_CHAIN = [
    UserRole.SALES_REP.value,
    UserRole.DEPT_MANAGER.value,
    UserRole.GROUP_MANAGER.value,
    UserRole.DIRECTOR.value,
]
DEPT_CONFIGURABLE_KEYS = {
    "opp.alert.no_substantive_activity_days",
    "opp.alert.stage_stalled_days",
    "opp.alert.profit_drop_pct",
    "opp.alert.profit_drop_usd",
    "opp.alert.pending_approval_days",
}
CLOSED_STAGES = {OpportunityStage.WON.value, OpportunityStage.LOST.value}


def _get_effective_int_threshold(
    db: Session, department_id: UUID | None, key: str, default: int
) -> int:
    if department_id is not None:
        dept_row = db.scalar(
            select(DepartmentAlertThreshold).where(
                DepartmentAlertThreshold.department_id == department_id,
                DepartmentAlertThreshold.setting_key == key,
            )
        )
        if dept_row and isinstance(dept_row.value_json, dict):
            try:
                return int(dept_row.value_json.get("value", default))
            except (TypeError, ValueError):
                pass
    sys_row = db.get(SystemSetting, key)
    if sys_row and isinstance(sys_row.value_json, dict):
        try:
            return int(sys_row.value_json.get("value", default))
        except (TypeError, ValueError):
            pass
    return default


def _find_user_for_level(
    db: Session,
    level: str,
    department_id: UUID | None,
    group_id: UUID | None,
) -> UUID | None:
    if level == UserRole.DEPT_MANAGER.value and department_id is not None:
        return db.scalar(
            select(User.id).where(
                User.is_active.is_(True),
                User.role == UserRole.DEPT_MANAGER.value,
                User.department_id == department_id,
            )
        )
    if level == UserRole.GROUP_MANAGER.value and group_id is not None:
        return db.scalar(
            select(User.id).where(
                User.is_active.is_(True),
                User.role == UserRole.GROUP_MANAGER.value,
                User.group_id == group_id,
            )
        )
    if level == UserRole.DIRECTOR.value:
        return db.scalar(
            select(User.id).where(
                User.is_active.is_(True),
                User.role == UserRole.DIRECTOR.value,
            )
        )
    return None


class OpportunityAlertService:
    @classmethod
    def _create_alert_if_missing(
        cls,
        db: Session,
        *,
        dedup_key: str,
        alert_type: str,
        department_id: UUID | None,
        group_id: UUID | None,
        opportunity_id: UUID | None,
        target_entity_id: UUID | None,
        title: str,
        message: str,
        level: str,
        assigned_to_user_id: UUID,
        due_at: datetime,
        now: datetime,
    ) -> bool:
        existing = db.scalar(
            select(OpportunityAlert.id).where(
                OpportunityAlert.dedup_key == dedup_key,
                OpportunityAlert.status.in_(OPEN_ALERT_STATUSES),
            )
        )
        if existing is not None:
            return False

        alert = OpportunityAlert(
            alert_type=alert_type,
            dedup_key=dedup_key,
            department_id=department_id,
            group_id=group_id,
            opportunity_id=opportunity_id,
            target_entity_id=target_entity_id,
            title=title[:255],
            message=message,
            current_level=level,
            assigned_to_user_id=assigned_to_user_id,
            status=AlertStatus.NEW.value,
            escalation_count=0,
            due_at=due_at,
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
                to_level=level,
                assigned_to_user_id=assigned_to_user_id,
                note=title,
                acted_at=now,
            )
        )
        return True

    @classmethod
    def _auto_complete_alerts_for_target(
        cls,
        db: Session,
        *,
        alert_types: set[str],
        target_entity_id: UUID,
        note: str,
        now: datetime,
    ) -> int:
        open_rows = list(
            db.scalars(
                select(OpportunityAlert).where(
                    OpportunityAlert.alert_type.in_(alert_types),
                    OpportunityAlert.target_entity_id == target_entity_id,
                    OpportunityAlert.status.in_(OPEN_ALERT_STATUSES),
                )
            ).all()
        )
        for alert in open_rows:
            prev_st = alert.status
            alert.status = AlertStatus.COMPLETED.value
            alert.resolution_reason = note
            alert.updated_at = now
            db.add(
                OpportunityAlertHistory(
                    alert_id=alert.id,
                    event_type="auto_completed",
                    from_status=prev_st,
                    to_status=alert.status,
                    from_level=alert.current_level,
                    to_level=alert.current_level,
                    assigned_to_user_id=alert.assigned_to_user_id,
                    note=note,
                    acted_at=now,
                )
            )
        return len(open_rows)

    @classmethod
    def sync_alert_for_next_action(
        cls,
        db: Session,
        na: OpportunityNextAction,
        *,
        now: datetime | None = None,
    ) -> bool:
        """Keep `opportunity_alerts` synchronized in real time with an OpportunityNextAction lifecycle."""
        ts = now or datetime.now(UTC)
        today = business_today(ts)
        remind_before_days = _get_effective_int_threshold(
            db, None, "alert.next_action_remind_before_days", 1
        )
        escalate_dept_days = _get_effective_int_threshold(
            db, None, "alert.next_action_escalate_dept_mgr_days", 2
        )

        open_na_statuses = {
            OpportunityNextActionStatus.NOT_STARTED.value,
            OpportunityNextActionStatus.IN_PROGRESS.value,
        }
        opp = db.get(Opportunity, na.opportunity_id)
        if na.status not in open_na_statuses:
            cls._auto_complete_alerts_for_target(
                db,
                alert_types={"opp_next_action_overdue", "opp_next_action_due_soon"},
                target_entity_id=na.id,
                note="Tự động đóng cảnh báo do Next Action đã hoàn thành/hủy.",
                now=ts,
            )
            return False

        if opp is None or opp.pipeline_stage in CLOSED_STAGES or opp.is_on_hold:
            cls._auto_complete_alerts_for_target(
                db,
                alert_types={"opp_next_action_overdue", "opp_next_action_due_soon"},
                target_entity_id=na.id,
                note="Tự động đóng cảnh báo do Cơ hội đã chốt Won/Lost hoặc đang Tạm hoãn.",
                now=ts,
            )
            return False

        dept = db.get(Department, opp.department_id)
        group_id = dept.group_id if dept else None

        if na.due_date < today:
            cls._auto_complete_alerts_for_target(
                db,
                alert_types={"opp_next_action_due_soon"},
                target_entity_id=na.id,
                note="Chuyển sang cảnh báo quá hạn do Next Action đã vượt ngày hạn.",
                now=ts,
            )
            return cls._create_alert_if_missing(
                db,
                dedup_key=f"opp_na_overdue:{na.id}",
                alert_type="opp_next_action_overdue",
                department_id=opp.department_id,
                group_id=group_id,
                opportunity_id=opp.id,
                target_entity_id=na.id,
                title=f"Quá hạn Next Action — {opp.opportunity_code}",
                message=f"Công việc '{na.action_description}' đã quá hạn từ {na.due_date.strftime('%d/%m/%Y')}.",
                level=UserRole.SALES_REP.value,
                assigned_to_user_id=na.responsible_user_id,
                due_at=ts + timedelta(days=escalate_dept_days),
                now=ts,
            )

        if na.due_date <= today + timedelta(days=remind_before_days):
            cls._auto_complete_alerts_for_target(
                db,
                alert_types={"opp_next_action_overdue"},
                target_entity_id=na.id,
                note="Tự động đóng cảnh báo quá hạn do Next Action đã được dời lịch sang hạn mới.",
                now=ts,
            )
            return cls._create_alert_if_missing(
                db,
                dedup_key=f"opp_na_due:{na.id}",
                alert_type="opp_next_action_due_soon",
                department_id=opp.department_id,
                group_id=group_id,
                opportunity_id=opp.id,
                target_entity_id=na.id,
                title=f"Sắp đến hạn Next Action — {opp.opportunity_code}",
                message=f"Công việc '{na.action_description}' đến hạn ngày {na.due_date.strftime('%d/%m/%Y')}.",
                level=UserRole.SALES_REP.value,
                assigned_to_user_id=na.responsible_user_id,
                due_at=ts + timedelta(days=escalate_dept_days),
                now=ts,
            )

        cls._auto_complete_alerts_for_target(
            db,
            alert_types={"opp_next_action_overdue", "opp_next_action_due_soon"},
            target_entity_id=na.id,
            note="Tự động đóng cảnh báo do Next Action đã được dời lịch sang ngày trong tương lai.",
            now=ts,
        )
        return False

    @classmethod
    def run_sweep(cls, db: Session, *, now_utc: datetime | None = None) -> dict[str, int]:
        """
        Sweep all 5 Opportunity alert groups (Section 39):
        1. No substantive activity beyond threshold (NOT reset by superficial edits!)
        2. Next Action due soon / overdue
        3. Stage stalled beyond threshold
        4. Estimated Profit drop (emitted live in ProfitService, auto-tracked here)
        5. Pending Won/Lost/On Hold / Quotation approval overdue
        """
        now = now_utc or datetime.now(UTC)
        today = business_today(now)
        remind_before_days = _get_effective_int_threshold(
            db, None, "alert.next_action_remind_before_days", 1
        )
        escalate_dept_days = _get_effective_int_threshold(
            db, None, "alert.next_action_escalate_dept_mgr_days", 2
        )
        escalate_group_days = _get_effective_int_threshold(
            db, None, "alert.dept_mgr_escalate_group_mgr_days", 5
        )
        escalate_dir_days = _get_effective_int_threshold(
            db, None, "alert.group_mgr_escalate_director_days", 7
        )

        dept_map = {d.id: d for d in db.scalars(select(Department)).all()}
        created_count = 0
        escalated_count = 0

        # Active (non-Won, non-Lost, non-On Hold) Opportunities
        active_opps = list(
            db.scalars(
                select(Opportunity).where(
                    Opportunity.pipeline_stage.not_in(list(CLOSED_STAGES)),
                    Opportunity.is_on_hold.is_(False),
                )
            ).all()
        )
        for opp in active_opps:
            dept = dept_map.get(opp.department_id)
            group_id = dept.group_id if dept else None
            assignee = opp.owner_user_id or _find_user_for_level(
                db, UserRole.DEPT_MANAGER.value, opp.department_id, group_id
            )
            if assignee is None:
                continue
            level = (
                UserRole.SALES_REP.value
                if opp.owner_user_id is not None
                else UserRole.DEPT_MANAGER.value
            )

            # Group 1: No substantive activity (based strictly on last_substantive_activity_at, NOT updated_at)
            no_act_days = _get_effective_int_threshold(
                db, opp.department_id, "opp.alert.no_substantive_activity_days", 14
            )
            ref_substantive = (
                _as_utc(opp.last_substantive_activity_at)
                if opp.last_substantive_activity_at
                else _as_utc(opp.created_at)
            )
            if (now - ref_substantive) >= timedelta(days=no_act_days):
                if cls._create_alert_if_missing(
                    db,
                    dedup_key=f"opp_no_substantive:{opp.id}",
                    alert_type="opp_no_substantive_activity",
                    department_id=opp.department_id,
                    group_id=group_id,
                    opportunity_id=opp.id,
                    target_entity_id=opp.id,
                    title=f"Opportunity không có hoạt động đáng kể — {opp.opportunity_code}",
                    message=f"Opportunity {opp.opportunity_name} đã quá {no_act_days} ngày chưa ghi nhận tương tác thực chất.",
                    level=level,
                    assigned_to_user_id=assignee,
                    due_at=now + timedelta(days=escalate_dept_days),
                    now=now,
                ):
                    created_count += 1

            # Group 3: Stage stalled too long
            stage_labels_vi = {
                "identified_need": "Đã xác định nhu cầu",
                "inquiry_rfq_received": "Đã nhận RFQ / Yêu cầu báo giá",
                "sourcing_costing": "Tìm nguồn & Tính giá",
                "quotation_sent": "Đã gửi báo giá",
                "negotiation": "Đang đàm phán",
            }
            stalled_days = _get_effective_int_threshold(
                db, opp.department_id, "opp.alert.stage_stalled_days", 21
            )
            if (now - _as_utc(opp.stage_entered_at)) >= timedelta(days=stalled_days):
                stage_lbl = stage_labels_vi.get(opp.pipeline_stage, opp.pipeline_stage)
                if cls._create_alert_if_missing(
                    db,
                    dedup_key=f"opp_stalled:{opp.id}:{opp.pipeline_stage}",
                    alert_type="opp_stage_stalled",
                    department_id=opp.department_id,
                    group_id=group_id,
                    opportunity_id=opp.id,
                    target_entity_id=opp.id,
                    title=f"Opportunity đình trệ giai đoạn — {opp.opportunity_code}",
                    message=f"Opportunity {opp.opportunity_name} đã ở giai đoạn {stage_lbl} quá {stalled_days} ngày.",
                    level=level,
                    assigned_to_user_id=assignee,
                    due_at=now + timedelta(days=escalate_dept_days),
                    now=now,
                ):
                    created_count += 1

        # Group 2: Next Action due soon / overdue
        open_nas = list(
            db.scalars(
                select(OpportunityNextAction).where(
                    OpportunityNextAction.status.in_(
                        [
                            OpportunityNextActionStatus.NOT_STARTED.value,
                            OpportunityNextActionStatus.IN_PROGRESS.value,
                        ]
                    )
                )
            ).all()
        )
        for na in open_nas:
            if cls.sync_alert_for_next_action(db, na, now=now):
                created_count += 1

        # Group 5: Pending Won/Lost/On Hold & Quotation approval overdue
        pending_reqs = list(
            db.scalars(
                select(OpportunityStageRequest).where(
                    OpportunityStageRequest.decision_status == "pending"
                )
            ).all()
        )
        for req in pending_reqs:
            pend_days = _get_effective_int_threshold(
                db, req.department_id, "opp.alert.pending_approval_days", 3
            )
            if (now - _as_utc(req.proposed_at)) >= timedelta(days=pend_days):
                opp = db.get(Opportunity, req.opportunity_id)
                dept = dept_map.get(req.department_id)
                group_id = dept.group_id if dept else None
                target_lvl = (
                    UserRole.DIRECTOR.value
                    if req.request_kind == "won_director_override"
                    else UserRole.DEPT_MANAGER.value
                )
                assignee = _find_user_for_level(db, target_lvl, req.department_id, group_id)
                if assignee and cls._create_alert_if_missing(
                    db,
                    dedup_key=f"opp_pending_req:{req.id}",
                    alert_type="opp_approval_pending_overdue",
                    department_id=req.department_id,
                    group_id=group_id,
                    opportunity_id=req.opportunity_id,
                    target_entity_id=req.id,
                    title=f"Chờ phê duyệt quá hạn ({req.request_kind}) — {opp.opportunity_code if opp else ''}",
                    message=f"Yêu cầu {req.request_kind} đã chờ phê duyệt quá {pend_days} ngày.",
                    level=target_lvl,
                    assigned_to_user_id=assignee,
                    due_at=now + timedelta(days=escalate_group_days),
                    now=now,
                ):
                    created_count += 1

        pending_quots = list(
            db.scalars(
                select(OpportunityQuotation).where(
                    OpportunityQuotation.approval_status.in_(
                        [
                            QuotationStatus.PENDING_DEPT_APPROVAL.value,
                            QuotationStatus.PENDING_GROUP_REVIEW.value,
                            QuotationStatus.PENDING_DIRECTOR_APPROVAL.value,
                        ]
                    )
                )
            ).all()
        )
        for q in pending_quots:
            pend_days = _get_effective_int_threshold(
                db, q.department_id, "opp.alert.pending_approval_days", 3
            )
            if (now - _as_utc(q.updated_at)) >= timedelta(days=pend_days):
                dept = dept_map.get(q.department_id)
                group_id = dept.group_id if dept else None
                lvl = (
                    UserRole.DEPT_MANAGER.value
                    if q.approval_status == QuotationStatus.PENDING_DEPT_APPROVAL.value
                    else (
                        UserRole.GROUP_MANAGER.value
                        if q.approval_status == QuotationStatus.PENDING_GROUP_REVIEW.value
                        else UserRole.DIRECTOR.value
                    )
                )
                assignee = _find_user_for_level(db, lvl, q.department_id, group_id)
                if assignee and cls._create_alert_if_missing(
                    db,
                    dedup_key=f"opp_pending_quot:{q.id}:{q.approval_status}",
                    alert_type="opp_approval_pending_overdue",
                    department_id=q.department_id,
                    group_id=group_id,
                    opportunity_id=q.opportunity_id,
                    target_entity_id=q.id,
                    title=f"Báo giá chờ phê duyệt quá hạn — {q.quotation_code}",
                    message=f"Báo giá {q.quotation_code} đã chờ duyệt quá {pend_days} ngày.",
                    level=lvl,
                    assigned_to_user_id=assignee,
                    due_at=now + timedelta(days=escalate_group_days),
                    now=now,
                ):
                    created_count += 1

        # Escalate overdue open alerts along 4-level chain & auto-complete resolved ones
        open_alerts = list(
            db.scalars(
                select(OpportunityAlert).where(OpportunityAlert.status.in_(OPEN_ALERT_STATUSES))
            ).all()
        )
        for alert in open_alerts:
            resolved_note: str | None = None
            if alert.alert_type in {"opp_next_action_overdue", "opp_next_action_due_soon"} and alert.target_entity_id:
                na_obj = db.get(OpportunityNextAction, alert.target_entity_id)
                if na_obj is None or na_obj.status in {
                    OpportunityNextActionStatus.COMPLETED.value,
                    OpportunityNextActionStatus.CANCELLED.value,
                }:
                    resolved_note = "Tự động đóng cảnh báo do Next Action đã hoàn thành/hủy."
                elif alert.alert_type == "opp_next_action_overdue" and na_obj.due_date >= today:
                    resolved_note = "Tự động đóng cảnh báo quá hạn do Next Action đã được dời lịch."
                elif alert.alert_type == "opp_next_action_due_soon" and na_obj.due_date > today + timedelta(
                    days=remind_before_days
                ):
                    resolved_note = "Tự động đóng cảnh báo nhắc hạn do Next Action đã được dời lịch."
                else:
                    o_na = db.get(Opportunity, na_obj.opportunity_id)
                    if o_na is not None and (o_na.pipeline_stage in CLOSED_STAGES or o_na.is_on_hold):
                        resolved_note = "Tự động đóng cảnh báo do Cơ hội đã chốt Won/Lost hoặc đang Tạm hoãn."
            elif alert.alert_type == "opp_approval_pending_overdue" and alert.target_entity_id:
                req_obj = db.get(OpportunityStageRequest, alert.target_entity_id)
                if req_obj is not None and req_obj.decision_status != "pending":
                    resolved_note = "Tự động đóng cảnh báo do yêu cầu phê duyệt đã được xử lý."
            elif alert.opportunity_id is not None:
                o_obj = db.get(Opportunity, alert.opportunity_id)
                if o_obj is not None and o_obj.pipeline_stage in CLOSED_STAGES and alert.alert_type in {
                    "opp_no_substantive_activity",
                    "opp_stage_stalled",
                }:
                    resolved_note = "Tự động đóng cảnh báo do Opportunity đã chốt Won hoặc Lost."

            if resolved_note is not None:
                prev_st = alert.status
                alert.status = AlertStatus.COMPLETED.value
                alert.resolution_reason = resolved_note
                alert.updated_at = now
                db.add(
                    OpportunityAlertHistory(
                        alert_id=alert.id,
                        event_type="auto_completed",
                        from_status=prev_st,
                        to_status=alert.status,
                        from_level=alert.current_level,
                        to_level=alert.current_level,
                        assigned_to_user_id=alert.assigned_to_user_id,
                        note=resolved_note,
                        acted_at=now,
                    )
                )
                continue

            if alert.due_at is None or _as_utc(alert.due_at) > now:
                continue
            if alert.current_level not in ESCALATION_CHAIN:
                continue
            idx = ESCALATION_CHAIN.index(alert.current_level)
            if idx >= len(ESCALATION_CHAIN) - 1:
                continue

            next_level = ESCALATION_CHAIN[idx + 1]
            next_assignee = _find_user_for_level(
                db, next_level, alert.department_id, alert.group_id
            )
            if next_assignee is None:
                continue

            prev_lvl = alert.current_level
            alert.current_level = next_level
            alert.assigned_to_user_id = next_assignee
            alert.escalation_count += 1
            next_window = (
                escalate_group_days
                if next_level == UserRole.DEPT_MANAGER.value
                else escalate_dir_days
            )
            alert.due_at = now + timedelta(days=next_window)
            alert.updated_at = now
            db.add(
                OpportunityAlertHistory(
                    alert_id=alert.id,
                    event_type="escalated",
                    from_status=alert.status,
                    to_status=alert.status,
                    from_level=prev_lvl,
                    to_level=next_level,
                    assigned_to_user_id=next_assignee,
                    note=f"Tự động chuyển cấp cảnh báo quá hạn từ {prev_lvl} lên {next_level}.",
                    acted_at=now,
                )
            )
            escalated_count += 1

        db.commit()
        return {"created_alerts": created_count, "escalated_alerts": escalated_count}

    @staticmethod
    def _can_view_alert(alert: OpportunityAlert, ctx: AccessContext) -> bool:
        return (
            ctx.role == UserRole.DIRECTOR
            or (
                ctx.role == UserRole.DIRECTOR_ASSISTANT
                and bool(ctx.active_delegations)
                and ctx.allowed_department_ids is None
            )
            or (
                ctx.role == UserRole.DIRECTOR_ASSISTANT
                and bool(ctx.active_delegations)
                and ctx.allowed_department_ids is not None
                and alert.department_id is not None
                and alert.department_id in ctx.allowed_department_ids
            )
            or (
                ctx.role == UserRole.SALES_REP
                and ctx.department_id is not None
                and alert.department_id == ctx.department_id
                and alert.assigned_to_user_id == ctx.user_id
            )
            or (
                ctx.role == UserRole.DEPT_MANAGER
                and ctx.department_id is not None
                and alert.department_id == ctx.department_id
            )
            or (
                ctx.role == UserRole.GROUP_MANAGER
                and ctx.group_id is not None
                and (alert.group_id == ctx.group_id or alert.assigned_to_user_id == ctx.user_id)
            )
        )

    @classmethod
    def _can_update_alert(cls, alert: OpportunityAlert, ctx: AccessContext) -> bool:
        """
        Strict Section XXI / Section 39 rule (including Director):
        Only the user currently assigned at the alert's active escalation level may update its status.
        """
        if not cls._can_view_alert(alert, ctx):
            return False
        if alert.assigned_to_user_id == ctx.user_id:
            return True
        if (
            ctx.role == UserRole.DIRECTOR_ASSISTANT
            and alert.current_level == UserRole.DIRECTOR.value
            and ctx.has_director_authority(alert.department_id)
        ):
            return True
        return False

    @classmethod
    def _build_scoped_alerts_stmt(
        cls,
        ctx: AccessContext,
        *,
        with_history: bool = False,
        status_filter: str | None = None,
        statuses_in: set[str] | None = None,
        alert_type: str | None = None,
        assigned_to_me: bool = False,
    ):
        if ctx.role == UserRole.IT_ADMIN:
            raise ForbiddenError("FORBIDDEN_IT_ALERTS", "IT không xử lý cảnh báo kinh doanh.")
        if ctx.role == UserRole.DIRECTOR_ASSISTANT and not ctx.active_delegations:
            raise ForbiddenError("FORBIDDEN_NO_ACTIVE_DELEGATION", "Cần quyết định ủy quyền từ Giám đốc.")

        stmt = select(OpportunityAlert)
        if with_history:
            stmt = stmt.options(selectinload(OpportunityAlert.history))

        if ctx.role == UserRole.SALES_REP:
            if ctx.department_id is None:
                return None
            stmt = stmt.where(
                OpportunityAlert.department_id == ctx.department_id,
                OpportunityAlert.assigned_to_user_id == ctx.user_id,
            )
        elif ctx.role == UserRole.DEPT_MANAGER:
            if ctx.department_id is None:
                return None
            stmt = stmt.where(OpportunityAlert.department_id == ctx.department_id)
        elif ctx.role == UserRole.GROUP_MANAGER:
            if ctx.group_id is None:
                return None
            stmt = stmt.where(
                (OpportunityAlert.group_id == ctx.group_id)
                | (OpportunityAlert.assigned_to_user_id == ctx.user_id)
            )
        elif ctx.allowed_department_ids is not None:
            if not ctx.allowed_department_ids:
                return None
            stmt = stmt.where(OpportunityAlert.department_id.in_(ctx.allowed_department_ids))

        if assigned_to_me:
            if ctx.role == UserRole.DIRECTOR_ASSISTANT:
                if ctx.has_director_authority():
                    stmt = stmt.where(
                        (OpportunityAlert.assigned_to_user_id == ctx.user_id)
                        | (OpportunityAlert.current_level == UserRole.DIRECTOR.value)
                    )
                else:
                    stmt = stmt.where(OpportunityAlert.assigned_to_user_id == ctx.user_id)
            else:
                stmt = stmt.where(OpportunityAlert.assigned_to_user_id == ctx.user_id)

        if status_filter:
            stmt = stmt.where(OpportunityAlert.status == status_filter)
        if statuses_in is not None:
            stmt = stmt.where(OpportunityAlert.status.in_(statuses_in))
        if alert_type:
            stmt = stmt.where(OpportunityAlert.alert_type == alert_type)
        return stmt

    @classmethod
    def count_open_alerts(cls, db: Session, ctx: AccessContext) -> int:
        if ctx.role == UserRole.IT_ADMIN:
            return 0
        if ctx.role == UserRole.DIRECTOR_ASSISTANT and not ctx.active_delegations:
            return 0
        stmt = cls._build_scoped_alerts_stmt(
            ctx, statuses_in=OPEN_ALERT_STATUSES, assigned_to_me=True
        )
        if stmt is None:
            return 0
        return int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)

    @classmethod
    def list_alerts(
        cls,
        db: Session,
        ctx: AccessContext,
        *,
        status_filter: str | None = None,
        alert_type: str | None = None,
        assigned_to_me: bool = False,
    ) -> list[dict[str, Any]]:
        stmt = cls._build_scoped_alerts_stmt(
            ctx,
            with_history=True,
            status_filter=status_filter,
            alert_type=alert_type,
            assigned_to_me=assigned_to_me,
        )
        if stmt is None:
            return []

        rows = list(db.scalars(stmt.order_by(OpportunityAlert.updated_at.desc())).all())
        opp_ids = {r.opportunity_id for r in rows if r.opportunity_id is not None}
        opps = (
            {o.id: o for o in db.scalars(select(Opportunity).where(Opportunity.id.in_(opp_ids))).all()}
            if opp_ids
            else {}
        )
        user_ids = {r.assigned_to_user_id for r in rows}
        users = (
            {u.id: u.full_name for u in db.scalars(select(User).where(User.id.in_(user_ids))).all()}
            if user_ids
            else {}
        )
        return [
            {
                "id": str(r.id),
                "alert_type": r.alert_type,
                "department_id": str(r.department_id) if r.department_id else None,
                "opportunity_id": str(r.opportunity_id) if r.opportunity_id else None,
                "opportunity_code": (
                    opps[r.opportunity_id].opportunity_code if r.opportunity_id in opps else None
                ),
                "opportunity_name": (
                    opps[r.opportunity_id].opportunity_name if r.opportunity_id in opps else None
                ),
                "title": r.title,
                "message": r.message,
                "current_level": r.current_level,
                "assigned_to_user_id": str(r.assigned_to_user_id),
                "assigned_to_name": users.get(r.assigned_to_user_id),
                "can_update_status": cls._can_update_alert(r, ctx),
                "status": r.status,
                "resolution_reason": r.resolution_reason,
                "escalation_count": r.escalation_count,
                "due_at": r.due_at.isoformat().replace("+00:00", "Z") if r.due_at else None,
                "created_at": r.created_at.isoformat().replace("+00:00", "Z"),
                "updated_at": r.updated_at.isoformat().replace("+00:00", "Z"),
            }
            for r in rows
        ]

    @classmethod
    def update_alert_status(
        cls,
        db: Session,
        alert_id: UUID,
        ctx: AccessContext,
        payload: OpportunityAlertStatusUpdate,
    ) -> dict[str, Any]:
        if ctx.role == UserRole.IT_ADMIN:
            raise ForbiddenError("FORBIDDEN_IT_ALERTS", "IT không xử lý cảnh báo kinh doanh.")
        alert = db.get(OpportunityAlert, alert_id)
        if alert is None or not cls._can_view_alert(alert, ctx):
            raise NotFoundError("ALERT_NOT_FOUND", "Không tìm thấy cảnh báo.")

        if not cls._can_update_alert(alert, ctx):
            if ctx.role == UserRole.DIRECTOR_ASSISTANT and ctx.active_delegations:
                raise ForbiddenError(
                    "FORBIDDEN_ALERT_ACTION",
                    "Quyền ủy quyền hiện tại không cho phép xử lý cảnh báo này.",
                )
            raise ForbiddenError(
                "FORBIDDEN_ALERT_NOT_ASSIGNED_TO_YOU",
                "Cảnh báo này đang thuộc thẩm quyền xử lý của cấp khác (người nhận hiện tại); bạn chỉ có quyền theo dõi giám sát.",
            )

        if alert.status in {
            AlertStatus.COMPLETED.value,
            AlertStatus.NO_ACTION_REQUIRED.value,
        }:
            raise ConflictError(
                "ALERT_ALREADY_CLOSED",
                "Cảnh báo đã đóng (Hoàn thành / Không cần xử lý) và bị khóa chuyển trạng thái tiếp theo.",
            )
        if payload.status == AlertStatus.NO_ACTION_REQUIRED:
            if ctx.role == UserRole.SALES_REP:
                raise ForbiddenError(
                    "FORBIDDEN_NO_ACTION_REQUIRED_ROLE",
                    "Chỉ từ cấp Trưởng phòng trở lên mới được xác nhận trạng thái Không cần xử lý trên cảnh báo.",
                )
            if not (payload.resolution_reason or "").strip():
                raise ValidationAppError(
                    "REASON_REQUIRED_FOR_NO_ACTION",
                    "Khi chọn trạng thái Không cần xử lý, bắt buộc nhập lý do cụ thể.",
                )
        if alert.status == payload.status.value:
            raise ConflictError("ALERT_STATUS_UNCHANGED", "Cảnh báo hiện đã ở trạng thái này.")

        now = datetime.now(UTC)
        prev_st = alert.status
        alert.status = payload.status.value
        if payload.resolution_reason and payload.resolution_reason.strip():
            alert.resolution_reason = payload.resolution_reason.strip()
        alert.updated_at = now
        db.add(
            OpportunityAlertHistory(
                alert_id=alert.id,
                event_type="status_changed",
                from_status=prev_st,
                to_status=alert.status,
                from_level=alert.current_level,
                to_level=alert.current_level,
                assigned_to_user_id=alert.assigned_to_user_id,
                acted_by_user_id=ctx.user_id,
                note=alert.resolution_reason,
                acted_at=now,
            )
        )
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=alert.department_id,
            module_name="02-opportunity",
            entity_type="opportunity_alert",
            entity_id=alert.id,
            action="opportunity_alert.status_updated",
            before_data={"status": prev_st},
            after_data={"status": alert.status},
            reason=alert.resolution_reason,
        )
        db.commit()
        return {
            "id": str(alert.id),
            "status": alert.status,
            "resolution_reason": alert.resolution_reason,
            "updated_at": alert.updated_at.isoformat().replace("+00:00", "Z"),
        }

    @classmethod
    def get_alert_history(
        cls, db: Session, alert_id: UUID, ctx: AccessContext
    ) -> list[dict[str, Any]]:
        if ctx.role == UserRole.IT_ADMIN:
            raise ForbiddenError("FORBIDDEN_IT_ALERTS", "IT không xử lý cảnh báo kinh doanh.")
        if ctx.role == UserRole.DIRECTOR_ASSISTANT and not ctx.active_delegations:
            raise ForbiddenError(
                "FORBIDDEN_NO_ACTIVE_DELEGATION", "Cần quyết định ủy quyền từ Giám đốc."
            )

        alert = db.get(OpportunityAlert, alert_id)
        if alert is None:
            raise NotFoundError("ALERT_NOT_FOUND", "Không tìm thấy cảnh báo.")

        can_view = (
            ctx.role == UserRole.DIRECTOR
            or (ctx.role == UserRole.DIRECTOR_ASSISTANT and ctx.allowed_department_ids is None)
            or (
                ctx.role == UserRole.DIRECTOR_ASSISTANT
                and ctx.allowed_department_ids is not None
                and alert.department_id is not None
                and alert.department_id in ctx.allowed_department_ids
            )
            or (
                ctx.role == UserRole.SALES_REP
                and ctx.department_id is not None
                and alert.department_id == ctx.department_id
                and alert.assigned_to_user_id == ctx.user_id
            )
            or (
                ctx.role == UserRole.DEPT_MANAGER
                and ctx.department_id is not None
                and alert.department_id == ctx.department_id
            )
            or (
                ctx.role == UserRole.GROUP_MANAGER
                and ctx.group_id is not None
                and (alert.group_id == ctx.group_id or alert.assigned_to_user_id == ctx.user_id)
            )
        )
        if not can_view:
            raise NotFoundError("ALERT_NOT_FOUND", "Không tìm thấy cảnh báo.")

        rows = list(
            db.scalars(
                select(OpportunityAlertHistory)
                .where(OpportunityAlertHistory.alert_id == alert.id)
                .order_by(OpportunityAlertHistory.acted_at.desc())
            ).all()
        )
        user_ids = {
            uid
            for r in rows
            for uid in (r.assigned_to_user_id, r.acted_by_user_id)
            if uid is not None
        }
        users = (
            {u.id: u.full_name for u in db.scalars(select(User).where(User.id.in_(user_ids))).all()}
            if user_ids
            else {}
        )
        return [
            {
                "id": str(h.id),
                "event_type": h.event_type,
                "from_status": h.from_status,
                "to_status": h.to_status,
                "from_level": h.from_level,
                "to_level": h.to_level,
                "assigned_to_user_id": str(h.assigned_to_user_id)
                if h.assigned_to_user_id
                else None,
                "assigned_to_name": (
                    users.get(h.assigned_to_user_id) if h.assigned_to_user_id else None
                ),
                "acted_by_user_id": str(h.acted_by_user_id) if h.acted_by_user_id else None,
                "acted_by_name": users.get(h.acted_by_user_id) if h.acted_by_user_id else None,
                "note": h.note,
                "acted_at": h.acted_at.isoformat().replace("+00:00", "Z"),
            }
            for h in rows
        ]

    # ---------------- Department Alert Threshold Customization within Director min-max (Section 39) ----------------

    @classmethod
    def list_department_thresholds(
        cls, db: Session, ctx: AccessContext, *, department_id: UUID | None = None
    ) -> list[dict[str, Any]]:
        if ctx.role == UserRole.IT_ADMIN:
            raise ForbiddenError(
                "FORBIDDEN_IT_BUSINESS_ACCESS",
                "Bộ phận IT không có quyền truy cập cấu hình ngưỡng cảnh báo kinh doanh cấp phòng.",
            )
        if ctx.role == UserRole.SALES_REP:
            raise ForbiddenError("FORBIDDEN_THRESHOLDS", "Nhân viên không quản lý cấu hình ngưỡng cảnh báo.")
        target_dept_id = department_id or ctx.department_id
        if ctx.role == UserRole.DEPT_MANAGER:
            target_dept_id = ctx.department_id
        elif (
            target_dept_id is not None
            and not ctx.can_read_department(target_dept_id)
        ):
            raise ForbiddenError("FORBIDDEN_CROSS_DEPT_THRESHOLDS", "Không có quyền xem ngưỡng của phòng khác.")

        overrides: dict[str, DepartmentAlertThreshold] = {}
        if target_dept_id is not None:
            overrides = {
                r.setting_key: r
                for r in db.scalars(
                    select(DepartmentAlertThreshold).where(
                        DepartmentAlertThreshold.department_id == target_dept_id
                    )
                ).all()
            }

        out: list[dict[str, Any]] = []
        for key in sorted(DEPT_CONFIGURABLE_KEYS):
            sys_row = db.get(SystemSetting, key)
            sys_json = sys_row.value_json if (sys_row and isinstance(sys_row.value_json, dict)) else {}
            ov = overrides.get(key)
            out.append(
                {
                    "setting_key": key,
                    "description": sys_row.description if sys_row else key,
                    "default_value": sys_json.get("value"),
                    "min_value": sys_json.get("min"),
                    "max_value": sys_json.get("max"),
                    "department_value": ov.value_json.get("value") if ov else None,
                    "effective_value": ov.value_json.get("value") if ov else sys_json.get("value"),
                }
            )
        return out

    @classmethod
    def upsert_department_threshold(
        cls,
        db: Session,
        ctx: AccessContext,
        payload: DepartmentAlertThresholdUpsert,
        *,
        department_id: UUID | None = None,
    ) -> dict[str, Any]:
        """Section 39: Dept Manager adjusts thresholds STRICTLY within Director-configured min-max bounds."""
        if ctx.role == UserRole.IT_ADMIN:
            raise ForbiddenError(
                "FORBIDDEN_IT_BUSINESS_ACCESS",
                "Bộ phận IT không có quyền tùy chỉnh ngưỡng cảnh báo kinh doanh cấp phòng.",
            )
        if ctx.role == UserRole.DEPT_MANAGER:
            if ctx.department_id is None:
                raise ForbiddenError("NO_DEPARTMENT", "Tài khoản chưa gắn phòng kinh doanh.")
            target_dept_id = ctx.department_id
        elif ctx.has_director_authority():
            target_dept_id = department_id or ctx.department_id
            if target_dept_id is None:
                raise ValidationAppError("DEPARTMENT_REQUIRED", "Bắt buộc chọn department_id.")
        else:
            raise ForbiddenError(
                "FORBIDDEN_UPDATE_DEPT_THRESHOLD",
                "Chỉ Trưởng phòng (trong phạm vi phòng mình) hoặc Giám đốc được tùy chỉnh ngưỡng cảnh báo cấp phòng.",
            )

        key = payload.setting_key.strip()
        if key not in DEPT_CONFIGURABLE_KEYS:
            raise ValidationAppError(
                "INVALID_THRESHOLD_KEY",
                f"Khóa '{key}' không thuộc nhóm ngưỡng cảnh báo cho phép tùy chỉnh theo phòng.",
            )

        sys_row = db.get(SystemSetting, key)
        if sys_row is None or not isinstance(sys_row.value_json, dict):
            raise ValidationAppError("MISSING_SYSTEM_BOUNDS", "Chưa có giới hạn min–max từ Giám đốc.")

        try:
            num_val = Decimal(str(payload.value))
            min_val = Decimal(str(sys_row.value_json.get("min")))
            max_val = Decimal(str(sys_row.value_json.get("max")))
        except Exception as exc:
            raise ValidationAppError("INVALID_THRESHOLD_VALUE", "Giá trị ngưỡng không hợp lệ.") from exc

        if num_val < min_val or num_val > max_val:
            raise ValidationAppError(
                "THRESHOLD_OUT_OF_DIRECTOR_BOUNDS",
                f"Giá trị ngưỡng '{key}' phải nằm trong giới hạn cho phép của Giám đốc từ {min_val} đến {max_val} (Mục 39).",
            )

        is_int_key = key.endswith("_days")
        stored_val: Any = int(num_val) if is_int_key else format(num_val, "f")

        now = datetime.now(UTC)
        existing = db.scalar(
            select(DepartmentAlertThreshold).where(
                DepartmentAlertThreshold.department_id == target_dept_id,
                DepartmentAlertThreshold.setting_key == key,
            )
        )
        before = existing.value_json if existing else None
        if existing is None:
            existing = DepartmentAlertThreshold(
                department_id=target_dept_id,
                setting_key=key,
                value_json={"value": stored_val},
                updated_by_user_id=ctx.user_id,
                updated_at=now,
            )
            db.add(existing)
        else:
            existing.value_json = {"value": stored_val}
            existing.updated_by_user_id = ctx.user_id
            existing.updated_at = now

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=target_dept_id,
            module_name="02-opportunity",
            entity_type="department_alert_threshold",
            action="department_alert_threshold.updated",
            before_data={"key": key, "value": before},
            after_data={"key": key, "value": existing.value_json},
            reason=payload.reason.strip(),
        )
        db.commit()
        return {
            "department_id": str(target_dept_id),
            "setting_key": key,
            "value": stored_val,
            "min_value": str(min_val),
            "max_value": str(max_val),
        }


@celery_app.task(name="opportunity.run_alert_escalation_sweep")
def run_opportunity_alert_escalation_sweep_task() -> dict[str, int]:
    with SessionLocal() as db:
        return OpportunityAlertService.run_sweep(db)
