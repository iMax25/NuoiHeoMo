"""Pydantic v2 schemas for Module 2 (02-opportunity). All Decimals serialize as exact strings."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import Field, model_validator

from app.core.schemas import BaseSchema
from app.shared.enums import (
    AlertStatus,
    DataCompleteness,
    InteractionQuality,
    InteractionType,
    NegotiationTopic,
    OpportunityNextActionStatus,
    OpportunityPriority,
    OpportunityStage,
    OpportunityWonType,
    PricingMode,
    QuotationStatus,
)

# ---------------- Line Items & Competitors ----------------


class LineItemInput(BaseSchema):
    product_group_id: UUID
    product_id: UUID | None = None
    product_name: str | None = Field(default=None, min_length=1, max_length=200)
    product_specification: str | None = Field(default=None, max_length=4000)
    quantity: Decimal | None = Field(default=None, gt=Decimal("0"))
    unit: str | None = Field(default=None, max_length=32)
    packaging: str | None = Field(default=None, max_length=255)
    pricing_mode: PricingMode = PricingMode.UNIT_BASED
    currency_code: str = Field(default="USD", min_length=3, max_length=3)
    target_unit_price: Decimal | None = Field(default=None, ge=Decimal("0"))
    target_amount: Decimal | None = Field(default=None, ge=Decimal("0"))
    unit_selling_price: Decimal | None = Field(default=None, ge=Decimal("0"))
    unit_purchasing_price: Decimal | None = Field(default=None, ge=Decimal("0"))
    estimated_selling_amount: Decimal | None = Field(default=None, ge=Decimal("0"))
    estimated_purchasing_amount: Decimal | None = Field(default=None, ge=Decimal("0"))
    required_delivery_time: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def validate_product(self) -> "LineItemInput":
        if self.product_id is None and not (self.product_name or "").strip():
            raise ValueError("Bắt buộc chọn sản phẩm từ danh mục hoặc nhập tên sản phẩm cụ thể.")
        return self


class LineItemUpdateRequest(BaseSchema):
    product_group_id: UUID | None = None
    product_id: UUID | None = None
    product_name: str | None = Field(default=None, min_length=1, max_length=200)
    product_specification: str | None = Field(default=None, max_length=4000)
    quantity: Decimal | None = Field(default=None, gt=Decimal("0"))
    unit: str | None = Field(default=None, max_length=32)
    packaging: str | None = Field(default=None, max_length=255)
    pricing_mode: PricingMode | None = None
    currency_code: str | None = Field(default=None, min_length=3, max_length=3)
    target_unit_price: Decimal | None = Field(default=None, ge=Decimal("0"))
    target_amount: Decimal | None = Field(default=None, ge=Decimal("0"))
    unit_selling_price: Decimal | None = Field(default=None, ge=Decimal("0"))
    unit_purchasing_price: Decimal | None = Field(default=None, ge=Decimal("0"))
    estimated_selling_amount: Decimal | None = Field(default=None, ge=Decimal("0"))
    estimated_purchasing_amount: Decimal | None = Field(default=None, ge=Decimal("0"))
    required_delivery_time: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=2000)
    reason: str | None = Field(default=None, max_length=1000)


class LineItemRemoveRequest(BaseSchema):
    reason: str = Field(min_length=3, max_length=1000)


class OpportunityLineItemOut(BaseSchema):
    id: UUID
    opportunity_id: UUID
    line_no: int
    product_group_id: UUID
    product_group_name: str | None = None
    product_id: UUID | None
    product_name: str
    product_specification: str | None
    quantity: Decimal | None
    unit: str | None
    packaging: str | None
    pricing_mode: PricingMode
    currency_code: str
    target_unit_price: Decimal | None
    target_amount: Decimal | None
    unit_selling_price: Decimal | None
    unit_purchasing_price: Decimal | None
    estimated_selling_amount: Decimal | None
    estimated_purchasing_amount: Decimal | None
    exchange_rate_to_usd: Decimal
    rate_effective_date: date | None
    estimated_selling_usd: Decimal | None
    estimated_purchasing_usd: Decimal | None
    allocated_export_cost_usd: Decimal
    estimated_profit_usd: Decimal | None
    is_calculable: bool
    required_delivery_time: str | None
    notes: str | None
    is_active: bool
    removed_at: datetime | None
    removal_reason: str | None


class LineItemHistoryOut(BaseSchema):
    id: UUID
    opportunity_id: UUID
    line_item_id: UUID
    action: str
    before_data: dict[str, Any] | None
    after_data: dict[str, Any] | None
    reason: str | None
    acted_by_user_id: UUID
    acted_by_name: str | None = None
    acted_at: datetime


class CompetitorCreateRequest(BaseSchema):
    competitor_name: str = Field(min_length=2, max_length=200)
    competitor_country_code: str | None = Field(default=None, min_length=2, max_length=2)
    competitor_price: Decimal | None = Field(default=None, ge=Decimal("0"))
    competitor_currency_code: str | None = Field(default=None, min_length=3, max_length=3)
    competitor_price_unit: str | None = Field(default=None, max_length=32)
    competitor_advantages: str | None = Field(default=None, max_length=2000)
    reason_buyer_chooses: str | None = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=2000)


class CompetitorUpdateRequest(BaseSchema):
    competitor_name: str | None = Field(default=None, min_length=2, max_length=200)
    competitor_country_code: str | None = Field(default=None, min_length=2, max_length=2)
    competitor_price: Decimal | None = Field(default=None, ge=Decimal("0"))
    competitor_currency_code: str | None = Field(default=None, min_length=3, max_length=3)
    competitor_price_unit: str | None = Field(default=None, max_length=32)
    competitor_advantages: str | None = Field(default=None, max_length=2000)
    reason_buyer_chooses: str | None = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=2000)
    is_active: bool | None = None


class CompetitorOut(BaseSchema):
    id: UUID
    opportunity_id: UUID
    competitor_name: str
    competitor_country_code: str | None
    competitor_price: Decimal | None
    competitor_currency_code: str | None
    competitor_price_unit: str | None
    competitor_advantages: str | None
    reason_buyer_chooses: str | None
    notes: str | None
    is_active: bool
    created_at: datetime


# ---------------- Opportunity Core ----------------


class OpportunityCreateRequest(BaseSchema):
    buyer_id: UUID
    line_items: list[LineItemInput] = Field(min_length=1)
    opportunity_name: str | None = Field(default=None, min_length=2, max_length=255)
    primary_contact_id: UUID | None = None
    owner_user_id: UUID | None = None
    buying_requirement: str | None = Field(default=None, max_length=4000)
    expected_purchase_time: str | None = Field(default=None, max_length=120)
    expected_purchase_date: date | None = None
    destination_country_code: str | None = Field(default=None, min_length=2, max_length=2)
    destination_port: str | None = Field(default=None, max_length=150)
    incoterms: str | None = Field(default=None, max_length=32)
    expected_delivery_time: str | None = Field(default=None, max_length=120)
    final_destination: str | None = Field(default=None, max_length=255)
    currency_code: str = Field(default="USD", min_length=3, max_length=3)
    payment_terms: str | None = Field(default=None, max_length=64)
    payment_details: str | None = Field(default=None, max_length=2000)


class OpportunityUpdateRequest(BaseSchema):
    opportunity_name: str | None = Field(default=None, min_length=2, max_length=255)
    primary_contact_id: UUID | None = None
    buying_requirement: str | None = Field(default=None, max_length=4000)
    expected_purchase_time: str | None = Field(default=None, max_length=120)
    expected_purchase_date: date | None = None
    destination_country_code: str | None = Field(default=None, min_length=2, max_length=2)
    destination_port: str | None = Field(default=None, max_length=150)
    incoterms: str | None = Field(default=None, max_length=32)
    expected_delivery_time: str | None = Field(default=None, max_length=120)
    final_destination: str | None = Field(default=None, max_length=255)
    currency_code: str | None = Field(default=None, min_length=3, max_length=3)
    payment_terms: str | None = Field(default=None, max_length=64)
    payment_details: str | None = Field(default=None, max_length=2000)
    no_next_action_reason: str | None = Field(default=None, max_length=1000)
    expected_updated_at: datetime | None = None


class OpportunityAssignRequest(BaseSchema):
    owner_user_id: UUID
    reason: str = Field(min_length=3, max_length=1000)


class OpportunityPriorityProposalCreate(BaseSchema):
    proposed_priority: OpportunityPriority
    proposal_reason: str = Field(min_length=3, max_length=1000)


class OpportunityPriorityProposalDecide(BaseSchema):
    decision: Literal["approved", "adjusted", "rejected"]
    approved_priority: OpportunityPriority | None = None
    decision_reason: str = Field(min_length=3, max_length=1000)

    @model_validator(mode="after")
    def validate_adjusted(self) -> "OpportunityPriorityProposalDecide":
        if self.decision == "adjusted" and self.approved_priority is None:
            raise ValueError("Khi điều chỉnh Priority, bắt buộc chọn approved_priority (A/B/C).")
        return self


class OpportunityPriorityProposalOut(BaseSchema):
    id: UUID
    opportunity_id: UUID
    opportunity_code: str | None = None
    opportunity_name: str | None = None
    department_id: UUID
    proposed_priority: OpportunityPriority
    proposal_reason: str
    proposed_by_user_id: UUID
    proposed_by_name: str | None = None
    proposed_at: datetime
    decision_status: str
    approved_priority: OpportunityPriority | None
    decided_by_user_id: UUID | None
    decided_at: datetime | None
    decision_reason: str | None


class OpportunityOut(BaseSchema):
    id: UUID
    opportunity_code: str
    opportunity_name: str
    department_id: UUID
    department_code: str | None = None
    department_name: str | None = None
    buyer_id: UUID
    buyer_code: str | None = None
    buyer_master_id: UUID | None = None
    master_buyer_code: str | None = None
    buyer_display_name: str | None = None
    buyer_country_code: str | None = None
    primary_contact_id: UUID | None
    owner_user_id: UUID | None
    owner_full_name: str | None = None
    assignment_status: str
    pipeline_stage: OpportunityStage
    stage_entered_at: datetime
    is_on_hold: bool
    on_hold_reason: str | None
    on_hold_review_date: date | None
    on_hold_since: datetime | None
    won_type: OpportunityWonType | None
    won_at: datetime | None
    lost_at: datetime | None
    lost_reason: str | None
    is_post_dispute_locked: bool
    priority: OpportunityPriority | None
    data_completeness: DataCompleteness
    buying_requirement: str | None
    expected_purchase_time: str | None
    expected_purchase_date: date | None
    destination_country_code: str | None
    destination_port: str | None
    incoterms: str | None
    expected_delivery_time: str | None
    final_destination: str | None
    currency_code: str
    payment_terms: str | None
    payment_details: str | None
    custom_exchange_rate: Decimal | None
    custom_exchange_rate_currency: str | None
    current_profit_version_no: int
    estimated_revenue_usd: Decimal | None
    estimated_purchasing_cost_usd: Decimal | None
    estimated_export_cost_usd: Decimal
    allocated_export_cost_usd: Decimal
    unallocated_export_cost_usd: Decimal = Decimal("0.0000")
    estimated_profit_usd: Decimal | None
    is_profit_calculable: bool
    profit_status_message: str | None = None
    profit_confirmed_by_user_id: UUID | None
    profit_confirmed_at: datetime | None
    actual_allocated_profit_usd: Decimal = Decimal("0.0000")
    last_activity_at: datetime | None
    last_substantive_activity_at: datetime | None
    next_action_due_date: date | None
    no_next_action_reason: str | None
    line_items: list[OpportunityLineItemOut] = Field(default_factory=list)
    competitors: list[CompetitorOut] = Field(default_factory=list)
    created_at: datetime
    created_by_user_id: UUID
    updated_at: datetime
    updated_by_user_id: UUID


# ---------------- Pipeline Stage, Won, Override, Lost, On Hold ----------------


class OpportunityDirectStageUpdate(BaseSchema):
    pipeline_stage: Literal[
        "identified_need",
        "inquiry_rfq_received",
        "sourcing_costing",
        "quotation_sent",
        "negotiation",
    ]
    reason: str = Field(min_length=2, max_length=1000)


StageRequestKind = Literal[
    "won_full_deposit",
    "won_director_override",
    "lost",
    "restore_lost",
    "on_hold",
    "resume_from_hold",
]


class OpportunityStageRequestCreate(BaseSchema):
    request_kind: StageRequestKind
    proposal_reason: str = Field(min_length=3, max_length=2000)
    target_stage: OpportunityStage | None = None
    # Deposit / Director Override fields
    deposit_amount_due: Decimal | None = Field(default=None, ge=Decimal("0"))
    actual_deposit_received: Decimal | None = Field(default=None, ge=Decimal("0"))
    deposit_currency_code: str | None = Field(default=None, min_length=3, max_length=3)
    deposit_received_date: date | None = None
    receiving_company_account_id: UUID | None = None
    accounting_verification_note: str | None = Field(default=None, max_length=2000)
    override_reason: str | None = Field(default=None, max_length=2000)
    override_conditions: str | None = Field(default=None, max_length=2000)
    # On Hold review date
    on_hold_review_date: date | None = None

    @model_validator(mode="after")
    def validate_by_kind(self) -> "OpportunityStageRequestCreate":
        if self.request_kind == "won_full_deposit":
            if self.deposit_amount_due is None or self.actual_deposit_received is None:
                raise ValueError("Xác nhận Won đủ Deposit bắt buộc nhập số tiền Deposit phải nhận và thực tế đã nhận.")
            if self.deposit_amount_due <= Decimal("0"):
                raise ValueError("Số tiền Deposit phải nhận phải lớn hơn 0.")
            if self.actual_deposit_received < self.deposit_amount_due:
                raise ValueError(
                    "Chưa nhận đủ tiền Deposit. Vui lòng chuyển sang đề xuất ngoại lệ Director Override để Giám đốc phê duyệt."
                )
            if not self.deposit_currency_code or self.deposit_received_date is None:
                raise ValueError("Bắt buộc nhập đồng tiền và ngày nhận tiền Deposit.")
            if self.receiving_company_account_id is None:
                raise ValueError("Bắt buộc chọn tài khoản ngân hàng công ty nhận tiền Deposit.")
        elif self.request_kind == "won_director_override":
            if self.deposit_amount_due is None or self.actual_deposit_received is None:
                raise ValueError("Director Override bắt buộc ghi rõ số tiền Deposit phải nhận và thực tế đã nhận.")
            if not (self.override_reason or "").strip():
                raise ValueError("Director Override bắt buộc nhập lý do ngoại lệ.")
        elif self.request_kind == "restore_lost":
            if self.target_stage not in {
                OpportunityStage.IDENTIFIED_NEED,
                OpportunityStage.INQUIRY_RFQ_RECEIVED,
                OpportunityStage.SOURCING_COSTING,
                OpportunityStage.QUOTATION_SENT,
                OpportunityStage.NEGOTIATION,
            }:
                raise ValueError("Khôi phục Lost bắt buộc chọn một giai đoạn Pipeline hoạt động (1–5).")
        return self


class OpportunityStageRequestDecide(BaseSchema):
    decision: Literal["approved", "rejected"]
    decision_note: str | None = Field(default=None, max_length=2000)
    accounting_verification_note: str | None = Field(default=None, max_length=2000)
    override_conditions: str | None = Field(default=None, max_length=2000)


class OpportunityStageRequestOut(BaseSchema):
    id: UUID
    opportunity_id: UUID
    opportunity_code: str | None = None
    opportunity_name: str | None = None
    department_id: UUID
    request_kind: str
    from_stage: str
    target_stage: str | None
    proposal_reason: str
    deposit_amount_due: Decimal | None
    actual_deposit_received: Decimal | None
    outstanding_deposit: Decimal | None
    deposit_currency_code: str | None
    deposit_received_date: date | None
    receiving_company_account_id: UUID | None
    accounting_verification_note: str | None
    override_reason: str | None
    override_conditions: str | None
    on_hold_review_date: date | None
    proposed_by_user_id: UUID
    proposed_by_name: str | None = None
    proposed_at: datetime
    decision_status: str
    decided_by_user_id: UUID | None
    decided_by_name: str | None = None
    decided_at: datetime | None
    decision_note: str | None


class OpportunityStageHistoryOut(BaseSchema):
    id: UUID
    opportunity_id: UUID
    from_stage: str | None
    to_stage: str
    event_type: str
    won_type: str | None
    reason: str
    request_id: UUID | None
    acted_by_user_id: UUID
    acted_by_name: str | None = None
    acted_at: datetime


# ---------------- Estimated Profit, Export Costs & FX ----------------


class ExportCostItemCreate(BaseSchema):
    cost_category_code: str = Field(min_length=2, max_length=64)
    cost_name: str = Field(min_length=2, max_length=200)
    original_currency_code: str = Field(default="USD", min_length=3, max_length=3)
    original_amount: Decimal = Field(ge=Decimal("0"))
    service_provider: str | None = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=1000)


class ExportCostItemUpdate(BaseSchema):
    cost_category_code: str | None = Field(default=None, min_length=2, max_length=64)
    cost_name: str | None = Field(default=None, min_length=2, max_length=200)
    original_currency_code: str | None = Field(default=None, min_length=3, max_length=3)
    original_amount: Decimal | None = Field(default=None, ge=Decimal("0"))
    service_provider: str | None = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=1000)


class ExportCostItemOut(BaseSchema):
    id: UUID
    opportunity_id: UUID
    cost_category_code: str
    cost_category_name: str | None = None
    cost_name: str
    original_currency_code: str
    original_amount: Decimal
    exchange_rate_to_usd: Decimal
    rate_effective_date: date
    amount_usd: Decimal
    service_provider: str | None
    notes: str | None
    is_active: bool
    created_at: datetime


class ExportCostAllocationEntry(BaseSchema):
    line_item_id: UUID
    allocated_amount_usd: Decimal = Field(ge=Decimal("0"))
    allocation_note: str | None = Field(default=None, max_length=500)


class ExportCostAllocationsUpdate(BaseSchema):
    allocations: list[ExportCostAllocationEntry]
    reason: str = Field(min_length=2, max_length=1000)


class ExportCostAllocationSummaryOut(BaseSchema):
    total_export_cost_usd: Decimal
    total_allocated_usd: Decimal
    unallocated_usd: Decimal
    is_balanced: bool
    warning_message: str | None = None
    allocations: list[dict[str, Any]]


class FxRateRequestCreate(BaseSchema):
    from_currency: str = Field(min_length=3, max_length=3)
    proposed_rate: Decimal = Field(gt=Decimal("0"))
    reason: str = Field(min_length=3, max_length=1000)


class FxRateRequestDecide(BaseSchema):
    decision: Literal["approved", "rejected"]
    decision_note: str | None = Field(default=None, max_length=1000)


class FxRateRequestOut(BaseSchema):
    id: UUID
    opportunity_id: UUID
    opportunity_code: str | None = None
    department_id: UUID
    from_currency: str
    to_currency: str
    system_rate_snapshot: Decimal
    proposed_rate: Decimal
    deviation_pct: Decimal
    required_approver_role: str
    reason: str
    proposed_by_user_id: UUID
    proposed_by_name: str | None = None
    proposed_at: datetime
    decision_status: str
    decided_by_user_id: UUID | None
    decided_at: datetime | None
    decision_note: str | None


class ProfitVersionCreateRequest(BaseSchema):
    adjustment_reason: str = Field(min_length=3, max_length=1000)
    submit_for_confirmation: bool = False


class ProfitVersionConfirmRequest(BaseSchema):
    decision: Literal["confirmed", "adjustment_requested"]
    note: str = Field(min_length=3, max_length=1000)


class ProfitVersionOut(BaseSchema):
    id: UUID
    opportunity_id: UUID
    version_no: int
    estimated_revenue_usd: Decimal
    estimated_purchasing_cost_usd: Decimal
    estimated_export_cost_usd: Decimal
    estimated_profit_usd: Decimal
    unallocated_export_cost_usd: Decimal
    line_items_snapshot: list[dict[str, Any]]
    export_costs_snapshot: list[dict[str, Any]]
    exchange_rates_snapshot: dict[str, Any]
    adjustment_reason: str
    confirmation_status: str
    confirmed_by_user_id: UUID | None
    confirmed_at: datetime | None
    confirmation_note: str | None
    created_by_user_id: UUID
    created_by_name: str | None = None
    created_at: datetime


# ---------------- Quotations & Approvals ----------------


class QuotationItemInput(BaseSchema):
    line_item_id: UUID | None = None
    product_group_id: UUID
    product_name: str = Field(min_length=1, max_length=200)
    product_specification: str | None = Field(default=None, max_length=4000)
    quantity: Decimal | None = Field(default=None, gt=Decimal("0"))
    unit: str | None = Field(default=None, max_length=32)
    packaging: str | None = Field(default=None, max_length=255)
    unit_selling_price: Decimal | None = Field(default=None, ge=Decimal("0"))
    total_selling_amount: Decimal = Field(ge=Decimal("0"))
    notes: str | None = Field(default=None, max_length=1000)


class QuotationCreateRequest(BaseSchema):
    quotation_date: date | None = None
    currency_code: str | None = Field(default=None, min_length=3, max_length=3)
    incoterms: str | None = Field(default=None, max_length=32)
    payment_terms: str | None = Field(default=None, max_length=64)
    payment_details: str | None = Field(default=None, max_length=2000)
    delivery_time: str | None = Field(default=None, max_length=120)
    validity_date: date | None = None
    commercial_terms_note: str | None = Field(default=None, max_length=2000)
    file_attachment_id: UUID | None = None
    items: list[QuotationItemInput] | None = None
    supersedes_quotation_id: UUID | None = None


class QuotationUpdateDraftRequest(BaseSchema):
    quotation_date: date | None = None
    incoterms: str | None = Field(default=None, max_length=32)
    payment_terms: str | None = Field(default=None, max_length=64)
    payment_details: str | None = Field(default=None, max_length=2000)
    delivery_time: str | None = Field(default=None, max_length=120)
    validity_date: date | None = None
    commercial_terms_note: str | None = Field(default=None, max_length=2000)
    file_attachment_id: UUID | None = None
    items: list[QuotationItemInput] | None = None


class QuotationSubmitRequest(BaseSchema):
    comment: str | None = Field(default=None, max_length=1000)


class QuotationDecideRequest(BaseSchema):
    action: Literal[
        "approved",
        "forwarded_to_group",
        "endorsed_to_director",
        "revision_requested",
        "rejected",
    ]
    comment: str = Field(min_length=2, max_length=2000)


class QuotationMarkSentRequest(BaseSchema):
    sent_channel: Literal["outlook_email", "whatsapp", "other"] = "outlook_email"
    note: str | None = Field(default=None, max_length=1000)


class QuotationItemOut(BaseSchema):
    id: UUID
    line_item_id: UUID | None
    line_no: int
    product_group_id: UUID
    product_name: str
    product_specification: str | None
    quantity: Decimal | None
    unit: str | None
    packaging: str | None
    unit_selling_price: Decimal | None
    total_selling_amount: Decimal
    notes: str | None


class QuotationApprovalOut(BaseSchema):
    id: UUID
    step_role: str
    action: str
    actor_user_id: UUID
    actor_name: str | None = None
    comment: str | None
    acted_at: datetime


class QuotationOut(BaseSchema):
    id: UUID
    opportunity_id: UUID
    opportunity_code: str | None = None
    opportunity_name: str | None = None
    department_id: UUID
    version_no: int
    quotation_code: str
    quotation_date: date
    currency_code: str
    exchange_rate_to_usd: Decimal
    incoterms: str | None
    payment_terms: str | None
    payment_details: str | None
    delivery_time: str | None
    validity_date: date | None
    commercial_terms_note: str | None
    total_selling_amount: Decimal
    total_selling_usd: Decimal
    linked_profit_version_id: UUID | None
    estimated_profit_usd: Decimal | None
    estimated_margin_pct: Decimal | None
    file_attachment_id: UUID | None
    approval_status: QuotationStatus
    requires_executive_approval: bool
    escalation_trigger_reason: str | None
    prepared_by_user_id: UUID
    prepared_by_name: str | None = None
    approved_by_user_id: UUID | None
    approved_by_name: str | None = None
    approved_at: datetime | None
    sent_at: datetime | None
    sent_by_user_id: UUID | None
    sent_channel: str | None
    supersedes_quotation_id: UUID | None
    items: list[QuotationItemOut] = Field(default_factory=list)
    approvals: list[QuotationApprovalOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


# ---------------- Engagement: Negotiations, Activities, Next Actions ----------------


class NegotiationNoteCreate(BaseSchema):
    topic: NegotiationTopic
    summary: str = Field(min_length=2, max_length=4000)
    previous_terms: str | None = Field(default=None, max_length=2000)
    agreed_or_proposed_terms: str | None = Field(default=None, max_length=2000)
    occurred_at: datetime | None = None

    @model_validator(mode="after")
    def validate_occurred_at(self) -> "NegotiationNoteCreate":
        if self.occurred_at is not None:
            occ = (
                self.occurred_at.astimezone(UTC)
                if self.occurred_at.tzinfo
                else self.occurred_at.replace(tzinfo=UTC)
            )
            if occ > datetime.now(UTC) + timedelta(minutes=2):
                raise ValueError("Thời điểm ghi nhận đàm phán không được ở trong tương lai.")
        return self


class NegotiationNoteUpdate(BaseSchema):
    summary: str | None = Field(default=None, min_length=2, max_length=4000)
    previous_terms: str | None = Field(default=None, max_length=2000)
    agreed_or_proposed_terms: str | None = Field(default=None, max_length=2000)
    edit_reason: str = Field(min_length=3, max_length=1000)


class NegotiationNoteOut(BaseSchema):
    id: UUID
    opportunity_id: UUID
    topic: NegotiationTopic
    summary: str
    previous_terms: str | None
    agreed_or_proposed_terms: str | None
    occurred_at: datetime
    edit_history: list[dict[str, Any]]
    created_by_user_id: UUID
    created_by_name: str | None = None
    created_at: datetime
    updated_at: datetime


class OpportunityActivityCreate(BaseSchema):
    contact_id: UUID | None = None
    interaction_type: InteractionType
    interaction_quality: InteractionQuality = InteractionQuality.ORDINARY
    is_unanswered_outreach: bool = False
    occurred_at: datetime | None = None
    summary: str = Field(min_length=2, max_length=4000)
    result: str | None = Field(default=None, max_length=4000)
    additional_opportunity_ids: list[UUID] = Field(default_factory=list)
    next_action_description: str | None = Field(default=None, max_length=1000)
    next_action_due_date: date | None = None
    next_action_priority: OpportunityPriority = OpportunityPriority.B

    @model_validator(mode="after")
    def validate_unanswered(self) -> "OpportunityActivityCreate":
        if (
            self.is_unanswered_outreach
            and self.interaction_quality == InteractionQuality.SUBSTANTIVE
        ):
            raise ValueError(
                "Liên hệ một chiều chưa có phản hồi không được tính là tương tác thực chất."
            )
        if self.next_action_description and self.next_action_due_date is None:
            raise ValueError("Bắt buộc nhập hạn hoàn thành cho Next Action kèm theo.")
        if self.occurred_at is not None:
            occ = (
                self.occurred_at.astimezone(UTC)
                if self.occurred_at.tzinfo
                else self.occurred_at.replace(tzinfo=UTC)
            )
            if occ > datetime.now(UTC) + timedelta(minutes=2):
                raise ValueError("Thời điểm tương tác (occurred_at) không được ở trong tương lai.")
        return self


class LinkExistingActivityRequest(BaseSchema):
    activity_id: UUID


class OpportunityNextActionCreate(BaseSchema):
    action_description: str = Field(min_length=3, max_length=1000)
    due_date: date
    priority: OpportunityPriority = OpportunityPriority.B
    responsible_user_id: UUID | None = None
    source_activity_id: UUID | None = None


class OpportunityNextActionUpdateStatus(BaseSchema):
    status: Literal["not_started", "in_progress"]


class OpportunityNextActionComplete(BaseSchema):
    result: str = Field(min_length=2, max_length=2000)
    follow_up_action_description: str | None = Field(default=None, max_length=1000)
    follow_up_due_date: date | None = None


class OpportunityNextActionReschedule(BaseSchema):
    new_due_date: date
    reason: str = Field(min_length=3, max_length=1000)


class OpportunityNextActionOut(BaseSchema):
    id: UUID
    opportunity_id: UUID
    opportunity_code: str | None = None
    opportunity_name: str | None = None
    department_id: UUID
    source_activity_id: UUID | None
    action_description: str
    responsible_user_id: UUID
    responsible_user_name: str | None = None
    due_date: date
    priority: OpportunityPriority
    status: OpportunityNextActionStatus
    display_status: str
    is_overdue: bool
    is_due_today: bool
    result: str | None
    completed_at: datetime | None
    reschedule_count: int
    previous_due_date: date | None
    last_reschedule_reason: str | None
    created_at: datetime
    updated_at: datetime


# ---------------- Order Links & Profit Allocations ----------------


class OpportunityOrderLinkCreate(BaseSchema):
    order_id: UUID
    allocated_profit_usd: Decimal | None = None
    allocation_note: str | None = Field(default=None, max_length=1000)


class OrderProfitAllocationEntry(BaseSchema):
    opportunity_id: UUID
    allocated_profit_usd: Decimal
    allocation_note: str | None = Field(default=None, max_length=1000)


class OrderProfitAllocationsPut(BaseSchema):
    allocations: list[OrderProfitAllocationEntry] = Field(min_length=1)
    confirm_complete: bool = True
    reason: str = Field(min_length=2, max_length=1000)


class OpportunityOrderLinkOut(BaseSchema):
    id: UUID
    link_code: str
    department_id: UUID
    opportunity_id: UUID
    opportunity_code: str | None = None
    opportunity_name: str | None = None
    order_id: UUID
    order_code: str | None = None
    order_confirmation_date: date | None = None
    order_actual_profit_usd: Decimal | None = None
    order_profit_status: str | None = None
    allocated_profit_usd: Decimal
    allocation_note: str | None
    allocation_status: str
    is_active: bool
    created_at: datetime


# ---------------- Alerts & Department Thresholds ----------------


class OpportunityAlertStatusUpdate(BaseSchema):
    status: AlertStatus
    resolution_reason: str | None = Field(default=None, max_length=1000)


class DepartmentAlertThresholdUpsert(BaseSchema):
    setting_key: str = Field(min_length=3, max_length=128)
    value: Any
    reason: str = Field(min_length=3, max_length=1000)
