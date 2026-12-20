from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.schemas import BaseSchema
from app.modules.buyer.duplicate_dispute_service import DuplicateDisputeService
from app.modules.buyer.schemas import BuyerOut
from app.shared.auth.context import AccessContext, get_current_access_context

duplicate_dispute_router = APIRouter(tags=["Module 01 — Duplicates & Intra-Department Merge"])


class DuplicateDismissRequest(BaseSchema):
    note: str = Field(min_length=3, max_length=1000)


class BuyerMergeRequest(BaseSchema):
    target_buyer_id: UUID
    source_buyer_ids: list[UUID] = Field(min_length=1)
    reason: str = Field(min_length=3, max_length=1000)


@duplicate_dispute_router.get("/buyer-duplicates")
def list_duplicate_flags(
    scope: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return DuplicateDisputeService.list_duplicate_flags(
        db, ctx, scope_filter=scope, status_filter=status_filter
    )


@duplicate_dispute_router.post("/buyer-duplicates/scan")
def scan_duplicates_now(
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    flagged = DuplicateDisputeService.scan_all_in_scope(db, ctx)
    return {"new_flags_created": flagged}


@duplicate_dispute_router.post("/buyer-duplicates/{flag_id}/dismiss")
def dismiss_duplicate_flag(
    flag_id: UUID,
    payload: DuplicateDismissRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return DuplicateDisputeService.dismiss_duplicate_flag(db, flag_id, ctx, payload.note)


@duplicate_dispute_router.post("/buyers/merge", response_model=BuyerOut)
def merge_intra_department_buyers(
    payload: BuyerMergeRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> BuyerOut:
    return DuplicateDisputeService.merge_intra_department_buyers(
        db,
        ctx,
        target_buyer_id=payload.target_buyer_id,
        source_buyer_ids=payload.source_buyer_ids,
        reason=payload.reason,
    )
