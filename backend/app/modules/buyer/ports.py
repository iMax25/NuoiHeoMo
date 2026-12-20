"""Read Ports consumed by 01-buyer from future modules (02-opportunity, 05-export-order)."""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from sqlalchemy.orm import Session

from app.shared.auth.context import AccessContext
from app.shared.enums import LifecycleStage


@dataclass(frozen=True)
class OpportunitySummaryDTO:
    opportunity_id: UUID
    opportunity_code: str
    title: str
    stage: str
    expected_value: Decimal
    expected_profit: Decimal
    currency_code: str
    is_active: bool = True


@dataclass(frozen=True)
class PipelineMetricsDTO:
    connected: bool = False
    stage_counts: dict[str, int] = field(default_factory=dict)
    total_expected_value: Decimal = Decimal("0.0000")
    total_expected_profit: Decimal = Decimal("0.0000")
    stalled_count: int = 0
    currency_code: str = "USD"


@dataclass(frozen=True)
class OrderSummaryDTO:
    order_id: UUID
    order_code: str
    confirmation_date: date
    product_group: str
    market_region: str
    order_profit: Decimal
    currency_code: str
    salesperson_id: UUID
    department_id: UUID
    opportunity_id: UUID | None = None


@dataclass(frozen=True)
class ChurnRiskCandidateDTO:
    buyer_id: UUID
    department_id: UUID
    last_order_date: date
    days_since_last_order: int
    total_orders: int


@dataclass(frozen=True)
class BusinessPerformanceDTO:
    connected: bool = False
    total_orders: int = 0
    total_order_profit: Decimal = Decimal("0.0000")
    kpi_period: str | None = None
    kpi_target_usd: Decimal | None = None
    kpi_completion_pct: Decimal | None = None
    currency_code: str = "USD"


def compute_lifecycle_stage(total_successful_orders: int) -> LifecycleStage:
    if total_successful_orders >= 2:
        return LifecycleStage.REPEAT_BUYER
    if total_successful_orders == 1:
        return LifecycleStage.TRANSACTED_BUYER
    return LifecycleStage.NEW_BUYER


@dataclass(frozen=True)
class BuyerOrderHistoryDTO:
    connected: bool = False
    orders: list[OrderSummaryDTO] = field(default_factory=list)
    total_orders: int = 0
    repeat_orders: int = 0
    cumulative_profit: Decimal = Decimal("0.0000")
    currency_code: str = "USD"
    last_order_date: date | None = None

    @property
    def lifecycle_stage(self) -> LifecycleStage:
        return compute_lifecycle_stage(self.total_orders)


class OpportunityReadPort(Protocol):
    def get_buyer_opportunities(
        self, buyer_id: UUID, ctx: AccessContext
    ) -> tuple[bool, list[OpportunitySummaryDTO]]: ...

    def get_pipeline_metrics(
        self, allowed_department_ids: frozenset[UUID] | None
    ) -> PipelineMetricsDTO: ...


class OrderHistoryReadPort(Protocol):
    def get_buyer_order_history(
        self, buyer_id: UUID, ctx: AccessContext
    ) -> BuyerOrderHistoryDTO: ...

    def get_buyer_lifecycle_counts(self, buyer_ids: list[UUID]) -> dict[UUID, int]: ...

    def get_churn_risk_candidates(
        self,
        inactive_days: int,
        allowed_department_ids: frozenset[UUID] | None,
        *,
        buyer_ids: list[UUID] | None = None,
    ) -> list[ChurnRiskCandidateDTO]: ...

    def get_business_performance_metrics(
        self,
        allowed_department_ids: frozenset[UUID] | None,
        *,
        buyer_ids: list[UUID] | None = None,
        owner_user_id: UUID | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        product_group_id: UUID | None = None,
        market_region_id: UUID | None = None,
    ) -> BusinessPerformanceDTO: ...


class EmptyOpportunityReadPort:
    """Default stub until Module 2 (02-opportunity) is implemented (Decision A2)."""

    def get_buyer_opportunities(
        self, buyer_id: UUID, ctx: AccessContext
    ) -> tuple[bool, list[OpportunitySummaryDTO]]:
        return (False, [])

    def get_pipeline_metrics(
        self, allowed_department_ids: frozenset[UUID] | None
    ) -> PipelineMetricsDTO:
        return PipelineMetricsDTO(connected=False)


class EmptyOrderHistoryReadPort:
    """Default stub until Module 5 (05-export-order) is implemented (Decision A2)."""

    def get_buyer_order_history(
        self, buyer_id: UUID, ctx: AccessContext
    ) -> BuyerOrderHistoryDTO:
        return BuyerOrderHistoryDTO(connected=False)

    def get_buyer_lifecycle_counts(self, buyer_ids: list[UUID]) -> dict[UUID, int]:
        return {bid: 0 for bid in buyer_ids}

    def get_churn_risk_candidates(
        self,
        inactive_days: int,
        allowed_department_ids: frozenset[UUID] | None,
        *,
        buyer_ids: list[UUID] | None = None,
    ) -> list[ChurnRiskCandidateDTO]:
        return []

    def get_business_performance_metrics(
        self,
        allowed_department_ids: frozenset[UUID] | None,
        *,
        buyer_ids: list[UUID] | None = None,
        owner_user_id: UUID | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        product_group_id: UUID | None = None,
        market_region_id: UUID | None = None,
    ) -> BusinessPerformanceDTO:
        return BusinessPerformanceDTO(connected=False)


class OpportunityLifecyclePort(Protocol):
    """Cross-module lifecycle hooks implemented by 02-opportunity."""

    def on_buyers_merged(
        self,
        db: Session,
        *,
        target_buyer_id: UUID,
        source_buyer_ids: list[UUID],
        actor: AccessContext,
    ) -> int: ...

    def on_employee_offboarded_or_transferred(
        self,
        db: Session,
        *,
        user_id: UUID,
        old_department_id: UUID | None,
        event_type: str,
        reason: str,
        actor: AccessContext,
    ) -> int: ...

    def on_manager_handover(
        self,
        db: Session,
        *,
        from_user_id: UUID,
        to_user_id: UUID,
        department_id: UUID | None,
        reason: str,
        actor: AccessContext,
    ) -> int: ...

    def on_buyer_stopped(
        self,
        db: Session,
        *,
        buyer_id: UUID,
        reason: str,
        actor: AccessContext,
    ) -> int: ...

    def link_activity_to_opportunities(
        self,
        db: Session,
        *,
        activity_id: UUID,
        buyer_id: UUID,
        opportunity_ids: list[UUID],
        actor: AccessContext,
    ) -> int: ...


class EmptyOpportunityLifecyclePort:
    def on_buyers_merged(
        self,
        db: Session,
        *,
        target_buyer_id: UUID,
        source_buyer_ids: list[UUID],
        actor: AccessContext,
    ) -> int:
        _ = (db, target_buyer_id, source_buyer_ids, actor)
        return 0

    def on_employee_offboarded_or_transferred(
        self,
        db: Session,
        *,
        user_id: UUID,
        old_department_id: UUID | None,
        event_type: str,
        reason: str,
        actor: AccessContext,
    ) -> int:
        _ = (db, user_id, old_department_id, event_type, reason, actor)
        return 0

    def on_manager_handover(
        self,
        db: Session,
        *,
        from_user_id: UUID,
        to_user_id: UUID,
        department_id: UUID | None,
        reason: str,
        actor: AccessContext,
    ) -> int:
        _ = (db, from_user_id, to_user_id, department_id, reason, actor)
        return 0

    def on_buyer_stopped(
        self,
        db: Session,
        *,
        buyer_id: UUID,
        reason: str,
        actor: AccessContext,
    ) -> int:
        _ = (db, buyer_id, reason, actor)
        return 0

    def link_activity_to_opportunities(
        self,
        db: Session,
        *,
        activity_id: UUID,
        buyer_id: UUID,
        opportunity_ids: list[UUID],
        actor: AccessContext,
    ) -> int:
        _ = (db, activity_id, buyer_id, opportunity_ids, actor)
        return 0


_opportunity_read_port: OpportunityReadPort = EmptyOpportunityReadPort()
_order_history_read_port: OrderHistoryReadPort = EmptyOrderHistoryReadPort()
_opportunity_lifecycle_port: OpportunityLifecyclePort = EmptyOpportunityLifecyclePort()


def get_opportunity_read_port() -> OpportunityReadPort:
    return _opportunity_read_port


def set_opportunity_read_port(port: OpportunityReadPort) -> None:
    global _opportunity_read_port
    _opportunity_read_port = port


def get_order_history_read_port() -> OrderHistoryReadPort:
    return _order_history_read_port


def set_order_history_read_port(port: OrderHistoryReadPort) -> None:
    global _order_history_read_port
    _order_history_read_port = port


def get_opportunity_lifecycle_port() -> OpportunityLifecyclePort:
    return _opportunity_lifecycle_port


def set_opportunity_lifecycle_port(port: OpportunityLifecyclePort) -> None:
    global _opportunity_lifecycle_port
    _opportunity_lifecycle_port = port
