from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import UnauthorizedError
from app.core.schemas import BaseSchema
from app.modules.buyer.engagement_service import BuyerEngagementService
from app.modules.buyer.integrations.outlook.sync_service import OutlookSyncService
from app.modules.buyer.schemas import BuyerActivityOut
from app.shared.auth.context import AccessContext, get_current_access_context
from app.shared.enums import InteractionQuality
from app.shared.models import User

outlook_router = APIRouter(prefix="/outlook", tags=["Module 01 — Microsoft 365 Outlook"])


class OutlookStatusOut(BaseSchema):
    mailbox_email: str
    provider_mode: str
    sync_status: str
    last_synced_at: datetime | None
    last_error: str | None
    pending_unmatched_count: int


class OutlookSyncRunOut(BaseSchema):
    synced_activities: int
    queued_unmatched: int
    skipped_duplicates: int
    skipped_internal: int
    provider_name: str


class OutlookUnmatchedEmailOut(BaseSchema):
    id: UUID
    internet_message_id: str
    email_direction: str
    email_sender: str
    email_recipients: list[str]
    counterparty_emails: list[str]
    email_subject: str | None
    email_body_preview: str | None
    occurred_at: datetime
    candidate_buyer_ids: list[str]
    match_reason: str
    queue_status: str


class OutlookLinkEmailRequest(BaseSchema):
    buyer_id: UUID
    contact_id: UUID | None = None
    opportunity_id: UUID | None = None
    opportunity_ids: list[UUID] = []
    interaction_quality: InteractionQuality = InteractionQuality.ORDINARY


@outlook_router.get("/status", response_model=OutlookStatusOut)
def get_outlook_status(
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> OutlookStatusOut:
    data = OutlookSyncService.get_user_sync_status(db, ctx)
    return OutlookStatusOut(**data)


@outlook_router.post("/sync-now", response_model=OutlookSyncRunOut)
def trigger_outlook_sync_now(
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> OutlookSyncRunOut:
    OutlookSyncService._ensure_sync_role(ctx)
    user = db.get(User, ctx.user_id)
    if user is None or not user.is_active:
        raise UnauthorizedError()
    summary = OutlookSyncService.sync_mailbox_for_user(db, user)
    return OutlookSyncRunOut(
        synced_activities=summary.synced_activities,
        queued_unmatched=summary.queued_unmatched,
        skipped_duplicates=summary.skipped_duplicates,
        skipped_internal=summary.skipped_internal,
        provider_name=summary.provider_name,
    )


@outlook_router.get("/unmatched-emails", response_model=list[OutlookUnmatchedEmailOut])
def list_unmatched_emails(
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[OutlookUnmatchedEmailOut]:
    rows = OutlookSyncService.list_unmatched_emails(db, ctx)
    return [OutlookUnmatchedEmailOut.model_validate(r) for r in rows]


@outlook_router.post(
    "/unmatched-emails/{email_id}/link",
    response_model=BuyerActivityOut,
)
def link_unmatched_email(
    email_id: UUID,
    payload: OutlookLinkEmailRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> BuyerActivityOut:
    act = OutlookSyncService.link_unmatched_email(
        db,
        email_id,
        ctx,
        buyer_id=payload.buyer_id,
        contact_id=payload.contact_id,
        opportunity_id=payload.opportunity_id,
        opportunity_ids=payload.opportunity_ids,
        interaction_quality=payload.interaction_quality,
    )
    return BuyerEngagementService._to_activity_out(db, act)


@outlook_router.post(
    "/unmatched-emails/{email_id}/ignore",
    status_code=status.HTTP_204_NO_CONTENT,
)
def ignore_unmatched_email(
    email_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> None:
    OutlookSyncService.ignore_unmatched_email(db, email_id, ctx)
