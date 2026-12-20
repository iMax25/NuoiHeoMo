import re
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any, Literal
from urllib.parse import urlparse
from uuid import UUID

from pydantic import EmailStr, Field, field_validator, model_validator

from app.core.schemas import BaseSchema
from app.core.timezone import business_today
from app.shared.enums import (
    ActivityScope,
    BuyerStatus,
    InteractionQuality,
    InteractionType,
    PotentialLevel,
    SpecialClassification,
)

_DANGEROUS_URL_SCHEME_RE = re.compile(r"^\s*([a-zA-Z][a-zA-Z0-9+.-]*):")
_VALID_DOMAIN_RE = re.compile(
    r"^(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+[a-zA-Z]{2,63}$"
)
_VALID_PHONE_CHARS_RE = re.compile(r"^[+\d\s().\-]+$")


def _validate_safe_web_url(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if any(ch.isspace() for ch in cleaned):
        raise ValueError(
            "Website không đúng định dạng URL hợp lệ (không được chứa khoảng trắng; VD: https://example.com)."
        )
    match = _DANGEROUS_URL_SCHEME_RE.match(cleaned)
    if match:
        scheme = match.group(1).lower()
        if scheme not in {"http", "https"}:
            raise ValueError("URL chỉ chấp nhận giao thức http:// hoặc https://.")
        if not cleaned.lower().startswith(f"{scheme}://"):
            raise ValueError("Website phải có cấu trúc hợp lệ (VD: https://example.com).")
    url_to_parse = cleaned if "://" in cleaned else f"https://{cleaned}"
    parsed = urlparse(url_to_parse)
    host = (parsed.hostname or "").strip().lower()
    if not host or not _VALID_DOMAIN_RE.match(host):
        raise ValueError(
            "Website không đúng định dạng tên miền hợp lệ (VD: https://example.com hoặc www.example.com)."
        )
    return cleaned


def _validate_phone_number(value: str | None, field_label: str) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if not _VALID_PHONE_CHARS_RE.match(cleaned):
        raise ValueError(
            f"{field_label} chỉ được chứa chữ số và các ký tự +, khoảng trắng, dấu ngoặc, dấu gạch ngang hoặc dấu chấm."
        )
    digit_count = sum(1 for ch in cleaned if ch.isdigit())
    if digit_count < 6 or digit_count > 20:
        raise ValueError(f"{field_label} phải có từ 6 đến 20 chữ số.")
    return cleaned


def _validate_due_date_not_past(value: date) -> date:
    if value < business_today():
        raise ValueError(
            "Ngày dự kiến thực hiện (due_date) không được nhỏ hơn ngày hiện tại (múi giờ Việt Nam UTC+7)."
        )
    return value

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

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str | None) -> str | None:
        return _validate_phone_number(value, "Số điện thoại")

    @field_validator("whatsapp")
    @classmethod
    def validate_whatsapp(cls, value: str | None) -> str | None:
        return _validate_phone_number(value, "Số WhatsApp")

    @model_validator(mode="after")
    def validate_at_least_one_channel(self) -> "ContactCreateRequest":
        has_email = bool(self.email and str(self.email).strip())
        has_phone = bool(self.phone and self.phone.strip())
        has_whatsapp = bool(self.whatsapp and self.whatsapp.strip())
        if not (has_email or has_phone or has_whatsapp):
            raise ValueError(
                "Mỗi người liên hệ bắt buộc có tối thiểu một kênh liên hệ (Email, Phone hoặc WhatsApp)."
            )
        return self


class ContactUpdateRequest(BaseSchema):
    contact_name: str | None = Field(default=None, min_length=1, max_length=200)
    job_title: str | None = Field(default=None, max_length=150)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=64)
    whatsapp: str | None = Field(default=None, max_length=64)
    is_active: bool | None = None

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str | None) -> str | None:
        return _validate_phone_number(value, "Số điện thoại")

    @field_validator("whatsapp")
    @classmethod
    def validate_whatsapp(cls, value: str | None) -> str | None:
        return _validate_phone_number(value, "Số WhatsApp")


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
    previous_contact_name: str | None = None
    new_contact_id: UUID | None
    new_contact_name: str | None = None
    changed_by_user_id: UUID
    changed_by_user_name: str | None = None
    changed_at: datetime
    reason: str | None


class BuyerCreateRequest(BaseSchema):
    """Department Buyer creation payload (Plan A: Master resolution is fully automatic & hidden)."""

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
    # Optional initial primary contact on creation (always department-private)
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
        if not (self.country_code or "").strip():
            raise ValueError("Bắt buộc chọn quốc gia của khách hàng.")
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
    expected_updated_at: datetime | None = None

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
    # Plan A: Populated ONLY for management observers (group_manager / director / delegated assistant);
    # ALWAYS None for sales_rep and dept_manager so Tier 1 Master is 100% hidden from departments.
    buyer_master_id: UUID | None = None
    master_buyer_code: str | None = None
    master_verification_status: Literal["unverified", "verified"] | None = None
    master_version: int | None = None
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


# ---------------- Phase M1-MD: Two-Tier Buyer Master Data Schemas ----------------

MasterVerificationStatus = Literal["unverified", "verified"]


class BuyerMasterPublicOut(BaseSchema):
    """
    Management Golden Record DTO for Tier 1 Buyer Master Data (Plan A).
    Accessible ONLY to management roles (group_manager / director / authorized assistant);
    strictly blocked (403) for sales_rep, dept_manager and it_admin.
    """

    id: UUID
    master_buyer_code: str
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
    buyer_type: str | None
    buyer_type_other_detail: str | None
    verification_status: MasterVerificationStatus = "unverified"
    version: int = 1
    active_department_count: int = 0
    created_at: datetime
    updated_at: datetime


class BuyerMasterUpdateRequest(BaseSchema):
    legal_name: str | None = Field(default=None, max_length=255)
    trading_name: str | None = Field(default=None, max_length=255)
    abbreviated_name: str | None = Field(default=None, max_length=120)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    city_state_province: str | None = Field(default=None, max_length=150)
    detailed_address: str | None = None
    website: str | None = Field(default=None, max_length=255)
    buyer_type: str | None = Field(default=None, min_length=2, max_length=64)
    buyer_type_other_detail: str | None = Field(default=None, max_length=255)
    reason: str | None = Field(default=None, max_length=1000)
    expected_version: int | None = Field(default=None, ge=1)

    @field_validator("website")
    @classmethod
    def validate_website_url(cls, value: str | None) -> str | None:
        return _validate_safe_web_url(value)


class BuyerMasterVerifyRequest(BaseSchema):
    verification_status: MasterVerificationStatus = "verified"
    reason: str | None = Field(default=None, max_length=1000)


class BuyerMasterEditHistoryOut(BaseSchema):
    id: UUID
    buyer_master_id: UUID
    before_data: dict[str, Any]
    after_data: dict[str, Any]
    change_reason: str | None
    change_request_id: UUID | None
    acted_by_user_id: UUID | None = None
    acted_by_name: str | None = None
    acted_at: datetime


class BuyerMasterMergeRequest(BaseSchema):
    target_master_id: UUID
    source_master_ids: list[UUID] = Field(min_length=1)
    reason: str = Field(min_length=3, max_length=1000)


class MultiDeptBuyerAccountOut(BaseSchema):
    buyer_id: UUID
    buyer_code: str
    department_id: UUID
    department_code: str | None = None
    department_name: str | None = None
    group_id: UUID | None = None
    group_code: str | None = None
    owner_user_id: UUID | None = None
    owner_full_name: str | None = None
    status: str
    potential_level: str | None = None
    buyer_source: str
    active_opportunity_count: int = 0
    total_orders: int = 0
    cumulative_profit_usd: Decimal = Decimal("0.0000")
    last_substantive_interaction_at: datetime | None = None
    created_at: datetime


class MultiDeptMasterItemOut(BaseSchema):
    master: BuyerMasterPublicOut
    active_department_count: int
    total_active_opportunities: int = 0
    total_orders: int = 0
    total_profit_usd: Decimal = Decimal("0.0000")
    currency_code: str = "USD"
    department_accounts: list[MultiDeptBuyerAccountOut] = Field(default_factory=list)


class MasterOverview360Out(BaseSchema):
    master: BuyerMasterPublicOut
    legacy_master_codes: list[str] = Field(default_factory=list)
    active_department_count: int
    total_active_opportunities: int = 0
    total_orders: int = 0
    total_profit_usd: Decimal = Decimal("0.0000")
    currency_code: str = "USD"
    department_accounts: list[MultiDeptBuyerAccountOut] = Field(default_factory=list)
    edit_history: list[BuyerMasterEditHistoryOut] = Field(default_factory=list)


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

    @model_validator(mode="after")
    def validate_reject_reason(self) -> "BuyerStatusRequestDecision":
        if self.decision == "rejected" and len((self.decision_note or "").strip()) < 3:
            raise ValueError("Khi từ chối đề xuất, bắt buộc nhập lý do từ chối (tối thiểu 3 ký tự).")
        return self


class BuyerSpecialClassificationDirectRequest(BaseSchema):
    special_classification: SpecialClassification | None = None
    reason: str = Field(min_length=3, max_length=1000)


class ProposalCancelRequest(BaseSchema):
    reason: str | None = Field(default=None, max_length=500)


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


class BuyerPotentialDirectUpdateRequest(BaseSchema):
    potential_level: PotentialLevel
    criteria_real_demand_evidence: str | None = Field(default=None, max_length=1000)
    reason: str = Field(min_length=3, max_length=1000)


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
    decision_status: Literal["pending", "approved", "adjusted", "rejected", "cancelled"]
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

    @field_validator("due_date")
    @classmethod
    def validate_due_date(cls, value: date) -> date:
        return _validate_due_date_not_past(value)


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
        if self.occurred_at is not None:
            occ = (
                self.occurred_at.astimezone(UTC)
                if self.occurred_at.tzinfo
                else self.occurred_at.replace(tzinfo=UTC)
            )
            if occ > datetime.now(UTC) + timedelta(minutes=2):
                raise ValueError("Thời điểm tương tác (occurred_at) không được ở trong tương lai.")
        return self


class BuyerActivityUpdateRequest(BaseSchema):
    contact_id: UUID | None = None
    interaction_type: InteractionType | None = None
    occurred_at: datetime | None = None
    summary: str | None = Field(default=None, min_length=2, max_length=4000)
    result: str | None = Field(default=None, max_length=4000)
    edit_reason: str = Field(min_length=3, max_length=1000)

    @model_validator(mode="after")
    def validate_occurred_at(self) -> "BuyerActivityUpdateRequest":
        if self.occurred_at is not None:
            occ = (
                self.occurred_at.astimezone(UTC)
                if self.occurred_at.tzinfo
                else self.occurred_at.replace(tzinfo=UTC)
            )
            if occ > datetime.now(UTC) + timedelta(minutes=2):
                raise ValueError("Thời điểm tương tác (occurred_at) không được ở trong tương lai.")
        return self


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

    @field_validator("due_date")
    @classmethod
    def validate_due_date(cls, value: date) -> date:
        return _validate_due_date_not_past(value)


class NextActionCompleteRequest(BaseSchema):
    completion_result: str = Field(min_length=2, max_length=2000)
    follow_up_next_action: InlineNextActionInput | None = None


class NextActionRescheduleRequest(BaseSchema):
    new_due_date: date
    reason: str = Field(min_length=3, max_length=1000)

    @field_validator("new_due_date")
    @classmethod
    def validate_new_due_date(cls, value: date) -> date:
        return _validate_due_date_not_past(value)


class NextActionCancelRequest(BaseSchema):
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
