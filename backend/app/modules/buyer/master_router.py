"""Phase M1-MD (Plan A): REST API routes for Management-Only Buyer Master Data & Governance."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.schemas import PaginatedResponse
from app.modules.buyer.master_service import BuyerMasterService
from app.modules.buyer.schemas import (
    BuyerMasterEditHistoryOut,
    BuyerMasterMergeRequest,
    BuyerMasterPublicOut,
    BuyerMasterUpdateRequest,
    BuyerMasterVerifyRequest,
    MasterOverview360Out,
    MultiDeptMasterItemOut,
)
from app.shared.auth.context import AccessContext, get_current_access_context

buyer_master_router = APIRouter(tags=["Module 01 — Buyer Master Data (Management Governance)"])


@buyer_master_router.get(
    "/buyer-masters/search",
    response_model=PaginatedResponse[BuyerMasterPublicOut],
)
def search_buyer_masters(
    q: str | None = Query(default=None),
    country_code: str | None = Query(default=None),
    verification_status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> PaginatedResponse[BuyerMasterPublicOut]:
    return BuyerMasterService.search_public_masters(
        db,
        ctx,
        q=q,
        country_code=country_code,
        verification_status=verification_status,
        page=page,
        page_size=page_size,
    )


@buyer_master_router.get(
    "/buyer-masters/multi-department",
    response_model=PaginatedResponse[MultiDeptMasterItemOut],
)
def list_multi_department_masters(
    q: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> PaginatedResponse[MultiDeptMasterItemOut]:
    return BuyerMasterService.list_multi_department_masters(
        db, ctx, q=q, page=page, page_size=page_size
    )


@buyer_master_router.post(
    "/buyer-masters/merge",
    response_model=BuyerMasterPublicOut,
)
def merge_buyer_masters(
    payload: BuyerMasterMergeRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> BuyerMasterPublicOut:
    return BuyerMasterService.merge_masters(
        db,
        ctx,
        target_master_id=payload.target_master_id,
        source_master_ids=payload.source_master_ids,
        reason=payload.reason,
    )


@buyer_master_router.get(
    "/buyer-masters/{master_id}",
    response_model=BuyerMasterPublicOut,
)
def get_buyer_master(
    master_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> BuyerMasterPublicOut:
    return BuyerMasterService.get_master_detail(db, master_id, ctx)


@buyer_master_router.patch(
    "/buyer-masters/{master_id}",
    response_model=BuyerMasterPublicOut,
)
def update_buyer_master(
    master_id: UUID,
    payload: BuyerMasterUpdateRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> BuyerMasterPublicOut:
    return BuyerMasterService.update_master_direct(db, master_id, ctx, payload)


@buyer_master_router.post(
    "/buyer-masters/{master_id}/verify",
    response_model=BuyerMasterPublicOut,
)
def verify_buyer_master(
    master_id: UUID,
    payload: BuyerMasterVerifyRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> BuyerMasterPublicOut:
    return BuyerMasterService.verify_master(db, master_id, ctx, payload)


@buyer_master_router.get(
    "/buyer-masters/{master_id}/overview",
    response_model=MasterOverview360Out,
)
def get_buyer_master_overview_360(
    master_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> MasterOverview360Out:
    return BuyerMasterService.get_master_overview_360(db, master_id, ctx)


@buyer_master_router.get(
    "/buyer-masters/{master_id}/edit-history",
    response_model=list[BuyerMasterEditHistoryOut],
)
def list_buyer_master_edit_history(
    master_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[BuyerMasterEditHistoryOut]:
    return BuyerMasterService.list_master_edit_history(db, master_id, ctx)
