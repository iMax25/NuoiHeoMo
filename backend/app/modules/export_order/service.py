"""Minimal 05-export-order Service: Basic Orders, Actual Order Profit Confirmation/Adjustment & Post-Won Events."""

from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationAppError,
)
from app.core.schemas import PaginatedResponse, PaginationMeta
from app.core.timezone import business_today
from app.modules.buyer.public_service import BuyerPublicService
from app.modules.export_order.models import (
    ExportOrder,
    ExportOrderCodeSequence,
    ExportOrderPostWonEvent,
    ExportOrderProfitAdjustment,
)
from app.modules.export_order.schemas import (
    ExportOrderCreateRequest,
    ExportOrderOut,
    ExportOrderProfitAdjustmentCreate,
    ExportOrderProfitAdjustmentDecide,
    ExportOrderProfitAdjustmentOut,
    ExportOrderProfitConfirmRequest,
    ExportOrderUpdateDraftRequest,
    PostWonEventCreate,
    PostWonEventOut,
)
from app.shared.audit import AuditService
from app.shared.auth.context import AccessContext
from app.shared.catalogs.service import CatalogService
from app.shared.enums import (
    ExportOrderStatus,
    PostWonEventType,
    ProfitConfirmationStatus,
    UserRole,
)
from app.shared.models import Department, MarketRegion, ProductGroup, SystemSetting, User

QUANT_4 = Decimal("0.0001")

# Optional callback registered by 02-opportunity so profit adjustments mark multi-Opp allocations for rebalance
_on_order_profit_changed_hook: Callable[[Session, UUID, Decimal], None] | None = None


def set_order_profit_changed_hook(
    fn: Callable[[Session, UUID, Decimal], None] | None,
) -> None:
    global _on_order_profit_changed_hook
    _on_order_profit_changed_hook = fn


def _q4(val: Decimal) -> Decimal:
    return val.quantize(QUANT_4)


def _generate_order_code(db: Session) -> str:
    setting = db.get(SystemSetting, "export_order.code_prefix")
    prefix = "VD-OR"
    pad_len = 6
    if setting and isinstance(setting.value_json, dict):
        prefix = str(setting.value_json.get("value", "VD-OR"))
        pad_len = int(setting.value_json.get("pad_length", 6))

    dialect_name = db.get_bind().dialect.name if db.get_bind() is not None else "sqlite"
    if dialect_name == "postgresql":
        seq_val = db.execute(text("SELECT nextval('seq_export_order_code')")).scalar_one()
        next_num = int(seq_val)
    else:
        counter = db.get(ExportOrderCodeSequence, 1)
        if counter is None:
            counter = ExportOrderCodeSequence(id=1, last_value=1)
            db.add(counter)
            db.flush()
            next_num = 1
        else:
            counter.last_value += 1
            db.flush()
            next_num = counter.last_value
    return f"{prefix}{next_num:0{pad_len}d}"


def _recompute_order_profit_fields(order: ExportOrder) -> None:
    fx = Decimal(str(order.exchange_rate_to_usd))
    rev = _q4(Decimal(str(order.actual_export_revenue)))
    pur = _q4(Decimal(str(order.actual_purchasing_cost)))
    exp = _q4(Decimal(str(order.actual_export_cost)))
    prof = _q4(rev - pur - exp)

    order.actual_export_revenue = rev
    order.actual_purchasing_cost = pur
    order.actual_export_cost = exp
    order.actual_order_profit = prof

    order.actual_export_revenue_usd = _q4(rev * fx)
    order.actual_purchasing_cost_usd = _q4(pur * fx)
    order.actual_export_cost_usd = _q4(exp * fx)
    order.actual_order_profit_usd = _q4(
        order.actual_export_revenue_usd
        - order.actual_purchasing_cost_usd
        - order.actual_export_cost_usd
    )


class ExportOrderService:
    @staticmethod
    def ensure_business_read_allowed(ctx: AccessContext) -> None:
        if ctx.role == UserRole.IT_ADMIN:
            raise ForbiddenError(
                "FORBIDDEN_IT_ORDER_ACCESS",
                "Bộ phận IT không có quyền truy cập dữ liệu đơn hàng và lợi nhuận thực tế.",
            )
        if ctx.role == UserRole.DIRECTOR_ASSISTANT and not ctx.active_delegations:
            raise ForbiddenError(
                "FORBIDDEN_NO_ACTIVE_DELEGATION",
                "Trợ lý Giám đốc cần quyết định ủy quyền đang hiệu lực.",
            )

    @staticmethod
    def apply_visibility_scope(stmt, ctx: AccessContext):
        if ctx.role == UserRole.SALES_REP:
            if ctx.department_id is None:
                return stmt.where(ExportOrder.id.is_(None))
            return stmt.where(
                ExportOrder.department_id == ctx.department_id,
                ExportOrder.owner_user_id == ctx.user_id,
            )
        if ctx.role == UserRole.DEPT_MANAGER:
            if ctx.department_id is None:
                return stmt.where(ExportOrder.id.is_(None))
            return stmt.where(ExportOrder.department_id == ctx.department_id)
        if ctx.allowed_department_ids is None:
            return stmt
        if not ctx.allowed_department_ids:
            return stmt.where(ExportOrder.id.is_(None))
        return stmt.where(ExportOrder.department_id.in_(ctx.allowed_department_ids))

    @classmethod
    def get_scoped_order_or_404(
        cls, db: Session, order_id: UUID, ctx: AccessContext
    ) -> ExportOrder:
        cls.ensure_business_read_allowed(ctx)
        order = db.scalar(
            cls.apply_visibility_scope(select(ExportOrder).where(ExportOrder.id == order_id), ctx)
        )
        if order is None:
            raise NotFoundError("EXPORT_ORDER_NOT_FOUND", "Không tìm thấy đơn hàng xuất khẩu.")
        return order

    @staticmethod
    def _ensure_can_mutate_order(order: ExportOrder, ctx: AccessContext) -> None:
        if ctx.role == UserRole.IT_ADMIN:
            raise ForbiddenError("FORBIDDEN_IT_ORDER", "IT không chỉnh sửa đơn hàng.")
        if ctx.role == UserRole.GROUP_MANAGER:
            raise ForbiddenError(
                "FORBIDDEN_GROUP_MGR_ORDER",
                "Trưởng nhóm chỉ giám sát đơn hàng toàn nhóm, không trực tiếp chỉnh sửa đơn hàng.",
            )
        if ctx.role == UserRole.DIRECTOR_ASSISTANT and not ctx.has_director_authority(order.department_id):
            raise ForbiddenError("FORBIDDEN_DELEGATION_ORDER", "Quyền ủy quyền không cho phép sửa đơn hàng.")
        if ctx.role == UserRole.SALES_REP and (
            order.department_id != ctx.department_id or order.owner_user_id != ctx.user_id
        ):
            raise ForbiddenError("FORBIDDEN_ORDER_OWNER", "Nhân viên chỉ được cập nhật đơn hàng do mình phụ trách.")
        if ctx.role == UserRole.DEPT_MANAGER and order.department_id != ctx.department_id:
            raise ForbiddenError("FORBIDDEN_CROSS_DEPT_ORDER", "Không có quyền chỉnh sửa đơn hàng phòng khác.")

    @classmethod
    def create_order(
        cls, db: Session, ctx: AccessContext, payload: ExportOrderCreateRequest
    ) -> ExportOrderOut:
        """Create a basic Export Order (linked to Opportunity OR directly from Buyer; Section 33)."""
        cls.ensure_business_read_allowed(ctx)
        if ctx.role == UserRole.DIRECTOR_ASSISTANT and not ctx.has_any_full_director_delegation():
            raise ForbiddenError("FORBIDDEN_CREATE_ORDER", "Quyền ủy quyền không cho phép tạo đơn hàng.")

        buyer_dto = BuyerPublicService.get_buyer_summary(db, payload.buyer_id, ctx)
        if ctx.role == UserRole.SALES_REP:
            if buyer_dto.owner_user_id != ctx.user_id or buyer_dto.department_id != ctx.department_id:
                raise ForbiddenError("FORBIDDEN_ORDER_BUYER", "Nhân viên chỉ tạo đơn hàng cho Buyer mình phụ trách.")
            owner_id = ctx.user_id
        elif ctx.role == UserRole.DEPT_MANAGER:
            if buyer_dto.department_id != ctx.department_id:
                raise ForbiddenError("FORBIDDEN_CROSS_DEPT_ORDER", "Chỉ tạo đơn hàng cho Buyer trong phòng mình.")
            owner_id = payload.owner_user_id or buyer_dto.owner_user_id or ctx.user_id
        elif ctx.role == UserRole.GROUP_MANAGER:
            raise ForbiddenError(
                "FORBIDDEN_GROUP_MGR_ORDER",
                "Trưởng nhóm không trực tiếp chăm sóc khách hàng hay tạo đơn hàng xuất khẩu.",
            )
        else:
            if not ctx.has_director_authority(buyer_dto.department_id):
                raise ForbiddenError("FORBIDDEN_CREATE_ORDER", "Không có quyền tạo đơn cho phòng này.")
            owner_id = payload.owner_user_id or buyer_dto.owner_user_id or ctx.user_id

        pg = db.get(ProductGroup, payload.primary_product_group_id)
        if pg is None or not pg.is_active:
            raise ValidationAppError("INVALID_PRODUCT_GROUP", "Nhóm sản phẩm không hợp lệ.")

        now = datetime.now(UTC)
        conf_date = payload.confirmation_date or business_today(now)
        ccy = payload.currency_code.strip().upper()
        fx_rate, eff_date = CatalogService.get_latest_exchange_rate(db, ccy, "USD", on_date=conf_date)

        order = ExportOrder(
            order_code=_generate_order_code(db),
            department_id=buyer_dto.department_id,
            buyer_id=buyer_dto.id,
            owner_user_id=owner_id,
            is_direct_buyer_order=payload.is_direct_buyer_order,
            confirmation_date=conf_date,
            primary_product_group_id=pg.id,
            market_region_id=buyer_dto.market_region_id,
            order_status=ExportOrderStatus.CONFIRMED.value,
            currency_code=ccy,
            exchange_rate_to_usd=fx_rate,
            rate_effective_date=eff_date,
            actual_export_revenue=payload.actual_export_revenue,
            actual_purchasing_cost=payload.actual_purchasing_cost,
            actual_export_cost=payload.actual_export_cost,
            profit_confirmation_status=ProfitConfirmationStatus.DRAFT.value,
            notes=payload.notes.strip() if payload.notes else None,
            created_by_user_id=ctx.user_id,
            updated_by_user_id=ctx.user_id,
            created_at=now,
            updated_at=now,
        )
        _recompute_order_profit_fields(order)
        db.add(order)
        db.flush()

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=order.department_id,
            module_name="05-export-order",
            entity_type="export_order",
            entity_id=order.id,
            action="export_order.created",
            after_data={
                "order_code": order.order_code,
                "buyer_id": str(order.buyer_id),
                "is_direct_buyer_order": order.is_direct_buyer_order,
                "actual_order_profit_usd": format(order.actual_order_profit_usd, "f"),
            },
        )
        db.commit()
        return cls.get_order(db, order.id, ctx)

    @classmethod
    def list_orders(
        cls,
        db: Session,
        ctx: AccessContext,
        *,
        buyer_id: UUID | None = None,
        department_id: UUID | None = None,
        profit_confirmation_status: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResponse[ExportOrderOut]:
        cls.ensure_business_read_allowed(ctx)
        stmt = cls.apply_visibility_scope(select(ExportOrder), ctx)
        if buyer_id is not None:
            stmt = stmt.where(ExportOrder.buyer_id == buyer_id)
        if department_id is not None:
            stmt = stmt.where(ExportOrder.department_id == department_id)
        if profit_confirmation_status:
            stmt = stmt.where(
                ExportOrder.profit_confirmation_status == profit_confirmation_status
            )
        total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        rows = list(
            db.scalars(
                stmt.order_by(ExportOrder.confirmation_date.desc(), ExportOrder.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
        )
        items = [cls._to_order_out(db, r, ctx) for r in rows]
        return PaginatedResponse(items=items, pagination=PaginationMeta.build(page, page_size, total))

    @classmethod
    def get_order(cls, db: Session, order_id: UUID, ctx: AccessContext) -> ExportOrderOut:
        order = cls.get_scoped_order_or_404(db, order_id, ctx)
        return cls._to_order_out(db, order, ctx)

    @classmethod
    def update_draft_order(
        cls,
        db: Session,
        order_id: UUID,
        ctx: AccessContext,
        payload: ExportOrderUpdateDraftRequest,
    ) -> ExportOrderOut:
        """Section 36: Once Actual Order Profit is confirmed, sales reps CANNOT directly edit numbers."""
        order = cls.get_scoped_order_or_404(db, order_id, ctx)
        cls._ensure_can_mutate_order(order, ctx)
        if order.profit_confirmation_status in {
            ProfitConfirmationStatus.CONFIRMED.value,
            ProfitConfirmationStatus.ADJUSTMENT_PENDING.value,
        }:
            raise ConflictError(
                "ACTUAL_PROFIT_LOCKED",
                "Actual Order Profit đã được Trưởng phòng xác nhận nên đã khóa chỉnh sửa trực tiếp. Vui lòng gửi yêu cầu điều chỉnh kèm lý do để Trưởng phòng phê duyệt (Mục 36).",
            )

        if payload.confirmation_date is not None:
            order.confirmation_date = payload.confirmation_date
        if payload.primary_product_group_id is not None:
            pg = db.get(ProductGroup, payload.primary_product_group_id)
            if pg is None or not pg.is_active:
                raise ValidationAppError("INVALID_PRODUCT_GROUP", "Nhóm sản phẩm không hợp lệ.")
            order.primary_product_group_id = pg.id
        if payload.currency_code is not None:
            ccy = payload.currency_code.strip().upper()
            fx_rate, eff_date = CatalogService.get_latest_exchange_rate(
                db, ccy, "USD", on_date=order.confirmation_date
            )
            order.currency_code = ccy
            order.exchange_rate_to_usd = fx_rate
            order.rate_effective_date = eff_date
        if payload.actual_export_revenue is not None:
            order.actual_export_revenue = payload.actual_export_revenue
        if payload.actual_purchasing_cost is not None:
            order.actual_purchasing_cost = payload.actual_purchasing_cost
        if payload.actual_export_cost is not None:
            order.actual_export_cost = payload.actual_export_cost
        if payload.notes is not None:
            order.notes = payload.notes.strip() or None

        _recompute_order_profit_fields(order)
        order.updated_by_user_id = ctx.user_id
        order.updated_at = datetime.now(UTC)
        db.commit()
        return cls.get_order(db, order.id, ctx)

    @classmethod
    def submit_actual_profit(
        cls, db: Session, order_id: UUID, ctx: AccessContext
    ) -> ExportOrderOut:
        """Section 35: Sales Rep proposes Actual Order Profit for Dept Manager confirmation."""
        order = cls.get_scoped_order_or_404(db, order_id, ctx)
        cls._ensure_can_mutate_order(order, ctx)
        if order.profit_confirmation_status in {
            ProfitConfirmationStatus.CONFIRMED.value,
            ProfitConfirmationStatus.ADJUSTMENT_PENDING.value,
        }:
            raise ConflictError("ACTUAL_PROFIT_ALREADY_CONFIRMED", "Actual Order Profit đã được xác nhận.")
        now = datetime.now(UTC)
        order.profit_confirmation_status = ProfitConfirmationStatus.PENDING_CONFIRMATION.value
        order.profit_proposed_by_user_id = ctx.user_id
        order.profit_proposed_at = now
        order.updated_by_user_id = ctx.user_id
        order.updated_at = now
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=order.department_id,
            module_name="05-export-order",
            entity_type="export_order",
            entity_id=order.id,
            action="export_order.profit_submitted",
            after_data={"actual_order_profit_usd": format(order.actual_order_profit_usd, "f")},
        )
        db.commit()
        return cls.get_order(db, order.id, ctx)

    @classmethod
    def confirm_actual_profit(
        cls,
        db: Session,
        order_id: UUID,
        ctx: AccessContext,
        payload: ExportOrderProfitConfirmRequest,
    ) -> ExportOrderOut:
        """Section 35: Dept Manager verifies and confirms Actual Order Profit."""
        order = cls.get_scoped_order_or_404(db, order_id, ctx)
        is_dept_mgr = (
            ctx.role == UserRole.DEPT_MANAGER and ctx.department_id == order.department_id
        )
        if not (is_dept_mgr or ctx.has_director_authority(order.department_id)):
            raise ForbiddenError(
                "FORBIDDEN_CONFIRM_ACTUAL_PROFIT",
                "Chỉ Trưởng phòng quản lý phòng này (hoặc Giám đốc) mới có trách nhiệm xác nhận Actual Order Profit (Mục 35).",
            )
        if order.profit_confirmation_status == ProfitConfirmationStatus.CONFIRMED.value:
            raise ConflictError("ACTUAL_PROFIT_ALREADY_CONFIRMED", "Actual Order Profit đã được xác nhận.")

        now = datetime.now(UTC)
        order.profit_confirmation_status = ProfitConfirmationStatus.CONFIRMED.value
        order.profit_confirmed_by_user_id = ctx.user_id
        order.profit_confirmed_at = now
        order.profit_confirmation_note = payload.note.strip() if payload.note else None
        order.updated_by_user_id = ctx.user_id
        order.updated_at = now

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=order.department_id,
            module_name="05-export-order",
            entity_type="export_order",
            entity_id=order.id,
            action="export_order.profit_confirmed",
            after_data={
                "actual_export_revenue_usd": format(order.actual_export_revenue_usd, "f"),
                "actual_purchasing_cost_usd": format(order.actual_purchasing_cost_usd, "f"),
                "actual_export_cost_usd": format(order.actual_export_cost_usd, "f"),
                "actual_order_profit_usd": format(order.actual_order_profit_usd, "f"),
            },
            reason=order.profit_confirmation_note,
        )
        db.commit()
        return cls.get_order(db, order.id, ctx)

    @classmethod
    def request_profit_adjustment(
        cls,
        db: Session,
        order_id: UUID,
        ctx: AccessContext,
        payload: ExportOrderProfitAdjustmentCreate,
    ) -> ExportOrderProfitAdjustmentOut:
        """Section 36: Post-confirmation adjustment request with before/after data."""
        order = cls.get_scoped_order_or_404(db, order_id, ctx)
        cls._ensure_can_mutate_order(order, ctx)
        if order.profit_confirmation_status not in {
            ProfitConfirmationStatus.CONFIRMED.value,
            ProfitConfirmationStatus.ADJUSTMENT_PENDING.value,
        }:
            raise ConflictError(
                "ORDER_NOT_CONFIRMED_YET",
                "Đơn hàng chưa xác nhận Actual Order Profit; có thể chỉnh sửa trực tiếp bản nháp.",
            )

        existing_pending = db.scalar(
            select(ExportOrderProfitAdjustment).where(
                ExportOrderProfitAdjustment.order_id == order.id,
                ExportOrderProfitAdjustment.decision_status == "pending",
            )
        )
        if existing_pending is not None:
            raise ConflictError(
                "PENDING_ADJUSTMENT_EXISTS",
                "Đơn hàng đang có một yêu cầu điều chỉnh Actual Order Profit chờ Trưởng phòng phê duyệt.",
            )

        ccy = (payload.currency_code or order.currency_code).strip().upper()
        fx_rate, eff_date = (
            (order.exchange_rate_to_usd, order.rate_effective_date)
            if ccy == order.currency_code
            else CatalogService.get_latest_exchange_rate(db, ccy, "USD", on_date=order.confirmation_date)
        )
        new_rev = _q4(payload.actual_export_revenue)
        new_pur = _q4(payload.actual_purchasing_cost)
        new_exp = _q4(payload.actual_export_cost)
        new_prof = _q4(new_rev - new_pur - new_exp)
        new_rev_usd = _q4(new_rev * fx_rate)
        new_pur_usd = _q4(new_pur * fx_rate)
        new_exp_usd = _q4(new_exp * fx_rate)
        new_prof_usd = _q4(new_rev_usd - new_pur_usd - new_exp_usd)

        before_data = {
            "currency_code": order.currency_code,
            "exchange_rate_to_usd": format(order.exchange_rate_to_usd, "f"),
            "actual_export_revenue": format(order.actual_export_revenue, "f"),
            "actual_purchasing_cost": format(order.actual_purchasing_cost, "f"),
            "actual_export_cost": format(order.actual_export_cost, "f"),
            "actual_order_profit": format(order.actual_order_profit, "f"),
            "actual_order_profit_usd": format(order.actual_order_profit_usd, "f"),
        }
        proposed_data = {
            "currency_code": ccy,
            "exchange_rate_to_usd": format(fx_rate, "f"),
            "rate_effective_date": eff_date.isoformat(),
            "actual_export_revenue": format(new_rev, "f"),
            "actual_purchasing_cost": format(new_pur, "f"),
            "actual_export_cost": format(new_exp, "f"),
            "actual_order_profit": format(new_prof, "f"),
            "actual_export_revenue_usd": format(new_rev_usd, "f"),
            "actual_purchasing_cost_usd": format(new_pur_usd, "f"),
            "actual_export_cost_usd": format(new_exp_usd, "f"),
            "actual_order_profit_usd": format(new_prof_usd, "f"),
        }

        now = datetime.now(UTC)
        adj = ExportOrderProfitAdjustment(
            order_id=order.id,
            department_id=order.department_id,
            before_data=before_data,
            proposed_data=proposed_data,
            reason=payload.reason.strip(),
            proposed_by_user_id=ctx.user_id,
            proposed_at=now,
            decision_status="pending",
        )
        order.profit_confirmation_status = ProfitConfirmationStatus.ADJUSTMENT_PENDING.value
        order.updated_by_user_id = ctx.user_id
        order.updated_at = now
        db.add(adj)
        db.flush()

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=order.department_id,
            module_name="05-export-order",
            entity_type="export_order_profit_adjustment",
            entity_id=adj.id,
            action="export_order.profit_adjustment_requested",
            before_data=before_data,
            after_data=proposed_data,
            reason=adj.reason,
        )
        db.commit()
        db.refresh(adj)
        return cls._to_adjustment_out(db, adj)

    @classmethod
    def list_profit_adjustments(
        cls,
        db: Session,
        ctx: AccessContext,
        *,
        decision_status: str | None = None,
    ) -> list[ExportOrderProfitAdjustmentOut]:
        cls.ensure_business_read_allowed(ctx)
        stmt = select(ExportOrderProfitAdjustment)
        if ctx.role == UserRole.SALES_REP:
            order_sub = select(ExportOrder.id).where(
                ExportOrder.department_id == ctx.department_id,
                ExportOrder.owner_user_id == ctx.user_id,
            )
            stmt = stmt.where(ExportOrderProfitAdjustment.order_id.in_(order_sub))
        elif ctx.role == UserRole.DEPT_MANAGER:
            stmt = stmt.where(ExportOrderProfitAdjustment.department_id == ctx.department_id)
        elif ctx.allowed_department_ids is not None:
            if not ctx.allowed_department_ids:
                return []
            stmt = stmt.where(
                ExportOrderProfitAdjustment.department_id.in_(ctx.allowed_department_ids)
            )
        if decision_status:
            stmt = stmt.where(ExportOrderProfitAdjustment.decision_status == decision_status)
        rows = list(
            db.scalars(stmt.order_by(ExportOrderProfitAdjustment.proposed_at.desc())).all()
        )
        return [cls._to_adjustment_out(db, r) for r in rows]

    @classmethod
    def decide_profit_adjustment(
        cls,
        db: Session,
        adjustment_id: UUID,
        ctx: AccessContext,
        payload: ExportOrderProfitAdjustmentDecide,
    ) -> ExportOrderProfitAdjustmentOut:
        adj = db.get(ExportOrderProfitAdjustment, adjustment_id)
        if adj is None:
            raise NotFoundError("ADJUSTMENT_NOT_FOUND", "Không tìm thấy yêu cầu điều chỉnh lợi nhuận.")
        is_dept_mgr = (
            ctx.role == UserRole.DEPT_MANAGER and ctx.department_id == adj.department_id
        )
        if not (is_dept_mgr or ctx.has_director_authority(adj.department_id)):
            if ctx.role == UserRole.DEPT_MANAGER:
                raise NotFoundError("ADJUSTMENT_NOT_FOUND", "Không tìm thấy yêu cầu điều chỉnh lợi nhuận.")
            raise ForbiddenError(
                "FORBIDDEN_ADJUSTMENT_APPROVAL",
                "Chỉ Trưởng phòng quản lý phòng này (hoặc Giám đốc) mới có quyền phê duyệt điều chỉnh Actual Order Profit.",
            )
        if adj.decision_status != "pending":
            raise ConflictError("ADJUSTMENT_ALREADY_DECIDED", "Yêu cầu điều chỉnh này đã được xử lý.")

        order = db.get(ExportOrder, adj.order_id)
        if order is None:
            raise NotFoundError("EXPORT_ORDER_NOT_FOUND", "Không tìm thấy đơn hàng.")

        now = datetime.now(UTC)
        adj.decision_status = payload.decision
        adj.decided_by_user_id = ctx.user_id
        adj.decided_at = now
        adj.decision_note = payload.decision_note.strip()

        if payload.decision == "approved":
            pd = adj.proposed_data
            order.currency_code = str(pd["currency_code"])
            order.exchange_rate_to_usd = Decimal(str(pd["exchange_rate_to_usd"]))
            order.actual_export_revenue = Decimal(str(pd["actual_export_revenue"]))
            order.actual_purchasing_cost = Decimal(str(pd["actual_purchasing_cost"]))
            order.actual_export_cost = Decimal(str(pd["actual_export_cost"]))
            _recompute_order_profit_fields(order)
            order.profit_confirmed_by_user_id = ctx.user_id
            order.profit_confirmed_at = now
            order.profit_confirmation_note = adj.decision_note
            if _on_order_profit_changed_hook is not None:
                _on_order_profit_changed_hook(db, order.id, order.actual_order_profit_usd)

        order.profit_confirmation_status = ProfitConfirmationStatus.CONFIRMED.value
        order.updated_by_user_id = ctx.user_id
        order.updated_at = now

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=order.department_id,
            module_name="05-export-order",
            entity_type="export_order_profit_adjustment",
            entity_id=adj.id,
            action=f"export_order.profit_adjustment_{payload.decision}",
            before_data=adj.before_data,
            after_data=adj.proposed_data if payload.decision == "approved" else adj.before_data,
            reason=adj.decision_note,
        )
        db.commit()
        db.refresh(adj)
        return cls._to_adjustment_out(db, adj)

    @classmethod
    def record_post_won_event(
        cls,
        db: Session,
        order_id: UUID,
        ctx: AccessContext,
        payload: PostWonEventCreate,
    ) -> PostWonEventOut:
        """Section 17: Record post-Won events separately linked to Order without ever reverting Won."""
        order = cls.get_scoped_order_or_404(db, order_id, ctx)
        cls._ensure_can_mutate_order(order, ctx)
        now = datetime.now(UTC)
        ev = ExportOrderPostWonEvent(
            order_id=order.id,
            department_id=order.department_id,
            event_type=payload.event_type.value,
            event_date=payload.event_date or now.date(),
            description=payload.description.strip(),
            impact_details=payload.impact_details,
            recorded_by_user_id=ctx.user_id,
            recorded_at=now,
        )
        db.add(ev)
        if payload.update_order_status is not None:
            order.order_status = payload.update_order_status.value
            order.updated_by_user_id = ctx.user_id
            order.updated_at = now
        elif payload.event_type == PostWonEventType.ORDER_CANCELLED:
            order.order_status = ExportOrderStatus.CANCELLED.value
            order.updated_by_user_id = ctx.user_id
            order.updated_at = now
        db.flush()

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=order.department_id,
            module_name="05-export-order",
            entity_type="export_order_post_won_event",
            entity_id=ev.id,
            action="export_order.post_won_event_recorded",
            after_data={
                "order_id": str(order.id),
                "event_type": ev.event_type,
                "order_status": order.order_status,
            },
            reason=ev.description,
        )
        db.commit()
        db.refresh(ev)
        recorder = db.get(User, ev.recorded_by_user_id)
        return PostWonEventOut(
            id=ev.id,
            order_id=ev.order_id,
            department_id=ev.department_id,
            event_type=PostWonEventType(ev.event_type),
            event_date=ev.event_date,
            description=ev.description,
            impact_details=ev.impact_details,
            recorded_by_user_id=ev.recorded_by_user_id,
            recorded_by_name=recorder.full_name if recorder else None,
            recorded_at=ev.recorded_at,
        )

    @classmethod
    def _to_adjustment_out(
        cls, db: Session, adj: ExportOrderProfitAdjustment
    ) -> ExportOrderProfitAdjustmentOut:
        order = db.get(ExportOrder, adj.order_id)
        proposer = db.get(User, adj.proposed_by_user_id)
        decider = db.get(User, adj.decided_by_user_id) if adj.decided_by_user_id else None
        return ExportOrderProfitAdjustmentOut(
            id=adj.id,
            order_id=adj.order_id,
            order_code=order.order_code if order else None,
            department_id=adj.department_id,
            before_data=adj.before_data,
            proposed_data=adj.proposed_data,
            reason=adj.reason,
            proposed_by_user_id=adj.proposed_by_user_id,
            proposed_by_name=proposer.full_name if proposer else None,
            proposed_at=adj.proposed_at,
            decision_status=adj.decision_status,
            decided_by_user_id=adj.decided_by_user_id,
            decided_by_name=decider.full_name if decider else None,
            decided_at=adj.decided_at,
            decision_note=adj.decision_note,
        )

    @classmethod
    def _to_order_out(
        cls, db: Session, o: ExportOrder, ctx: AccessContext
    ) -> ExportOrderOut:
        dept = db.get(Department, o.department_id)
        owner = db.get(User, o.owner_user_id)
        confirmer = db.get(User, o.profit_confirmed_by_user_id) if o.profit_confirmed_by_user_id else None
        pg = db.get(ProductGroup, o.primary_product_group_id)
        region = db.get(MarketRegion, o.market_region_id)
        buyer_map = BuyerPublicService.get_buyers_batch(db, [o.buyer_id], ctx)
        buyer_dto = buyer_map.get(o.buyer_id)

        events_rows = list(
            db.scalars(
                select(ExportOrderPostWonEvent)
                .where(ExportOrderPostWonEvent.order_id == o.id)
                .order_by(ExportOrderPostWonEvent.event_date.desc())
            ).all()
        )
        adj_rows = list(
            db.scalars(
                select(ExportOrderProfitAdjustment)
                .where(ExportOrderProfitAdjustment.order_id == o.id)
                .order_by(ExportOrderProfitAdjustment.proposed_at.desc())
            ).all()
        )
        ev_users = {
            u.id: u.full_name
            for u in db.scalars(
                select(User).where(User.id.in_({e.recorded_by_user_id for e in events_rows}))
            ).all()
        } if events_rows else {}

        return ExportOrderOut(
            id=o.id,
            order_code=o.order_code,
            department_id=o.department_id,
            department_code=dept.code if dept else None,
            department_name=dept.name if dept else None,
            buyer_id=o.buyer_id,
            buyer_code=buyer_dto.buyer_code if buyer_dto else None,
            buyer_master_id=buyer_dto.buyer_master_id if buyer_dto else None,
            master_buyer_code=buyer_dto.master_buyer_code if buyer_dto else None,
            buyer_display_name=buyer_dto.display_name if buyer_dto else None,
            owner_user_id=o.owner_user_id,
            owner_full_name=owner.full_name if owner else None,
            is_direct_buyer_order=o.is_direct_buyer_order,
            confirmation_date=o.confirmation_date,
            primary_product_group_id=o.primary_product_group_id,
            primary_product_group_name=pg.name if pg else None,
            market_region_id=o.market_region_id,
            market_region_name=region.name if region else None,
            order_status=ExportOrderStatus(o.order_status),
            currency_code=o.currency_code,
            exchange_rate_to_usd=o.exchange_rate_to_usd,
            rate_effective_date=o.rate_effective_date,
            actual_export_revenue=o.actual_export_revenue,
            actual_purchasing_cost=o.actual_purchasing_cost,
            actual_export_cost=o.actual_export_cost,
            actual_order_profit=o.actual_order_profit,
            actual_export_revenue_usd=o.actual_export_revenue_usd,
            actual_purchasing_cost_usd=o.actual_purchasing_cost_usd,
            actual_export_cost_usd=o.actual_export_cost_usd,
            actual_order_profit_usd=o.actual_order_profit_usd,
            profit_confirmation_status=ProfitConfirmationStatus(o.profit_confirmation_status),
            profit_proposed_by_user_id=o.profit_proposed_by_user_id,
            profit_proposed_at=o.profit_proposed_at,
            profit_confirmed_by_user_id=o.profit_confirmed_by_user_id,
            profit_confirmed_by_name=confirmer.full_name if confirmer else None,
            profit_confirmed_at=o.profit_confirmed_at,
            profit_confirmation_note=o.profit_confirmation_note,
            notes=o.notes,
            post_won_events=[
                PostWonEventOut(
                    id=e.id,
                    order_id=e.order_id,
                    department_id=e.department_id,
                    event_type=PostWonEventType(e.event_type),
                    event_date=e.event_date,
                    description=e.description,
                    impact_details=e.impact_details,
                    recorded_by_user_id=e.recorded_by_user_id,
                    recorded_by_name=ev_users.get(e.recorded_by_user_id),
                    recorded_at=e.recorded_at,
                )
                for e in events_rows
            ],
            profit_adjustments=[cls._to_adjustment_out(db, a) for a in adj_rows],
            created_at=o.created_at,
            updated_at=o.updated_at,
        )
