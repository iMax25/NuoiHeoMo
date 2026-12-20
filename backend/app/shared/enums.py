from enum import StrEnum


class UserRole(StrEnum):
    SALES_REP = "sales_rep"
    DEPT_MANAGER = "dept_manager"
    GROUP_MANAGER = "group_manager"
    DIRECTOR = "director"
    DIRECTOR_ASSISTANT = "director_assistant"
    IT_ADMIN = "it_admin"


class DelegationAccessLevel(StrEnum):
    READ_ONLY = "read_only"
    READ_AND_EXPORT = "read_and_export"
    FULL_DIRECTOR_AUTHORITY = "full_director_authority"


class DelegationScopeType(StrEnum):
    COMPANY = "company"
    GROUPS = "groups"
    DEPARTMENTS = "departments"


class DelegationStatus(StrEnum):
    ACTIVE = "active"
    EXPIRED = "expired"
    REVOKED = "revoked"


class BuyerSource(StrEnum):
    ALIBABA = "alibaba"
    TRADESPARQ = "tradesparq"
    GOOGLE_SEARCH = "google_search"
    IMPORTER_WEBSITE = "importer_website"
    COMPANY_IMPORTER_LIST = "company_importer_list"
    REFERRAL_RELATIONSHIP = "referral_relationship"
    TRADE_FAIR_EXHIBITION = "trade_fair_exhibition"
    OTHER = "other"


class BuyerType(StrEnum):
    IMPORTER = "importer"
    DISTRIBUTOR = "distributor"
    WHOLESALER = "wholesaler"
    MANUFACTURER = "manufacturer"
    TRADING_COMPANY = "trading_company"
    AGENT_BROKER = "agent_broker"
    RETAILER = "retailer"
    OTHER = "other"


class BuyerStatus(StrEnum):
    NEWLY_RECORDED = "newly_recorded"
    APPROACHING = "approaching"
    DEVELOPING_RELATIONSHIP = "developing_relationship"
    HAS_OPPORTUNITY = "has_opportunity"
    PAUSED = "paused"
    STOPPED = "stopped"


class SpecialClassification(StrEnum):
    NOT_QUALIFIED = "not_qualified"
    INACTIVE_BUSINESS = "inactive_business"


class PotentialLevel(StrEnum):
    A = "A"
    B = "B"
    C = "C"


class LifecycleStage(StrEnum):
    NEW_BUYER = "new_buyer"
    TRANSACTED_BUYER = "transacted_buyer"
    REPEAT_BUYER = "repeat_buyer"


class InteractionType(StrEnum):
    EMAIL = "email"
    WHATSAPP = "whatsapp"
    PHONE_CALL = "phone_call"
    MEETING = "meeting"  # Legacy M1 value preserved for backward compatibility
    ONLINE_MEETING = "online_meeting"
    PHYSICAL_MEETING = "physical_meeting"
    QUOTATION_FOLLOW_UP = "quotation_follow_up"
    NEGOTIATION = "negotiation"
    OTHER = "other"


class InteractionQuality(StrEnum):
    ORDINARY = "ordinary"
    SUBSTANTIVE = "substantive"


class ActivityScope(StrEnum):
    BUYER_LEVEL = "buyer_level"
    OPPORTUNITY_LEVEL = "opportunity_level"


class AlertStatus(StrEnum):
    NEW = "new"
    ACCEPTED = "accepted"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    NO_ACTION_REQUIRED = "no_action_required"


# ---------------- Module 2 (02-opportunity) & Export Order Core (05-export-order) ----------------


class OpportunityStage(StrEnum):
    IDENTIFIED_NEED = "identified_need"
    INQUIRY_RFQ_RECEIVED = "inquiry_rfq_received"
    SOURCING_COSTING = "sourcing_costing"
    QUOTATION_SENT = "quotation_sent"
    NEGOTIATION = "negotiation"
    WON = "won"
    LOST = "lost"


class OpportunityWonType(StrEnum):
    FULL_DEPOSIT = "full_deposit"
    DIRECTOR_OVERRIDE = "director_override"


class OpportunityPriority(StrEnum):
    A = "A"
    B = "B"
    C = "C"


class DataCompleteness(StrEnum):
    INCOMPLETE = "incomplete"
    UPDATING = "updating"
    BASIC_COMPLETE = "basic_complete"


class PricingMode(StrEnum):
    UNIT_BASED = "unit_based"
    LUMP_SUM = "lump_sum"


class QuotationStatus(StrEnum):
    DRAFT = "draft"
    PENDING_DEPT_APPROVAL = "pending_dept_approval"
    PENDING_GROUP_REVIEW = "pending_group_review"
    PENDING_DIRECTOR_APPROVAL = "pending_director_approval"
    APPROVED = "approved"
    REVISION_REQUESTED = "revision_requested"
    REJECTED = "rejected"
    SENT = "sent"
    SUPERSEDED = "superseded"


class OpportunityNextActionStatus(StrEnum):
    NOT_STARTED = "not_started"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class NegotiationTopic(StrEnum):
    SELLING_PRICE = "selling_price"
    SPEC_QUALITY = "spec_quality"
    QUANTITY = "quantity"
    PACKAGING_LABEL = "packaging_label"
    DELIVERY_TIME = "delivery_time"
    INCOTERMS = "incoterms"
    PAYMENT_TERMS = "payment_terms"
    SPECIAL_AGREEMENTS = "special_agreements"


class ExportOrderStatus(StrEnum):
    CONFIRMED = "confirmed"
    MODIFIED = "modified"
    CANCELLED = "cancelled"


class ProfitConfirmationStatus(StrEnum):
    DRAFT = "draft"
    PENDING_CONFIRMATION = "pending_confirmation"
    CONFIRMED = "confirmed"
    ADJUSTMENT_PENDING = "adjustment_pending"


class PostWonEventType(StrEnum):
    ORDER_CANCELLED = "order_cancelled"
    QUANTITY_CHANGED = "quantity_changed"
    VALUE_CHANGED = "value_changed"
    OTHER_POST_WON = "other_post_won"
