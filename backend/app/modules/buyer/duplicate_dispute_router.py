from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from pydantic import Field, field_validator
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.schemas import BaseSchema
from app.modules.buyer.duplicate_dispute_service import DuplicateDisputeService
from app.modules.buyer.schemas import BuyerOut
from app.shared.auth.context import AccessContext, get_current_access_context

duplicate_dispute_router = APIRouter(tags=["Module 01 — Duplicates, Merge & Disputes"])


class DuplicateDismissRequest(BaseSchema):
    note: str = Field(min_length=3, max_length=1000)


class BuyerMergeRequest(BaseSchema):
    target_buyer_id: UUID
    source_buyer_ids: list[UUID] = Field(min_length=1)
    reason: str = Field(min_length=3, max_length=1000)


class DisputeCreateRequest(BaseSchema):
    buyer_ids: list[UUID] = Field(min_length=2)
    opening_note: str | None = Field(default=None, max_length=1000)


EvidenceType = Literal[
    "email_reply",
    "whatsapp_log",
    "rfq",
    "negotiation",
    "quotation",
    "order_confirmation",
    "other",
]


class DisputeEvidenceCreateRequest(BaseSchema):
    buyer_id: UUID
    evidence_type: EvidenceType
    description: str = Field(min_length=5, max_length=2000)
    activity_id: UUID | None = None
    attachment_url: str | None = Field(default=None, max_length=1000)

    @field_validator("attachment_url")
    @classmethod
    def validate_attachment_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        lower = cleaned.lower()
        if not (lower.startswith("http://") or lower.startswith("https://")):
            raise ValueError("attachment_url phải bắt đầu bằng http:// hoặc https://.")
        return cleaned


class DisputeResolveRequest(BaseSchema):
    winning_buyer_id: UUID
    resolution_reason: str = Field(min_length=10, max_length=2000)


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


@duplicate_dispute_router.get("/buyer-disputes")
def list_disputes(
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return DuplicateDisputeService.list_disputes(db, ctx)


@duplicate_dispute_router.post("/buyer-disputes", status_code=status.HTTP_201_CREATED)
def create_dispute(
    payload: DisputeCreateRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return DuplicateDisputeService.create_dispute(
        db,
        ctx,
        buyer_ids=payload.buyer_ids,
        opening_note=payload.opening_note,
    )


@duplicate_dispute_router.get("/buyer-disputes/{dispute_id}")
def get_dispute(
    dispute_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return DuplicateDisputeService.get_dispute(db, dispute_id, ctx)


@duplicate_dispute_router.post(
    "/buyer-disputes/{dispute_id}/evidences",
    status_code=status.HTTP_201_CREATED,
)
def add_dispute_evidence(
    dispute_id: UUID,
    payload: DisputeEvidenceCreateRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return DuplicateDisputeService.add_dispute_evidence(
        db,
        dispute_id,
        ctx,
        buyer_id=payload.buyer_id,
        evidence_type=payload.evidence_type,
        description=payload.description,
        activity_id=payload.activity_id,
        attachment_url=payload.attachment_url,
    )


@duplicate_dispute_router.post("/buyer-disputes/{dispute_id}/resolve")
def resolve_dispute(
    dispute_id: UUID,
    payload: DisputeResolveRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return DuplicateDisputeService.resolve_dispute(
        db,
        dispute_id,
        ctx,
        winning_buyer_id=payload.winning_buyer_id,
        resolution_reason=payload.resolution_reason,
    )
