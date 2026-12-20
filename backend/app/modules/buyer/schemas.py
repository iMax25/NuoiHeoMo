import re
from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import EmailStr, Field, field_validator, model_validator

from app.core.schemas import BaseSchema
from app.shared.enums import (
    ActivityScope,
    BuyerStatus,
    InteractionQuality,
    InteractionType,
    PotentialLevel,
    SpecialClassification,
)

_DANGEROUS_URL_SCHEME_RE = re.compile(r"^\s*([a-zA-Z][a-zA-Z0-9+.-]*):")


def _validate_safe_web_url(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    match = _DANGEROUS_URL_SCHEME_RE.match(cleaned)
    if match and match.group(1).lower() not in {"http", "https"}:
        raise ValueError("URL chỉ chấp nhận giao thức http:// hoặc https://.")
    return cleaned

AssignmentStatus = Literal["assigned", "unassigned", "pending_reassignment"]


class ProductGroupBrief(BaseSchema):
    id: UUID
    code: str
    name: str


class ContactCreateRequest(BaseSchema):
    contact_name: str = Field(min_length=1, max_length=200)
    job_title: str | None = Field(default=None, max_length=150)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=64)
    whatsapp: str | None = Field(default=None, max_length=64)
    is_primary: bool = False
    reason: str | None = Field(default=None, max_length=500)


class ContactUpdateRequest(BaseSchema):
    contact_name: str | None = Field(default=None, min_length=1, max_length=200)
    job_title: str | None = Field(default=None, max_length=150)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=64)
    whatsapp: str | None = Field(default=None, max_length=64)
    is_active: bool | None = None


class SetPrimaryContactRequest(BaseSchema):
    reason: str | None = Field(default=None, max_length=500)


class ContactOut(BaseSchema):
    id: UUID
    buyer_id: UUID
    department_id: UUID
    contact_name: str
    job_title: str | None
    email: str | None
    phone: str | None
    whatsapp: str | None
    is_primary: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime


class PrimaryContactHistoryOut(BaseSchema):
    id: UUID
    buyer_id: UUID
    previous_contact_id: UUID | None
    new_contact_id: UUID | None
    changed_by_user_id: UUID
    changed_at: datetime
    reason: str | None


class BuyerCreateRequest(BaseSchema):
    legal_name: str | None = Field(default=None, max_length=255)
    trading_name: str | None = Field(default=None, max_length=255)
    abbreviated_name: str | None = Field(default=None, max_length=120)
    country_code: str = Field(min_length=2, max_length=2)
    city_state_province: str | None = Field(default=None, max_length=150)
    detailed_address: str | None = None
    website: str | None = Field(default=None, max_length=255)
    buyer_source: str = Field(min_length=2, max_length=64)
    buyer_source_other_detail: str | None = Field(default=None, max_length=255)
    buyer_type: str | None = Field(default=None, min_length=2, max_length=64)
    buyer_type_other_detail: str | None = Field(default=None, max_length=255)
    product_group_ids: list[UUID] = Field(default_factory=list)
    # Role-governed optional routing fields
    department_id: UUID | None = None
    owner_user_id: UUID | None = None
    leave_unassigned: bool = False
    # Optional initial primary contact on creation
    initial_contact: ContactCreateRequest | None = None

    @field_validator("website")
    @classmethod
    def validate_website_url(cls, value: str | None) -> str | None:
        return _validate_safe_web_url(value)

    @model_validator(mode="after")
    def validate_business_rules(self) -> "BuyerCreateRequest":
        names = [
            (self.legal_name or "").strip(),
            (self.trading_name or "").strip(),
            (self.abbreviated_name or "").strip(),
        ]
        if not any(names):
            raise ValueError(
                "Bắt buộc nhập ít nhất một trường tên công ty (Legal Name, Trading Name hoặc Abbreviated Name)."
            )
        self.buyer_source = self.buyer_source.strip().lower()
        if self.buyer_type is not None:
            cleaned_bt = self.buyer_type.strip().lower()
            self.buyer_type = cleaned_bt or None
        if self.buyer_source == "other" and not (self.buyer_source_other_detail or "").strip():
            raise ValueError("Khi chọn Buyer Source là Other, bắt buộc ghi rõ nguồn.")
        if self.buyer_type == "other" and not (self.buyer_type_other_detail or "").strip():
            raise ValueError("Khi chọn Buyer Type là Other, bắt buộc ghi chú chi tiết.")
        if self.leave_unassigned and self.owner_user_id is not None:
            raise ValueError("Không thể vừa chọn leave_unassigned vừa chỉ định owner_user_id.")
        return self


class BuyerUpdateRequest(BaseSchema):
    """Note: buyer_code and department_id are strictly immutable and omitted by design."""

    legal_name: str | None = Field(default=None, max_length=255)
    trading_name: str | None = Field(default=None, max_length=255)
    abbreviated_name: str | None = Field(default=None, max_length=120)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    city_state_province: str | None = Field(default=None, max_length=150)
    detailed_address: str | None = None
    website: str | None = Field(default=None, max_length=255)
    buyer_source: str | None = Field(default=None, min_length=2, max_length=64)
    buyer_source_other_detail: str | None = Field(default=None, max_length=255)
    buyer_type: str | None = Field(default=None, min_length=2, max_length=64)
    buyer_type_other_detail: str | None = Field(default=None, max_length=255)
    product_group_ids: list[UUID] | None = None

    @field_validator("website")
    @classmethod
    def validate_website_url(cls, value: str | None) -> str | None:
        return _validate_safe_web_url(value)


class BuyerAssignRequest(BaseSchema):
    owner_user_id: UUID
    reason: str | None = Field(default=None, max_length=500)


class BuyerReassignRequest(BaseSchema):
    new_owner_user_id: UUID
    reason: str = Field(min_length=3, max_length=1000)


class BuyerRevokePriorityRequest(BaseSchema):
    new_owner_user_id: UUID | None = None
    reason: str = Field(min_length=3, max_length=1000)


class BuyerAssignmentHistoryOut(BaseSchema):
    id: UUID
    buyer_id: UUID
    department_id: UUID
    previous_owner_user_id: UUID | None
    new_owner_user_id: UUID | None
    previous_assignment_status: str | None
    new_assignment_status: str
    event_type: str
    reason: str | None
    acted_by_user_id: UUID
    acted_at: datetime


class AssigneeOptionOut(BaseSchema):
    user_id: UUID
    full_name: str
    email: str
    role: str
    department_id: UUID | None


class BuyerOut(BaseSchema):
    id: UUID
    buyer_code: str
    department_id: UUID
    department_code: str | None = None
    department_name: str | None = None
    legal_name: str | None
    trading_name: str | None
    abbreviated_name: str | None
    display_name: str
    country_code: str
    country_name: str | None = None
    market_region_id: UUID
    market_region_name: str | None = None
    city_state_province: str | None
    detailed_address: str | None
    website: str | None
    normalized_domain: str | None
    buyer_source: str
    buyer_source_other_detail: str | None
    buyer_type: str | None
    buyer_type_other_detail: str | None
    status: BuyerStatus
    special_classification: SpecialClassification | None
    potential_level: PotentialLevel | None
    assignment_status: AssignmentStatus
    owner_user_id: UUID | None
    owner_full_name: str | None = None
    product_interests: list[ProductGroupBrief] = Field(default_factory=list)
    primary_contact: ContactOut | None = None
    last_interaction_at: datetime | None
    last_substantive_interaction_at: datetime | None
    next_action_due_date: date | None
    requires_next_action: bool = True
    has_overdue_next_action: bool = False
    created_at: datetime
    created_by_user_id: UUID
    updated_at: datetime
    updated_by_user_id: UUID


# ---------------- Phase 2: Status, Special Classification & Potential ----------------

StatusRequestKind = Literal[
    "status_change",
    "restore_status",
    "special_classification",
    "restore_special_classification",
]


class BuyerStatusDirectUpdateRequest(BaseSchema):
    status: BuyerStatus
    reason: str = Field(min_length=3, max_length=1000)


class BuyerStatusProposalCreateRequest(BaseSchema):
    request_kind: StatusRequestKind
    target_status: BuyerStatus | None = None
    target_special_classification: SpecialClassification | None = None
    proposal_reason: str = Field(min_length=3, max_length=1000)

    @model_validator(mode="after")
    def validate_targets(self) -> "BuyerStatusProposalCreateRequest":
        if self.request_kind == "status_change":
            if self.target_status not in {BuyerStatus.PAUSED, BuyerStatus.STOPPED}:
                raise ValueError(
                    "Đề xuất duyệt trạng thái chỉ áp dụng cho Tạm ngưng theo đuổi (paused) hoặc Ngừng khai thác (stopped)."
                )
        elif self.request_kind == "restore_status":
            if self.target_status not in {
                BuyerStatus.NEWLY_RECORDED,
                BuyerStatus.APPROACHING,
                BuyerStatus.DEVELOPING_RELATIONSHIP,
                BuyerStatus.HAS_OPPORTUNITY,
            }:
                raise ValueError(
                    "Đề xuất khôi phục trạng thái bắt buộc chọn một trạng thái khai thác hoạt động."
                )
        elif self.request_kind == "special_classification":
            if self.target_special_classification is None:
                raise ValueError("Bắt buộc chọn Not Qualified hoặc Inactive Business.")
        return self


class BuyerStatusRequestDecision(BaseSchema):
    decision: Literal["approved", "rejected"]
    decision_note: str | None = Field(default=None, max_length=1000)


class BuyerStatusRequestOut(BaseSchema):
    id: UUID
    buyer_id: UUID
    buyer_code: str | None = None
    buyer_display_name: str | None = None
    department_id: UUID
    request_kind: StatusRequestKind
    target_status: BuyerStatus | None
    target_special_classification: SpecialClassification | None
    proposal_reason: str
    proposed_by_user_id: UUID
    proposed_by_name: str | None = None
    proposed_at: datetime
    decision_status: Literal["pending", "approved", "rejected", "cancelled"]
    decided_by_user_id: UUID | None
    decided_at: datetime | None
    decision_note: str | None


class BuyerStatusHistoryOut(BaseSchema):
    id: UUID
    buyer_id: UUID
    department_id: UUID
    field_changed: str
    from_value: str | None
    to_value: str | None
    reason: str
    request_id: UUID | None
    acted_by_user_id: UUID
    acted_at: datetime


class BuyerPotentialProposalCreateRequest(BaseSchema):
    proposed_level: PotentialLevel
    criteria_product_fit: str | None = Field(default=None, max_length=1000)
    criteria_buying_scale: str | None = Field(default=None, max_length=1000)
    criteria_decision_maker_access: str | None = Field(default=None, max_length=1000)
    criteria_real_demand_evidence: str | None = Field(default=None, max_length=1000)
    proposal_reason: str = Field(min_length=3, max_length=1000)


class BuyerPotentialProposalDecision(BaseSchema):
    decision: Literal["approved", "adjusted", "rejected"]
    approved_level: PotentialLevel | None = None
    decision_reason: str = Field(min_length=3, max_length=1000)

    @model_validator(mode="after")
    def validate_adjusted(self) -> "BuyerPotentialProposalDecision":
        if self.decision == "adjusted" and self.approved_level is None:
            raise ValueError("Khi điều chỉnh mức tiềm năng, bắt buộc chọn approved_level (A/B/C).")
        return self


class BuyerPotentialProposalOut(BaseSchema):
    id: UUID
    buyer_id: UUID
    buyer_code: str | None = None
    buyer_display_name: str | None = None
    department_id: UUID
    proposed_level: PotentialLevel
    criteria_product_fit: str | None
    criteria_buying_scale: str | None
    criteria_decision_maker_access: str | None
    criteria_real_demand_evidence: str | None
    proposal_reason: str
    proposed_by_user_id: UUID
    proposed_by_name: str | None = None
    proposed_at: datetime
    decision_status: Literal["pending", "approved", "adjusted", "rejected"]
    approved_level: PotentialLevel | None
    decided_by_user_id: UUID | None
    decided_at: datetime | None
    decision_reason: str | None


class BuyerPotentialHistoryOut(BaseSchema):
    id: UUID
    buyer_id: UUID
    department_id: UUID
    from_level: PotentialLevel | None
    to_level: PotentialLevel
    proposed_by_user_id: UUID | None
    approved_by_user_id: UUID
    reason: str
    acted_at: datetime


# ---------------- Phase 2: Activities & Next Actions ----------------


class InlineNextActionInput(BaseSchema):
    action_description: str = Field(min_length=3, max_length=1000)
    due_date: date


class BuyerActivityCreateRequest(BaseSchema):
    contact_id: UUID | None = None
    activity_scope: ActivityScope = ActivityScope.BUYER_LEVEL
    opportunity_id: UUID | None = None
    interaction_type: InteractionType
    interaction_quality: InteractionQuality = InteractionQuality.ORDINARY
    # Explicit guardrail flag for one-way unanswered outreach (Rule X.3)
    is_unanswered_outreach: bool = False
    occurred_at: datetime | None = None
    summary: str = Field(min_length=2, max_length=4000)
    result: str | None = Field(default=None, max_length=4000)
    next_action: InlineNextActionInput | None = None

    @model_validator(mode="after")
    def validate_activity(self) -> "BuyerActivityCreateRequest":
        if self.activity_scope == ActivityScope.OPPORTUNITY_LEVEL and self.opportunity_id is None:
            raise ValueError("Hoạt động cấp Opportunity bắt buộc truyền opportunity_id.")
        if self.activity_scope == ActivityScope.BUYER_LEVEL and self.opportunity_id is not None:
            raise ValueError("Hoạt động cấp Buyer không gắn opportunity_id.")
        if (
            self.is_unanswered_outreach
            and self.interaction_quality == InteractionQuality.SUBSTANTIVE
        ):
            raise ValueError(
                "Chỉ gửi email/tin nhắn hoặc gọi điện chưa có phản hồi không được tính là tương tác thực chất (Substantive Interaction)."
            )
        return self


class BuyerActivityUpdateRequest(BaseSchema):
    contact_id: UUID | None = None
    interaction_type: InteractionType | None = None
    occurred_at: datetime | None = None
    summary: str | None = Field(default=None, min_length=2, max_length=4000)
    result: str | None = Field(default=None, max_length=4000)
    edit_reason: str = Field(min_length=3, max_length=1000)


class ActivityAdjustmentRequestInput(BaseSchema):
    note: str = Field(min_length=3, max_length=1000)


class BuyerActivityEditHistoryOut(BaseSchema):
    id: UUID
    activity_id: UUID
    department_id: UUID
    previous_payload: dict
    new_payload: dict
    edit_reason: str
    edited_by_user_id: UUID
    edited_by_name: str | None = None
    edited_at: datetime


class ActivityQualityAdjustRequest(BaseSchema):
    interaction_quality: InteractionQuality
    reason: str = Field(min_length=3, max_length=1000)


class BuyerActivityOut(BaseSchema):
    id: UUID
    buyer_id: UUID
    department_id: UUID
    contact_id: UUID | None
    contact_name: str | None = None
    activity_scope: ActivityScope
    opportunity_id: UUID | None
    interaction_type: InteractionType
    interaction_quality: InteractionQuality
    quality_proposed_by_user_id: UUID
    quality_adjusted_by_user_id: UUID | None
    quality_adjusted_at: datetime | None
    quality_adjustment_reason: str | None
    occurred_at: datetime
    summary: str
    result: str | None = None
    source: str
    email_direction: str | None
    email_sender: str | None = None
    email_recipients: list[str] | None = None
    email_subject: str | None
    email_body_preview: str | None = None
    email_body_text: str | None = None
    adjustment_requested: bool = False
    adjustment_request_note: str | None = None
    adjustment_requested_by_user_id: UUID | None = None
    adjustment_requested_at: datetime | None = None
    created_by_user_id: UUID
    created_by_name: str | None = None
    created_at: datetime
    updated_at: datetime | None = None


class NextActionCreateRequest(BaseSchema):
    action_description: str = Field(min_length=3, max_length=1000)
    due_date: date
    source_activity_id: UUID | None = None


class NextActionCompleteRequest(BaseSchema):
    completion_result: str = Field(min_length=2, max_length=2000)
    follow_up_next_action: InlineNextActionInput | None = None


class NextActionRescheduleRequest(BaseSchema):
    new_due_date: date
    reason: str = Field(min_length=3, max_length=1000)


class BuyerNextActionOut(BaseSchema):
    id: UUID
    buyer_id: UUID
    buyer_code: str | None = None
    buyer_display_name: str | None = None
    department_id: UUID
    assigned_user_id: UUID
    assigned_user_name: str | None = None
    source_activity_id: UUID | None
    action_description: str
    due_date: date
    status: Literal["pending", "completed", "rescheduled", "cancelled"]
    is_overdue: bool = False
    is_due_today: bool = False
    completed_at: datetime | None
    completion_result: str | None
    reschedule_count: int
    last_reschedule_reason: str | None
    previous_due_date: date | None
    created_by_user_id: UUID
    created_at: datetime
    updated_at: datetime
