"""Phase 5: Buyer 360° Profile aggregating all 6 sections (Section XVII) + M2/M5 Read Ports."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.schemas import BaseSchema
from app.modules.buyer.engagement_service import BuyerEngagementService
from app.modules.buyer.models import BuyerCodeAlias, BuyerMasterCodeAlias
from app.modules.buyer.ports import (
    get_opportunity_read_port,
    get_order_history_read_port,
)
from app.modules.buyer.schemas import (
    BuyerActivityOut,
    BuyerNextActionOut,
    BuyerOut,
    BuyerPotentialHistoryOut,
    BuyerPotentialProposalOut,
    BuyerStatusHistoryOut,
    BuyerStatusRequestOut,
    ContactOut,
    PrimaryContactHistoryOut,
    ProductGroupBrief,
)
from app.modules.buyer.service import BuyerService
from app.shared.auth.context import AccessContext
from app.shared.enums import LifecycleStage


class Buyer360OverviewOut(BaseSchema):
    buyer_master_id: UUID | None = None
    master_buyer_code: str | None = None
    master_verification_status: str | None = None
    buyer_code: str
    display_name: str
    status: str
    special_classification: str | None
    potential_level: str | None
    lifecycle_stage: LifecycleStage
    department_id: UUID
    department_code: str | None
    department_name: str | None
    owner_user_id: UUID | None
    owner_full_name: str | None
    assignment_status: str
    product_interests: list[ProductGroupBrief]
    active_opportunity_count: int
    latest_substantive_interaction_at: datetime | None
    last_order_date: date | None
    cumulative_order_profit: Decimal
    currency_code: str
    legacy_buyer_codes: list[str]
    legacy_master_codes: list[str] = []


class Buyer360ContactsSectionOut(BaseSchema):
    items: list[ContactOut]
    primary_contact_history: list[PrimaryContactHistoryOut]


class Buyer360ClassificationSectionOut(BaseSchema):
    status: str
    special_classification: str | None
    potential_level: str | None
    pending_status_requests: list[BuyerStatusRequestOut]
    pending_potential_proposals: list[BuyerPotentialProposalOut]
    status_history: list[BuyerStatusHistoryOut]
    potential_history: list[BuyerPotentialHistoryOut]


class Buyer360ActivitySectionOut(BaseSchema):
    activities: list[BuyerActivityOut]
    next_actions: list[BuyerNextActionOut]


class Buyer360OpportunityItemOut(BaseSchema):
    opportunity_id: UUID
    opportunity_code: str
    title: str
    stage: str
    expected_value: Decimal
    expected_profit: Decimal
    currency_code: str
    is_active: bool


class Buyer360OpportunitiesSectionOut(BaseSchema):
    connected: bool
    message: str | None
    items: list[Buyer360OpportunityItemOut]


class Buyer360OrderItemOut(BaseSchema):
    order_id: UUID
    order_code: str
    confirmation_date: date
    product_group: str
    market_region: str
    order_profit: Decimal
    currency_code: str
    salesperson_id: UUID
    department_id: UUID
    opportunity_id: UUID | None


class Buyer360OrderHistorySectionOut(BaseSchema):
    connected: bool
    message: str | None
    lifecycle_stage: LifecycleStage
    total_orders: int
    repeat_orders: int
    cumulative_profit: Decimal
    currency_code: str
    last_order_date: date | None
    orders: list[Buyer360OrderItemOut]


class Buyer360ProfileOut(BaseSchema):
    overview: Buyer360OverviewOut
    company_information: BuyerOut
    contacts: Buyer360ContactsSectionOut
    classification_and_potential: Buyer360ClassificationSectionOut
    activity_history: Buyer360ActivitySectionOut
    opportunities: Buyer360OpportunitiesSectionOut
    order_history: Buyer360OrderHistorySectionOut


class Buyer360Service:
    @classmethod
    def get_profile_360(
        cls, db: Session, buyer_id: UUID, ctx: AccessContext
    ) -> Buyer360ProfileOut:
        buyer_out = BuyerService.get_buyer(db, buyer_id, ctx)
        contacts = BuyerService.list_contacts(db, buyer_id, ctx)
        primary_history = BuyerService.list_primary_contact_history_out(db, buyer_id, ctx)
        status_history = BuyerEngagementService.list_status_history(db, buyer_id, ctx)
        potential_history = BuyerEngagementService.list_potential_history(db, buyer_id, ctx)
        pending_status_reqs = BuyerEngagementService.list_status_requests(
            db, ctx, decision_status="pending", buyer_id=buyer_id
        )
        pending_potential_props = BuyerEngagementService.list_potential_proposals(
            db, ctx, decision_status="pending", buyer_id=buyer_id
        )
        activities = BuyerEngagementService.list_activities(db, buyer_id, ctx)
        next_actions = BuyerEngagementService.list_buyer_next_actions(db, buyer_id, ctx)

        legacy_codes = list(
            db.scalars(
                select(BuyerCodeAlias.legacy_buyer_code)
                .where(BuyerCodeAlias.buyer_id == buyer_id)
                .order_by(BuyerCodeAlias.merged_at.asc())
            ).all()
        )
        legacy_master_codes: list[str] = []
        if buyer_out.buyer_master_id is not None:
            legacy_master_codes = list(
                db.scalars(
                    select(BuyerMasterCodeAlias.legacy_master_buyer_code)
                    .where(BuyerMasterCodeAlias.master_id == buyer_out.buyer_master_id)
                    .order_by(BuyerMasterCodeAlias.merged_at.asc())
                ).all()
            )

        # Read cross-module ports (stubbed cleanly until Module 2 and Module 5 per Decision A2)
        opp_port = get_opportunity_read_port()
        opp_connected, opp_dtos = opp_port.get_buyer_opportunities(buyer_id, ctx)
        active_opp_count = sum(1 for o in opp_dtos if o.is_active)

        order_port = get_order_history_read_port()
        order_history = order_port.get_buyer_order_history(buyer_id, ctx)

        overview = Buyer360OverviewOut(
            buyer_master_id=buyer_out.buyer_master_id,
            master_buyer_code=buyer_out.master_buyer_code,
            master_verification_status=buyer_out.master_verification_status,
            buyer_code=buyer_out.buyer_code,
            display_name=buyer_out.display_name,
            status=buyer_out.status.value,
            special_classification=(
                buyer_out.special_classification.value
                if buyer_out.special_classification
                else None
            ),
            potential_level=(
                buyer_out.potential_level.value if buyer_out.potential_level else None
            ),
            lifecycle_stage=order_history.lifecycle_stage,
            department_id=buyer_out.department_id,
            department_code=buyer_out.department_code,
            department_name=buyer_out.department_name,
            owner_user_id=buyer_out.owner_user_id,
            owner_full_name=buyer_out.owner_full_name,
            assignment_status=buyer_out.assignment_status,
            product_interests=buyer_out.product_interests,
            active_opportunity_count=active_opp_count,
            latest_substantive_interaction_at=buyer_out.last_substantive_interaction_at,
            last_order_date=order_history.last_order_date,
            cumulative_order_profit=order_history.cumulative_profit,
            currency_code=order_history.currency_code,
            legacy_buyer_codes=legacy_codes,
            legacy_master_codes=legacy_master_codes,
        )

        return Buyer360ProfileOut(
            overview=overview,
            company_information=buyer_out,
            contacts=Buyer360ContactsSectionOut(
                items=contacts,
                primary_contact_history=primary_history,
            ),
            classification_and_potential=Buyer360ClassificationSectionOut(
                status=buyer_out.status.value,
                special_classification=(
                    buyer_out.special_classification.value
                    if buyer_out.special_classification
                    else None
                ),
                potential_level=(
                    buyer_out.potential_level.value if buyer_out.potential_level else None
                ),
                pending_status_requests=pending_status_reqs,
                pending_potential_proposals=pending_potential_props,
                status_history=status_history,
                potential_history=potential_history,
            ),
            activity_history=Buyer360ActivitySectionOut(
                activities=activities,
                next_actions=next_actions,
            ),
            opportunities=Buyer360OpportunitiesSectionOut(
                connected=opp_connected,
                message=None if opp_connected else "Chờ kết nối Module 2 — Quản lý Opportunity.",
                items=[
                    Buyer360OpportunityItemOut(
                        opportunity_id=o.opportunity_id,
                        opportunity_code=o.opportunity_code,
                        title=o.title,
                        stage=o.stage,
                        expected_value=o.expected_value,
                        expected_profit=o.expected_profit,
                        currency_code=o.currency_code,
                        is_active=o.is_active,
                    )
                    for o in opp_dtos
                ],
            ),
            order_history=Buyer360OrderHistorySectionOut(
                connected=order_history.connected,
                message=(
                    None
                    if order_history.connected
                    else "Chờ kết nối Module 5 — Quản lý đơn hàng xuất khẩu."
                ),
                lifecycle_stage=order_history.lifecycle_stage,
                total_orders=order_history.total_orders,
                repeat_orders=order_history.repeat_orders,
                cumulative_profit=order_history.cumulative_profit,
                currency_code=order_history.currency_code,
                last_order_date=order_history.last_order_date,
                orders=[
                    Buyer360OrderItemOut(
                        order_id=ord_dto.order_id,
                        order_code=ord_dto.order_code,
                        confirmation_date=ord_dto.confirmation_date,
                        product_group=ord_dto.product_group,
                        market_region=ord_dto.market_region,
                        order_profit=ord_dto.order_profit,
                        currency_code=ord_dto.currency_code,
                        salesperson_id=ord_dto.salesperson_id,
                        department_id=ord_dto.department_id,
                        opportunity_id=ord_dto.opportunity_id,
                    )
                    for ord_dto in order_history.orders
                ],
            ),
        )
