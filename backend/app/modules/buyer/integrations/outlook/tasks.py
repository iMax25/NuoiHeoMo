import logging
from uuid import UUID

from sqlalchemy import select

from app.core.celery_app import celery_app
from app.core.database import SessionLocal
from app.modules.buyer.integrations.outlook.sync_service import OutlookSyncService
from app.shared.enums import UserRole
from app.shared.models import User

logger = logging.getLogger(__name__)


@celery_app.task(name="buyer.sync_user_outlook_mailbox")
def sync_user_outlook_mailbox(user_id_str: str) -> dict[str, int | str]:
    user_id = UUID(user_id_str)
    with SessionLocal() as db:
        user = db.get(User, user_id)
        if user is None or not user.is_active:
            return {"status": "skipped_inactive"}
        summary = OutlookSyncService.sync_mailbox_for_user(db, user)
        return {
            "status": "ok",
            "synced_activities": summary.synced_activities,
            "queued_unmatched": summary.queued_unmatched,
            "skipped_duplicates": summary.skipped_duplicates,
            "skipped_internal": summary.skipped_internal,
            "provider": summary.provider_name,
        }


@celery_app.task(name="buyer.sync_all_active_outlook_mailboxes")
def sync_all_active_outlook_mailboxes() -> dict[str, int]:
    total_users = 0
    total_synced = 0
    total_queued = 0
    failed_users = 0
    with SessionLocal() as db:
        users = db.scalars(
            select(User).where(
                User.is_active.is_(True),
                User.department_id.is_not(None),
                User.role.in_([UserRole.SALES_REP.value, UserRole.DEPT_MANAGER.value]),
            )
        ).all()
        for user in users:
            total_users += 1
            try:
                summary = OutlookSyncService.sync_mailbox_for_user(db, user)
                total_synced += summary.synced_activities
                total_queued += summary.queued_unmatched
            except Exception:
                # M-02: Isolate per-mailbox failures so one user error never aborts company-wide sync
                db.rollback()
                failed_users += 1
                logger.exception("Outlook batch sync skipped failed user_id=%s", user.id)
    return {
        "processed_users": total_users,
        "synced_activities": total_synced,
        "queued_unmatched": total_queued,
        "failed_users": failed_users,
    }
