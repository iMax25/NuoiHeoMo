"""REST API Router for minimal 05-export-order core (Decision B2)."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.schemas import PaginatedResponse
from app.modules.export_order.schemas import (
    ExportOrderCreateRequest,
    ExportOrderOut,
    ExportOrderProfitAdjustmentCreate,
    ExportOrderProfitAdjustmentDecide,
    ExportOrderProfitAdjustmentOut,
    ExportOrderProfitConfirmRequest,
    ExportOrderUpdateDraftRequest,
    PostWonEventCreate,
    PostWonEventOut,
)
from app.modules.export_order.service import ExportOrderService
from app.shared.auth.context import AccessContext, get_current_access_context

export_order_router = APIRouter(
    prefix="/export-orders", tags=["Module 05 (Core) — Export Orders & Actual Profit"]
)
export_order_adj_router = APIRouter(
    prefix="/export-order-profit-adjustments",
    tags=["Module 05 (Core) — Actual Profit Adjustments"],
)


@export_order_router.get("", response_model=PaginatedResponse[ExportOrderOut])
def list_export_orders(
    buyer_id: UUID | None = Query(default=None),
    department_id: UUID | None = Query(default=None),
    profit_confirmation_status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ExportOrderOut]:
    return ExportOrderService.list_orders(
        db,
        ctx,
        buyer_id=buyer_id,
        department_id=department_id,
        profit_confirmation_status=profit_confirmation_status,
        page=page,
        page_size=page_size,
    )


@export_order_router.post(
    "", response_model=ExportOrderOut, status_code=status.HTTP_201_CREATED
)
def create_export_order(
    payload: ExportOrderCreateRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> ExportOrderOut:
    return ExportOrderService.create_order(db, ctx, payload)


@export_order_router.get("/{order_id}", response_model=ExportOrderOut)
def get_export_order(
    order_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> ExportOrderOut:
    return ExportOrderService.get_order(db, order_id, ctx)


@export_order_router.patch("/{order_id}", response_model=ExportOrderOut)
def update_draft_export_order(
    order_id: UUID,
    payload: ExportOrderUpdateDraftRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> ExportOrderOut:
    return ExportOrderService.update_draft_order(db, order_id, ctx, payload)


@export_order_router.post("/{order_id}/submit-profit", response_model=ExportOrderOut)
def submit_export_order_profit(
    order_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> ExportOrderOut:
    return ExportOrderService.submit_actual_profit(db, order_id, ctx)


@export_order_router.post("/{order_id}/confirm-profit", response_model=ExportOrderOut)
def confirm_export_order_profit(
    order_id: UUID,
    payload: ExportOrderProfitConfirmRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> ExportOrderOut:
    return ExportOrderService.confirm_actual_profit(db, order_id, ctx, payload)


@export_order_router.post(
    "/{order_id}/profit-adjustments",
    response_model=ExportOrderProfitAdjustmentOut,
    status_code=status.HTTP_201_CREATED,
)
def request_export_order_profit_adjustment(
    order_id: UUID,
    payload: ExportOrderProfitAdjustmentCreate,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> ExportOrderProfitAdjustmentOut:
    return ExportOrderService.request_profit_adjustment(db, order_id, ctx, payload)


@export_order_router.post(
    "/{order_id}/post-won-events",
    response_model=PostWonEventOut,
    status_code=status.HTTP_201_CREATED,
)
def record_post_won_event(
    order_id: UUID,
    payload: PostWonEventCreate,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> PostWonEventOut:
    return ExportOrderService.record_post_won_event(db, order_id, ctx, payload)


@export_order_adj_router.get("", response_model=list[ExportOrderProfitAdjustmentOut])
def list_export_order_profit_adjustments(
    decision_status: str | None = Query(default=None),
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[ExportOrderProfitAdjustmentOut]:
    return ExportOrderService.list_profit_adjustments(db, ctx, decision_status=decision_status)


@export_order_adj_router.post(
    "/{adjustment_id}/decide", response_model=ExportOrderProfitAdjustmentOut
)
def decide_export_order_profit_adjustment(
    adjustment_id: UUID,
    payload: ExportOrderProfitAdjustmentDecide,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> ExportOrderProfitAdjustmentOut:
    return ExportOrderService.decide_profit_adjustment(db, adjustment_id, ctx, payload)
