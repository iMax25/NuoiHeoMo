"""SQLAlchemy ORM models owned strictly by Module 2 (02-opportunity)."""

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
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.shared.models import JSON_TYPE, UUID_TYPE, utcnow


class OpportunityCodeSequence(Base):
    """Fallback counter table for SQLite tests (PostgreSQL uses seq_opportunity_code)."""

    __tablename__ = "opportunity_code_sequences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    last_value: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class Opportunity(Base):
    __tablename__ = "opportunities"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    opportunity_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    opportunity_name: Mapped[str] = mapped_column(String(255), nullable=False)
    department_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=False
    )
    # Cross-module logical reference to 01-buyer (verified via BuyerPublicService)
    buyer_id: Mapped[UUID] = mapped_column(UUID_TYPE, nullable=False)
    primary_contact_id: Mapped[UUID | None] = mapped_column(UUID_TYPE, nullable=True)

    owner_user_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=True
    )
    assignment_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="assigned"
    )

    # Pipeline 7 stages + separate On Hold flag (Sections 12-17)
    pipeline_stage: Mapped[str] = mapped_column(
        String(48), nullable=False, default="identified_need"
    )
    stage_entered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    is_on_hold: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    on_hold_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    on_hold_review_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    on_hold_since: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    won_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    won_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lost_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lost_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_post_dispute_locked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    # Priority A/B/C & Data Completeness (Sections 10-11; NO Win Probability %)
    priority: Mapped[str | None] = mapped_column(String(8), nullable=True)
    data_completeness: Mapped[str] = mapped_column(
        String(32), nullable=False, default="incomplete"
    )

    # Commercial & Delivery Fields (Sections 8, 10)
    buying_requirement: Mapped[str | None] = mapped_column(Text, nullable=True)
    expected_purchase_time: Mapped[str | None] = mapped_column(String(120), nullable=True)
    expected_purchase_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    destination_country_code: Mapped[str | None] = mapped_column(
        String(2), ForeignKey("countries.code"), nullable=True
    )
    destination_port: Mapped[str | None] = mapped_column(String(150), nullable=True)
    incoterms: Mapped[str | None] = mapped_column(String(32), nullable=True)
    expected_delivery_time: Mapped[str | None] = mapped_column(String(120), nullable=True)
    final_destination: Mapped[str | None] = mapped_column(String(255), nullable=True)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    payment_terms: Mapped[str | None] = mapped_column(String(64), nullable=True)
    payment_details: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Approved custom exchange rate for this Opportunity (Section 30 & Decision B6)
    custom_exchange_rate: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 6), nullable=True
    )
    custom_exchange_rate_currency: Mapped[str | None] = mapped_column(
        String(3), nullable=True
    )
    custom_exchange_rate_approved_by: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=True
    )
    custom_exchange_rate_approved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # System-calculated Estimated Profit summary (NEVER manually edited; Section 27)
    current_profit_version_no: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    estimated_revenue_usd: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 4), nullable=True
    )
    estimated_purchasing_cost_usd: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 4), nullable=True
    )
    estimated_export_cost_usd: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    allocated_export_cost_usd: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    estimated_profit_usd: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 4), nullable=True
    )
    is_profit_calculable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    profit_confirmed_by_user_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=True
    )
    profit_confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Engagement & Next Action summary
    last_activity_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_substantive_activity_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    next_action_due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    no_next_action_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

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

    line_items: Mapped[list["OpportunityLineItem"]] = relationship(
        back_populates="opportunity",
        order_by="OpportunityLineItem.line_no.asc()",
    )
    competitors: Mapped[list["OpportunityCompetitor"]] = relationship(
        back_populates="opportunity",
        order_by="OpportunityCompetitor.created_at.asc()",
    )

    __table_args__ = (
        Index("ix_opportunities_dept_stage", "department_id", "pipeline_stage", "is_on_hold"),
        Index("ix_opportunities_dept_owner", "department_id", "owner_user_id"),
        Index("ix_opportunities_buyer", "department_id", "buyer_id"),
        Index("ix_opportunities_stage_entered", "pipeline_stage", "stage_entered_at"),
    )


class OpportunityLineItem(Base):
    """Multi-product line items with unit_based or lump_sum pricing (Section 9 & Decision B3)."""

    __tablename__ = "opportunity_line_items"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    opportunity_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("opportunities.id"), nullable=False
    )
    department_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=False
    )
    line_no: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    product_group_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("product_groups.id"), nullable=False
    )
    product_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("products.id"), nullable=True
    )
    product_name: Mapped[str] = mapped_column(String(200), nullable=False)
    product_specification: Mapped[str | None] = mapped_column(Text, nullable=True)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    packaging: Mapped[str | None] = mapped_column(String(255), nullable=True)

    pricing_mode: Mapped[str] = mapped_column(
        String(16), nullable=False, default="unit_based"
    )
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    target_unit_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    target_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    unit_selling_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    unit_purchasing_price: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 4), nullable=True
    )
    estimated_selling_amount: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 4), nullable=True
    )
    estimated_purchasing_amount: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 4), nullable=True
    )
    exchange_rate_to_usd: Mapped[Decimal] = mapped_column(
        Numeric(18, 6), nullable=False, default=Decimal("1.000000")
    )
    rate_effective_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    estimated_selling_usd: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 4), nullable=True
    )
    estimated_purchasing_usd: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 4), nullable=True
    )
    allocated_export_cost_usd: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    estimated_profit_usd: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 4), nullable=True
    )
    is_calculable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    required_delivery_time: Mapped[str | None] = mapped_column(String(120), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Soft-remove only (NEVER hard-delete; Section 9)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    removed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    removed_by_user_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=True
    )
    removal_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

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

    opportunity: Mapped[Opportunity] = relationship(back_populates="line_items")

    __table_args__ = (
        CheckConstraint("exchange_rate_to_usd > 0", name="positive_line_fx"),
        Index("ix_opp_line_items_opp", "opportunity_id", "is_active"),
        Index("ix_opp_line_items_product_group", "product_group_id"),
    )


class OpportunityLineItemHistory(Base):
    __tablename__ = "opportunity_line_item_history"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    opportunity_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("opportunities.id"), nullable=False
    )
    line_item_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("opportunity_line_items.id"), nullable=False
    )
    department_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=False
    )
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    before_data: Mapped[dict[str, Any] | None] = mapped_column(JSON_TYPE, nullable=True)
    after_data: Mapped[dict[str, Any] | None] = mapped_column(JSON_TYPE, nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    acted_by_user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=False
    )
    acted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    __table_args__ = (
        Index("ix_opp_line_item_hist_opp", "opportunity_id", "acted_at"),
    )


class OpportunityCompetitor(Base):
    __tablename__ = "opportunity_competitors"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    opportunity_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("opportunities.id"), nullable=False
    )
    department_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=False
    )
    competitor_name: Mapped[str] = mapped_column(String(200), nullable=False)
    competitor_country_code: Mapped[str | None] = mapped_column(
        String(2), ForeignKey("countries.code"), nullable=True
    )
    competitor_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    competitor_currency_code: Mapped[str | None] = mapped_column(String(3), nullable=True)
    competitor_price_unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    competitor_advantages: Mapped[str | None] = mapped_column(Text, nullable=True)
    reason_buyer_chooses: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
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

    opportunity: Mapped[Opportunity] = relationship(back_populates="competitors")

    __table_args__ = (Index("ix_opp_competitors_opp", "opportunity_id", "is_active"),)


class OpportunityAssignmentHistory(Base):
    __tablename__ = "opportunity_assignment_history"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    opportunity_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("opportunities.id"), nullable=False
    )
    department_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=False
    )
    previous_owner_user_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=True
    )
    new_owner_user_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=True
    )
    previous_assignment_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    new_assignment_status: Mapped[str] = mapped_column(String(32), nullable=False)
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    acted_by_user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=False
    )
    acted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    __table_args__ = (Index("ix_opp_assign_hist_opp", "opportunity_id", "acted_at"),)


class OpportunityPriorityProposal(Base):
    __tablename__ = "opportunity_priority_proposals"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    opportunity_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("opportunities.id"), nullable=False
    )
    department_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=False
    )
    proposed_priority: Mapped[str] = mapped_column(String(8), nullable=False)
    proposal_reason: Mapped[str] = mapped_column(Text, nullable=False)
    proposed_by_user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=False
    )
    proposed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    decision_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pending"
    )
    approved_priority: Mapped[str | None] = mapped_column(String(8), nullable=True)
    decided_by_user_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=True
    )
    decided_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    decision_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        Index("ix_opp_priority_prop_dept_status", "department_id", "decision_status"),
        Index("ix_opp_priority_prop_opp", "opportunity_id", "proposed_at"),
    )


class OpportunityPriorityHistory(Base):
    __tablename__ = "opportunity_priority_history"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    opportunity_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("opportunities.id"), nullable=False
    )
    department_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=False
    )
    from_priority: Mapped[str | None] = mapped_column(String(8), nullable=True)
    to_priority: Mapped[str] = mapped_column(String(8), nullable=False)
    proposed_by_user_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=True
    )
    approved_by_user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=False
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    acted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    __table_args__ = (Index("ix_opp_priority_hist_opp", "opportunity_id", "acted_at"),)


class OpportunityStageRequest(Base):
    """Approval workflow for Won (Full Deposit & Director Override), Lost, Restore Lost, On Hold & Resume."""

    __tablename__ = "opportunity_stage_requests"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    opportunity_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("opportunities.id"), nullable=False
    )
    department_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=False
    )
    request_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    from_stage: Mapped[str] = mapped_column(String(48), nullable=False)
    target_stage: Mapped[str | None] = mapped_column(String(48), nullable=True)
    proposal_reason: Mapped[str] = mapped_column(Text, nullable=False)

    # Deposit & Director Override fields (Section 13)
    deposit_amount_due: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    actual_deposit_received: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 4), nullable=True
    )
    outstanding_deposit: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    deposit_currency_code: Mapped[str | None] = mapped_column(String(3), nullable=True)
    deposit_received_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    receiving_company_account_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("company_bank_accounts.id"), nullable=True
    )
    accounting_verification_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    override_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    override_conditions: Mapped[str | None] = mapped_column(Text, nullable=True)

    # On Hold review date (Section 16)
    on_hold_review_date: Mapped[date | None] = mapped_column(Date, nullable=True)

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
        Index("ix_opp_stage_req_dept_status", "department_id", "decision_status"),
        Index("ix_opp_stage_req_opp", "opportunity_id", "proposed_at"),
    )


class OpportunityStageHistory(Base):
    __tablename__ = "opportunity_stage_history"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    opportunity_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("opportunities.id"), nullable=False
    )
    department_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=False
    )
    from_stage: Mapped[str | None] = mapped_column(String(48), nullable=True)
    to_stage: Mapped[str] = mapped_column(String(48), nullable=False)
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    won_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    request_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("opportunity_stage_requests.id"), nullable=True
    )
    acted_by_user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=False
    )
    acted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    __table_args__ = (Index("ix_opp_stage_hist_opp", "opportunity_id", "acted_at"),)


class OpportunityExportCostItem(Base):
    __tablename__ = "opportunity_export_cost_items"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    opportunity_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("opportunities.id"), nullable=False
    )
    department_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=False
    )
    cost_category_code: Mapped[str] = mapped_column(
        String(64), ForeignKey("export_cost_categories.code"), nullable=False
    )
    cost_name: Mapped[str] = mapped_column(String(200), nullable=False)
    original_currency_code: Mapped[str] = mapped_column(
        String(3), nullable=False, default="USD"
    )
    original_amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    exchange_rate_to_usd: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    rate_effective_date: Mapped[date] = mapped_column(Date, nullable=False)
    amount_usd: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    service_provider: Mapped[str | None] = mapped_column(String(200), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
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
        CheckConstraint("original_amount >= 0", name="non_negative_cost"),
        CheckConstraint("exchange_rate_to_usd > 0", name="positive_cost_fx"),
        Index("ix_opp_export_costs_opp", "opportunity_id", "is_active"),
    )


class OpportunityExportCostAllocation(Base):
    __tablename__ = "opportunity_export_cost_allocations"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    opportunity_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("opportunities.id"), nullable=False
    )
    line_item_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("opportunity_line_items.id"), nullable=False
    )
    department_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=False
    )
    allocated_amount_usd: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    allocation_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_by_user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    __table_args__ = (
        CheckConstraint("allocated_amount_usd >= 0", name="non_negative_allocation"),
        UniqueConstraint("opportunity_id", "line_item_id", name="uq_opp_cost_alloc_line"),
    )


class OpportunityExportCostAllocationHistory(Base):
    __tablename__ = "opportunity_export_cost_allocation_history"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    opportunity_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("opportunities.id"), nullable=False
    )
    department_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=False
    )
    before_allocations: Mapped[list[dict[str, Any]]] = mapped_column(JSON_TYPE, nullable=False)
    after_allocations: Mapped[list[dict[str, Any]]] = mapped_column(JSON_TYPE, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    acted_by_user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=False
    )
    acted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    __table_args__ = (Index("ix_opp_cost_alloc_hist_opp", "opportunity_id", "acted_at"),)


class OpportunityFxRateRequest(Base):
    """Custom FX rate request for an Opportunity (Dept Mgr within deviation; Director beyond; Section 30)."""

    __tablename__ = "opportunity_fx_rate_requests"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    opportunity_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("opportunities.id"), nullable=False
    )
    department_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=False
    )
    from_currency: Mapped[str] = mapped_column(String(3), nullable=False)
    to_currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    system_rate_snapshot: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    proposed_rate: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    deviation_pct: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    required_approver_role: Mapped[str] = mapped_column(String(32), nullable=False)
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
        CheckConstraint("proposed_rate > 0", name="positive_proposed_rate"),
        Index("ix_opp_fx_req_dept_status", "department_id", "decision_status"),
        Index("ix_opp_fx_req_opp", "opportunity_id", "proposed_at"),
    )


class OpportunityProfitVersion(Base):
    """Immutable snapshot of Estimated Profit calculations & fixed FX rates (Sections 30-32)."""

    __tablename__ = "opportunity_profit_versions"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    opportunity_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("opportunities.id"), nullable=False
    )
    department_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=False
    )
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    estimated_revenue_usd: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    estimated_purchasing_cost_usd: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False
    )
    estimated_export_cost_usd: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    estimated_profit_usd: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    unallocated_export_cost_usd: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    line_items_snapshot: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON_TYPE, nullable=False
    )
    export_costs_snapshot: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON_TYPE, nullable=False
    )
    exchange_rates_snapshot: Mapped[dict[str, Any]] = mapped_column(
        JSON_TYPE, nullable=False
    )
    adjustment_reason: Mapped[str] = mapped_column(Text, nullable=False)
    confirmation_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="draft"
    )
    confirmed_by_user_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=True
    )
    confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    confirmation_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    __table_args__ = (
        UniqueConstraint("opportunity_id", "version_no", name="uq_opp_profit_versions_no"),
        Index("ix_opp_profit_versions_opp", "opportunity_id", "version_no"),
    )


class OpportunityQuotation(Base):
    """Immutable versioned Quotations requiring approval before sending (Sections 18-19)."""

    __tablename__ = "opportunity_quotations"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    opportunity_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("opportunities.id"), nullable=False
    )
    department_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=False
    )
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    quotation_code: Mapped[str] = mapped_column(String(48), unique=True, nullable=False)
    quotation_date: Mapped[date] = mapped_column(Date, nullable=False)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    exchange_rate_to_usd: Mapped[Decimal] = mapped_column(
        Numeric(18, 6), nullable=False, default=Decimal("1.000000")
    )
    incoterms: Mapped[str | None] = mapped_column(String(32), nullable=True)
    payment_terms: Mapped[str | None] = mapped_column(String(64), nullable=True)
    payment_details: Mapped[str | None] = mapped_column(Text, nullable=True)
    delivery_time: Mapped[str | None] = mapped_column(String(120), nullable=True)
    validity_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    commercial_terms_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    total_selling_amount: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    total_selling_usd: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    linked_profit_version_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("opportunity_profit_versions.id"), nullable=True
    )
    estimated_profit_usd: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 4), nullable=True
    )
    estimated_margin_pct: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 6), nullable=True
    )
    file_attachment_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("attachments.id"), nullable=True
    )

    approval_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="draft"
    )
    requires_executive_approval: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    escalation_trigger_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    prepared_by_user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=False
    )
    approved_by_user_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sent_by_user_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=True
    )
    sent_channel: Mapped[str | None] = mapped_column(String(32), nullable=True)
    supersedes_quotation_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("opportunity_quotations.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    items: Mapped[list["OpportunityQuotationItem"]] = relationship(
        back_populates="quotation",
        order_by="OpportunityQuotationItem.line_no.asc()",
    )
    approvals: Mapped[list["OpportunityQuotationApproval"]] = relationship(
        back_populates="quotation",
        order_by="OpportunityQuotationApproval.acted_at.asc()",
    )

    __table_args__ = (
        UniqueConstraint("opportunity_id", "version_no", name="uq_opp_quotations_version"),
        Index("ix_opp_quotations_dept_status", "department_id", "approval_status"),
    )


class OpportunityQuotationItem(Base):
    __tablename__ = "opportunity_quotation_items"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    quotation_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("opportunity_quotations.id"), nullable=False
    )
    line_item_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("opportunity_line_items.id"), nullable=True
    )
    line_no: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    product_group_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("product_groups.id"), nullable=False
    )
    product_name: Mapped[str] = mapped_column(String(200), nullable=False)
    product_specification: Mapped[str | None] = mapped_column(Text, nullable=True)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    packaging: Mapped[str | None] = mapped_column(String(255), nullable=True)
    unit_selling_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    total_selling_amount: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    quotation: Mapped[OpportunityQuotation] = relationship(back_populates="items")

    __table_args__ = (Index("ix_opp_quotation_items_quot", "quotation_id"),)


class OpportunityQuotationApproval(Base):
    __tablename__ = "opportunity_quotation_approvals"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    quotation_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("opportunity_quotations.id"), nullable=False
    )
    department_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=False
    )
    step_role: Mapped[str] = mapped_column(String(32), nullable=False)
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=False
    )
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    acted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    quotation: Mapped[OpportunityQuotation] = relationship(back_populates="approvals")

    __table_args__ = (Index("ix_opp_quot_approvals_quot", "quotation_id", "acted_at"),)


class OpportunityNegotiationNote(Base):
    __tablename__ = "opportunity_negotiation_notes"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    opportunity_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("opportunities.id"), nullable=False
    )
    department_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=False
    )
    topic: Mapped[str] = mapped_column(String(48), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    previous_terms: Mapped[str | None] = mapped_column(Text, nullable=True)
    agreed_or_proposed_terms: Mapped[str | None] = mapped_column(Text, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    edit_history: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON_TYPE, nullable=False, default=list
    )
    created_by_user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    __table_args__ = (Index("ix_opp_neg_notes_opp", "opportunity_id", "occurred_at"),)


class OpportunityActivityLink(Base):
    """Many-to-Many link between Opportunity and 01-buyer Activity (Decision B5 — 1 Outlook email -> N Opps)."""

    __tablename__ = "opportunity_activity_links"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    opportunity_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("opportunities.id"), nullable=False
    )
    # Logical reference to buyer_activities.id (verified via BuyerPublicService)
    activity_id: Mapped[UUID] = mapped_column(UUID_TYPE, nullable=False)
    department_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=False
    )
    linked_by_user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=False
    )
    linked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    __table_args__ = (
        UniqueConstraint("opportunity_id", "activity_id", name="uq_opp_activity_link"),
        Index("ix_opp_activity_links_act", "activity_id"),
    )


class OpportunityNextAction(Base):
    __tablename__ = "opportunity_next_actions"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    opportunity_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("opportunities.id"), nullable=False
    )
    department_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=False
    )
    source_activity_id: Mapped[UUID | None] = mapped_column(UUID_TYPE, nullable=True)
    action_description: Mapped[str] = mapped_column(Text, nullable=False)
    responsible_user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=False
    )
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    priority: Mapped[str] = mapped_column(String(8), nullable=False, default="B")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="not_started")
    result: Mapped[str | None] = mapped_column(Text, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    reschedule_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    previous_due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    last_reschedule_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    __table_args__ = (
        Index("ix_opp_next_actions_opp_status", "opportunity_id", "status", "due_date"),
        Index("ix_opp_next_actions_resp_status", "responsible_user_id", "status", "due_date"),
    )


class OpportunityOrderLink(Base):
    """Many-to-Many link between Opportunity and 05-export-order + Actual Order Profit allocation (Sections 33-36)."""

    __tablename__ = "opportunity_order_links"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    link_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    department_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=False
    )
    opportunity_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("opportunities.id"), nullable=False
    )
    # Cross-module logical reference to 05-export-order (verified via ExportOrderPublicService)
    order_id: Mapped[UUID] = mapped_column(UUID_TYPE, nullable=False)
    allocated_profit_usd: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    allocation_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    allocation_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pending"
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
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
        Index(
            "uq_opp_order_active_link",
            "opportunity_id",
            "order_id",
            unique=True,
            postgresql_where=text("is_active IS TRUE"),
            sqlite_where=text("is_active = 1"),
        ),
        Index("ix_opp_order_links_order", "order_id", "is_active"),
        Index("ix_opp_order_links_dept", "department_id", "is_active"),
    )


class OpportunityOrderLinkHistory(Base):
    __tablename__ = "opportunity_order_link_history"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    order_id: Mapped[UUID] = mapped_column(UUID_TYPE, nullable=False)
    department_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=False
    )
    action: Mapped[str] = mapped_column(String(48), nullable=False)
    before_data: Mapped[dict[str, Any] | None] = mapped_column(JSON_TYPE, nullable=True)
    after_data: Mapped[dict[str, Any] | None] = mapped_column(JSON_TYPE, nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    acted_by_user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=False
    )
    acted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    __table_args__ = (Index("ix_opp_order_link_hist_order", "order_id", "acted_at"),)


class OpportunityAlert(Base):
    """Module 2 governance alerts & 4-level escalation (Section 39)."""

    __tablename__ = "opportunity_alerts"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    alert_type: Mapped[str] = mapped_column(String(64), nullable=False)
    dedup_key: Mapped[str | None] = mapped_column(String(200), nullable=True)
    department_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=True
    )
    group_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("sales_groups.id"), nullable=True
    )
    opportunity_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("opportunities.id"), nullable=True
    )
    target_entity_id: Mapped[UUID | None] = mapped_column(UUID_TYPE, nullable=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    current_level: Mapped[str] = mapped_column(String(32), nullable=False)
    assigned_to_user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="new")
    resolution_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    escalation_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    history: Mapped[list["OpportunityAlertHistory"]] = relationship(
        back_populates="alert",
        order_by="OpportunityAlertHistory.acted_at.asc()",
    )

    __table_args__ = (
        Index("ix_opp_alerts_assignee_status", "assigned_to_user_id", "status"),
        Index("ix_opp_alerts_dept_status", "department_id", "status"),
        Index("ix_opp_alerts_dedup", "dedup_key"),
    )


class OpportunityAlertHistory(Base):
    __tablename__ = "opportunity_alert_history"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    alert_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("opportunity_alerts.id"), nullable=False
    )
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    from_level: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_level: Mapped[str | None] = mapped_column(String(32), nullable=True)
    assigned_to_user_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=True
    )
    acted_by_user_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=True
    )
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    acted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    alert: Mapped[OpportunityAlert] = relationship(back_populates="history")

    __table_args__ = (Index("ix_opp_alert_hist_alert", "alert_id", "acted_at"),)
