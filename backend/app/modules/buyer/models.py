from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.shared.models import JSON_TYPE, UUID_TYPE, utcnow


class BuyerMasterCodeSequence(Base):
    """Fallback counter table for non-PostgreSQL test dialects (PostgreSQL uses seq_buyer_master_code)."""

    __tablename__ = "buyer_master_code_sequences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    last_value: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class BuyerMaster(Base):
    """Tier 1 — Company-wide Golden Record for Buyer legal/public identity (Decision M1-MD)."""

    __tablename__ = "buyer_masters"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    master_buyer_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)

    legal_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    trading_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    abbreviated_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    normalized_company_name: Mapped[str] = mapped_column(String(255), nullable=False)

    country_code: Mapped[str] = mapped_column(
        String(2), ForeignKey("countries.code"), nullable=False
    )
    market_region_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("market_regions.id"), nullable=False
    )
    city_state_province: Mapped[str | None] = mapped_column(String(150), nullable=True)
    detailed_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    website: Mapped[str | None] = mapped_column(String(255), nullable=True)
    normalized_domain: Mapped[str | None] = mapped_column(String(255), nullable=True)

    buyer_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    buyer_type_other_detail: Mapped[str | None] = mapped_column(String(255), nullable=True)

    verification_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="unverified"
    )
    verified_by_user_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=True
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    is_merged: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    merged_into_master_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("buyer_masters.id"), nullable=True
    )
    merged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    merged_by_user_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=True
    )

    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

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
        CheckConstraint(
            "COALESCE(NULLIF(TRIM(legal_name), ''), NULLIF(TRIM(trading_name), ''), NULLIF(TRIM(abbreviated_name), '')) IS NOT NULL",
            name="master_at_least_one_company_name",
        ),
        CheckConstraint(
            "buyer_type IS NULL OR buyer_type <> 'other' OR NULLIF(TRIM(buyer_type_other_detail), '') IS NOT NULL",
            name="master_buyer_type_other_required",
        ),
        Index(
            "uq_buyer_masters_normalized_domain",
            "normalized_domain",
            unique=True,
            postgresql_where=text("normalized_domain IS NOT NULL AND is_merged IS FALSE"),
            sqlite_where=text("normalized_domain IS NOT NULL AND is_merged = 0"),
        ),
        Index(
            "uq_buyer_masters_norm_name_country",
            "normalized_company_name",
            "country_code",
            unique=True,
            postgresql_where=text("is_merged IS FALSE"),
            sqlite_where=text("is_merged = 0"),
        ),
        Index("ix_buyer_masters_country", "country_code"),
        Index("ix_buyer_masters_verification", "verification_status"),
    )


class BuyerMasterCodeAlias(Base):
    """Preserves legacy master_buyer_code history after master-level merge (Decision M1-MD)."""

    __tablename__ = "buyer_master_code_aliases"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    master_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("buyer_masters.id"), nullable=False
    )
    legacy_master_buyer_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    source_master_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("buyer_masters.id"), nullable=False
    )
    merged_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    merged_by_user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=False
    )

    __table_args__ = (Index("ix_buyer_master_code_aliases_master_id", "master_id"),)


class BuyerMasterChangeRequest(Base):
    """Approval queue for proposing edits on locked Buyer Master records (>=2 depts or verified)."""

    __tablename__ = "buyer_master_change_requests"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    buyer_master_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("buyer_masters.id"), nullable=False
    )
    requested_by_user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=False
    )
    requested_by_department_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=True
    )
    proposed_changes: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    decision_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    decided_by_user_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=True
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decision_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    __table_args__ = (
        Index("ix_buyer_master_change_requests_master_status", "buyer_master_id", "decision_status"),
        Index("ix_buyer_master_change_requests_status_created", "decision_status", "created_at"),
    )


class BuyerMasterEditHistory(Base):
    """Append-only audit trail for every mutation on buyer_masters."""

    __tablename__ = "buyer_master_edit_history"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    buyer_master_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("buyer_masters.id"), nullable=False
    )
    before_data: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    after_data: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    change_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    change_request_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("buyer_master_change_requests.id"), nullable=True
    )
    acted_by_user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=False
    )
    acted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    __table_args__ = (
        Index("ix_buyer_master_edit_history_master_time", "buyer_master_id", "acted_at"),
    )


class BuyerCodeSequence(Base):
    """Fallback counter table for non-PostgreSQL test dialects (PostgreSQL uses seq_buyer_code)."""

    __tablename__ = "buyer_code_sequences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    last_value: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class Buyer(Base):
    __tablename__ = "buyers"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    buyer_master_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("buyer_masters.id"), nullable=False
    )
    buyer_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    department_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=False
    )

    legal_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    trading_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    abbreviated_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)

    country_code: Mapped[str] = mapped_column(
        String(2), ForeignKey("countries.code"), nullable=False
    )
    market_region_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("market_regions.id"), nullable=False
    )
    city_state_province: Mapped[str | None] = mapped_column(String(150), nullable=True)
    detailed_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    website: Mapped[str | None] = mapped_column(String(255), nullable=True)
    normalized_domain: Mapped[str | None] = mapped_column(String(255), nullable=True)

    buyer_source: Mapped[str] = mapped_column(String(64), nullable=False)
    buyer_source_other_detail: Mapped[str | None] = mapped_column(String(255), nullable=True)
    buyer_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    buyer_type_other_detail: Mapped[str | None] = mapped_column(String(255), nullable=True)

    status: Mapped[str] = mapped_column(String(64), nullable=False, default="newly_recorded")
    special_classification: Mapped[str | None] = mapped_column(String(64), nullable=True)
    potential_level: Mapped[str | None] = mapped_column(String(8), nullable=True)

    assignment_status: Mapped[str] = mapped_column(String(32), nullable=False, default="assigned")
    owner_user_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=True
    )

    is_merged: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    merged_into_buyer_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("buyers.id"), nullable=True
    )
    merged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    merged_by_user_id: Mapped[UUID | None] = mapped_column(UUID_TYPE, nullable=True)

    last_interaction_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_substantive_interaction_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    next_action_due_date: Mapped[date | None] = mapped_column(Date, nullable=True)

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

    master: Mapped[BuyerMaster] = relationship(foreign_keys=[buyer_master_id])
    contacts: Mapped[list["BuyerContact"]] = relationship(
        back_populates="buyer", order_by="BuyerContact.created_at.asc()"
    )
    product_interests: Mapped[list["BuyerProductInterest"]] = relationship(
        back_populates="buyer", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint(
            "COALESCE(NULLIF(TRIM(legal_name), ''), NULLIF(TRIM(trading_name), ''), NULLIF(TRIM(abbreviated_name), '')) IS NOT NULL",
            name="at_least_one_company_name",
        ),
        CheckConstraint(
            "buyer_source <> 'other' OR NULLIF(TRIM(buyer_source_other_detail), '') IS NOT NULL",
            name="buyer_source_other_required",
        ),
        CheckConstraint(
            "buyer_type IS NULL OR buyer_type <> 'other' OR NULLIF(TRIM(buyer_type_other_detail), '') IS NOT NULL",
            name="buyer_type_other_required",
        ),
        Index(
            "uq_buyers_master_department",
            "buyer_master_id",
            "department_id",
            unique=True,
            postgresql_where=text("is_merged IS FALSE"),
            sqlite_where=text("is_merged = 0"),
        ),
        Index("ix_buyers_master_id", "buyer_master_id"),
        Index("ix_buyers_dept_status", "department_id", "status"),
        Index("ix_buyers_dept_owner", "department_id", "owner_user_id"),
        Index("ix_buyers_dept_country", "department_id", "country_code"),
        Index("ix_buyers_normalized_domain", "normalized_domain"),
    )


class BuyerCodeAlias(Base):
    """Preserves legacy buyer_code history after intra-department merge (Phase 4)."""

    __tablename__ = "buyer_code_aliases"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    buyer_id: Mapped[UUID] = mapped_column(UUID_TYPE, ForeignKey("buyers.id"), nullable=False)
    legacy_buyer_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    source_buyer_id: Mapped[UUID] = mapped_column(UUID_TYPE, ForeignKey("buyers.id"), nullable=False)
    merged_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    merged_by_user_id: Mapped[UUID] = mapped_column(UUID_TYPE, ForeignKey("users.id"), nullable=False)

    __table_args__ = (Index("ix_buyer_code_aliases_buyer_id", "buyer_id"),)


class BuyerProductInterest(Base):
    __tablename__ = "buyer_product_interests"

    buyer_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("buyers.id"), primary_key=True
    )
    product_group_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("product_groups.id"), primary_key=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    created_by_user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=False
    )

    buyer: Mapped[Buyer] = relationship(back_populates="product_interests")


class BuyerContact(Base):
    __tablename__ = "buyer_contacts"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    buyer_id: Mapped[UUID] = mapped_column(UUID_TYPE, ForeignKey("buyers.id"), nullable=False)
    department_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=False
    )
    contact_name: Mapped[str] = mapped_column(String(200), nullable=False)
    job_title: Mapped[str | None] = mapped_column(String(150), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    email_normalized: Mapped[str | None] = mapped_column(String(255), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    whatsapp: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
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

    buyer: Mapped[Buyer] = relationship(back_populates="contacts")

    __table_args__ = (
        Index("ix_buyer_contacts_buyer_id", "buyer_id"),
        Index("ix_buyer_contacts_dept_email", "department_id", "email_normalized"),
        Index(
            "uq_buyer_contacts_one_primary",
            "buyer_id",
            unique=True,
            postgresql_where=text("is_primary IS TRUE AND is_active IS TRUE"),
            sqlite_where=text("is_primary = 1 AND is_active = 1"),
        ),
    )


class BuyerPrimaryContactHistory(Base):
    __tablename__ = "buyer_primary_contact_history"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    buyer_id: Mapped[UUID] = mapped_column(UUID_TYPE, ForeignKey("buyers.id"), nullable=False)
    previous_contact_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("buyer_contacts.id"), nullable=True
    )
    new_contact_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("buyer_contacts.id"), nullable=True
    )
    changed_by_user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=False
    )
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (Index("ix_buyer_primary_contact_history_buyer", "buyer_id", "changed_at"),)


class BuyerAssignmentHistory(Base):
    __tablename__ = "buyer_assignment_history"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    buyer_id: Mapped[UUID] = mapped_column(UUID_TYPE, ForeignKey("buyers.id"), nullable=False)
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

    __table_args__ = (Index("ix_buyer_assignment_history_buyer", "buyer_id", "acted_at"),)


class BuyerStatusRequest(Base):
    """Approval workflow for paused, stopped, not_qualified, inactive_business, and restoration."""

    __tablename__ = "buyer_status_requests"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    buyer_id: Mapped[UUID] = mapped_column(UUID_TYPE, ForeignKey("buyers.id"), nullable=False)
    department_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=False
    )
    request_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    target_status: Mapped[str | None] = mapped_column(String(64), nullable=True)
    target_special_classification: Mapped[str | None] = mapped_column(String(64), nullable=True)
    proposal_reason: Mapped[str] = mapped_column(Text, nullable=False)
    proposed_by_user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=False
    )
    proposed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    decision_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    decided_by_user_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=True
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decision_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        Index("ix_buyer_status_requests_dept_decision", "department_id", "decision_status"),
        Index("ix_buyer_status_requests_buyer", "buyer_id", "proposed_at"),
    )


class BuyerStatusHistory(Base):
    __tablename__ = "buyer_status_history"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    buyer_id: Mapped[UUID] = mapped_column(UUID_TYPE, ForeignKey("buyers.id"), nullable=False)
    department_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=False
    )
    field_changed: Mapped[str] = mapped_column(String(32), nullable=False)
    from_value: Mapped[str | None] = mapped_column(String(64), nullable=True)
    to_value: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    request_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("buyer_status_requests.id"), nullable=True
    )
    acted_by_user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=False
    )
    acted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    __table_args__ = (Index("ix_buyer_status_history_buyer", "buyer_id", "acted_at"),)


class BuyerPotentialProposal(Base):
    __tablename__ = "buyer_potential_proposals"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    buyer_id: Mapped[UUID] = mapped_column(UUID_TYPE, ForeignKey("buyers.id"), nullable=False)
    department_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=False
    )
    proposed_level: Mapped[str] = mapped_column(String(8), nullable=False)
    criteria_product_fit: Mapped[str | None] = mapped_column(Text, nullable=True)
    criteria_buying_scale: Mapped[str | None] = mapped_column(Text, nullable=True)
    criteria_decision_maker_access: Mapped[str | None] = mapped_column(Text, nullable=True)
    criteria_real_demand_evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    proposal_reason: Mapped[str] = mapped_column(Text, nullable=False)
    proposed_by_user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=False
    )
    proposed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    decision_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    approved_level: Mapped[str | None] = mapped_column(String(8), nullable=True)
    decided_by_user_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=True
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decision_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        Index("ix_buyer_potential_proposals_dept_decision", "department_id", "decision_status"),
        Index("ix_buyer_potential_proposals_buyer", "buyer_id", "proposed_at"),
    )


class BuyerPotentialHistory(Base):
    __tablename__ = "buyer_potential_history"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    buyer_id: Mapped[UUID] = mapped_column(UUID_TYPE, ForeignKey("buyers.id"), nullable=False)
    department_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=False
    )
    from_level: Mapped[str | None] = mapped_column(String(8), nullable=True)
    to_level: Mapped[str] = mapped_column(String(8), nullable=False)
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

    __table_args__ = (Index("ix_buyer_potential_history_buyer", "buyer_id", "acted_at"),)


class BuyerActivity(Base):
    __tablename__ = "buyer_activities"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    buyer_id: Mapped[UUID] = mapped_column(UUID_TYPE, ForeignKey("buyers.id"), nullable=False)
    department_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=False
    )
    contact_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("buyer_contacts.id"), nullable=True
    )
    activity_scope: Mapped[str] = mapped_column(
        String(32), nullable=False, default="buyer_level"
    )
    opportunity_id: Mapped[UUID | None] = mapped_column(UUID_TYPE, nullable=True)
    interaction_type: Mapped[str] = mapped_column(String(32), nullable=False)
    interaction_quality: Mapped[str] = mapped_column(
        String(32), nullable=False, default="ordinary"
    )
    quality_proposed_by_user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=False
    )
    quality_adjusted_by_user_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=True
    )
    quality_adjusted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    quality_adjustment_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    result: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="manual")
    # Outlook email metadata (populated by Phase 3 Graph API sync / extended M2-0)
    internet_message_id: Mapped[str | None] = mapped_column(String(512), nullable=True)
    outlook_graph_message_id: Mapped[str | None] = mapped_column(String(512), nullable=True)
    email_direction: Mapped[str | None] = mapped_column(String(16), nullable=True)
    email_sender: Mapped[str | None] = mapped_column(String(255), nullable=True)
    email_recipients: Mapped[list[str] | None] = mapped_column(JSON_TYPE, nullable=True)
    email_subject: Mapped[str | None] = mapped_column(String(500), nullable=True)
    email_body_preview: Mapped[str | None] = mapped_column(Text, nullable=True)
    email_body_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Dept Manager adjustment request flag (M2 Section 25)
    adjustment_requested: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    adjustment_request_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    adjustment_requested_by_user_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=True
    )
    adjustment_requested_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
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

    __table_args__ = (
        CheckConstraint(
            "activity_scope <> 'opportunity_level' OR opportunity_id IS NOT NULL",
            name="opportunity_id_required_for_opp_scope",
        ),
        Index("ix_buyer_activities_buyer_occurred", "buyer_id", "occurred_at"),
        Index(
            "ix_buyer_activities_dept_quality",
            "department_id",
            "interaction_quality",
            "occurred_at",
        ),
        Index(
            "uq_buyer_activities_dept_msgid",
            "department_id",
            "internet_message_id",
            unique=True,
            postgresql_where=text("internet_message_id IS NOT NULL"),
            sqlite_where=text("internet_message_id IS NOT NULL"),
        ),
    )


class BuyerActivityEditHistory(Base):
    """Immutable edit audit trail for Activity edits (M2 Section 25; never hard-delete)."""

    __tablename__ = "buyer_activity_edit_history"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    activity_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("buyer_activities.id"), nullable=False
    )
    department_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=False
    )
    previous_payload: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False)
    new_payload: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False)
    edit_reason: Mapped[str] = mapped_column(Text, nullable=False)
    edited_by_user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=False
    )
    edited_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    __table_args__ = (
        Index("ix_buyer_activity_edit_history_activity", "activity_id", "edited_at"),
    )


class BuyerNextAction(Base):
    __tablename__ = "buyer_next_actions"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    buyer_id: Mapped[UUID] = mapped_column(UUID_TYPE, ForeignKey("buyers.id"), nullable=False)
    department_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=False
    )
    assigned_user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=False
    )
    source_activity_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("buyer_activities.id"), nullable=True
    )
    action_description: Mapped[str] = mapped_column(Text, nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completion_result: Mapped[str | None] = mapped_column(Text, nullable=True)
    reschedule_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_reschedule_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    previous_due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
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
        Index("ix_buyer_next_actions_buyer_status", "buyer_id", "status", "due_date"),
        Index("ix_buyer_next_actions_dept_due", "department_id", "status", "due_date"),
    )


class OutlookSyncState(Base):
    """Per-user Microsoft 365 Outlook delta sync cursor and mailbox handover metadata."""

    __tablename__ = "outlook_sync_states"

    user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), primary_key=True
    )
    department_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=True
    )
    mailbox_email: Mapped[str] = mapped_column(String(255), nullable=False)
    delta_link_inbox: Mapped[str | None] = mapped_column(Text, nullable=True)
    delta_link_sent: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sync_status: Mapped[str] = mapped_column(String(32), nullable=False, default="idle")
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    mailbox_assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class OutlookUnmatchedEmail(Base):
    """Queue of Outlook emails requiring manual Buyer/Opportunity confirmation or personal exclusion."""

    __tablename__ = "outlook_unmatched_emails"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(UUID_TYPE, ForeignKey("users.id"), nullable=False)
    department_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=False
    )
    internet_message_id: Mapped[str] = mapped_column(String(512), nullable=False)
    outlook_graph_message_id: Mapped[str | None] = mapped_column(String(512), nullable=True)
    email_direction: Mapped[str] = mapped_column(String(16), nullable=False)
    email_sender: Mapped[str] = mapped_column(String(255), nullable=False)
    email_recipients: Mapped[list[str]] = mapped_column(JSON_TYPE, nullable=False, default=list)
    counterparty_emails: Mapped[list[str]] = mapped_column(JSON_TYPE, nullable=False, default=list)
    email_subject: Mapped[str | None] = mapped_column(String(500), nullable=True)
    email_body_preview: Mapped[str | None] = mapped_column(Text, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    candidate_buyer_ids: Mapped[list[str]] = mapped_column(JSON_TYPE, nullable=False, default=list)
    match_reason: Mapped[str] = mapped_column(String(64), nullable=False)
    queue_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    linked_activity_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("buyer_activities.id"), nullable=True
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    __table_args__ = (
        Index("uq_outlook_unmatched_user_msgid", "user_id", "internet_message_id", unique=True),
        Index("ix_outlook_unmatched_user_status", "user_id", "queue_status", "occurred_at"),
    )


class BuyerDuplicateFlag(Base):
    """Tracks intra-department duplicate alerts, master-level possible duplicates & legacy cross-dept monitoring flags."""

    __tablename__ = "buyer_duplicate_flags"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    scope: Mapped[str] = mapped_column(String(32), nullable=False)
    match_level: Mapped[str] = mapped_column(String(32), nullable=False)
    buyer_a_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("buyers.id"), nullable=True
    )
    buyer_b_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("buyers.id"), nullable=True
    )
    master_a_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("buyer_masters.id"), nullable=True
    )
    master_b_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("buyer_masters.id"), nullable=True
    )
    department_a_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=True
    )
    department_b_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=True
    )
    group_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("sales_groups.id"), nullable=True
    )
    match_signals: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="open")
    reviewed_by_user_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    __table_args__ = (
        Index(
            "uq_buyer_duplicate_flags_pair",
            "buyer_a_id",
            "buyer_b_id",
            unique=True,
            postgresql_where=text("buyer_a_id IS NOT NULL AND buyer_b_id IS NOT NULL"),
            sqlite_where=text("buyer_a_id IS NOT NULL AND buyer_b_id IS NOT NULL"),
        ),
        Index(
            "uq_buyer_duplicate_flags_master_pair",
            "master_a_id",
            "master_b_id",
            unique=True,
            postgresql_where=text("master_a_id IS NOT NULL AND master_b_id IS NOT NULL"),
            sqlite_where=text("master_a_id IS NOT NULL AND master_b_id IS NOT NULL"),
        ),
        Index("ix_buyer_duplicate_flags_scope_status", "scope", "status"),
        Index("ix_buyer_duplicate_flags_dept_a", "department_a_id", "scope", "status"),
    )


class BuyerDispute(Base):
    """Cross-department Buyer dispute supervised by Group Manager (same group) or Director (cross group)."""

    __tablename__ = "buyer_disputes"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    dispute_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    scope: Mapped[str] = mapped_column(String(32), nullable=False)
    group_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("sales_groups.id"), nullable=True
    )
    supervisor_role: Mapped[str] = mapped_column(String(32), nullable=False)
    buyer_ids: Mapped[list[str]] = mapped_column(JSON_TYPE, nullable=False, default=list)
    department_ids: Mapped[list[str]] = mapped_column(JSON_TYPE, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="open")
    winning_buyer_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("buyers.id"), nullable=True
    )
    winning_department_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=True
    )
    resolution_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_by_user_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=True
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    evidences: Mapped[list["BuyerDisputeEvidence"]] = relationship(
        back_populates="dispute", order_by="BuyerDisputeEvidence.submitted_at.asc()"
    )

    __table_args__ = (Index("ix_buyer_disputes_scope_status", "scope", "status"),)


class BuyerDisputeEvidence(Base):
    __tablename__ = "buyer_dispute_evidences"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    dispute_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("buyer_disputes.id"), nullable=False
    )
    buyer_id: Mapped[UUID] = mapped_column(UUID_TYPE, ForeignKey("buyers.id"), nullable=False)
    department_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=False
    )
    evidence_type: Mapped[str] = mapped_column(String(48), nullable=False)
    activity_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("buyer_activities.id"), nullable=True
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)
    attachment_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    submitted_by_user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=False
    )
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    dispute: Mapped[BuyerDispute] = relationship(back_populates="evidences")

    __table_args__ = (Index("ix_buyer_dispute_evidences_dispute", "dispute_id", "buyer_id"),)


class BuyerImportJob(Base):
    """Department-scoped Excel Buyer import job requiring Dept Manager confirmation (Section XX)."""

    __tablename__ = "buyer_import_jobs"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    department_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=False
    )
    uploaded_by_user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=False
    )
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="preview_ready")
    total_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    valid_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicate_warning_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    imported_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    skipped_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    confirmed_by_dept_mgr_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=True
    )
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    confirmation_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    rows: Mapped[list["BuyerImportRow"]] = relationship(
        back_populates="job", order_by="BuyerImportRow.row_number.asc()"
    )

    __table_args__ = (Index("ix_buyer_import_jobs_dept_created", "department_id", "created_at"),)


class BuyerImportRow(Base):
    __tablename__ = "buyer_import_rows"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    job_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("buyer_import_jobs.id"), nullable=False
    )
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    raw_payload: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    normalized_payload: Mapped[dict | None] = mapped_column(JSON_TYPE, nullable=True)
    validation_errors: Mapped[list[str]] = mapped_column(JSON_TYPE, nullable=False, default=list)
    matched_master_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("buyer_masters.id"), nullable=True
    )
    duplicate_candidates: Mapped[list[dict]] = mapped_column(
        JSON_TYPE, nullable=False, default=list
    )
    resolution_action: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    target_buyer_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("buyers.id"), nullable=True
    )
    created_buyer_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("buyers.id"), nullable=True
    )

    job: Mapped[BuyerImportJob] = relationship(back_populates="rows")

    __table_args__ = (Index("ix_buyer_import_rows_job_row", "job_id", "row_number"),)


class ExportLog(Base):
    """Immutable log of all report and Buyer data exports (Excel/PDF)."""

    __tablename__ = "export_logs"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    exported_by_user_id: Mapped[UUID] = mapped_column(
        UUID_TYPE, ForeignKey("users.id"), nullable=False
    )
    delegation_grant_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("delegation_grants.id"), nullable=True
    )
    department_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=True
    )
    export_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    report_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    file_format: Mapped[str] = mapped_column(String(16), nullable=False)
    scope_summary: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    exported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    __table_args__ = (Index("ix_export_logs_actor_time", "exported_by_user_id", "exported_at"),)


class Alert(Base):
    """Governance alert & 4-level escalation tracker (Section XXI). Never auto-mutates Buyer ownership."""

    __tablename__ = "alerts"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    alert_type: Mapped[str] = mapped_column(String(64), nullable=False)
    dedup_key: Mapped[str] = mapped_column(String(160), nullable=False)
    department_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("departments.id"), nullable=True
    )
    group_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("sales_groups.id"), nullable=True
    )
    buyer_id: Mapped[UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey("buyers.id"), nullable=True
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

    history: Mapped[list["AlertHistory"]] = relationship(
        back_populates="alert", order_by="AlertHistory.acted_at.asc()"
    )

    __table_args__ = (
        Index("ix_alerts_assigned_status", "assigned_to_user_id", "status"),
        Index("ix_alerts_dept_status", "department_id", "status"),
        Index("ix_alerts_dedup_status", "dedup_key", "status"),
    )


class AlertHistory(Base):
    __tablename__ = "alert_history"

    id: Mapped[UUID] = mapped_column(UUID_TYPE, primary_key=True, default=uuid4)
    alert_id: Mapped[UUID] = mapped_column(UUID_TYPE, ForeignKey("alerts.id"), nullable=False)
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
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

    alert: Mapped[Alert] = relationship(back_populates="history")

    __table_args__ = (Index("ix_alert_history_alert_time", "alert_id", "acted_at"),)
