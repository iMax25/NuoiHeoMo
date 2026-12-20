"""
Public cross-module interface owned by 05-export-order (Decision B2).
- ExportOrderPublicService: consumed by 02-opportunity and 08-executive-report (NEVER direct table JOINs).
- LiveOrderHistoryReadPort: implements OrderHistoryReadPort consumed by 01-buyer (Buyer 360°, Lifecycle, Churn Risk).
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal, get_active_db_session
from app.core.timezone import business_today
from app.modules.buyer.ports import (
    BusinessPerformanceDTO,
    BuyerOrderHistoryDTO,
    ChurnRiskCandidateDTO,
    OrderSummaryDTO,
)
from app.modules.export_order.models import ExportOrder, ExportOrderProfitAdjustment
from app.modules.export_order.service import ExportOrderService, _q4
from app.shared.auth.context import AccessContext
from app.shared.enums import ExportOrderStatus, ProfitConfirmationStatus, UserRole
from app.shared.models import MarketRegion, ProductGroup

_order_opportunity_link_reader: Callable[[Session, list[UUID]], dict[UUID, UUID]] | None = None


def set_order_opportunity_link_reader(
    reader: Callable[[Session, list[UUID]], dict[UUID, UUID]] | None,
) -> None:
    """Wire cross-module lookup from 02-opportunity without direct table JOINs."""
    global _order_opportunity_link_reader
    _order_opportunity_link_reader = reader


@dataclass(frozen=True)
class ExportOrderSummaryDTO:
    id: UUID
    order_code: str
    department_id: UUID
    buyer_id: UUID
    owner_user_id: UUID
    is_direct_buyer_order: bool
    confirmation_date: date
    primary_product_group_id: UUID
    order_status: str
    actual_export_revenue_usd: Decimal
    actual_purchasing_cost_usd: Decimal
    actual_export_cost_usd: Decimal
    actual_order_profit_usd: Decimal
    profit_confirmation_status: str


class ExportOrderPublicService:
    module_code: str = "05-export-order"

    @classmethod
    def get_order_summary(
        cls, db: Session, order_id: UUID, ctx: AccessContext
    ) -> ExportOrderSummaryDTO:
        o = ExportOrderService.get_scoped_order_or_404(db, order_id, ctx)
        return cls._to_dto(o)

    @classmethod
    def get_orders_batch(
        cls, db: Session, order_ids: list[UUID], ctx: AccessContext
    ) -> dict[UUID, ExportOrderSummaryDTO]:
        unique_ids = list(dict.fromkeys(order_ids))
        if not unique_ids:
            return {}
        stmt = ExportOrderService.apply_visibility_scope(
            select(ExportOrder).where(ExportOrder.id.in_(unique_ids)), ctx
        )
        rows = db.scalars(stmt).all()
        return {o.id: cls._to_dto(o) for o in rows}

    @classmethod
    def list_confirmed_orders_in_scope(
        cls,
        db: Session,
        ctx: AccessContext,
        *,
        department_ids: frozenset[UUID] | None = None,
        owner_user_id: UUID | None = None,
        buyer_id: UUID | None = None,
        product_group_id: UUID | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> list[ExportOrderSummaryDTO]:
        """Authoritative distinct-Order reader guaranteeing zero double-counting in Module 2 Dashboards & Reports."""
        stmt = ExportOrderService.apply_visibility_scope(
            select(ExportOrder).where(
                ExportOrder.order_status != ExportOrderStatus.CANCELLED.value,
                ExportOrder.profit_confirmation_status.in_(
                    [
                        ProfitConfirmationStatus.CONFIRMED.value,
                        ProfitConfirmationStatus.ADJUSTMENT_PENDING.value,
                    ]
                ),
            ),
            ctx,
        )
        if department_ids is not None:
            if not department_ids:
                return []
            stmt = stmt.where(ExportOrder.department_id.in_(department_ids))
        if owner_user_id is not None:
            stmt = stmt.where(ExportOrder.owner_user_id == owner_user_id)
        if buyer_id is not None:
            stmt = stmt.where(ExportOrder.buyer_id == buyer_id)
        if product_group_id is not None:
            stmt = stmt.where(ExportOrder.primary_product_group_id == product_group_id)
        if date_from is not None:
            stmt = stmt.where(ExportOrder.confirmation_date >= date_from)
        if date_to is not None:
            stmt = stmt.where(ExportOrder.confirmation_date <= date_to)
        rows = db.scalars(stmt).all()
        return [cls._to_dto(o) for o in rows]

    @staticmethod
    def repoint_orders_on_buyer_merge(
        db: Session, *, target_buyer_id: UUID, source_buyer_ids: list[UUID]
    ) -> int:
        if not source_buyer_ids:
            return 0
        orders = list(
            db.scalars(
                select(ExportOrder).where(ExportOrder.buyer_id.in_(source_buyer_ids))
            ).all()
        )
        for o in orders:
            o.buyer_id = target_buyer_id
        return len(orders)

    @staticmethod
    def count_pending_profit_adjustments(db: Session, ctx: AccessContext) -> int:
        """Count pending Actual Order Profit adjustment requests visible to the actor."""
        if ctx.role in {UserRole.SALES_REP, UserRole.IT_ADMIN}:
            return 0
        if ctx.role == UserRole.DIRECTOR_ASSISTANT and not ctx.active_delegations:
            return 0

        stmt = select(func.count(ExportOrderProfitAdjustment.id)).where(
            ExportOrderProfitAdjustment.decision_status == "pending"
        )
        if ctx.role == UserRole.DEPT_MANAGER:
            if ctx.department_id is None:
                return 0
            stmt = stmt.where(ExportOrderProfitAdjustment.department_id == ctx.department_id)
        elif ctx.allowed_department_ids is not None:
            if not ctx.allowed_department_ids:
                return 0
            stmt = stmt.where(
                ExportOrderProfitAdjustment.department_id.in_(ctx.allowed_department_ids)
            )
        return int(db.scalar(stmt) or 0)

    @staticmethod
    def _to_dto(o: ExportOrder) -> ExportOrderSummaryDTO:
        return ExportOrderSummaryDTO(
            id=o.id,
            order_code=o.order_code,
            department_id=o.department_id,
            buyer_id=o.buyer_id,
            owner_user_id=o.owner_user_id,
            is_direct_buyer_order=o.is_direct_buyer_order,
            confirmation_date=o.confirmation_date,
            primary_product_group_id=o.primary_product_group_id,
            order_status=o.order_status,
            actual_export_revenue_usd=_q4(Decimal(str(o.actual_export_revenue_usd))),
            actual_purchasing_cost_usd=_q4(Decimal(str(o.actual_purchasing_cost_usd))),
            actual_export_cost_usd=_q4(Decimal(str(o.actual_export_cost_usd))),
            actual_order_profit_usd=_q4(Decimal(str(o.actual_order_profit_usd))),
            profit_confirmation_status=o.profit_confirmation_status,
        )


class LiveOrderHistoryReadPort:
    """Implements 01-buyer's OrderHistoryReadPort directly from 05-export-order (Decision B2)."""

    @staticmethod
    def _with_session(fn):
        active = get_active_db_session()
        if active is not None:
            return fn(active)
        with SessionLocal() as db:
            return fn(db)

    def get_buyer_order_history(
        self, buyer_id: UUID, ctx: AccessContext
    ) -> BuyerOrderHistoryDTO:
        def _run(db: Session) -> BuyerOrderHistoryDTO:
            stmt = ExportOrderService.apply_visibility_scope(
                select(ExportOrder).where(
                    ExportOrder.buyer_id == buyer_id,
                    ExportOrder.order_status != ExportOrderStatus.CANCELLED.value,
                ),
                ctx,
            ).order_by(ExportOrder.confirmation_date.desc())
            rows = list(db.scalars(stmt).all())
            pg_ids = {r.primary_product_group_id for r in rows}
            reg_ids = {r.market_region_id for r in rows}
            pgs = (
                {p.id: p.name for p in db.scalars(select(ProductGroup).where(ProductGroup.id.in_(pg_ids))).all()}
                if pg_ids
                else {}
            )
            regs = (
                {m.id: m.name for m in db.scalars(select(MarketRegion).where(MarketRegion.id.in_(reg_ids))).all()}
                if reg_ids
                else {}
            )
            opp_link_map = (
                _order_opportunity_link_reader(db, [r.id for r in rows])
                if (_order_opportunity_link_reader is not None and rows)
                else {}
            )
            orders = [
                OrderSummaryDTO(
                    order_id=r.id,
                    order_code=r.order_code,
                    confirmation_date=r.confirmation_date,
                    product_group=pgs.get(r.primary_product_group_id, ""),
                    market_region=regs.get(r.market_region_id, ""),
                    order_profit=_q4(Decimal(str(r.actual_order_profit_usd))),
                    currency_code="USD",
                    salesperson_id=r.owner_user_id,
                    department_id=r.department_id,
                    opportunity_id=opp_link_map.get(r.id),
                )
                for r in rows
            ]
            total_profit = _q4(
                sum((o.order_profit for o in orders), Decimal("0.0000"))
            )
            return BuyerOrderHistoryDTO(
                connected=True,
                orders=orders,
                total_orders=len(orders),
                repeat_orders=max(0, len(orders) - 1),
                cumulative_profit=total_profit,
                currency_code="USD",
                last_order_date=orders[0].confirmation_date if orders else None,
            )

        return self._with_session(_run)

    def get_buyer_lifecycle_counts(self, buyer_ids: list[UUID]) -> dict[UUID, int]:
        if not buyer_ids:
            return {}

        def _run(db: Session) -> dict[UUID, int]:
            rows = db.execute(
                select(ExportOrder.buyer_id, func.count(ExportOrder.id))
                .where(
                    ExportOrder.buyer_id.in_(buyer_ids),
                    ExportOrder.order_status != ExportOrderStatus.CANCELLED.value,
                )
                .group_by(ExportOrder.buyer_id)
            ).all()
            counts = {bid: 0 for bid in buyer_ids}
            for bid, cnt in rows:
                counts[bid] = int(cnt)
            return counts

        return self._with_session(_run)

    def get_churn_risk_candidates(
        self,
        inactive_days: int,
        allowed_department_ids: frozenset[UUID] | None,
        *,
        buyer_ids: list[UUID] | None = None,
    ) -> list[ChurnRiskCandidateDTO]:
        def _run(db: Session) -> list[ChurnRiskCandidateDTO]:
            if buyer_ids is not None and not buyer_ids:
                return []
            stmt = (
                select(
                    ExportOrder.buyer_id,
                    ExportOrder.department_id,
                    func.max(ExportOrder.confirmation_date).label("last_date"),
                    func.count(ExportOrder.id).label("total_orders"),
                )
                .where(ExportOrder.order_status != ExportOrderStatus.CANCELLED.value)
                .group_by(ExportOrder.buyer_id, ExportOrder.department_id)
            )
            if allowed_department_ids is not None:
                if not allowed_department_ids:
                    return []
                stmt = stmt.where(ExportOrder.department_id.in_(allowed_department_ids))
            if buyer_ids is not None:
                stmt = stmt.where(ExportOrder.buyer_id.in_(buyer_ids))
            today = business_today()
            cutoff = today - timedelta(days=inactive_days)
            out: list[ChurnRiskCandidateDTO] = []
            for bid, dept_id, last_d, total_o in db.execute(stmt).all():
                if last_d is not None and last_d <= cutoff:
                    out.append(
                        ChurnRiskCandidateDTO(
                            buyer_id=bid,
                            department_id=dept_id,
                            last_order_date=last_d,
                            days_since_last_order=(today - last_d).days,
                            total_orders=int(total_o),
                        )
                    )
            return out

        return self._with_session(_run)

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
        def _run(db: Session) -> BusinessPerformanceDTO:
            from app.shared.kpi import KpiTargetService, calc_kpi_completion_pct, current_kpi_period

            period_key = (
                f"{date_from.year:04d}-{date_from.month:02d}"
                if date_from is not None
                else current_kpi_period()
            )
            kpi_targets = KpiTargetService.get_resolved_period_targets(db, period_key)
            target_usd: Decimal | None = None
            if owner_user_id is not None:
                target_usd = kpi_targets["sales_reps"].get(owner_user_id)
            elif allowed_department_ids is None:
                target_usd = kpi_targets["company"]
            else:
                dept_vals = [
                    kpi_targets["departments"][did]
                    for did in allowed_department_ids
                    if did in kpi_targets["departments"]
                ]
                if dept_vals:
                    target_usd = _q4(sum(dept_vals, Decimal("0.0000")))

            if buyer_ids is not None and not buyer_ids:
                pct_zero = calc_kpi_completion_pct(Decimal("0.0000"), target_usd)
                return BusinessPerformanceDTO(
                    connected=True,
                    total_orders=0,
                    total_order_profit=Decimal("0.0000"),
                    kpi_period=period_key,
                    kpi_target_usd=target_usd,
                    kpi_completion_pct=Decimal(pct_zero) if pct_zero is not None else None,
                    currency_code="USD",
                )

            stmt = select(ExportOrder).where(
                ExportOrder.order_status != ExportOrderStatus.CANCELLED.value,
                ExportOrder.profit_confirmation_status.in_(
                    [
                        ProfitConfirmationStatus.CONFIRMED.value,
                        ProfitConfirmationStatus.ADJUSTMENT_PENDING.value,
                    ]
                ),
            )
            if allowed_department_ids is not None:
                if not allowed_department_ids:
                    return BusinessPerformanceDTO(connected=True, kpi_period=period_key)
                stmt = stmt.where(ExportOrder.department_id.in_(allowed_department_ids))
            if buyer_ids is not None:
                stmt = stmt.where(ExportOrder.buyer_id.in_(buyer_ids))
            if owner_user_id is not None:
                stmt = stmt.where(ExportOrder.owner_user_id == owner_user_id)
            if date_from is not None:
                stmt = stmt.where(ExportOrder.confirmation_date >= date_from)
            if date_to is not None:
                stmt = stmt.where(ExportOrder.confirmation_date <= date_to)
            if product_group_id is not None:
                stmt = stmt.where(ExportOrder.primary_product_group_id == product_group_id)
            if market_region_id is not None:
                stmt = stmt.where(ExportOrder.market_region_id == market_region_id)

            rows = list(db.scalars(stmt).all())
            total_profit = _q4(
                sum((Decimal(str(r.actual_order_profit_usd)) for r in rows), Decimal("0.0000"))
            )
            if date_from is not None or date_to is not None:
                kpi_actual = total_profit
            else:
                kpi_actual = _q4(
                    sum(
                        (
                            Decimal(str(r.actual_order_profit_usd))
                            for r in rows
                            if f"{r.confirmation_date.year:04d}-{r.confirmation_date.month:02d}" == period_key
                        ),
                        Decimal("0.0000"),
                    )
                )
            pct_str = calc_kpi_completion_pct(kpi_actual, target_usd)
            return BusinessPerformanceDTO(
                connected=True,
                total_orders=len(rows),
                total_order_profit=total_profit,
                kpi_period=period_key,
                kpi_target_usd=target_usd,
                kpi_completion_pct=Decimal(pct_str) if pct_str is not None else None,
                currency_code="USD",
            )

        return self._with_session(_run)
