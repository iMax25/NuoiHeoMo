"""SQLAlchemy ORM models owned by 05-export-order (minimal core per Decision B2)."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.shared.models import JSON_TYPE, UUID_TYPE, utcnow


class ExportOrderCodeSequence(Base):
    """Fallback counter for SQLite tests (PostgreSQL uses seq_export_order_code)."""

    __tablename__ = "export_order_code_sequences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    last_value: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class ExportOrder(Base):
    """Basic export order record supporting Opp-linked and direct Buyer orders + Actual Order Profit."""

    __tablename__ = "export_orders"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    order_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    department_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=False
    )
    # Cross-module logical reference to 01-buyer (verified via BuyerPublicService; no hard cross-module FK)
    buyer_id: Mapped[UUID] = mapped_column(UUID_TYPE, nullable=False)
    owner_user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=False
    )
    is_direct_buyer_order: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    confirmation_date: Mapped[date] = mapped_column(Date, nullable=False)
    primary_product_group_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("product_groups.id"), nullable=False
    )
    market_region_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("market_regions.id"), nullable=False
    )
    order_status: Mapped[str] = mapped_column(String(32), nullable=False, default="confirmed")

    # Actual Order Profit (Section 34-36; all Decimal/NUMERIC, NO accounting/banking integration)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    exchange_rate_to_usd: Mapped[Decimal] = mapped_column(
        Numeric(18, 6), nullable=False, default=Decimal("1.000000")
    )
    rate_effective_date: Mapped[date] = mapped_column(Date, nullable=False)

    actual_export_revenue: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    actual_purchasing_cost: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    actual_export_cost: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    actual_order_profit: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )

    actual_export_revenue_usd: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    actual_purchasing_cost_usd: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    actual_export_cost_usd: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    actual_order_profit_usd: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )

    profit_confirmation_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="draft"
    )
    profit_proposed_by_user_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=True
    )
    profit_proposed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    profit_confirmed_by_user_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=True
    )
    profit_confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    profit_confirmation_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    created_by_user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
    updated_by_user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=False
    )

    __table_args__ = (
        CheckConstraint("exchange_rate_to_usd > 0", name="positive_fx_rate"),
        CheckConstraint("actual_export_revenue >= 0", name="non_negative_revenue"),
        CheckConstraint("actual_purchasing_cost >= 0", name="non_negative_purchasing"),
        CheckConstraint("actual_export_cost >= 0", name="non_negative_export_cost"),
        Index("ix_export_orders_dept_date", "department_id", "confirmation_date"),
        Index("ix_export_orders_buyer", "department_id", "buyer_id"),
        Index("ix_export_orders_owner", "department_id", "owner_user_id"),
    )


class ExportOrderProfitAdjustment(Base):
    """Post-confirmation adjustment requests & approval history for Actual Order Profit (Section 36)."""

    __tablename__ = "export_order_profit_adjustments"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    order_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("export_orders.id"), nullable=False
    )
    department_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=False
    )
    before_data: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE, nullable=False)
    proposed_data: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    proposed_by_user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=False
    )
    proposed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    decision_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pending"
    )
    decided_by_user_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=True
    )
    decided_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    decision_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        Index("ix_export_order_profit_adj_order", "order_id", "proposed_at"),
        Index("ix_export_order_profit_adj_dept_status", "department_id", "decision_status"),
    )


class ExportOrderPostWonEvent(Base):
    """Post-Won events (cancellation, qty/value change) recorded separately on Order without reverting Won (Section 17)."""

    __tablename__ = "export_order_post_won_events"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    order_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("export_orders.id"), nullable=False
    )
    department_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=False
    )
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    event_date: Mapped[date] = mapped_column(Date, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    impact_details: Mapped[dict[str, Any] | None] = mapped_column(JSON_TYPE, nullable=True)
    recorded_by_user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=False
    )
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    __table_args__ = (
        Index("ix_export_order_post_won_order", "order_id", "event_date"),
    )
