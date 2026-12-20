"""
Public cross-module service boundary for 01-buyer.
Other modules (shared-auth HR events, 02-opportunity, 05-export-order, 08-executive-report)
MUST access Buyer data through BuyerPublicService and NEVER query or JOIN 01-buyer tables directly.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenError, NotFoundError, ValidationAppError
from app.modules.buyer.models import (
    Alert,
    AlertHistory,
    Buyer,
    BuyerActivity,
    BuyerAssignmentHistory,
    BuyerContact,
    BuyerMaster,
    BuyerNextAction,
    BuyerStatusHistory,
    ExportLog,
    OutlookSyncState,
    OutlookUnmatchedEmail,
)
from app.modules.buyer.ports import get_opportunity_lifecycle_port
from app.shared.audit import AuditService
from app.shared.auth.context import AccessContext, _as_utc
from app.shared.enums import AlertStatus, UserRole
from app.shared.models import Department, User


@dataclass(frozen=True)
class BuyerSummaryDTO:
    id: UUID
    buyer_code: str
    department_id: UUID
    display_name: str
    country_code: str
    market_region_id: UUID
    status: str
    assignment_status: str
    owner_user_id: UUID | None
    buyer_master_id: UUID | None = None
    master_buyer_code: str | None = None


@dataclass(frozen=True)
class BuyerMasterPublicDTO:
    id: UUID
    master_buyer_code: str
    display_name: str
    country_code: str
    market_region_id: UUID
    website: str | None
    buyer_type: str | None
    verification_status: str


@dataclass(frozen=True)
class ContactSummaryDTO:
    id: UUID
    buyer_id: UUID
    contact_name: str
    job_title: str | None
    email: str | None
    phone: str | None
    whatsapp: str | None


@dataclass(frozen=True)
class ActivitySummaryDTO:
    id: UUID
    buyer_id: UUID
    department_id: UUID
    contact_id: UUID | None
    contact_name: str | None
    activity_scope: str
    opportunity_id: UUID | None
    interaction_type: str
    interaction_quality: str
    occurred_at: datetime
    summary: str
    result: str | None
    source: str
    email_direction: str | None
    email_sender: str | None
    email_recipients: list[str] | None
    email_subject: str | None
    email_body_preview: str | None
    email_body_text: str | None
    adjustment_requested: bool
    adjustment_request_note: str | None
    created_by_user_id: UUID
    created_by_name: str | None
    created_at: datetime
    updated_at: datetime


class BuyerPublicService:
    """Authoritative cross-module interface owned by 01-buyer."""

    module_code: str = "01-buyer"

    @staticmethod
    def _resolve_canonical_buyer(db: Session, buyer_id: UUID) -> Buyer | None:
        buyer = db.get(Buyer, buyer_id)
        if buyer is None:
            return None
        # Follow merge pointer transparently so downstream modules stay consistent
        if buyer.is_merged and buyer.merged_into_buyer_id is not None:
            target = db.get(Buyer, buyer.merged_into_buyer_id)
            return target or buyer
        return buyer

    @classmethod
    def get_buyer_summary(
        cls, db: Session, buyer_id: UUID, ctx: AccessContext
    ) -> BuyerSummaryDTO:
        buyer = cls._resolve_canonical_buyer(db, buyer_id)
        if buyer is None:
            raise NotFoundError("BUYER_NOT_FOUND", "Không tìm thấy hồ sơ Buyer.")
        if not ctx.can_read_department(buyer.department_id):
            raise NotFoundError("BUYER_NOT_FOUND", "Không tìm thấy hồ sơ Buyer.")
        if ctx.role == UserRole.SALES_REP and buyer.owner_user_id != ctx.user_id:
            raise NotFoundError("BUYER_NOT_FOUND", "Không tìm thấy hồ sơ Buyer.")
        from app.modules.buyer.master_service import BuyerMasterService

        show_master = BuyerMasterService.can_observe_master(ctx)
        master = db.get(BuyerMaster, buyer.buyer_master_id) if show_master else None
        return BuyerSummaryDTO(
            id=buyer.id,
            buyer_code=buyer.buyer_code,
            department_id=buyer.department_id,
            display_name=buyer.display_name,
            country_code=buyer.country_code,
            market_region_id=buyer.market_region_id,
            status=buyer.status,
            assignment_status=buyer.assignment_status,
            owner_user_id=buyer.owner_user_id,
            buyer_master_id=buyer.buyer_master_id if show_master else None,
            master_buyer_code=(master.master_buyer_code if (show_master and master) else None),
        )

    @classmethod
    def get_buyer_master_summary(
        cls, db: Session, master_id: UUID, ctx: AccessContext
    ) -> BuyerMasterPublicDTO:
        from app.modules.buyer.master_service import BuyerMasterService

        BuyerMasterService._ensure_master_observer(ctx)
        master = BuyerMasterService.resolve_canonical_master(db, master_id)
        if master is None:
            raise NotFoundError("BUYER_MASTER_NOT_FOUND", "Không tìm thấy Master Buyer.")
        BuyerMasterService._assert_master_in_observer_scope_or_404(db, master, ctx)
        return BuyerMasterPublicDTO(
            id=master.id,
            master_buyer_code=master.master_buyer_code,
            display_name=master.display_name,
            country_code=master.country_code,
            market_region_id=master.market_region_id,
            website=master.website,
            buyer_type=master.buyer_type,
            verification_status=master.verification_status,
        )

    @classmethod
    def get_buyers_batch(
        cls, db: Session, buyer_ids: list[UUID], ctx: AccessContext
    ) -> dict[UUID, BuyerSummaryDTO]:
        """Batch loader preventing N+1 cross-module queries while enforcing department/role scope."""
        from app.modules.buyer.master_service import BuyerMasterService

        unique_ids = list(dict.fromkeys(buyer_ids))
        if not unique_ids:
            return {}
        rows = db.scalars(select(Buyer).where(Buyer.id.in_(unique_ids))).all()
        canon_pairs: list[tuple[UUID, Buyer]] = []
        for raw_buyer in rows:
            canonical = (
                cls._resolve_canonical_buyer(db, raw_buyer.id)
                if raw_buyer.is_merged
                else raw_buyer
            )
            if canonical is None:
                continue
            if not ctx.can_read_department(canonical.department_id):
                continue
            if ctx.role == UserRole.SALES_REP and canonical.owner_user_id != ctx.user_id:
                continue
            canon_pairs.append((raw_buyer.id, canonical))

        show_master = BuyerMasterService.can_observe_master(ctx)
        master_ids = list({c.buyer_master_id for _, c in canon_pairs}) if show_master else []
        master_map = (
            {
                m.id: m
                for m in db.scalars(
                    select(BuyerMaster).where(BuyerMaster.id.in_(master_ids))
                ).all()
            }
            if master_ids
            else {}
        )

        result: dict[UUID, BuyerSummaryDTO] = {}
        for orig_id, canonical in canon_pairs:
            master = master_map.get(canonical.buyer_master_id) if show_master else None
            result[orig_id] = BuyerSummaryDTO(
                id=canonical.id,
                buyer_code=canonical.buyer_code,
                department_id=canonical.department_id,
                display_name=canonical.display_name,
                country_code=canonical.country_code,
                market_region_id=canonical.market_region_id,
                status=canonical.status,
                assignment_status=canonical.assignment_status,
                owner_user_id=canonical.owner_user_id,
                buyer_master_id=canonical.buyer_master_id if show_master else None,
                master_buyer_code=(master.master_buyer_code if (show_master and master) else None),
            )
        return result

    @classmethod
    def get_primary_contact(
        cls, db: Session, buyer_id: UUID, ctx: AccessContext
    ) -> ContactSummaryDTO | None:
        summary = cls.get_buyer_summary(db, buyer_id, ctx)
        contact = db.scalar(
            select(BuyerContact).where(
                BuyerContact.buyer_id == summary.id,
                BuyerContact.is_primary.is_(True),
                BuyerContact.is_active.is_(True),
            )
        )
        if contact is None:
            return None
        return ContactSummaryDTO(
            id=contact.id,
            buyer_id=contact.buyer_id,
            contact_name=contact.contact_name,
            job_title=contact.job_title,
            email=contact.email,
            phone=contact.phone,
            whatsapp=contact.whatsapp,
        )

    @staticmethod
    def verify_buyer_belongs_to_department(
        db: Session, buyer_id: UUID, department_id: UUID
    ) -> bool:
        buyer = db.get(Buyer, buyer_id)
        return buyer is not None and buyer.department_id == department_id and not buyer.is_merged

    @staticmethod
    def count_owned_active_buyers(
        db: Session, *, user_id: UUID, department_id: UUID | None
    ) -> int:
        stmt = select(func.count(Buyer.id)).where(
            Buyer.owner_user_id == user_id,
            Buyer.is_merged.is_(False),
        )
        if department_id is not None:
            stmt = stmt.where(Buyer.department_id == department_id)
        return int(db.scalar(stmt) or 0)

    @staticmethod
    def handover_manager_portfolio(
        db: Session,
        *,
        from_user_id: UUID,
        to_user_id: UUID,
        department_id: UUID | None,
        reason: str,
        actor: AccessContext,
    ) -> int:
        """Rule XVI.3: Cleanly hand over a departing manager's owned Buyers, Next Actions, Alerts & Opportunities to successor."""
        stmt = select(Buyer).where(
            Buyer.owner_user_id == from_user_id,
            Buyer.is_merged.is_(False),
        )
        if department_id is not None:
            stmt = stmt.where(Buyer.department_id == department_id)
        buyers = list(db.scalars(stmt).all())
        now = datetime.now(UTC)
        for buyer in buyers:
            prev_status = buyer.assignment_status
            buyer.owner_user_id = to_user_id
            buyer.assignment_status = "assigned"
            buyer.updated_by_user_id = actor.user_id
            buyer.updated_at = now
            db.add(
                BuyerAssignmentHistory(
                    buyer_id=buyer.id,
                    department_id=buyer.department_id,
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
                department_id=buyer.department_id,
                module_name="01-buyer",
                entity_type="buyer",
                entity_id=buyer.id,
                action="buyer.manager_handover",
                before_data={"owner_user_id": str(from_user_id)},
                after_data={"owner_user_id": str(to_user_id)},
                reason=reason,
            )

        na_stmt = select(BuyerNextAction).where(
            BuyerNextAction.assigned_user_id == from_user_id,
            BuyerNextAction.status == "pending",
        )
        if department_id is not None:
            na_stmt = na_stmt.where(BuyerNextAction.department_id == department_id)
        for na in db.scalars(na_stmt).all():
            na.assigned_user_id = to_user_id
            na.updated_at = now

        open_statuses = (
            AlertStatus.NEW.value,
            AlertStatus.ACCEPTED.value,
            AlertStatus.IN_PROGRESS.value,
        )
        al_stmt = select(Alert).where(
            Alert.assigned_to_user_id == from_user_id,
            Alert.status.in_(open_statuses),
        )
        if department_id is not None:
            al_stmt = al_stmt.where(Alert.department_id == department_id)
        for al in db.scalars(al_stmt).all():
            al.assigned_to_user_id = to_user_id
            al.updated_at = now
            db.add(
                AlertHistory(
                    alert_id=al.id,
                    event_type="reassigned_hr_event",
                    from_status=al.status,
                    to_status=al.status,
                    from_level=al.current_level,
                    to_level=al.current_level,
                    assigned_to_user_id=to_user_id,
                    acted_by_user_id=actor.user_id,
                    note=f"Bàn giao cảnh báo cho người kế nhiệm: {reason}",
                    acted_at=now,
                )
            )

        get_opportunity_lifecycle_port().on_manager_handover(
            db,
            from_user_id=from_user_id,
            to_user_id=to_user_id,
            department_id=department_id,
            reason=reason,
            actor=actor,
        )
        return len(buyers)

    @staticmethod
    def handle_employee_offboarding_or_transfer(
        db: Session,
        *,
        user_id: UUID,
        old_department_id: UUID | None,
        event_type: str,
        reason: str,
        actor: AccessContext,
    ) -> int:
        """
        Rule XVI.3: When an employee leaves or transfers departments:
        - Keep all Buyers in old_department_id (NEVER move Buyers across departments).
        - Preserve 100% of contacts, activities, and histories.
        - Transition owned Buyers to assignment_status='pending_reassignment', owner_user_id=None.
        - Record BuyerAssignmentHistory and AuditLog in caller's transaction.
        """
        stmt = select(Buyer).where(
            Buyer.owner_user_id == user_id,
            Buyer.is_merged.is_(False),
        )
        if old_department_id is not None:
            stmt = stmt.where(Buyer.department_id == old_department_id)

        buyers = list(db.scalars(stmt).all())
        now = datetime.now(UTC)

        # Resolve fallback Dept Manager in the old department for handoff of Next Actions & Alerts
        old_dept = db.get(Department, old_department_id) if old_department_id is not None else None
        dept_mgr_id: UUID | None = None
        if old_dept is not None:
            if old_dept.manager_user_id is not None and old_dept.manager_user_id != user_id:
                mgr_user = db.get(User, old_dept.manager_user_id)
                if mgr_user is not None and mgr_user.is_active:
                    dept_mgr_id = mgr_user.id
            if dept_mgr_id is None:
                fallback_mgr = db.scalar(
                    select(User).where(
                        User.department_id == old_dept.id,
                        User.role == UserRole.DEPT_MANAGER.value,
                        User.is_active.is_(True),
                        User.id != user_id,
                    )
                )
                if fallback_mgr is not None:
                    dept_mgr_id = fallback_mgr.id

        # Resolve business handoff assignee: Dept Manager -> Group Manager -> Director (never IT_ADMIN if avoidable)
        handoff_assignee_id: UUID | None = dept_mgr_id
        if handoff_assignee_id is None and old_dept is not None:
            handoff_assignee_id = db.scalar(
                select(User.id).where(
                    User.group_id == old_dept.group_id,
                    User.role == UserRole.GROUP_MANAGER.value,
                    User.is_active.is_(True),
                    User.id != user_id,
                )
            )
        if handoff_assignee_id is None:
            handoff_assignee_id = db.scalar(
                select(User.id).where(
                    User.role == UserRole.DIRECTOR.value,
                    User.is_active.is_(True),
                    User.id != user_id,
                )
            )
        if handoff_assignee_id is None:
            handoff_assignee_id = actor.user_id

        for buyer in buyers:
            prev_status = buyer.assignment_status
            buyer.owner_user_id = None
            buyer.assignment_status = "pending_reassignment"
            buyer.updated_by_user_id = actor.user_id
            buyer.updated_at = now

            db.add(
                BuyerAssignmentHistory(
                    buyer_id=buyer.id,
                    department_id=buyer.department_id,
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
                department_id=buyer.department_id,
                module_name="01-buyer",
                entity_type="buyer",
                entity_id=buyer.id,
                action=f"buyer.{event_type}",
                before_data={
                    "owner_user_id": str(user_id),
                    "assignment_status": prev_status,
                    "department_id": str(buyer.department_id),
                },
                after_data={
                    "owner_user_id": None,
                    "assignment_status": "pending_reassignment",
                    "department_id": str(buyer.department_id),
                },
                reason=reason,
            )

        # H-02 & BUG-06: Transfer pending Next Actions in old department away from offboarded/transferred user
        na_stmt = select(BuyerNextAction).where(
            BuyerNextAction.assigned_user_id == user_id,
            BuyerNextAction.status == "pending",
        )
        if old_department_id is not None:
            na_stmt = na_stmt.where(BuyerNextAction.department_id == old_department_id)
        for pending_na in db.scalars(na_stmt).all():
            pending_na.assigned_user_id = handoff_assignee_id
            pending_na.updated_at = now

        # H-02: Reassign open Alerts in old department so transferred employee cannot view/act on old dept alerts
        open_statuses = (
            AlertStatus.NEW.value,
            AlertStatus.ACCEPTED.value,
            AlertStatus.IN_PROGRESS.value,
        )
        alert_stmt = select(Alert).where(
            Alert.assigned_to_user_id == user_id,
            Alert.status.in_(open_statuses),
        )
        if old_department_id is not None:
            alert_stmt = alert_stmt.where(Alert.department_id == old_department_id)
        for open_alert in db.scalars(alert_stmt).all():
            prev_level = open_alert.current_level
            open_alert.assigned_to_user_id = handoff_assignee_id
            if prev_level == UserRole.SALES_REP.value:
                open_alert.current_level = UserRole.DEPT_MANAGER.value
            open_alert.updated_at = now
            db.add(
                AlertHistory(
                    alert_id=open_alert.id,
                    event_type="reassigned_hr_event",
                    from_status=open_alert.status,
                    to_status=open_alert.status,
                    from_level=prev_level,
                    to_level=open_alert.current_level,
                    assigned_to_user_id=handoff_assignee_id,
                    acted_by_user_id=actor.user_id,
                    note=f"Tự động bàn giao cảnh báo do sự kiện nhân sự ({event_type}): {reason}",
                    acted_at=now,
                )
            )

        # H-02: Scrub/close pending Outlook unmatched emails from old department & reset sync state
        unmatched_stmt = select(OutlookUnmatchedEmail).where(
            OutlookUnmatchedEmail.user_id == user_id,
            OutlookUnmatchedEmail.queue_status == "pending",
        )
        if old_department_id is not None:
            unmatched_stmt = unmatched_stmt.where(
                OutlookUnmatchedEmail.department_id == old_department_id
            )
        for queued_mail in db.scalars(unmatched_stmt).all():
            queued_mail.queue_status = "cancelled_hr_event"
            queued_mail.email_subject = None
            queued_mail.email_body_preview = None
            queued_mail.resolved_at = now

        sync_state = db.get(OutlookSyncState, user_id)
        if sync_state is not None:
            target_user = db.get(User, user_id)
            if target_user is not None and target_user.department_id is not None:
                sync_state.department_id = target_user.department_id
            sync_state.delta_link_inbox = None
            sync_state.delta_link_sent = None
            sync_state.mailbox_assigned_at = now
            sync_state.updated_at = now

        # BUG-06 (Rule XVI.3): Create priority alert notifying old Dept Manager to reassign pending Buyers
        if buyers and old_dept is not None:
            dedup_key = f"hr_pending_reassign:{old_dept.id}:{user_id}:{int(now.timestamp())}"
            event_label = "nghỉ việc" if event_type == "employee_offboarded" else "chuyển phòng"
            notif = Alert(
                alert_type="buyer_pending_reassignment",
                dedup_key=dedup_key,
                department_id=old_dept.id,
                group_id=old_dept.group_id,
                buyer_id=buyers[0].id if len(buyers) == 1 else None,
                target_entity_id=user_id,
                title=f"Cần phân công lại {len(buyers)} Buyer tại phòng {old_dept.code}",
                message=(
                    f"Nhân sự đã {event_label} ({reason}). "
                    f"{len(buyers)} hồ sơ Buyer được giữ nguyên tại phòng {old_dept.code} "
                    f"ở trạng thái Chờ phân công lại; vui lòng phân công nhân sự tiếp quản."
                ),
                current_level=UserRole.DEPT_MANAGER.value,
                assigned_to_user_id=handoff_assignee_id,
                status=AlertStatus.NEW.value,
                escalation_count=0,
                due_at=now,
                created_at=now,
                updated_at=now,
            )
            db.add(notif)
            db.flush()
            db.add(
                AlertHistory(
                    alert_id=notif.id,
                    event_type="created",
                    from_status=None,
                    to_status=AlertStatus.NEW.value,
                    from_level=None,
                    to_level=UserRole.DEPT_MANAGER.value,
                    assigned_to_user_id=handoff_assignee_id,
                    acted_by_user_id=actor.user_id,
                    note=f"Thông báo ưu tiên gửi Trưởng phòng {old_dept.code} theo Quy tắc XVI.3.",
                    acted_at=now,
                )
            )

        # Synchronize Module 2 Opportunities via OpportunityLifecyclePort (Decision B6)
        get_opportunity_lifecycle_port().on_employee_offboarded_or_transferred(
            db,
            user_id=user_id,
            old_department_id=old_department_id,
            event_type=event_type,
            reason=reason,
            actor=actor,
        )

        return len(buyers)

    @staticmethod
    def _ensure_actor_can_mutate_buyer(buyer: Buyer, actor: AccessContext) -> None:
        """M-03 (4) & Decision B4: Enforce strict department & role ownership before cross-module mutations."""
        if actor.role == UserRole.IT_ADMIN:
            raise ForbiddenError(
                "FORBIDDEN_CROSS_MODULE_MUTATION",
                "Bộ phận IT không có quyền cập nhật nghiệp vụ trên hồ sơ Buyer.",
            )
        if actor.role == UserRole.GROUP_MANAGER:
            raise ForbiddenError(
                "FORBIDDEN_CROSS_MODULE_MUTATION",
                "Trưởng nhóm không trực tiếp chăm sóc Buyer hay thực hiện nghiệp vụ Opportunity.",
            )
        if actor.role == UserRole.DIRECTOR_ASSISTANT and not actor.has_director_authority(
            buyer.department_id
        ):
            raise ForbiddenError(
                "FORBIDDEN_CROSS_MODULE_MUTATION",
                "Quyền ủy quyền không bao gồm quyền cập nhật hồ sơ Buyer thuộc phòng này.",
            )
        if actor.role == UserRole.SALES_REP and (
            buyer.department_id != actor.department_id or buyer.owner_user_id != actor.user_id
        ):
            raise ForbiddenError(
                "FORBIDDEN_CROSS_MODULE_MUTATION",
                "Nhân viên chỉ được cập nhật Opportunity/Activity trên Buyer do mình phụ trách.",
            )
        if actor.role == UserRole.DEPT_MANAGER and buyer.department_id != actor.department_id:
            raise ForbiddenError(
                "FORBIDDEN_CROSS_MODULE_MUTATION",
                "Không có quyền cập nhật hồ sơ Buyer của phòng kinh doanh khác.",
            )

    @classmethod
    def on_opportunity_created(
        cls,
        db: Session,
        *,
        buyer_id: UUID,
        opportunity_id: UUID,
        actor: AccessContext,
    ) -> None:
        """Called by 02-opportunity when a concrete commercial Opportunity is opened."""
        buyer = cls._resolve_canonical_buyer(db, buyer_id)
        if buyer is None:
            raise NotFoundError("BUYER_NOT_FOUND", "Không tìm thấy hồ sơ Buyer.")
        cls._ensure_actor_can_mutate_buyer(buyer, actor)
        if buyer.status in {"newly_recorded", "approaching", "developing_relationship"}:
            now = datetime.now(UTC)
            prev = buyer.status
            buyer.status = "has_opportunity"
            buyer.updated_by_user_id = actor.user_id
            buyer.updated_at = now
            db.add(
                BuyerStatusHistory(
                    buyer_id=buyer.id,
                    department_id=buyer.department_id,
                    field_changed="status",
                    from_value=prev,
                    to_value="has_opportunity",
                    reason=f"Tự động cập nhật khi phát sinh Opportunity {opportunity_id}",
                    acted_by_user_id=actor.user_id,
                    acted_at=now,
                )
            )
            AuditService.record(
                db,
                actor_user_id=actor.user_id,
                actor_role=actor.role,
                delegation_grant_id=actor.primary_delegation_grant_id,
                department_id=buyer.department_id,
                module_name="01-buyer",
                entity_type="buyer",
                entity_id=buyer.id,
                action="buyer.status_auto_has_opportunity",
                before_data={"status": prev},
                after_data={"status": "has_opportunity", "opportunity_id": str(opportunity_id)},
            )

    @classmethod
    def record_opportunity_activity(
        cls,
        db: Session,
        *,
        buyer_id: UUID,
        opportunity_id: UUID,
        interaction_type: str,
        interaction_quality: str,
        summary: str,
        actor: AccessContext,
        contact_id: UUID | None = None,
        occurred_at: datetime | None = None,
        result: str | None = None,
    ) -> UUID:
        """Records an Opportunity-level Activity once, linked to both Buyer and Opportunity."""
        buyer = cls._resolve_canonical_buyer(db, buyer_id)
        if buyer is None:
            raise NotFoundError("BUYER_NOT_FOUND", "Không tìm thấy hồ sơ Buyer.")
        cls._ensure_actor_can_mutate_buyer(buyer, actor)
        if contact_id is not None:
            contact = db.get(BuyerContact, contact_id)
            if contact is None or contact.buyer_id != buyer.id:
                raise ValidationAppError("INVALID_CONTACT", "Người liên hệ không thuộc khách hàng đã chọn.")
            if not contact.is_active:
                raise ValidationAppError(
                    "INACTIVE_CONTACT",
                    "Người liên hệ đã ngừng hoạt động; vui lòng chọn người liên hệ đang hoạt động.",
                )
        now = datetime.now(UTC)
        act_time = occurred_at or now
        activity = BuyerActivity(
            buyer_id=buyer.id,
            department_id=buyer.department_id,
            contact_id=contact_id,
            activity_scope="opportunity_level",
            opportunity_id=opportunity_id,
            interaction_type=interaction_type,
            interaction_quality=interaction_quality,
            quality_proposed_by_user_id=actor.user_id,
            occurred_at=act_time,
            summary=summary.strip(),
            result=result.strip() if result else None,
            source="manual",
            created_by_user_id=actor.user_id,
            created_at=now,
            updated_at=now,
        )
        db.add(activity)
        db.flush()
        if buyer.last_interaction_at is None or _as_utc(act_time) > _as_utc(buyer.last_interaction_at):
            buyer.last_interaction_at = act_time
        if interaction_quality == "substantive" and (
            buyer.last_substantive_interaction_at is None
            or _as_utc(act_time) > _as_utc(buyer.last_substantive_interaction_at)
        ):
            buyer.last_substantive_interaction_at = act_time
        return activity.id

    @classmethod
    def list_activities_by_ids(
        cls,
        db: Session,
        activity_ids: list[UUID],
        ctx: AccessContext,
    ) -> list[ActivitySummaryDTO]:
        """Batch-fetch Activities for Module 2 Opportunity Timeline strictly within caller scope."""
        unique_ids = list(dict.fromkeys(activity_ids))
        if not unique_ids:
            return []
        stmt = select(BuyerActivity).where(BuyerActivity.id.in_(unique_ids))
        if ctx.allowed_department_ids is not None:
            if not ctx.allowed_department_ids:
                return []
            stmt = stmt.where(BuyerActivity.department_id.in_(ctx.allowed_department_ids))
        rows = list(db.scalars(stmt.order_by(BuyerActivity.occurred_at.desc())).all())
        if not rows:
            return []
        contact_ids = {r.contact_id for r in rows if r.contact_id is not None}
        contacts = (
            {
                c.id: c.contact_name
                for c in db.scalars(select(BuyerContact).where(BuyerContact.id.in_(contact_ids))).all()
            }
            if contact_ids
            else {}
        )
        user_ids = {r.created_by_user_id for r in rows}
        users = (
            {
                u.id: u.full_name
                for u in db.scalars(select(User).where(User.id.in_(user_ids))).all()
            }
            if user_ids
            else {}
        )
        return [
            ActivitySummaryDTO(
                id=r.id,
                buyer_id=r.buyer_id,
                department_id=r.department_id,
                contact_id=r.contact_id,
                contact_name=contacts.get(r.contact_id) if r.contact_id else None,
                activity_scope=r.activity_scope,
                opportunity_id=r.opportunity_id,
                interaction_type=r.interaction_type,
                interaction_quality=r.interaction_quality,
                occurred_at=r.occurred_at,
                summary=r.summary,
                result=r.result,
                source=r.source,
                email_direction=r.email_direction,
                email_sender=r.email_sender,
                email_recipients=r.email_recipients,
                email_subject=r.email_subject,
                email_body_preview=r.email_body_preview,
                email_body_text=r.email_body_text,
                adjustment_requested=r.adjustment_requested,
                adjustment_request_note=r.adjustment_request_note,
                created_by_user_id=r.created_by_user_id,
                created_by_name=users.get(r.created_by_user_id),
                created_at=r.created_at,
                updated_at=r.updated_at,
            )
            for r in rows
        ]

    @classmethod
    def get_activity_for_linking(
        cls, db: Session, activity_id: UUID, buyer_id: UUID, ctx: AccessContext
    ) -> ActivitySummaryDTO:
        """Verify an existing BuyerActivity (e.g. synced Outlook email) belongs to buyer & caller scope."""
        buyer = cls._resolve_canonical_buyer(db, buyer_id)
        if buyer is None:
            raise NotFoundError("BUYER_NOT_FOUND", "Không tìm thấy hồ sơ Buyer.")
        cls._ensure_actor_can_mutate_buyer(buyer, ctx)
        act = db.get(BuyerActivity, activity_id)
        if act is None or act.department_id != buyer.department_id or act.buyer_id != buyer.id:
            raise NotFoundError(
                "ACTIVITY_NOT_FOUND",
                "Không tìm thấy hoạt động/email thuộc Buyer này trong phạm vi quyền của bạn.",
            )
        items = cls.list_activities_by_ids(db, [act.id], ctx)
        if not items:
            raise NotFoundError("ACTIVITY_NOT_FOUND", "Không tìm thấy hoạt động chăm sóc.")
        return items[0]

    @staticmethod
    def record_export_log(
        db: Session,
        *,
        ctx: AccessContext,
        export_kind: str,
        report_type: str | None,
        file_format: str,
        scope_summary: dict,
        row_count: int,
    ) -> UUID:
        """Centralized cross-module export audit trail writer (owned by 01-buyer ExportLog)."""
        log = ExportLog(
            exported_by_user_id=ctx.user_id,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            export_kind=export_kind,
            report_type=report_type,
            file_format=file_format,
            scope_summary=scope_summary,
            row_count=row_count,
            exported_at=datetime.now(UTC),
        )
        db.add(log)
        db.flush()
        return log.id

    @staticmethod
    def get_dashboard_snapshot(
        db: Session, ctx: AccessContext, role_view: str = "auto"
    ) -> dict:
        """Public dashboard snapshot owned by 01-buyer for cross-module unified dashboard composition."""
        from app.modules.buyer.analytics_service import BuyerAnalyticsService

        return BuyerAnalyticsService.get_dashboard(db, ctx, role_view)

    @staticmethod
    def list_due_next_actions(
        db: Session,
        ctx: AccessContext,
        *,
        due_on_or_before,
        assigned_to_me: bool = False,
    ) -> list[dict]:
        """Public due/overdue Buyer Next Actions snapshot for unified dashboard agenda."""
        from app.modules.buyer.engagement_service import BuyerEngagementService

        rows = BuyerEngagementService.list_overdue_or_upcoming_next_actions(
            db,
            ctx,
            overdue_only=False,
            due_on_or_before=due_on_or_before,
            assigned_to_me=assigned_to_me,
        )
        return [r.model_dump(mode="json") for r in rows]

    @staticmethod
    def count_open_alerts(db: Session, ctx: AccessContext) -> int:
        """Exact count of open Buyer alerts visible to ctx (matches GET /api/v1/alerts 1-to-1)."""
        from app.modules.buyer.alerts_service import AlertEscalationService

        return AlertEscalationService.count_open_alerts(db, ctx)
