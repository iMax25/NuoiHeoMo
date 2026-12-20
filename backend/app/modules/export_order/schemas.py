"""Pydantic v2 schemas for minimal 05-export-order core (Decision B2)."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import Field

from app.core.schemas import BaseSchema
from app.shared.enums import ExportOrderStatus, PostWonEventType, ProfitConfirmationStatus


class ExportOrderCreateRequest(BaseSchema):
    buyer_id: UUID
    is_direct_buyer_order: bool = False
    confirmation_date: date | None = None
    primary_product_group_id: UUID
    owner_user_id: UUID | None = None
    currency_code: str = Field(default="USD", min_length=3, max_length=3)
    actual_export_revenue: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"))
    actual_purchasing_cost: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"))
    actual_export_cost: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"))
    notes: str | None = Field(default=None, max_length=2000)


class ExportOrderUpdateDraftRequest(BaseSchema):
    confirmation_date: date | None = None
    primary_product_group_id: UUID | None = None
    currency_code: str | None = Field(default=None, min_length=3, max_length=3)
    actual_export_revenue: Decimal | None = Field(default=None, ge=Decimal("0"))
    actual_purchasing_cost: Decimal | None = Field(default=None, ge=Decimal("0"))
    actual_export_cost: Decimal | None = Field(default=None, ge=Decimal("0"))
    notes: str | None = Field(default=None, max_length=2000)


class ExportOrderProfitConfirmRequest(BaseSchema):
    note: str | None = Field(default=None, max_length=1000)


class ExportOrderProfitAdjustmentCreate(BaseSchema):
    currency_code: str | None = Field(default=None, min_length=3, max_length=3)
    actual_export_revenue: Decimal = Field(ge=Decimal("0"))
    actual_purchasing_cost: Decimal = Field(ge=Decimal("0"))
    actual_export_cost: Decimal = Field(ge=Decimal("0"))
    reason: str = Field(min_length=3, max_length=2000)


class ExportOrderProfitAdjustmentDecide(BaseSchema):
    decision: Literal["approved", "rejected"]
    decision_note: str = Field(min_length=2, max_length=2000)


class ExportOrderProfitAdjustmentOut(BaseSchema):
    id: UUID
    order_id: UUID
    order_code: str | None = None
    department_id: UUID
    before_data: dict[str, Any]
    proposed_data: dict[str, Any]
    reason: str
    proposed_by_user_id: UUID
    proposed_by_name: str | None = None
    proposed_at: datetime
    decision_status: str
    decided_by_user_id: UUID | None
    decided_by_name: str | None = None
    decided_at: datetime | None
    decision_note: str | None


class PostWonEventCreate(BaseSchema):
    event_type: PostWonEventType
    event_date: date | None = None
    description: str = Field(min_length=3, max_length=2000)
    impact_details: dict[str, Any] | None = None
    update_order_status: ExportOrderStatus | None = None


class PostWonEventOut(BaseSchema):
    id: UUID
    order_id: UUID
    department_id: UUID
    event_type: PostWonEventType
    event_date: date
    description: str
    impact_details: dict[str, Any] | None
    recorded_by_user_id: UUID
    recorded_by_name: str | None = None
    recorded_at: datetime


class ExportOrderOut(BaseSchema):
    id: UUID
    order_code: str
    department_id: UUID
    department_code: str | None = None
    department_name: str | None = None
    buyer_id: UUID
    buyer_code: str | None = None
    buyer_master_id: UUID | None = None
    master_buyer_code: str | None = None
    buyer_display_name: str | None = None
    owner_user_id: UUID
    owner_full_name: str | None = None
    is_direct_buyer_order: bool
    confirmation_date: date
    primary_product_group_id: UUID
    primary_product_group_name: str | None = None
    market_region_id: UUID
    market_region_name: str | None = None
    order_status: ExportOrderStatus
    currency_code: str
    exchange_rate_to_usd: Decimal
    rate_effective_date: date
    actual_export_revenue: Decimal
    actual_purchasing_cost: Decimal
    actual_export_cost: Decimal
    actual_order_profit: Decimal
    actual_export_revenue_usd: Decimal
    actual_purchasing_cost_usd: Decimal
    actual_export_cost_usd: Decimal
    actual_order_profit_usd: Decimal
    profit_confirmation_status: ProfitConfirmationStatus
    profit_proposed_by_user_id: UUID | None
    profit_proposed_at: datetime | None
    profit_confirmed_by_user_id: UUID | None
    profit_confirmed_by_name: str | None = None
    profit_confirmed_at: datetime | None
    profit_confirmation_note: str | None
    notes: str | None
    post_won_events: list[PostWonEventOut] = Field(default_factory=list)
    profit_adjustments: list[ExportOrderProfitAdjustmentOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
