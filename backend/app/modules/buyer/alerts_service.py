"""Phase 6: Governance Alerts & 4-Level Escalation Engine (Section XXI)."""

from datetime import UTC, datetime, timedelta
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
from app.modules.buyer.models import (
    Alert,
    AlertHistory,
    Buyer,
    BuyerDuplicateFlag,
    BuyerNextAction,
)
from app.modules.buyer.ports import get_order_history_read_port
from app.shared.audit import AuditService
from app.shared.auth.context import AccessContext, _as_utc
from app.shared.enums import AlertStatus, DelegationStatus, UserRole
from app.shared.models import DelegationGrant, Department, SystemSetting, User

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


def _get_int_setting(db: Session, key: str, default: int) -> int:
    row = db.get(SystemSetting, key)
    if row and isinstance(row.value_json, dict):
        try:
            return int(row.value_json.get("value", default))
        except (TypeError, ValueError):
            return default
    return default


def _find_user_for_level(
    db: Session,
    level: str,
    department_id: UUID | None,
    group_id: UUID | None,
) -> UUID | None:
    if level == UserRole.DEPT_MANAGER.value and department_id is not None:
        u = db.scalar(
            select(User.id).where(
                User.is_active.is_(True),
                User.role == UserRole.DEPT_MANAGER.value,
                User.department_id == department_id,
            )
        )
        return u
    if level == UserRole.GROUP_MANAGER.value and group_id is not None:
        u = db.scalar(
            select(User.id).where(
                User.is_active.is_(True),
                User.role == UserRole.GROUP_MANAGER.value,
                User.group_id == group_id,
            )
        )
        return u
    if level == UserRole.DIRECTOR.value:
        return db.scalar(
            select(User.id).where(
                User.is_active.is_(True),
                User.role == UserRole.DIRECTOR.value,
            )
        )
    return None


class AlertEscalationService:
    @classmethod
    def _create_alert_if_missing(
        cls,
        db: Session,
        *,
        dedup_key: str,
        alert_type: str,
        department_id: UUID | None,
        group_id: UUID | None,
        buyer_id: UUID | None,
        target_entity_id: UUID | None,
        title: str,
        message: str,
        level: str,
        assigned_to_user_id: UUID,
        due_at: datetime,
        now: datetime,
    ) -> bool:
        existing = db.scalar(
            select(Alert.id).where(
                Alert.dedup_key == dedup_key,
                Alert.status.in_(OPEN_ALERT_STATUSES),
            )
        )
        if existing is not None:
            return False

        alert = Alert(
            alert_type=alert_type,
            dedup_key=dedup_key,
            department_id=department_id,
            group_id=group_id,
            buyer_id=buyer_id,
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
            AlertHistory(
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
                select(Alert).where(
                    Alert.alert_type.in_(alert_types),
                    Alert.target_entity_id == target_entity_id,
                    Alert.status.in_(OPEN_ALERT_STATUSES),
                )
            ).all()
        )
        for alert in open_rows:
            prev_st = alert.status
            alert.status = AlertStatus.COMPLETED.value
            alert.resolution_reason = note
            alert.updated_at = now
            db.add(
                AlertHistory(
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
    def auto_complete_exempt_buyer_alerts(
        cls,
        db: Session,
        buyer: Buyer,
        *,
        now: datetime | None = None,
    ) -> int:
        """Immediately auto-complete open care/priority/Next Action alerts when Buyer becomes exempt (paused/stopped/special_classification)."""
        if not (
            buyer.is_merged
            or buyer.status in {"paused", "stopped"}
            or buyer.special_classification is not None
        ):
            return 0
        ts = now or datetime.now(UTC)
        note = "Tự động đóng cảnh báo do Buyer đã chuyển sang Tạm ngưng/Ngừng khai thác hoặc phân loại đặc biệt (Not Qualified / Inactive Business)."
        open_rows = list(
            db.scalars(
                select(Alert).where(
                    Alert.buyer_id == buyer.id,
                    Alert.alert_type.in_(
                        {
                            "buyer_unattended",
                            "priority_risk",
                            "next_action_overdue",
                            "next_action_due_soon",
                        }
                    ),
                    Alert.status.in_(OPEN_ALERT_STATUSES),
                )
            ).all()
        )
        for alert in open_rows:
            prev_st = alert.status
            alert.status = AlertStatus.COMPLETED.value
            alert.resolution_reason = note
            alert.updated_at = ts
            db.add(
                AlertHistory(
                    alert_id=alert.id,
                    event_type="auto_completed",
                    from_status=prev_st,
                    to_status=alert.status,
                    from_level=alert.current_level,
                    to_level=alert.current_level,
                    assigned_to_user_id=alert.assigned_to_user_id,
                    note=note,
                    acted_at=ts,
                )
            )
        return len(open_rows)

    @classmethod
    def sync_alert_for_next_action(
        cls,
        db: Session,
        na: BuyerNextAction,
        *,
        now: datetime | None = None,
    ) -> bool:
        """Keep `alerts` synchronized in real time with a BuyerNextAction lifecycle."""
        ts = now or datetime.now(UTC)
        today = business_today(ts)
        remind_before_days = _get_int_setting(db, "alert.next_action_remind_before_days", 1)
        escalate_dept_days = _get_int_setting(db, "alert.next_action_escalate_dept_mgr_days", 2)

        buyer = db.get(Buyer, na.buyer_id)
        if na.status != "pending":
            cls._auto_complete_alerts_for_target(
                db,
                alert_types={"next_action_overdue", "next_action_due_soon"},
                target_entity_id=na.id,
                note="Tự động đóng cảnh báo do Next Action đã được xử lý/hoàn thành.",
                now=ts,
            )
            return False

        if (
            buyer is None
            or buyer.is_merged
            or buyer.status in {"paused", "stopped"}
            or buyer.special_classification is not None
        ):
            cls._auto_complete_alerts_for_target(
                db,
                alert_types={"next_action_overdue", "next_action_due_soon"},
                target_entity_id=na.id,
                note="Tự động đóng cảnh báo do Buyer đã tạm ngưng/ngừng khai thác hoặc đã hợp nhất.",
                now=ts,
            )
            return False

        dept = db.get(Department, buyer.department_id)
        group_id = dept.group_id if dept else None

        if na.due_date < today:
            cls._auto_complete_alerts_for_target(
                db,
                alert_types={"next_action_due_soon"},
                target_entity_id=na.id,
                note="Chuyển sang cảnh báo quá hạn do Next Action đã vượt ngày hạn.",
                now=ts,
            )
            return cls._create_alert_if_missing(
                db,
                dedup_key=f"na_overdue:{na.id}",
                alert_type="next_action_overdue",
                department_id=buyer.department_id,
                group_id=group_id,
                buyer_id=buyer.id,
                target_entity_id=na.id,
                title=f"Quá hạn Next Action — {buyer.buyer_code}",
                message=f"Công việc '{na.action_description}' đã quá hạn từ {na.due_date.strftime('%d/%m/%Y')}.",
                level=UserRole.SALES_REP.value,
                assigned_to_user_id=na.assigned_user_id,
                due_at=ts + timedelta(days=escalate_dept_days),
                now=ts,
            )

        if na.due_date <= today + timedelta(days=remind_before_days):
            cls._auto_complete_alerts_for_target(
                db,
                alert_types={"next_action_overdue"},
                target_entity_id=na.id,
                note="Tự động đóng cảnh báo quá hạn do Next Action đã được dời lịch sang hạn mới.",
                now=ts,
            )
            return cls._create_alert_if_missing(
                db,
                dedup_key=f"na_due_soon:{na.id}",
                alert_type="next_action_due_soon",
                department_id=buyer.department_id,
                group_id=group_id,
                buyer_id=buyer.id,
                target_entity_id=na.id,
                title=f"Nhắc hạn Next Action — {buyer.buyer_code}",
                message=f"Công việc '{na.action_description}' đến hạn ngày {na.due_date.strftime('%d/%m/%Y')}.",
                level=UserRole.SALES_REP.value,
                assigned_to_user_id=na.assigned_user_id,
                due_at=ts + timedelta(days=escalate_dept_days),
                now=ts,
            )

        cls._auto_complete_alerts_for_target(
            db,
            alert_types={"next_action_overdue", "next_action_due_soon"},
            target_entity_id=na.id,
            note="Tự động đóng cảnh báo do Next Action đã được dời lịch sang ngày trong tương lai.",
            now=ts,
        )
        return False

    @classmethod
    def sync_alert_for_duplicate_flag(
        cls,
        db: Session,
        flg: BuyerDuplicateFlag,
        *,
        now: datetime | None = None,
    ) -> bool:
        """Keep `alerts` synchronized in real time with a BuyerDuplicateFlag lifecycle."""
        ts = now or datetime.now(UTC)
        if flg.status not in {"open", "monitoring"}:
            cls._auto_complete_alerts_for_target(
                db,
                alert_types={"duplicate_intra_dept", "duplicate_cross_dept", "duplicate_master_level"},
                target_entity_id=flg.id,
                note="Tự động đóng cảnh báo do cờ trùng lặp đã được xác minh hoặc hợp nhất.",
                now=ts,
            )
            return False

        escalate_group_days = _get_int_setting(db, "alert.dept_mgr_escalate_group_mgr_days", 5)
        escalate_dir_days = _get_int_setting(db, "alert.group_mgr_escalate_director_days", 7)

        if flg.scope == "intra_department":
            mgr_id = _find_user_for_level(
                db, UserRole.DEPT_MANAGER.value, flg.department_a_id, flg.group_id
            )
            match_label = (
                "trùng rõ ràng" if flg.match_level == "definite" else "có khả năng trùng"
            )
            if mgr_id:
                return cls._create_alert_if_missing(
                    db,
                    dedup_key=f"dup_intra:{flg.id}",
                    alert_type="duplicate_intra_dept",
                    department_id=flg.department_a_id,
                    group_id=flg.group_id,
                    buyer_id=flg.buyer_a_id,
                    target_entity_id=flg.id,
                    title="Phát hiện Buyer trùng trong phòng",
                    message=f"Cảnh báo trùng ({match_label}) trong phòng, cần Trưởng phòng xác minh hoặc hợp nhất.",
                    level=UserRole.DEPT_MANAGER.value,
                    assigned_to_user_id=mgr_id,
                    due_at=ts + timedelta(days=escalate_group_days),
                    now=ts,
                )
        elif flg.scope == "cross_department_same_group":
            gm_id = _find_user_for_level(
                db, UserRole.GROUP_MANAGER.value, None, flg.group_id
            )
            if gm_id:
                return cls._create_alert_if_missing(
                    db,
                    dedup_key=f"dup_cross:{flg.id}",
                    alert_type="duplicate_cross_dept",
                    department_id=None,
                    group_id=flg.group_id,
                    buyer_id=flg.buyer_a_id,
                    target_entity_id=flg.id,
                    title="Quan sát Buyer trùng giữa các phòng trong nhóm",
                    message="Phát hiện 2 phòng trong nhóm đang cùng quản lý hồ sơ trùng (chỉ quan sát có hệ thống; nếu phát sinh tranh chấp xử lý nội bộ offline).",
                    level=UserRole.GROUP_MANAGER.value,
                    assigned_to_user_id=gm_id,
                    due_at=ts + timedelta(days=escalate_dir_days),
                    now=ts,
                )
        elif flg.scope == "master_level":
            dir_id = _find_user_for_level(db, UserRole.DIRECTOR.value, None, None)
            if dir_id:
                return cls._create_alert_if_missing(
                    db,
                    dedup_key=f"dup_master:{flg.id}",
                    alert_type="duplicate_master_level",
                    department_id=None,
                    group_id=None,
                    buyer_id=None,
                    target_entity_id=flg.id,
                    title="Nghi trùng pháp nhân tầng Master Buyer",
                    message="Phát hiện cặp Master Buyer có tên gần giống tại cùng quốc gia; cần Giám đốc rà soát xác minh hoặc hợp nhất tầng Master.",
                    level=UserRole.DIRECTOR.value,
                    assigned_to_user_id=dir_id,
                    due_at=ts + timedelta(days=escalate_dir_days),
                    now=ts,
                )
        elif flg.scope == "cross_group":
            dir_id = _find_user_for_level(db, UserRole.DIRECTOR.value, None, None)
            if dir_id:
                return cls._create_alert_if_missing(
                    db,
                    dedup_key=f"dup_cross_group:{flg.id}",
                    alert_type="duplicate_cross_dept",
                    department_id=None,
                    group_id=None,
                    buyer_id=flg.buyer_a_id,
                    target_entity_id=flg.id,
                    title="Quan sát Buyer trùng liên nhóm (Nhóm A – B)",
                    message="Phát hiện Buyer trùng giữa hai nhóm kinh doanh (chỉ quan sát có hệ thống; nếu phát sinh tranh chấp xử lý nội bộ offline).",
                    level=UserRole.DIRECTOR.value,
                    assigned_to_user_id=dir_id,
                    due_at=ts + timedelta(days=escalate_dir_days),
                    now=ts,
                )
        return False

    @classmethod
    def run_sweep(cls, db: Session, *, now_utc: datetime | None = None) -> dict[str, int]:
        """
        Generates governance alerts & escalates overdue open alerts along:
        sales_rep -> dept_manager -> group_manager -> director.
        CRITICAL (Rule XXI): Alerts NEVER auto-change Buyer ownership or management rights.
        """
        now = now_utc or datetime.now(UTC)
        today = business_today(now)

        remind_before_days = _get_int_setting(db, "alert.next_action_remind_before_days", 1)
        escalate_dept_days = _get_int_setting(db, "alert.next_action_escalate_dept_mgr_days", 2)
        escalate_group_days = _get_int_setting(db, "alert.dept_mgr_escalate_group_mgr_days", 5)
        escalate_dir_days = _get_int_setting(db, "alert.group_mgr_escalate_director_days", 7)
        unattended_days = _get_int_setting(db, "alert.unattended_buyer_days", 7)
        priority_risk_days = _get_int_setting(db, "alert.priority_risk_no_substantive_days", 30)
        churn_risk_days = _get_int_setting(db, "alert.churn_risk_no_order_days", 180)

        dept_map = {d.id: d for d in db.scalars(select(Department)).all()}
        created_count = 0
        escalated_count = 0
        expired_grants = 0

        # 0. Sync expired delegation grants
        active_grants = db.scalars(
            select(DelegationGrant).where(DelegationGrant.status == DelegationStatus.ACTIVE.value)
        ).all()
        for grant in active_grants:
            if _as_utc(grant.expires_at) <= now:
                grant.status = DelegationStatus.EXPIRED.value
                grant.updated_at = now
                expired_grants += 1

        # 1. Next Action due soon / overdue alerts (skipping paused/stopped/special Buyers)
        pending_nas = db.scalars(
            select(BuyerNextAction).where(BuyerNextAction.status == "pending")
        ).all()
        for na in pending_nas:
            if cls.sync_alert_for_next_action(db, na, now=now):
                created_count += 1

        # 2. Unattended Buyers & Priority Risk Buyers
        active_buyers = db.scalars(
            select(Buyer).where(
                Buyer.is_merged.is_(False),
                Buyer.status.not_in(["paused", "stopped"]),
                Buyer.special_classification.is_(None),
            )
        ).all()
        for buyer in active_buyers:
            dept = dept_map.get(buyer.department_id)
            group_id = dept.group_id if dept else None
            assignee = buyer.owner_user_id or _find_user_for_level(
                db, UserRole.DEPT_MANAGER.value, buyer.department_id, group_id
            )
            if assignee is None:
                continue
            level = (
                UserRole.SALES_REP.value
                if buyer.owner_user_id is not None
                else UserRole.DEPT_MANAGER.value
            )

            created_utc = _as_utc(buyer.created_at)
            if buyer.last_interaction_at is None and (now - created_utc) >= timedelta(days=unattended_days):
                if cls._create_alert_if_missing(
                    db,
                    dedup_key=f"buyer_unattended:{buyer.id}",
                    alert_type="buyer_unattended",
                    department_id=buyer.department_id,
                    group_id=group_id,
                    buyer_id=buyer.id,
                    target_entity_id=buyer.id,
                    title=f"Buyer chưa được chăm sóc — {buyer.buyer_code}",
                    message=f"Buyer {buyer.display_name} đã tạo quá {unattended_days} ngày chưa ghi nhận tương tác.",
                    level=level,
                    assigned_to_user_id=assignee,
                    due_at=now + timedelta(days=escalate_dept_days),
                    now=now,
                ):
                    created_count += 1

            ref_substantive = (
                _as_utc(buyer.last_substantive_interaction_at)
                if buyer.last_substantive_interaction_at
                else created_utc
            )
            if buyer.owner_user_id is not None and (now - ref_substantive) >= timedelta(days=priority_risk_days):
                if cls._create_alert_if_missing(
                    db,
                    dedup_key=f"priority_risk:{buyer.id}",
                    alert_type="priority_risk",
                    department_id=buyer.department_id,
                    group_id=group_id,
                    buyer_id=buyer.id,
                    target_entity_id=buyer.id,
                    title=f"Nguy cơ mất quyền ưu tiên khai thác — {buyer.buyer_code}",
                    message=f"Quá {priority_risk_days} ngày chưa có tương tác thực chất với {buyer.display_name}.",
                    level=UserRole.SALES_REP.value,
                    assigned_to_user_id=buyer.owner_user_id,
                    due_at=now + timedelta(days=escalate_dept_days),
                    now=now,
                ):
                    created_count += 1

        # 3. Churn Risk Alerts (from Module 5 Read Port — never concludes Buyer is lost!)
        order_port = get_order_history_read_port()
        for cand in order_port.get_churn_risk_candidates(churn_risk_days, None):
            buyer = db.get(Buyer, cand.buyer_id)
            if buyer is None or buyer.is_merged:
                continue
            dept = dept_map.get(buyer.department_id)
            group_id = dept.group_id if dept else None
            assignee = buyer.owner_user_id or _find_user_for_level(
                db, UserRole.DEPT_MANAGER.value, buyer.department_id, group_id
            )
            if assignee is None:
                continue
            if cls._create_alert_if_missing(
                db,
                dedup_key=f"churn_risk:{buyer.id}:{cand.last_order_date.isoformat()}",
                alert_type="churn_risk",
                department_id=buyer.department_id,
                group_id=group_id,
                buyer_id=buyer.id,
                target_entity_id=buyer.id,
                title=f"Nguy cơ mất giao dịch — {buyer.buyer_code}",
                message=f"Đã {cand.days_since_last_order} ngày kể từ đơn hàng thành công gần nhất ({cand.last_order_date.strftime('%d/%m/%Y')}). Cần xem xét kế hoạch phát triển lại.",
                level=UserRole.SALES_REP.value if buyer.owner_user_id else UserRole.DEPT_MANAGER.value,
                assigned_to_user_id=assignee,
                due_at=now + timedelta(days=escalate_dept_days),
                now=now,
            ):
                created_count += 1

        # 4. Open Duplicate Alerts (intra-dept review + cross-dept systematic observation)
        dup_flags = db.scalars(
            select(BuyerDuplicateFlag).where(BuyerDuplicateFlag.status.in_(["open", "monitoring"]))
        ).all()
        for flg in dup_flags:
            if cls.sync_alert_for_duplicate_flag(db, flg, now=now):
                created_count += 1

        # 5. Escalate overdue open alerts up the 4-level chain (BUG-15: auto-complete if underlying issue resolved)
        open_alerts = db.scalars(
            select(Alert).where(Alert.status.in_(OPEN_ALERT_STATUSES))
        ).all()
        for alert in open_alerts:
            resolved_note: str | None = None
            if alert.alert_type in {"next_action_overdue", "next_action_due_soon"} and alert.target_entity_id:
                na_obj = db.get(BuyerNextAction, alert.target_entity_id)
                if na_obj is None or na_obj.status != "pending":
                    resolved_note = "Tự động đóng cảnh báo do Next Action đã được xử lý/hoàn thành."
                elif alert.alert_type == "next_action_overdue" and na_obj.due_date >= today:
                    resolved_note = "Tự động đóng cảnh báo quá hạn do Next Action đã được dời lịch."
                elif alert.alert_type == "next_action_due_soon" and na_obj.due_date > today + timedelta(
                    days=remind_before_days
                ):
                    resolved_note = "Tự động đóng cảnh báo nhắc hạn do Next Action đã được dời lịch."
                else:
                    b_obj = db.get(Buyer, na_obj.buyer_id)
                    if b_obj is not None and (
                        b_obj.is_merged
                        or b_obj.status in {"paused", "stopped"}
                        or b_obj.special_classification is not None
                    ):
                        resolved_note = "Tự động đóng cảnh báo do Buyer đã tạm ngưng/ngừng khai thác hoặc đã hợp nhất."
            elif alert.alert_type == "buyer_unattended" and alert.buyer_id:
                b_obj = db.get(Buyer, alert.buyer_id)
                if (
                    b_obj is None
                    or b_obj.is_merged
                    or b_obj.status in {"paused", "stopped"}
                    or b_obj.special_classification is not None
                    or b_obj.last_interaction_at is not None
                ):
                    resolved_note = "Tự động đóng cảnh báo do Buyer đã có tương tác chăm sóc hoặc tạm ngưng/ngừng khai thác/phân loại đặc biệt."
            elif alert.alert_type == "priority_risk" and alert.buyer_id:
                b_obj = db.get(Buyer, alert.buyer_id)
                if (
                    b_obj is None
                    or b_obj.is_merged
                    or b_obj.status in {"paused", "stopped"}
                    or b_obj.special_classification is not None
                    or (
                        b_obj.last_substantive_interaction_at is not None
                        and (now - _as_utc(b_obj.last_substantive_interaction_at)) < timedelta(days=priority_risk_days)
                    )
                ):
                    resolved_note = "Tự động đóng cảnh báo do Buyer đã có tương tác thực chất mới hoặc ngừng khai thác/phân loại đặc biệt."
            elif alert.alert_type in {"duplicate_intra_dept", "duplicate_cross_dept"} and alert.target_entity_id:
                flg_obj = db.get(BuyerDuplicateFlag, alert.target_entity_id)
                if flg_obj is None or flg_obj.status not in {"open", "monitoring"}:
                    resolved_note = "Tự động đóng cảnh báo do cờ trùng lặp đã được xử lý/hợp nhất."

            if resolved_note is not None:
                prev_st = alert.status
                alert.status = AlertStatus.COMPLETED.value
                alert.resolution_reason = resolved_note
                alert.updated_at = now
                db.add(
                    AlertHistory(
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
                continue  # Already at Director level

            next_level = ESCALATION_CHAIN[idx + 1]
            next_assignee = _find_user_for_level(
                db, next_level, alert.department_id, alert.group_id
            )
            if next_assignee is None:
                continue

            prev_level = alert.current_level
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
                AlertHistory(
                    alert_id=alert.id,
                    event_type="escalated",
                    from_status=alert.status,
                    to_status=alert.status,
                    from_level=prev_level,
                    to_level=next_level,
                    assigned_to_user_id=next_assignee,
                    note=f"Tự động chuyển cấp cảnh báo quá hạn từ {prev_level} lên {next_level} (không thay đổi quyền sở hữu Buyer).",
                    acted_at=now,
                )
            )
            escalated_count += 1

        db.commit()
        return {
            "created_alerts": created_count,
            "escalated_alerts": escalated_count,
            "expired_delegation_grants": expired_grants,
        }

    @staticmethod
    def _can_view_alert(alert: Alert, ctx: AccessContext) -> bool:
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
    def _can_update_alert(cls, alert: Alert, ctx: AccessContext) -> bool:
        """
        Strict Section XXI rule (including Director):
        Only the user currently assigned at the alert's active escalation level may update its status.
        Superiors viewing lower/higher-level alerts have read-only supervisory visibility.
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

        stmt = select(Alert)
        if with_history:
            stmt = stmt.options(selectinload(Alert.history))

        if ctx.role == UserRole.SALES_REP:
            if ctx.department_id is None:
                return None
            stmt = stmt.where(
                Alert.department_id == ctx.department_id,
                Alert.assigned_to_user_id == ctx.user_id,
            )
        elif ctx.role == UserRole.DEPT_MANAGER:
            if ctx.department_id is None:
                return None
            stmt = stmt.where(Alert.department_id == ctx.department_id)
        elif ctx.role == UserRole.GROUP_MANAGER:
            if ctx.group_id is None:
                return None
            stmt = stmt.where(
                (Alert.group_id == ctx.group_id)
                | (Alert.assigned_to_user_id == ctx.user_id)
            )
        elif ctx.allowed_department_ids is not None:
            if not ctx.allowed_department_ids:
                return None
            stmt = stmt.where(Alert.department_id.in_(ctx.allowed_department_ids))

        if assigned_to_me:
            if ctx.role == UserRole.DIRECTOR_ASSISTANT:
                if ctx.has_director_authority():
                    stmt = stmt.where(
                        (Alert.assigned_to_user_id == ctx.user_id)
                        | (Alert.current_level == UserRole.DIRECTOR.value)
                    )
                else:
                    stmt = stmt.where(Alert.assigned_to_user_id == ctx.user_id)
            else:
                stmt = stmt.where(Alert.assigned_to_user_id == ctx.user_id)

        if status_filter:
            stmt = stmt.where(Alert.status == status_filter)
        if statuses_in is not None:
            stmt = stmt.where(Alert.status.in_(statuses_in))
        if alert_type:
            stmt = stmt.where(Alert.alert_type == alert_type)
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

        rows = list(db.scalars(stmt.order_by(Alert.updated_at.desc())).all())
        buyer_ids = {r.buyer_id for r in rows if r.buyer_id is not None}
        buyers = (
            {b.id: b for b in db.scalars(select(Buyer).where(Buyer.id.in_(buyer_ids))).all()}
            if buyer_ids
            else {}
        )
        user_ids = {r.assigned_to_user_id for r in rows}
        users = (
            {u.id: u for u in db.scalars(select(User).where(User.id.in_(user_ids))).all()}
            if user_ids
            else {}
        )
        return [
            {
                "id": r.id,
                "alert_type": r.alert_type,
                "department_id": r.department_id,
                "group_id": r.group_id,
                "buyer_id": r.buyer_id,
                "buyer_code": buyers[r.buyer_id].buyer_code if r.buyer_id in buyers else None,
                "buyer_display_name": (
                    buyers[r.buyer_id].display_name if r.buyer_id in buyers else None
                ),
                "title": r.title,
                "message": r.message,
                "current_level": r.current_level,
                "assigned_to_user_id": r.assigned_to_user_id,
                "assigned_to_name": (
                    users[r.assigned_to_user_id].full_name
                    if r.assigned_to_user_id in users
                    else None
                ),
                "can_update_status": cls._can_update_alert(r, ctx),
                "status": r.status,
                "resolution_reason": r.resolution_reason,
                "escalation_count": r.escalation_count,
                "due_at": r.due_at,
                "created_at": r.created_at,
                "updated_at": r.updated_at,
            }
            for r in rows
        ]

    @classmethod
    def update_alert_status(
        cls,
        db: Session,
        alert_id: UUID,
        ctx: AccessContext,
        *,
        new_status: AlertStatus,
        resolution_reason: str | None = None,
    ) -> dict[str, Any]:
        if ctx.role == UserRole.IT_ADMIN:
            raise ForbiddenError("FORBIDDEN_IT_ALERTS", "IT không xử lý cảnh báo kinh doanh.")

        alert = db.get(Alert, alert_id)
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
                code="ALERT_ALREADY_CLOSED",
                message="Cảnh báo đã đóng (Hoàn thành / Không cần xử lý) và bị khóa chuyển trạng thái tiếp theo.",
            )

        if new_status == AlertStatus.NO_ACTION_REQUIRED:
            if ctx.role == UserRole.SALES_REP:
                raise ForbiddenError(
                    code="FORBIDDEN_NO_ACTION_REQUIRED_ROLE",
                    message="Chỉ từ cấp Trưởng phòng trở lên mới được xác nhận trạng thái Không cần xử lý trên cảnh báo.",
                )
            if not (resolution_reason or "").strip():
                raise ValidationAppError(
                    code="REASON_REQUIRED_FOR_NO_ACTION",
                    message="Khi chọn trạng thái Không cần xử lý, bắt buộc ghi lý do cụ thể.",
                )

        if alert.status == new_status.value:
            raise ConflictError("ALERT_STATUS_UNCHANGED", "Cảnh báo hiện đã ở trạng thái này.")

        now = datetime.now(UTC)
        prev_status = alert.status
        alert.status = new_status.value
        if resolution_reason and resolution_reason.strip():
            alert.resolution_reason = resolution_reason.strip()
        alert.updated_at = now

        db.add(
            AlertHistory(
                alert_id=alert.id,
                event_type="status_changed",
                from_status=prev_status,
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
            module_name="01-buyer",
            entity_type="alert",
            entity_id=alert.id,
            action="alert.status_updated",
            before_data={"status": prev_status},
            after_data={"status": alert.status},
            reason=alert.resolution_reason,
        )
        db.commit()
        return {
            "id": alert.id,
            "status": alert.status,
            "current_level": alert.current_level,
            "resolution_reason": alert.resolution_reason,
            "escalation_count": alert.escalation_count,
            "updated_at": alert.updated_at,
        }

    @classmethod
    def get_alert_history(cls, db: Session, alert_id: UUID, ctx: AccessContext) -> list[dict[str, Any]]:
        if ctx.role == UserRole.IT_ADMIN:
            raise ForbiddenError("FORBIDDEN_IT_ALERTS", "IT không xử lý cảnh báo kinh doanh.")
        if ctx.role == UserRole.DIRECTOR_ASSISTANT and not ctx.active_delegations:
            raise ForbiddenError("FORBIDDEN_NO_ACTIVE_DELEGATION", "Cần quyết định ủy quyền từ Giám đốc.")

        alert = db.scalar(
            select(Alert).options(selectinload(Alert.history)).where(Alert.id == alert_id)
        )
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
        return [
            {
                "id": h.id,
                "event_type": h.event_type,
                "from_status": h.from_status,
                "to_status": h.to_status,
                "from_level": h.from_level,
                "to_level": h.to_level,
                "assigned_to_user_id": h.assigned_to_user_id,
                "acted_by_user_id": h.acted_by_user_id,
                "note": h.note,
                "acted_at": h.acted_at,
            }
            for h in alert.history
        ]


@celery_app.task(name="buyer.run_alert_escalation_sweep")
def run_alert_escalation_sweep_task() -> dict[str, int]:
    with SessionLocal() as db:
        return AlertEscalationService.run_sweep(db)
