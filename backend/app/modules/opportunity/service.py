"""Phase M2-1: Opportunity Core, Multi-product Line Items, Competitors, Assignment & Priority."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationAppError,
)
from app.core.schemas import PaginatedResponse, PaginationMeta
from app.core.timezone import business_today
from app.modules.buyer.public_service import BuyerPublicService
from app.modules.opportunity.models import (
    Opportunity,
    OpportunityAssignmentHistory,
    OpportunityCodeSequence,
    OpportunityCompetitor,
    OpportunityExportCostItem,
    OpportunityLineItem,
    OpportunityLineItemHistory,
    OpportunityOrderLink,
    OpportunityPriorityHistory,
    OpportunityPriorityProposal,
    OpportunityStageHistory,
)
from app.modules.opportunity.schemas import (
    CompetitorCreateRequest,
    CompetitorOut,
    CompetitorUpdateRequest,
    LineItemHistoryOut,
    LineItemInput,
    LineItemRemoveRequest,
    LineItemUpdateRequest,
    OpportunityAssignRequest,
    OpportunityCreateRequest,
    OpportunityLineItemOut,
    OpportunityOut,
    OpportunityPriorityProposalCreate,
    OpportunityPriorityProposalDecide,
    OpportunityPriorityProposalOut,
    OpportunityUpdateRequest,
)
from app.shared.audit import AuditService
from app.shared.auth.context import AccessContext
from app.shared.catalogs.service import CatalogService
from app.shared.enums import (
    DataCompleteness,
    OpportunityPriority,
    OpportunityStage,
    PricingMode,
    UserRole,
)
from app.shared.models import (
    Country,
    Department,
    Product,
    ProductGroup,
    SystemSetting,
    User,
)

QUANT_4 = Decimal("0.0001")


def _q4(val: Decimal) -> Decimal:
    return val.quantize(QUANT_4)


def _generate_opportunity_code(db: Session) -> str:
    setting = db.get(SystemSetting, "opportunity.code_prefix")
    prefix = "VD-OP"
    pad_len = 6
    if setting and isinstance(setting.value_json, dict):
        prefix = str(setting.value_json.get("value", "VD-OP"))
        pad_len = int(setting.value_json.get("pad_length", 6))

    dialect_name = db.get_bind().dialect.name if db.get_bind() is not None else "sqlite"
    if dialect_name == "postgresql":
        seq_val = db.execute(text("SELECT nextval('seq_opportunity_code')")).scalar_one()
        next_num = int(seq_val)
    else:
        counter = db.get(OpportunityCodeSequence, 1)
        if counter is None:
            counter = OpportunityCodeSequence(id=1, last_value=1)
            db.add(counter)
            db.flush()
            next_num = 1
        else:
            counter.last_value += 1
            db.flush()
            next_num = counter.last_value

    return f"{prefix}{next_num:0{pad_len}d}"


def _resolve_opportunity_fx(
    db: Session, opp: Opportunity, currency_code: str
) -> tuple[Decimal, Any]:
    ccy = currency_code.strip().upper()
    if ccy == "USD":
        return Decimal("1.000000"), business_today()
    if (
        opp.custom_exchange_rate is not None
        and opp.custom_exchange_rate_currency
        and opp.custom_exchange_rate_currency.upper() == ccy
    ):
        eff = (
            business_today(opp.custom_exchange_rate_approved_at)
            if opp.custom_exchange_rate_approved_at
            else business_today()
        )
        return Decimal(str(opp.custom_exchange_rate)), eff
    return CatalogService.get_latest_exchange_rate(db, ccy, "USD")


def _compute_line_item_financials(
    db: Session, opp: Opportunity, item: OpportunityLineItem
) -> None:
    """Compute Decimal revenue/purchasing/USD/profit on a single line item (NEVER binary float)."""
    fx_rate, eff_date = _resolve_opportunity_fx(db, opp, item.currency_code)
    item.exchange_rate_to_usd = fx_rate
    item.rate_effective_date = eff_date

    if item.pricing_mode == PricingMode.UNIT_BASED.value:
        if item.quantity is not None and item.unit_selling_price is not None:
            item.estimated_selling_amount = _q4(
                Decimal(str(item.quantity)) * Decimal(str(item.unit_selling_price))
            )
        if item.quantity is not None and item.unit_purchasing_price is not None:
            item.estimated_purchasing_amount = _q4(
                Decimal(str(item.quantity)) * Decimal(str(item.unit_purchasing_price))
            )
        if item.quantity is not None and item.target_unit_price is not None:
            item.target_amount = _q4(
                Decimal(str(item.quantity)) * Decimal(str(item.target_unit_price))
            )

    item.estimated_selling_usd = (
        _q4(Decimal(str(item.estimated_selling_amount)) * fx_rate)
        if item.estimated_selling_amount is not None
        else None
    )
    item.estimated_purchasing_usd = (
        _q4(Decimal(str(item.estimated_purchasing_amount)) * fx_rate)
        if item.estimated_purchasing_amount is not None
        else None
    )

    if item.estimated_selling_usd is not None and item.estimated_purchasing_usd is not None:
        alloc = Decimal(str(item.allocated_export_cost_usd or Decimal("0.0000")))
        item.estimated_profit_usd = _q4(
            item.estimated_selling_usd - item.estimated_purchasing_usd - alloc
        )
        item.is_calculable = True
    else:
        item.estimated_profit_usd = None
        item.is_calculable = False


def recalculate_opportunity_aggregates(db: Session, opp: Opportunity) -> None:
    """Recompute line-item financials, total Estimated Profit, Export Cost, and Data Completeness."""
    active_lines = list(
        db.scalars(
            select(OpportunityLineItem)
            .where(
                OpportunityLineItem.opportunity_id == opp.id,
                OpportunityLineItem.is_active.is_(True),
            )
            .order_by(OpportunityLineItem.line_no.asc())
        ).all()
    )
    active_costs = list(
        db.scalars(
            select(OpportunityExportCostItem).where(
                OpportunityExportCostItem.opportunity_id == opp.id,
                OpportunityExportCostItem.is_active.is_(True),
            )
        ).all()
    )

    total_export_cost_usd = sum(
        (Decimal(str(c.amount_usd)) for c in active_costs), Decimal("0.0000")
    )
    opp.estimated_export_cost_usd = _q4(total_export_cost_usd)

    for ln in active_lines:
        _compute_line_item_financials(db, opp, ln)

    total_alloc = sum(
        (Decimal(str(ln.allocated_export_cost_usd or Decimal("0.0000"))) for ln in active_lines),
        Decimal("0.0000"),
    )
    opp.allocated_export_cost_usd = _q4(total_alloc)

    if active_lines and all(ln.is_calculable for ln in active_lines):
        total_rev = sum(
            (Decimal(str(ln.estimated_selling_usd)) for ln in active_lines), Decimal("0.0000")
        )
        total_pur = sum(
            (Decimal(str(ln.estimated_purchasing_usd)) for ln in active_lines), Decimal("0.0000")
        )
        # Opportunity Estimated Profit = Total Est Selling - Total Est Purchasing - Total Est Export Cost (Section 27)
        opp.estimated_revenue_usd = _q4(total_rev)
        opp.estimated_purchasing_cost_usd = _q4(total_pur)
        opp.estimated_profit_usd = _q4(total_rev - total_pur - opp.estimated_export_cost_usd)
        opp.is_profit_calculable = True
    else:
        has_any_rev = any(ln.estimated_selling_usd is not None for ln in active_lines)
        has_any_pur = any(ln.estimated_purchasing_usd is not None for ln in active_lines)
        opp.estimated_revenue_usd = (
            _q4(
                sum(
                    (
                        Decimal(str(ln.estimated_selling_usd))
                        for ln in active_lines
                        if ln.estimated_selling_usd is not None
                    ),
                    Decimal("0.0000"),
                )
            )
            if has_any_rev
            else None
        )
        opp.estimated_purchasing_cost_usd = (
            _q4(
                sum(
                    (
                        Decimal(str(ln.estimated_purchasing_usd))
                        for ln in active_lines
                        if ln.estimated_purchasing_usd is not None
                    ),
                    Decimal("0.0000"),
                )
            )
            if has_any_pur
            else None
        )
        opp.estimated_profit_usd = None
        opp.is_profit_calculable = False

    # Auto-classify Data Completeness (Section 11)
    has_qty_unit = any(ln.quantity is not None and bool(ln.unit) for ln in active_lines)
    has_delivery_terms = bool(opp.destination_country_code and opp.incoterms and opp.payment_terms)
    has_any_enrichment = bool(
        has_qty_unit
        or opp.buying_requirement
        or opp.expected_purchase_time
        or opp.destination_country_code
        or opp.incoterms
        or opp.payment_terms
        or opp.estimated_revenue_usd is not None
    )
    if active_lines and has_qty_unit and has_delivery_terms and opp.is_profit_calculable:
        opp.data_completeness = DataCompleteness.BASIC_COMPLETE.value
    elif has_any_enrichment:
        opp.data_completeness = DataCompleteness.UPDATING.value
    else:
        opp.data_completeness = DataCompleteness.INCOMPLETE.value


def _line_item_snapshot(item: OpportunityLineItem) -> dict[str, Any]:
    return {
        "line_no": item.line_no,
        "product_group_id": str(item.product_group_id),
        "product_id": str(item.product_id) if item.product_id else None,
        "product_name": item.product_name,
        "product_specification": item.product_specification,
        "quantity": format(item.quantity, "f") if item.quantity is not None else None,
        "unit": item.unit,
        "packaging": item.packaging,
        "pricing_mode": item.pricing_mode,
        "currency_code": item.currency_code,
        "unit_selling_price": (
            format(item.unit_selling_price, "f") if item.unit_selling_price is not None else None
        ),
        "unit_purchasing_price": (
            format(item.unit_purchasing_price, "f")
            if item.unit_purchasing_price is not None
            else None
        ),
        "estimated_selling_amount": (
            format(item.estimated_selling_amount, "f")
            if item.estimated_selling_amount is not None
            else None
        ),
        "estimated_purchasing_amount": (
            format(item.estimated_purchasing_amount, "f")
            if item.estimated_purchasing_amount is not None
            else None
        ),
        "allocated_export_cost_usd": format(item.allocated_export_cost_usd, "f"),
        "estimated_profit_usd": (
            format(item.estimated_profit_usd, "f")
            if item.estimated_profit_usd is not None
            else None
        ),
        "is_active": item.is_active,
    }


class OpportunityService:
    # ---------------- Access & Scope Helpers ----------------

    @staticmethod
    def ensure_business_read_allowed(ctx: AccessContext) -> None:
        if ctx.role == UserRole.IT_ADMIN:
            raise ForbiddenError(
                "FORBIDDEN_IT_OPPORTUNITY_ACCESS",
                "Bộ phận IT không có quyền truy cập dữ liệu Opportunity, giá vốn hoặc lợi nhuận.",
            )
        if ctx.role == UserRole.DIRECTOR_ASSISTANT and not ctx.active_delegations:
            raise ForbiddenError(
                "FORBIDDEN_NO_ACTIVE_DELEGATION",
                "Trợ lý Giám đốc không có quyền mặc định; cần quyết định ủy quyền đang hiệu lực từ Giám đốc.",
            )

    @staticmethod
    def apply_visibility_scope(stmt, ctx: AccessContext):
        if ctx.role == UserRole.SALES_REP:
            if ctx.department_id is None:
                return stmt.where(Opportunity.id.is_(None))
            return stmt.where(
                Opportunity.department_id == ctx.department_id,
                Opportunity.owner_user_id == ctx.user_id,
            )
        if ctx.role == UserRole.DEPT_MANAGER:
            if ctx.department_id is None:
                return stmt.where(Opportunity.id.is_(None))
            return stmt.where(Opportunity.department_id == ctx.department_id)
        if ctx.allowed_department_ids is None:
            return stmt
        if not ctx.allowed_department_ids:
            return stmt.where(Opportunity.id.is_(None))
        return stmt.where(Opportunity.department_id.in_(ctx.allowed_department_ids))

    @classmethod
    def get_scoped_opportunity_or_404(
        cls, db: Session, opp_id: UUID, ctx: AccessContext
    ) -> Opportunity:
        cls.ensure_business_read_allowed(ctx)
        stmt = cls.apply_visibility_scope(
            select(Opportunity)
            .execution_options(populate_existing=True)
            .options(
                selectinload(Opportunity.line_items),
                selectinload(Opportunity.competitors),
            )
            .where(Opportunity.id == opp_id),
            ctx,
        )
        opp = db.scalar(stmt)
        if opp is None:
            raise NotFoundError("OPPORTUNITY_NOT_FOUND", "Không tìm thấy cơ hội kinh doanh.")
        return opp

    @staticmethod
    def ensure_can_mutate_opportunity(
        opp: Opportunity, ctx: AccessContext, *, allow_when_dispute_locked: bool = False
    ) -> None:
        if ctx.role == UserRole.IT_ADMIN:
            raise ForbiddenError(
                "FORBIDDEN_IT_OPPORTUNITY_MUTATION",
                "Bộ phận IT không có quyền chỉnh sửa nghiệp vụ Opportunity.",
            )
        if ctx.role == UserRole.DIRECTOR_ASSISTANT and not ctx.has_director_authority(
            opp.department_id
        ):
            raise ForbiddenError(
                "FORBIDDEN_READ_ONLY_DELEGATION",
                "Quyền ủy quyền hiện tại không cho phép chỉnh sửa Opportunity thuộc phòng này.",
            )
        if ctx.role == UserRole.GROUP_MANAGER:
            raise ForbiddenError(
                "FORBIDDEN_GROUP_MANAGER_MUTATION",
                "Trưởng nhóm chỉ giám sát Opportunity toàn nhóm và duyệt vượt cấp, không trực tiếp chăm sóc hay chỉnh sửa Opportunity.",
            )
        if ctx.role == UserRole.SALES_REP and (
            opp.department_id != ctx.department_id or opp.owner_user_id != ctx.user_id
        ):
            raise ForbiddenError(
                "FORBIDDEN_OPPORTUNITY_OWNERSHIP",
                "Nhân viên chỉ được cập nhật Opportunity do mình phụ trách.",
            )
        if ctx.role == UserRole.DEPT_MANAGER and opp.department_id != ctx.department_id:
            raise ForbiddenError(
                "FORBIDDEN_CROSS_DEPARTMENT_MUTATION",
                "Không có quyền chỉnh sửa Opportunity của phòng kinh doanh khác.",
            )
        if opp.is_post_dispute_locked and not allow_when_dispute_locked:
            raise ConflictError(
                "OPPORTUNITY_BUYER_STOPPED_LOCKED",
                "Hồ sơ Buyer thuộc phòng này đã chuyển sang trạng thái Ngừng khai thác. Vui lòng Trưởng phòng xem xét xác nhận đóng Lost hoặc khôi phục Buyer trước khi tiếp tục.",
            )

    @staticmethod
    def require_dept_manager_for_opp(opp: Opportunity, ctx: AccessContext) -> None:
        if ctx.role == UserRole.DEPT_MANAGER and ctx.department_id == opp.department_id:
            return
        if ctx.has_director_authority(opp.department_id):
            return
        raise ForbiddenError(
            "FORBIDDEN_DEPT_MANAGER_REQUIRED",
            "Hành động này thuộc thẩm quyền Trưởng phòng quản lý phòng kinh doanh tương ứng.",
        )

    @staticmethod
    def _resolve_line_product(
        db: Session, product_group_id: UUID, product_id: UUID | None, product_name: str | None
    ) -> tuple[ProductGroup, Product | None, str]:
        pg = db.get(ProductGroup, product_group_id)
        if pg is None or not pg.is_active:
            raise ValidationAppError("INVALID_PRODUCT_GROUP", "Nhóm sản phẩm không hợp lệ.")
        prod: Product | None = None
        resolved_name = (product_name or "").strip()
        if product_id is not None:
            prod = db.get(Product, product_id)
            if prod is None or not prod.is_active:
                raise ValidationAppError("INVALID_PRODUCT", "Sản phẩm chọn từ danh mục không hợp lệ.")
            if prod.product_group_id != pg.id:
                raise ValidationAppError(
                    "PRODUCT_GROUP_MISMATCH",
                    "Sản phẩm đã chọn không thuộc Nhóm sản phẩm tương ứng.",
                )
            if not resolved_name:
                resolved_name = prod.name
        if not resolved_name:
            raise ValidationAppError("PRODUCT_NAME_REQUIRED", "Bắt buộc nhập tên sản phẩm cụ thể.")
        return pg, prod, resolved_name

    # ---------------- CRUD & Serialization ----------------

    @classmethod
    def to_opportunity_out(
        cls,
        db: Session,
        opp: Opportunity,
        ctx: AccessContext,
        *,
        include_details: bool = True,
    ) -> OpportunityOut:
        dept = db.get(Department, opp.department_id)
        owner = db.get(User, opp.owner_user_id) if opp.owner_user_id else None
        buyer_map = BuyerPublicService.get_buyers_batch(db, [opp.buyer_id], ctx)
        buyer_dto = buyer_map.get(opp.buyer_id)

        pg_ids = {ln.product_group_id for ln in opp.line_items}
        pgs = (
            {p.id: p.name for p in db.scalars(select(ProductGroup).where(ProductGroup.id.in_(pg_ids))).all()}
            if pg_ids
            else {}
        )

        actual_alloc = (
            db.scalar(
                select(func.coalesce(func.sum(OpportunityOrderLink.allocated_profit_usd), 0)).where(
                    OpportunityOrderLink.opportunity_id == opp.id,
                    OpportunityOrderLink.is_active.is_(True),
                )
            )
            or Decimal("0.0000")
        )
        unalloc = _q4(
            Decimal(str(opp.estimated_export_cost_usd or 0))
            - Decimal(str(opp.allocated_export_cost_usd or 0))
        )

        lines_out = (
            [
                OpportunityLineItemOut(
                    id=ln.id,
                    opportunity_id=ln.opportunity_id,
                    line_no=ln.line_no,
                    product_group_id=ln.product_group_id,
                    product_group_name=pgs.get(ln.product_group_id),
                    product_id=ln.product_id,
                    product_name=ln.product_name,
                    product_specification=ln.product_specification,
                    quantity=ln.quantity,
                    unit=ln.unit,
                    packaging=ln.packaging,
                    pricing_mode=PricingMode(ln.pricing_mode),
                    currency_code=ln.currency_code,
                    target_unit_price=ln.target_unit_price,
                    target_amount=ln.target_amount,
                    unit_selling_price=ln.unit_selling_price,
                    unit_purchasing_price=ln.unit_purchasing_price,
                    estimated_selling_amount=ln.estimated_selling_amount,
                    estimated_purchasing_amount=ln.estimated_purchasing_amount,
                    exchange_rate_to_usd=ln.exchange_rate_to_usd,
                    rate_effective_date=ln.rate_effective_date,
                    estimated_selling_usd=ln.estimated_selling_usd,
                    estimated_purchasing_usd=ln.estimated_purchasing_usd,
                    allocated_export_cost_usd=ln.allocated_export_cost_usd,
                    estimated_profit_usd=ln.estimated_profit_usd,
                    is_calculable=ln.is_calculable,
                    required_delivery_time=ln.required_delivery_time,
                    notes=ln.notes,
                    is_active=ln.is_active,
                    removed_at=ln.removed_at,
                    removal_reason=ln.removal_reason,
                )
                for ln in opp.line_items
            ]
            if include_details
            else []
        )
        comps_out = (
            [CompetitorOut.model_validate(c) for c in opp.competitors if c.is_active]
            if include_details
            else []
        )

        return OpportunityOut(
            id=opp.id,
            opportunity_code=opp.opportunity_code,
            opportunity_name=opp.opportunity_name,
            department_id=opp.department_id,
            department_code=dept.code if dept else None,
            department_name=dept.name if dept else None,
            buyer_id=opp.buyer_id,
            buyer_code=buyer_dto.buyer_code if buyer_dto else None,
            buyer_master_id=buyer_dto.buyer_master_id if buyer_dto else None,
            master_buyer_code=(
                buyer_dto.master_buyer_code or None if buyer_dto else None
            ),
            buyer_display_name=buyer_dto.display_name if buyer_dto else None,
            buyer_country_code=buyer_dto.country_code if buyer_dto else None,
            primary_contact_id=opp.primary_contact_id,
            owner_user_id=opp.owner_user_id,
            owner_full_name=owner.full_name if owner else None,
            assignment_status=opp.assignment_status,
            pipeline_stage=OpportunityStage(opp.pipeline_stage),
            stage_entered_at=opp.stage_entered_at,
            is_on_hold=opp.is_on_hold,
            on_hold_reason=opp.on_hold_reason,
            on_hold_review_date=opp.on_hold_review_date,
            on_hold_since=opp.on_hold_since,
            won_type=opp.won_type,  # type: ignore[arg-type]
            won_at=opp.won_at,
            lost_at=opp.lost_at,
            lost_reason=opp.lost_reason,
            is_post_dispute_locked=opp.is_post_dispute_locked,
            priority=opp.priority,  # type: ignore[arg-type]
            data_completeness=DataCompleteness(opp.data_completeness),
            buying_requirement=opp.buying_requirement,
            expected_purchase_time=opp.expected_purchase_time,
            expected_purchase_date=opp.expected_purchase_date,
            destination_country_code=opp.destination_country_code,
            destination_port=opp.destination_port,
            incoterms=opp.incoterms,
            expected_delivery_time=opp.expected_delivery_time,
            final_destination=opp.final_destination,
            currency_code=opp.currency_code,
            payment_terms=opp.payment_terms,
            payment_details=opp.payment_details,
            custom_exchange_rate=opp.custom_exchange_rate,
            custom_exchange_rate_currency=opp.custom_exchange_rate_currency,
            current_profit_version_no=opp.current_profit_version_no,
            estimated_revenue_usd=opp.estimated_revenue_usd,
            estimated_purchasing_cost_usd=opp.estimated_purchasing_cost_usd,
            estimated_export_cost_usd=opp.estimated_export_cost_usd,
            allocated_export_cost_usd=opp.allocated_export_cost_usd,
            unallocated_export_cost_usd=unalloc,
            estimated_profit_usd=opp.estimated_profit_usd,
            is_profit_calculable=opp.is_profit_calculable,
            profit_status_message=(
                None if opp.is_profit_calculable else "Chưa đủ cơ sở tính toán Estimated Profit."
            ),
            profit_confirmed_by_user_id=opp.profit_confirmed_by_user_id,
            profit_confirmed_at=opp.profit_confirmed_at,
            actual_allocated_profit_usd=_q4(Decimal(str(actual_alloc))),
            last_activity_at=opp.last_activity_at,
            last_substantive_activity_at=opp.last_substantive_activity_at,
            next_action_due_date=opp.next_action_due_date,
            no_next_action_reason=opp.no_next_action_reason,
            line_items=lines_out,
            competitors=comps_out,
            created_at=opp.created_at,
            created_by_user_id=opp.created_by_user_id,
            updated_at=opp.updated_at,
            updated_by_user_id=opp.updated_by_user_id,
        )

    @classmethod
    def create_opportunity(
        cls, db: Session, ctx: AccessContext, payload: OpportunityCreateRequest
    ) -> OpportunityOut:
        """Create Opportunity immediately upon concrete need (no RFQ required; Sections 5, 7, 8)."""
        if ctx.role == UserRole.IT_ADMIN:
            raise ForbiddenError("FORBIDDEN_IT_CREATE_OPP", "IT không tạo Opportunity kinh doanh.")
        if ctx.role == UserRole.DIRECTOR_ASSISTANT and not ctx.has_any_full_director_delegation():
            raise ForbiddenError(
                "FORBIDDEN_DELEGATION_CREATE_OPP",
                "Quyền ủy quyền hiện tại không cho phép tạo Opportunity.",
            )

        # Verify Buyer strictly via 01-buyer Public Service (never direct SELECT/JOIN on buyers)
        buyer_dto = BuyerPublicService.get_buyer_summary(db, payload.buyer_id, ctx)
        if buyer_dto.status == "stopped":
            raise ConflictError(
                "BUYER_STOPPED",
                "Không thể tạo Opportunity mới trên hồ sơ Buyer đã ở trạng thái Ngừng khai thác.",
            )

        # Enforce creation role rules (Section 7 & Decision B4)
        if ctx.role == UserRole.SALES_REP:
            if buyer_dto.owner_user_id != ctx.user_id or buyer_dto.department_id != ctx.department_id:
                raise ForbiddenError(
                    "FORBIDDEN_CREATE_OPP_BUYER",
                    "Nhân viên kinh doanh chỉ được tạo Opportunity từ Buyer được giao cho mình.",
                )
            owner_id: UUID | None = ctx.user_id
            assign_status = "assigned"
        elif ctx.role == UserRole.DEPT_MANAGER:
            if buyer_dto.department_id != ctx.department_id:
                raise ForbiddenError(
                    "FORBIDDEN_CROSS_DEPT_OPP",
                    "Trưởng phòng chỉ tạo Opportunity từ Buyer thuộc phòng mình.",
                )
            if payload.owner_user_id is not None:
                assignee = db.get(User, payload.owner_user_id)
                if (
                    assignee is None
                    or not assignee.is_active
                    or assignee.department_id != buyer_dto.department_id
                ):
                    raise ValidationAppError(
                        "INVALID_ASSIGNEE", "Nhân viên phụ trách phải đang hoạt động và thuộc cùng phòng."
                    )
                owner_id = assignee.id
            else:
                owner_id = buyer_dto.owner_user_id or ctx.user_id
            assign_status = "assigned" if owner_id else "unassigned"
        elif ctx.role == UserRole.GROUP_MANAGER:
            raise ForbiddenError(
                "FORBIDDEN_GROUP_MGR_CREATE_OPP",
                "Trưởng nhóm không trực tiếp chăm sóc Buyer hay tạo Opportunity; chỉ giám sát toàn nhóm và duyệt báo giá vượt cấp.",
            )
        else:
            # Director or Full Director Authority Assistant
            if not ctx.has_director_authority(buyer_dto.department_id):
                raise ForbiddenError("FORBIDDEN_CREATE_OPP", "Không có quyền tạo Opportunity cho phòng này.")
            owner_id = payload.owner_user_id or buyer_dto.owner_user_id or ctx.user_id
            assign_status = "assigned" if owner_id else "unassigned"

        if payload.destination_country_code:
            dest_cc = payload.destination_country_code.strip().upper()
            if db.get(Country, dest_cc) is None:
                raise ValidationAppError("INVALID_COUNTRY", f"Quốc gia đích '{dest_cc}' không hợp lệ.")
        else:
            dest_cc = None

        # Validate line items & resolve first product name for auto-generated Opportunity Name
        resolved_lines: list[tuple[LineItemInput, ProductGroup, Product | None, str]] = []
        for li in payload.line_items:
            pg, prod, prod_name = cls._resolve_line_product(
                db, li.product_group_id, li.product_id, li.product_name
            )
            resolved_lines.append((li, pg, prod, prod_name))

        now = datetime.now(UTC)
        opp_code = _generate_opportunity_code(db)
        first_product_name = resolved_lines[0][3]
        auto_name = f"{buyer_dto.display_name} - {first_product_name} ({now.strftime('%m/%Y')})"
        opp_name = (payload.opportunity_name or "").strip() or auto_name[:255]

        # Validate primary contact if omitted -> pull Buyer's primary contact via Public Service
        contact_id = payload.primary_contact_id
        if contact_id is None:
            pc = BuyerPublicService.get_primary_contact(db, buyer_dto.id, ctx)
            contact_id = pc.id if pc else None

        opp = Opportunity(
            opportunity_code=opp_code,
            opportunity_name=opp_name,
            department_id=buyer_dto.department_id,
            buyer_id=buyer_dto.id,
            primary_contact_id=contact_id,
            owner_user_id=owner_id,
            assignment_status=assign_status,
            pipeline_stage=OpportunityStage.IDENTIFIED_NEED.value,
            stage_entered_at=now,
            buying_requirement=payload.buying_requirement.strip() if payload.buying_requirement else None,
            expected_purchase_time=payload.expected_purchase_time.strip() if payload.expected_purchase_time else None,
            expected_purchase_date=payload.expected_purchase_date,
            destination_country_code=dest_cc,
            destination_port=payload.destination_port.strip() if payload.destination_port else None,
            incoterms=payload.incoterms.strip().upper() if payload.incoterms else None,
            expected_delivery_time=payload.expected_delivery_time.strip() if payload.expected_delivery_time else None,
            final_destination=payload.final_destination.strip() if payload.final_destination else None,
            currency_code=payload.currency_code.strip().upper(),
            payment_terms=payload.payment_terms.strip().upper() if payload.payment_terms else None,
            payment_details=payload.payment_details.strip() if payload.payment_details else None,
            created_by_user_id=ctx.user_id,
            updated_by_user_id=ctx.user_id,
            created_at=now,
            updated_at=now,
        )
        db.add(opp)
        db.flush()

        for idx, (li, pg, prod, prod_name) in enumerate(resolved_lines, start=1):
            item = OpportunityLineItem(
                opportunity_id=opp.id,
                department_id=opp.department_id,
                line_no=idx,
                product_group_id=pg.id,
                product_id=prod.id if prod else None,
                product_name=prod_name,
                product_specification=li.product_specification.strip() if li.product_specification else None,
                quantity=li.quantity,
                unit=(li.unit.strip().upper() if li.unit else (prod.default_unit if prod else None)),
                packaging=li.packaging.strip() if li.packaging else None,
                pricing_mode=li.pricing_mode.value,
                currency_code=li.currency_code.strip().upper(),
                target_unit_price=li.target_unit_price,
                target_amount=li.target_amount,
                unit_selling_price=li.unit_selling_price,
                unit_purchasing_price=li.unit_purchasing_price,
                estimated_selling_amount=li.estimated_selling_amount,
                estimated_purchasing_amount=li.estimated_purchasing_amount,
                required_delivery_time=li.required_delivery_time.strip() if li.required_delivery_time else None,
                notes=li.notes.strip() if li.notes else None,
                is_active=True,
                created_by_user_id=ctx.user_id,
                updated_by_user_id=ctx.user_id,
                created_at=now,
                updated_at=now,
            )
            db.add(item)
            db.flush()
            recalculate_opportunity_aggregates(db, opp)
            db.add(
                OpportunityLineItemHistory(
                    opportunity_id=opp.id,
                    line_item_id=item.id,
                    department_id=opp.department_id,
                    action="added",
                    before_data=None,
                    after_data=_line_item_snapshot(item),
                    reason="Khởi tạo dòng sản phẩm khi tạo Opportunity",
                    acted_by_user_id=ctx.user_id,
                    acted_at=now,
                )
            )

        recalculate_opportunity_aggregates(db, opp)

        db.add(
            OpportunityStageHistory(
                opportunity_id=opp.id,
                department_id=opp.department_id,
                from_stage=None,
                to_stage=OpportunityStage.IDENTIFIED_NEED.value,
                event_type="created",
                reason="Tạo cơ hội kinh doanh mới",
                acted_by_user_id=ctx.user_id,
                acted_at=now,
            )
        )
        db.add(
            OpportunityAssignmentHistory(
                opportunity_id=opp.id,
                department_id=opp.department_id,
                previous_owner_user_id=None,
                new_owner_user_id=owner_id,
                previous_assignment_status=None,
                new_assignment_status=assign_status,
                event_type="initial_create",
                reason="Khởi tạo cơ hội kinh doanh",
                acted_by_user_id=ctx.user_id,
                acted_at=now,
            )
        )

        # Notify 01-buyer via Public Service to auto-advance Buyer status to has_opportunity
        BuyerPublicService.on_opportunity_created(
            db, buyer_id=buyer_dto.id, opportunity_id=opp.id, actor=ctx
        )

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=opp.department_id,
            module_name="02-opportunity",
            entity_type="opportunity",
            entity_id=opp.id,
            action="opportunity.created",
            after_data={
                "opportunity_code": opp.opportunity_code,
                "opportunity_name": opp.opportunity_name,
                "buyer_id": str(opp.buyer_id),
                "department_id": str(opp.department_id),
                "line_item_count": len(resolved_lines),
            },
        )
        db.commit()
        return cls.get_opportunity(db, opp.id, ctx)

    @classmethod
    def list_opportunities(
        cls,
        db: Session,
        ctx: AccessContext,
        *,
        q: str | None = None,
        buyer_id: UUID | None = None,
        group_id: UUID | None = None,
        department_id: UUID | None = None,
        owner_user_id: UUID | None = None,
        country_code: str | None = None,
        product_group_id: UUID | None = None,
        pipeline_stage: str | None = None,
        priority: str | None = None,
        is_on_hold: bool | None = None,
        won_type: str | None = None,
        estimated_profit_min: Decimal | None = None,
        estimated_profit_max: Decimal | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResponse[OpportunityOut]:
        cls.ensure_business_read_allowed(ctx)
        stmt = cls.apply_visibility_scope(
            select(Opportunity).options(
                selectinload(Opportunity.line_items),
                selectinload(Opportunity.competitors),
            ),
            ctx,
        )
        if q and q.strip():
            escaped = q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            like_val = f"%{escaped}%"
            stmt = stmt.where(
                or_(
                    Opportunity.opportunity_code.ilike(like_val, escape="\\"),
                    Opportunity.opportunity_name.ilike(like_val, escape="\\"),
                    Opportunity.buying_requirement.ilike(like_val, escape="\\"),
                )
            )
        if buyer_id is not None:
            stmt = stmt.where(Opportunity.buyer_id == buyer_id)
        if group_id is not None:
            dept_ids_in_group = list(
                db.scalars(select(Department.id).where(Department.group_id == group_id)).all()
            )
            if not dept_ids_in_group:
                return PaginatedResponse(items=[], pagination=PaginationMeta.build(page, page_size, 0))
            stmt = stmt.where(Opportunity.department_id.in_(dept_ids_in_group))
        if department_id is not None:
            stmt = stmt.where(Opportunity.department_id == department_id)
        if owner_user_id is not None:
            stmt = stmt.where(Opportunity.owner_user_id == owner_user_id)
        if country_code:
            stmt = stmt.where(
                Opportunity.destination_country_code == country_code.strip().upper()
            )
        if product_group_id is not None:
            subq = (
                select(OpportunityLineItem.opportunity_id)
                .where(
                    OpportunityLineItem.product_group_id == product_group_id,
                    OpportunityLineItem.is_active.is_(True),
                )
                .distinct()
            )
            stmt = stmt.where(Opportunity.id.in_(subq))
        if pipeline_stage:
            stmt = stmt.where(Opportunity.pipeline_stage == pipeline_stage)
        if priority:
            stmt = stmt.where(Opportunity.priority == priority.upper())
        if is_on_hold is not None:
            stmt = stmt.where(Opportunity.is_on_hold.is_(is_on_hold))
        if won_type:
            stmt = stmt.where(Opportunity.won_type == won_type)
        if estimated_profit_min is not None:
            stmt = stmt.where(Opportunity.estimated_profit_usd >= estimated_profit_min)
        if estimated_profit_max is not None:
            stmt = stmt.where(Opportunity.estimated_profit_usd <= estimated_profit_max)

        total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        rows = list(
            db.scalars(
                stmt.order_by(Opportunity.updated_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
        )
        items = [cls.to_opportunity_out(db, r, ctx, include_details=True) for r in rows]
        return PaginatedResponse(items=items, pagination=PaginationMeta.build(page, page_size, total))

    @classmethod
    def get_opportunity(cls, db: Session, opp_id: UUID, ctx: AccessContext) -> OpportunityOut:
        opp = cls.get_scoped_opportunity_or_404(db, opp_id, ctx)
        return cls.to_opportunity_out(db, opp, ctx, include_details=True)

    @classmethod
    def update_opportunity(
        cls,
        db: Session,
        opp_id: UUID,
        ctx: AccessContext,
        payload: OpportunityUpdateRequest,
    ) -> OpportunityOut:
        opp = cls.get_scoped_opportunity_or_404(db, opp_id, ctx)
        cls.ensure_can_mutate_opportunity(opp, ctx)

        if payload.expected_updated_at is not None and opp.updated_at is not None:
            exp_utc = (
                payload.expected_updated_at.astimezone(UTC)
                if payload.expected_updated_at.tzinfo
                else payload.expected_updated_at.replace(tzinfo=UTC)
            )
            cur_utc = (
                opp.updated_at.astimezone(UTC)
                if opp.updated_at.tzinfo
                else opp.updated_at.replace(tzinfo=UTC)
            )
            if abs((cur_utc - exp_utc).total_seconds()) >= 0.001:
                raise ConflictError(
                    code="CONCURRENT_MODIFICATION",
                    message="Hồ sơ Cơ hội đã được người khác cập nhật trước đó. Vui lòng tải lại dữ liệu mới nhất trước khi lưu.",
                )

        before = {
            "opportunity_name": opp.opportunity_name,
            "destination_country_code": opp.destination_country_code,
            "incoterms": opp.incoterms,
            "currency_code": opp.currency_code,
            "payment_terms": opp.payment_terms,
        }
        if payload.opportunity_name is not None:
            opp.opportunity_name = payload.opportunity_name.strip()
        if payload.primary_contact_id is not None:
            opp.primary_contact_id = payload.primary_contact_id
        if payload.buying_requirement is not None:
            opp.buying_requirement = payload.buying_requirement.strip() or None
        if payload.expected_purchase_time is not None:
            opp.expected_purchase_time = payload.expected_purchase_time.strip() or None
        if payload.expected_purchase_date is not None:
            opp.expected_purchase_date = payload.expected_purchase_date
        if payload.destination_country_code is not None:
            cc = payload.destination_country_code.strip().upper()
            if db.get(Country, cc) is None:
                raise ValidationAppError("INVALID_COUNTRY", f"Quốc gia đích '{cc}' không hợp lệ.")
            opp.destination_country_code = cc
        if payload.destination_port is not None:
            opp.destination_port = payload.destination_port.strip() or None
        if payload.incoterms is not None:
            opp.incoterms = payload.incoterms.strip().upper() or None
        if payload.expected_delivery_time is not None:
            opp.expected_delivery_time = payload.expected_delivery_time.strip() or None
        if payload.final_destination is not None:
            opp.final_destination = payload.final_destination.strip() or None
        if payload.currency_code is not None:
            opp.currency_code = payload.currency_code.strip().upper()
        if payload.payment_terms is not None:
            opp.payment_terms = payload.payment_terms.strip().upper() or None
        if payload.payment_details is not None:
            opp.payment_details = payload.payment_details.strip() or None
        if payload.no_next_action_reason is not None:
            opp.no_next_action_reason = payload.no_next_action_reason.strip() or None

        opp.updated_by_user_id = ctx.user_id
        opp.updated_at = datetime.now(UTC)
        recalculate_opportunity_aggregates(db, opp)

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=opp.department_id,
            module_name="02-opportunity",
            entity_type="opportunity",
            entity_id=opp.id,
            action="opportunity.updated",
            before_data=before,
            after_data={
                "opportunity_name": opp.opportunity_name,
                "destination_country_code": opp.destination_country_code,
                "incoterms": opp.incoterms,
                "currency_code": opp.currency_code,
                "payment_terms": opp.payment_terms,
            },
        )
        db.commit()
        return cls.get_opportunity(db, opp.id, ctx)

    # ---------------- Line Items Management (Section 9) ----------------

    @classmethod
    def add_line_item(
        cls, db: Session, opp_id: UUID, ctx: AccessContext, payload: LineItemInput
    ) -> OpportunityOut:
        opp = cls.get_scoped_opportunity_or_404(db, opp_id, ctx)
        cls.ensure_can_mutate_opportunity(opp, ctx)
        pg, prod, prod_name = cls._resolve_line_product(
            db, payload.product_group_id, payload.product_id, payload.product_name
        )
        max_no = (
            db.scalar(
                select(func.max(OpportunityLineItem.line_no)).where(
                    OpportunityLineItem.opportunity_id == opp.id
                )
            )
            or 0
        )
        now = datetime.now(UTC)
        item = OpportunityLineItem(
            opportunity_id=opp.id,
            department_id=opp.department_id,
            line_no=int(max_no) + 1,
            product_group_id=pg.id,
            product_id=prod.id if prod else None,
            product_name=prod_name,
            product_specification=payload.product_specification.strip()
            if payload.product_specification
            else None,
            quantity=payload.quantity,
            unit=(
                payload.unit.strip().upper()
                if payload.unit
                else (prod.default_unit if prod else None)
            ),
            packaging=payload.packaging.strip() if payload.packaging else None,
            pricing_mode=payload.pricing_mode.value,
            currency_code=payload.currency_code.strip().upper(),
            target_unit_price=payload.target_unit_price,
            target_amount=payload.target_amount,
            unit_selling_price=payload.unit_selling_price,
            unit_purchasing_price=payload.unit_purchasing_price,
            estimated_selling_amount=payload.estimated_selling_amount,
            estimated_purchasing_amount=payload.estimated_purchasing_amount,
            required_delivery_time=payload.required_delivery_time.strip()
            if payload.required_delivery_time
            else None,
            notes=payload.notes.strip() if payload.notes else None,
            is_active=True,
            created_by_user_id=ctx.user_id,
            updated_by_user_id=ctx.user_id,
            created_at=now,
            updated_at=now,
        )
        db.add(item)
        db.flush()
        recalculate_opportunity_aggregates(db, opp)
        db.add(
            OpportunityLineItemHistory(
                opportunity_id=opp.id,
                line_item_id=item.id,
                department_id=opp.department_id,
                action="added",
                before_data=None,
                after_data=_line_item_snapshot(item),
                reason="Bổ sung dòng sản phẩm mới",
                acted_by_user_id=ctx.user_id,
                acted_at=now,
            )
        )
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=opp.department_id,
            module_name="02-opportunity",
            entity_type="opportunity_line_item",
            entity_id=item.id,
            action="opportunity_line_item.added",
            after_data=_line_item_snapshot(item),
        )
        db.commit()
        return cls.get_opportunity(db, opp.id, ctx)

    @classmethod
    def update_line_item(
        cls,
        db: Session,
        opp_id: UUID,
        line_item_id: UUID,
        ctx: AccessContext,
        payload: LineItemUpdateRequest,
    ) -> OpportunityOut:
        opp = cls.get_scoped_opportunity_or_404(db, opp_id, ctx)
        cls.ensure_can_mutate_opportunity(opp, ctx)
        item = db.get(OpportunityLineItem, line_item_id)
        if item is None or item.opportunity_id != opp.id:
            raise NotFoundError("LINE_ITEM_NOT_FOUND", "Không tìm thấy dòng sản phẩm.")
        if not item.is_active:
            raise ConflictError("LINE_ITEM_REMOVED", "Dòng sản phẩm này đã được gỡ bỏ trước đó.")

        before = _line_item_snapshot(item)
        if (
            "product_group_id" in payload.model_fields_set
            or "product_id" in payload.model_fields_set
            or "product_name" in payload.model_fields_set
        ):
            target_pg_id = payload.product_group_id or item.product_group_id
            if "product_id" in payload.model_fields_set:
                target_prod_id = payload.product_id
            elif payload.product_group_id is not None and payload.product_group_id != item.product_group_id:
                target_prod_id = None
            else:
                target_prod_id = item.product_id
            pg, prod, prod_name = cls._resolve_line_product(
                db,
                target_pg_id,
                target_prod_id,
                payload.product_name if payload.product_name is not None else item.product_name,
            )
            item.product_group_id = pg.id
            item.product_id = prod.id if prod else None
            item.product_name = prod_name

        for attr in (
            "product_specification",
            "packaging",
            "required_delivery_time",
            "notes",
        ):
            val = getattr(payload, attr)
            if val is not None:
                setattr(item, attr, val.strip() or None)
        if payload.quantity is not None:
            item.quantity = payload.quantity
        if payload.unit is not None:
            item.unit = payload.unit.strip().upper() or None
        if payload.pricing_mode is not None:
            item.pricing_mode = payload.pricing_mode.value
        if payload.currency_code is not None:
            item.currency_code = payload.currency_code.strip().upper()
        for num_attr in (
            "target_unit_price",
            "target_amount",
            "unit_selling_price",
            "unit_purchasing_price",
            "estimated_selling_amount",
            "estimated_purchasing_amount",
        ):
            val = getattr(payload, num_attr)
            if val is not None:
                setattr(item, num_attr, val)

        now = datetime.now(UTC)
        item.updated_by_user_id = ctx.user_id
        item.updated_at = now
        recalculate_opportunity_aggregates(db, opp)
        after = _line_item_snapshot(item)

        db.add(
            OpportunityLineItemHistory(
                opportunity_id=opp.id,
                line_item_id=item.id,
                department_id=opp.department_id,
                action="updated",
                before_data=before,
                after_data=after,
                reason=payload.reason.strip() if payload.reason else "Cập nhật thông tin dòng sản phẩm",
                acted_by_user_id=ctx.user_id,
                acted_at=now,
            )
        )
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=opp.department_id,
            module_name="02-opportunity",
            entity_type="opportunity_line_item",
            entity_id=item.id,
            action="opportunity_line_item.updated",
            before_data=before,
            after_data=after,
            reason=payload.reason,
        )
        db.commit()
        return cls.get_opportunity(db, opp.id, ctx)

    @classmethod
    def remove_line_item(
        cls,
        db: Session,
        opp_id: UUID,
        line_item_id: UUID,
        ctx: AccessContext,
        payload: LineItemRemoveRequest,
    ) -> OpportunityOut:
        """Soft-remove Line Item preserving full history (NEVER hard-delete; Section 9)."""
        opp = cls.get_scoped_opportunity_or_404(db, opp_id, ctx)
        cls.ensure_can_mutate_opportunity(opp, ctx)
        item = db.get(OpportunityLineItem, line_item_id)
        if item is None or item.opportunity_id != opp.id:
            raise NotFoundError("LINE_ITEM_NOT_FOUND", "Không tìm thấy dòng sản phẩm.")
        if not item.is_active:
            raise ConflictError("LINE_ITEM_ALREADY_REMOVED", "Dòng sản phẩm này đã được gỡ bỏ.")

        active_count = (
            db.scalar(
                select(func.count()).where(
                    OpportunityLineItem.opportunity_id == opp.id,
                    OpportunityLineItem.is_active.is_(True),
                )
            )
            or 0
        )
        if active_count <= 1:
            raise ValidationAppError(
                "MIN_ONE_LINE_ITEM",
                "Mỗi Opportunity phải giữ lại ít nhất 1 dòng sản phẩm đang hoạt động.",
            )

        now = datetime.now(UTC)
        before = _line_item_snapshot(item)
        item.is_active = False
        item.allocated_export_cost_usd = Decimal("0.0000")
        item.removed_at = now
        item.removed_by_user_id = ctx.user_id
        item.removal_reason = payload.reason.strip()
        item.updated_by_user_id = ctx.user_id
        item.updated_at = now
        db.flush()
        recalculate_opportunity_aggregates(db, opp)

        db.add(
            OpportunityLineItemHistory(
                opportunity_id=opp.id,
                line_item_id=item.id,
                department_id=opp.department_id,
                action="removed",
                before_data=before,
                after_data=_line_item_snapshot(item),
                reason=item.removal_reason,
                acted_by_user_id=ctx.user_id,
                acted_at=now,
            )
        )
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=opp.department_id,
            module_name="02-opportunity",
            entity_type="opportunity_line_item",
            entity_id=item.id,
            action="opportunity_line_item.removed",
            before_data=before,
            after_data=_line_item_snapshot(item),
            reason=item.removal_reason,
        )
        db.commit()
        return cls.get_opportunity(db, opp.id, ctx)

    @classmethod
    def list_line_item_history(
        cls, db: Session, opp_id: UUID, ctx: AccessContext
    ) -> list[LineItemHistoryOut]:
        opp = cls.get_scoped_opportunity_or_404(db, opp_id, ctx)
        rows = list(
            db.scalars(
                select(OpportunityLineItemHistory)
                .where(OpportunityLineItemHistory.opportunity_id == opp.id)
                .order_by(OpportunityLineItemHistory.acted_at.desc())
            ).all()
        )
        user_ids = {r.acted_by_user_id for r in rows}
        users = (
            {u.id: u.full_name for u in db.scalars(select(User).where(User.id.in_(user_ids))).all()}
            if user_ids
            else {}
        )
        return [
            LineItemHistoryOut(
                id=r.id,
                opportunity_id=r.opportunity_id,
                line_item_id=r.line_item_id,
                action=r.action,
                before_data=r.before_data,
                after_data=r.after_data,
                reason=r.reason,
                acted_by_user_id=r.acted_by_user_id,
                acted_by_name=users.get(r.acted_by_user_id),
                acted_at=r.acted_at,
            )
            for r in rows
        ]

    # ---------------- Competitors (Section 10) ----------------

    @classmethod
    def add_competitor(
        cls, db: Session, opp_id: UUID, ctx: AccessContext, payload: CompetitorCreateRequest
    ) -> CompetitorOut:
        opp = cls.get_scoped_opportunity_or_404(db, opp_id, ctx)
        cls.ensure_can_mutate_opportunity(opp, ctx)
        cc = payload.competitor_country_code.strip().upper() if payload.competitor_country_code else None
        if cc and db.get(Country, cc) is None:
            raise ValidationAppError("INVALID_COUNTRY", f"Quốc gia đối thủ '{cc}' không hợp lệ.")
        now = datetime.now(UTC)
        comp = OpportunityCompetitor(
            opportunity_id=opp.id,
            department_id=opp.department_id,
            competitor_name=payload.competitor_name.strip(),
            competitor_country_code=cc,
            competitor_price=payload.competitor_price,
            competitor_currency_code=(
                payload.competitor_currency_code.strip().upper()
                if payload.competitor_currency_code
                else None
            ),
            competitor_price_unit=payload.competitor_price_unit.strip()
            if payload.competitor_price_unit
            else None,
            competitor_advantages=payload.competitor_advantages.strip()
            if payload.competitor_advantages
            else None,
            reason_buyer_chooses=payload.reason_buyer_chooses.strip()
            if payload.reason_buyer_chooses
            else None,
            notes=payload.notes.strip() if payload.notes else None,
            is_active=True,
            created_by_user_id=ctx.user_id,
            updated_by_user_id=ctx.user_id,
            created_at=now,
            updated_at=now,
        )
        db.add(comp)
        db.flush()
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=opp.department_id,
            module_name="02-opportunity",
            entity_type="opportunity_competitor",
            entity_id=comp.id,
            action="opportunity_competitor.added",
            after_data={"opportunity_id": str(opp.id), "competitor_name": comp.competitor_name},
        )
        db.commit()
        db.refresh(comp)
        return CompetitorOut.model_validate(comp)

    @classmethod
    def update_competitor(
        cls,
        db: Session,
        opp_id: UUID,
        competitor_id: UUID,
        ctx: AccessContext,
        payload: CompetitorUpdateRequest,
    ) -> CompetitorOut:
        opp = cls.get_scoped_opportunity_or_404(db, opp_id, ctx)
        cls.ensure_can_mutate_opportunity(opp, ctx)
        comp = db.get(OpportunityCompetitor, competitor_id)
        if comp is None or comp.opportunity_id != opp.id:
            raise NotFoundError("COMPETITOR_NOT_FOUND", "Không tìm thấy thông tin đối thủ cạnh tranh.")
        if payload.competitor_name is not None:
            comp.competitor_name = payload.competitor_name.strip()
        if payload.competitor_country_code is not None:
            cc = payload.competitor_country_code.strip().upper()
            if db.get(Country, cc) is None:
                raise ValidationAppError("INVALID_COUNTRY", f"Quốc gia '{cc}' không hợp lệ.")
            comp.competitor_country_code = cc
        if payload.competitor_price is not None:
            comp.competitor_price = payload.competitor_price
        if payload.competitor_currency_code is not None:
            comp.competitor_currency_code = payload.competitor_currency_code.strip().upper()
        if payload.competitor_price_unit is not None:
            comp.competitor_price_unit = payload.competitor_price_unit.strip() or None
        if payload.competitor_advantages is not None:
            comp.competitor_advantages = payload.competitor_advantages.strip() or None
        if payload.reason_buyer_chooses is not None:
            comp.reason_buyer_chooses = payload.reason_buyer_chooses.strip() or None
        if payload.notes is not None:
            comp.notes = payload.notes.strip() or None
        if payload.is_active is not None:
            comp.is_active = payload.is_active
        comp.updated_by_user_id = ctx.user_id
        comp.updated_at = datetime.now(UTC)
        db.commit()
        db.refresh(comp)
        return CompetitorOut.model_validate(comp)

    # ---------------- Assignment & Priority A/B/C (Sections 10, 38) ----------------

    @classmethod
    def reassign_opportunity(
        cls, db: Session, opp_id: UUID, ctx: AccessContext, payload: OpportunityAssignRequest
    ) -> OpportunityOut:
        """Only Dept Manager of the department may reassign Opportunity within the department (Section 38)."""
        if ctx.role != UserRole.DEPT_MANAGER or ctx.department_id is None:
            raise ForbiddenError(
                "FORBIDDEN_REASSIGN_OPPORTUNITY",
                "Chỉ Trưởng phòng mới có quyền phân công lại nhân viên phụ trách Opportunity trong phòng mình.",
            )
        opp = cls.get_scoped_opportunity_or_404(db, opp_id, ctx)
        if opp.department_id != ctx.department_id:
            raise NotFoundError("OPPORTUNITY_NOT_FOUND", "Không tìm thấy cơ hội kinh doanh.")

        target_user = db.get(User, payload.owner_user_id)
        if (
            target_user is None
            or not target_user.is_active
            or target_user.department_id != opp.department_id
        ):
            raise ValidationAppError(
                "INVALID_ASSIGNEE",
                "Nhân viên được phân công phải đang hoạt động và thuộc cùng phòng kinh doanh.",
            )

        now = datetime.now(UTC)
        prev_owner = opp.owner_user_id
        prev_status = opp.assignment_status
        opp.owner_user_id = target_user.id
        opp.assignment_status = "assigned"
        opp.updated_by_user_id = ctx.user_id
        opp.updated_at = now

        db.add(
            OpportunityAssignmentHistory(
                opportunity_id=opp.id,
                department_id=opp.department_id,
                previous_owner_user_id=prev_owner,
                new_owner_user_id=target_user.id,
                previous_assignment_status=prev_status,
                new_assignment_status="assigned",
                event_type="reassign" if prev_owner else "assign",
                reason=payload.reason.strip(),
                acted_by_user_id=ctx.user_id,
                acted_at=now,
            )
        )
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            department_id=opp.department_id,
            module_name="02-opportunity",
            entity_type="opportunity",
            entity_id=opp.id,
            action="opportunity.reassigned",
            before_data={"owner_user_id": str(prev_owner) if prev_owner else None},
            after_data={"owner_user_id": str(target_user.id)},
            reason=payload.reason.strip(),
        )
        db.commit()
        return cls.get_opportunity(db, opp.id, ctx)

    @classmethod
    def create_priority_proposal(
        cls,
        db: Session,
        opp_id: UUID,
        ctx: AccessContext,
        payload: OpportunityPriorityProposalCreate,
    ) -> OpportunityPriorityProposalOut:
        opp = cls.get_scoped_opportunity_or_404(db, opp_id, ctx)
        cls.ensure_can_mutate_opportunity(opp, ctx)

        # If Dept Manager sets priority directly on their dept's opp, auto-approve immediately
        now = datetime.now(UTC)
        is_dept_mgr = (
            ctx.role == UserRole.DEPT_MANAGER and ctx.department_id == opp.department_id
        )
        if not is_dept_mgr:
            existing = db.scalar(
                select(OpportunityPriorityProposal).where(
                    OpportunityPriorityProposal.opportunity_id == opp.id,
                    OpportunityPriorityProposal.decision_status == "pending",
                )
            )
            if existing is not None:
                raise ConflictError(
                    "PENDING_PRIORITY_PROPOSAL_EXISTS",
                    "Đã có đề xuất Priority đang chờ Trưởng phòng phê duyệt cho Opportunity này.",
                )

        prop = OpportunityPriorityProposal(
            opportunity_id=opp.id,
            department_id=opp.department_id,
            proposed_priority=payload.proposed_priority.value,
            proposal_reason=payload.proposal_reason.strip(),
            proposed_by_user_id=ctx.user_id,
            proposed_at=now,
            decision_status="approved" if is_dept_mgr else "pending",
            approved_priority=payload.proposed_priority.value if is_dept_mgr else None,
            decided_by_user_id=ctx.user_id if is_dept_mgr else None,
            decided_at=now if is_dept_mgr else None,
            decision_reason=payload.proposal_reason.strip() if is_dept_mgr else None,
        )
        db.add(prop)
        db.flush()

        if is_dept_mgr:
            prev_p = opp.priority
            opp.priority = payload.proposed_priority.value
            opp.updated_by_user_id = ctx.user_id
            opp.updated_at = now
            db.add(
                OpportunityPriorityHistory(
                    opportunity_id=opp.id,
                    department_id=opp.department_id,
                    from_priority=prev_p,
                    to_priority=opp.priority,
                    proposed_by_user_id=ctx.user_id,
                    approved_by_user_id=ctx.user_id,
                    reason=payload.proposal_reason.strip(),
                    acted_at=now,
                )
            )

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=opp.department_id,
            module_name="02-opportunity",
            entity_type="opportunity_priority_proposal",
            entity_id=prop.id,
            action="opportunity.priority_proposed",
            after_data={
                "opportunity_id": str(opp.id),
                "proposed_priority": prop.proposed_priority,
                "decision_status": prop.decision_status,
            },
            reason=prop.proposal_reason,
        )
        db.commit()
        db.refresh(prop)
        return cls._to_priority_proposal_out(db, prop)

    @classmethod
    def list_priority_proposals(
        cls,
        db: Session,
        ctx: AccessContext,
        *,
        decision_status: str | None = None,
        opportunity_id: UUID | None = None,
    ) -> list[OpportunityPriorityProposalOut]:
        cls.ensure_business_read_allowed(ctx)
        stmt = select(OpportunityPriorityProposal)
        if ctx.role == UserRole.SALES_REP:
            opp_sub = select(Opportunity.id).where(
                Opportunity.department_id == ctx.department_id,
                Opportunity.owner_user_id == ctx.user_id,
            )
            stmt = stmt.where(OpportunityPriorityProposal.opportunity_id.in_(opp_sub))
        elif ctx.role == UserRole.DEPT_MANAGER:
            stmt = stmt.where(OpportunityPriorityProposal.department_id == ctx.department_id)
        elif ctx.allowed_department_ids is not None:
            if not ctx.allowed_department_ids:
                return []
            stmt = stmt.where(
                OpportunityPriorityProposal.department_id.in_(ctx.allowed_department_ids)
            )
        if decision_status:
            stmt = stmt.where(OpportunityPriorityProposal.decision_status == decision_status)
        if opportunity_id:
            stmt = stmt.where(OpportunityPriorityProposal.opportunity_id == opportunity_id)
        rows = list(
            db.scalars(stmt.order_by(OpportunityPriorityProposal.proposed_at.desc())).all()
        )
        return [cls._to_priority_proposal_out(db, r) for r in rows]

    @classmethod
    def decide_priority_proposal(
        cls,
        db: Session,
        proposal_id: UUID,
        ctx: AccessContext,
        payload: OpportunityPriorityProposalDecide,
    ) -> OpportunityPriorityProposalOut:
        if ctx.role != UserRole.DEPT_MANAGER or ctx.department_id is None:
            raise ForbiddenError(
                "FORBIDDEN_PRIORITY_APPROVAL",
                "Chỉ Trưởng phòng mới có quyền xác nhận hoặc điều chỉnh Priority của Opportunity.",
            )
        prop = db.get(OpportunityPriorityProposal, proposal_id)
        if prop is None or prop.department_id != ctx.department_id:
            raise NotFoundError("PRIORITY_PROPOSAL_NOT_FOUND", "Không tìm thấy đề xuất Priority.")
        if prop.decision_status != "pending":
            raise ConflictError("PROPOSAL_ALREADY_DECIDED", "Đề xuất này đã được xử lý.")
        opp = db.get(Opportunity, prop.opportunity_id)
        if opp is None:
            raise NotFoundError("OPPORTUNITY_NOT_FOUND", "Không tìm thấy Opportunity.")

        now = datetime.now(UTC)
        prop.decision_status = payload.decision
        prop.decided_by_user_id = ctx.user_id
        prop.decided_at = now
        prop.decision_reason = payload.decision_reason.strip()
        if payload.decision in {"approved", "adjusted"}:
            final_p = (
                payload.approved_priority.value
                if payload.decision == "adjusted" and payload.approved_priority
                else prop.proposed_priority
            )
            prop.approved_priority = final_p
            prev_p = opp.priority
            opp.priority = final_p
            opp.updated_by_user_id = ctx.user_id
            opp.updated_at = now
            db.add(
                OpportunityPriorityHistory(
                    opportunity_id=opp.id,
                    department_id=opp.department_id,
                    from_priority=prev_p,
                    to_priority=final_p,
                    proposed_by_user_id=prop.proposed_by_user_id,
                    approved_by_user_id=ctx.user_id,
                    reason=prop.decision_reason,
                    acted_at=now,
                )
            )

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            department_id=opp.department_id,
            module_name="02-opportunity",
            entity_type="opportunity_priority_proposal",
            entity_id=prop.id,
            action=f"opportunity.priority_{payload.decision}",
            after_data={"approved_priority": prop.approved_priority},
            reason=prop.decision_reason,
        )
        db.commit()
        db.refresh(prop)
        return cls._to_priority_proposal_out(db, prop)

    @staticmethod
    def _to_priority_proposal_out(
        db: Session, p: OpportunityPriorityProposal
    ) -> OpportunityPriorityProposalOut:
        opp = db.get(Opportunity, p.opportunity_id)
        proposer = db.get(User, p.proposed_by_user_id)
        return OpportunityPriorityProposalOut(
            id=p.id,
            opportunity_id=p.opportunity_id,
            opportunity_code=opp.opportunity_code if opp else None,
            opportunity_name=opp.opportunity_name if opp else None,
            department_id=p.department_id,
            proposed_priority=OpportunityPriority(p.proposed_priority),
            proposal_reason=p.proposal_reason,
            proposed_by_user_id=p.proposed_by_user_id,
            proposed_by_name=proposer.full_name if proposer else None,
            proposed_at=p.proposed_at,
            decision_status=p.decision_status,
            approved_priority=(
                OpportunityPriority(p.approved_priority) if p.approved_priority else None
            ),
            decided_by_user_id=p.decided_by_user_id,
            decided_at=p.decided_at,
            decision_reason=p.decision_reason,
        )
