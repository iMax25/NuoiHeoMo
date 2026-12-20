"""Phase M2-3: Estimated Profit Engine (Decimal), Export Costs, Manual Allocation, FX Approval & Profit Versions."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationAppError,
)
from app.modules.opportunity.models import (
    Opportunity,
    OpportunityAlert,
    OpportunityAlertHistory,
    OpportunityExportCostAllocation,
    OpportunityExportCostAllocationHistory,
    OpportunityExportCostItem,
    OpportunityFxRateRequest,
    OpportunityLineItem,
    OpportunityProfitVersion,
)
from app.modules.opportunity.schemas import (
    ExportCostAllocationSummaryOut,
    ExportCostAllocationsUpdate,
    ExportCostItemCreate,
    ExportCostItemOut,
    ExportCostItemUpdate,
    FxRateRequestCreate,
    FxRateRequestDecide,
    FxRateRequestOut,
    ProfitVersionConfirmRequest,
    ProfitVersionCreateRequest,
    ProfitVersionOut,
)
from app.modules.opportunity.service import (
    OpportunityService,
    _line_item_snapshot,
    _q4,
    _resolve_opportunity_fx,
    recalculate_opportunity_aggregates,
)
from app.shared.audit import AuditService
from app.shared.auth.context import AccessContext
from app.shared.catalogs.service import CatalogService
from app.shared.enums import AlertStatus, UserRole
from app.shared.models import (
    Department,
    DepartmentAlertThreshold,
    ExportCostCategory,
    SystemSetting,
    User,
)

QUANT_6 = Decimal("0.000001")


def _get_decimal_threshold(
    db: Session, department_id: UUID, key: str, default: Decimal
) -> Decimal:
    dept_row = db.scalar(
        select(DepartmentAlertThreshold).where(
            DepartmentAlertThreshold.department_id == department_id,
            DepartmentAlertThreshold.setting_key == key,
        )
    )
    if dept_row and isinstance(dept_row.value_json, dict):
        try:
            return Decimal(str(dept_row.value_json.get("value", default)))
        except Exception:
            pass
    sys_row = db.get(SystemSetting, key)
    if sys_row and isinstance(sys_row.value_json, dict):
        try:
            return Decimal(str(sys_row.value_json.get("value", default)))
        except Exception:
            pass
    return default


class OpportunityProfitService:
    # ---------------- Export Cost Items (Section 28) ----------------

    @classmethod
    def list_export_costs(
        cls, db: Session, opp_id: UUID, ctx: AccessContext
    ) -> list[ExportCostItemOut]:
        opp = OpportunityService.get_scoped_opportunity_or_404(db, opp_id, ctx)
        rows = list(
            db.scalars(
                select(OpportunityExportCostItem)
                .where(
                    OpportunityExportCostItem.opportunity_id == opp.id,
                    OpportunityExportCostItem.is_active.is_(True),
                )
                .order_by(OpportunityExportCostItem.created_at.asc())
            ).all()
        )
        cats = {c.code: c.name for c in db.scalars(select(ExportCostCategory)).all()}
        return [
            ExportCostItemOut(
                id=r.id,
                opportunity_id=r.opportunity_id,
                cost_category_code=r.cost_category_code,
                cost_category_name=cats.get(r.cost_category_code),
                cost_name=r.cost_name,
                original_currency_code=r.original_currency_code,
                original_amount=r.original_amount,
                exchange_rate_to_usd=r.exchange_rate_to_usd,
                rate_effective_date=r.rate_effective_date,
                amount_usd=r.amount_usd,
                service_provider=r.service_provider,
                notes=r.notes,
                is_active=r.is_active,
                created_at=r.created_at,
            )
            for r in rows
        ]

    @classmethod
    def add_export_cost(
        cls,
        db: Session,
        opp_id: UUID,
        ctx: AccessContext,
        payload: ExportCostItemCreate,
    ) -> ExportCostItemOut:
        opp = OpportunityService.get_scoped_opportunity_or_404(db, opp_id, ctx)
        OpportunityService.ensure_can_mutate_opportunity(opp, ctx)

        cat_code = payload.cost_category_code.strip().lower()
        cat = db.get(ExportCostCategory, cat_code)
        if cat is None or not cat.is_active:
            raise ValidationAppError(
                "INVALID_EXPORT_COST_CATEGORY",
                f"Danh mục chi phí xuất khẩu '{cat_code}' không hợp lệ.",
            )

        ccy = payload.original_currency_code.strip().upper()
        fx_rate, eff_date = _resolve_opportunity_fx(db, opp, ccy)
        amount_usd = _q4(payload.original_amount * fx_rate)

        now = datetime.now(UTC)
        item = OpportunityExportCostItem(
            opportunity_id=opp.id,
            department_id=opp.department_id,
            cost_category_code=cat.code,
            cost_name=payload.cost_name.strip(),
            original_currency_code=ccy,
            original_amount=_q4(payload.original_amount),
            exchange_rate_to_usd=fx_rate,
            rate_effective_date=eff_date,
            amount_usd=amount_usd,
            service_provider=payload.service_provider.strip() if payload.service_provider else None,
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

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=opp.department_id,
            module_name="02-opportunity",
            entity_type="opportunity_export_cost_item",
            entity_id=item.id,
            action="opportunity_export_cost.added",
            after_data={
                "cost_name": item.cost_name,
                "original_currency_code": item.original_currency_code,
                "original_amount": format(item.original_amount, "f"),
                "exchange_rate_to_usd": format(item.exchange_rate_to_usd, "f"),
                "amount_usd": format(item.amount_usd, "f"),
            },
        )
        db.commit()
        db.refresh(item)
        return ExportCostItemOut(
            id=item.id,
            opportunity_id=item.opportunity_id,
            cost_category_code=item.cost_category_code,
            cost_category_name=cat.name,
            cost_name=item.cost_name,
            original_currency_code=item.original_currency_code,
            original_amount=item.original_amount,
            exchange_rate_to_usd=item.exchange_rate_to_usd,
            rate_effective_date=item.rate_effective_date,
            amount_usd=item.amount_usd,
            service_provider=item.service_provider,
            notes=item.notes,
            is_active=item.is_active,
            created_at=item.created_at,
        )

    @classmethod
    def update_export_cost(
        cls,
        db: Session,
        opp_id: UUID,
        cost_id: UUID,
        ctx: AccessContext,
        payload: ExportCostItemUpdate,
    ) -> ExportCostItemOut:
        opp = OpportunityService.get_scoped_opportunity_or_404(db, opp_id, ctx)
        OpportunityService.ensure_can_mutate_opportunity(opp, ctx)
        item = db.get(OpportunityExportCostItem, cost_id)
        if item is None or item.opportunity_id != opp.id or not item.is_active:
            raise NotFoundError("EXPORT_COST_NOT_FOUND", "Không tìm thấy khoản chi phí xuất khẩu.")

        if payload.cost_category_code is not None:
            cat = db.get(ExportCostCategory, payload.cost_category_code.strip().lower())
            if cat is None or not cat.is_active:
                raise ValidationAppError("INVALID_EXPORT_COST_CATEGORY", "Danh mục chi phí không hợp lệ.")
            item.cost_category_code = cat.code
        if payload.cost_name is not None:
            item.cost_name = payload.cost_name.strip()
        if payload.original_currency_code is not None:
            item.original_currency_code = payload.original_currency_code.strip().upper()
        if payload.original_amount is not None:
            item.original_amount = _q4(payload.original_amount)
        if payload.service_provider is not None:
            item.service_provider = payload.service_provider.strip() or None
        if payload.notes is not None:
            item.notes = payload.notes.strip() or None

        fx_rate, eff_date = _resolve_opportunity_fx(db, opp, item.original_currency_code)
        item.exchange_rate_to_usd = fx_rate
        item.rate_effective_date = eff_date
        item.amount_usd = _q4(Decimal(str(item.original_amount)) * fx_rate)
        item.updated_by_user_id = ctx.user_id
        item.updated_at = datetime.now(UTC)

        db.flush()
        recalculate_opportunity_aggregates(db, opp)
        db.commit()
        db.refresh(item)
        cat_obj = db.get(ExportCostCategory, item.cost_category_code)
        return ExportCostItemOut(
            id=item.id,
            opportunity_id=item.opportunity_id,
            cost_category_code=item.cost_category_code,
            cost_category_name=cat_obj.name if cat_obj else None,
            cost_name=item.cost_name,
            original_currency_code=item.original_currency_code,
            original_amount=item.original_amount,
            exchange_rate_to_usd=item.exchange_rate_to_usd,
            rate_effective_date=item.rate_effective_date,
            amount_usd=item.amount_usd,
            service_provider=item.service_provider,
            notes=item.notes,
            is_active=item.is_active,
            created_at=item.created_at,
        )

    @classmethod
    def remove_export_cost(
        cls, db: Session, opp_id: UUID, cost_id: UUID, ctx: AccessContext
    ) -> dict[str, str]:
        opp = OpportunityService.get_scoped_opportunity_or_404(db, opp_id, ctx)
        OpportunityService.ensure_can_mutate_opportunity(opp, ctx)
        item = db.get(OpportunityExportCostItem, cost_id)
        if item is None or item.opportunity_id != opp.id or not item.is_active:
            raise NotFoundError("EXPORT_COST_NOT_FOUND", "Không tìm thấy khoản chi phí xuất khẩu.")
        item.is_active = False
        item.updated_by_user_id = ctx.user_id
        item.updated_at = datetime.now(UTC)
        db.flush()
        recalculate_opportunity_aggregates(db, opp)
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=opp.department_id,
            module_name="02-opportunity",
            entity_type="opportunity_export_cost_item",
            entity_id=item.id,
            action="opportunity_export_cost.removed",
            before_data={"cost_name": item.cost_name, "amount_usd": format(item.amount_usd, "f")},
        )
        db.commit()
        return {"status": "removed"}

    # ---------------- Manual Export Cost Allocation (Section 29) ----------------

    @classmethod
    def get_cost_allocation_summary(
        cls, db: Session, opp_id: UUID, ctx: AccessContext
    ) -> ExportCostAllocationSummaryOut:
        opp = OpportunityService.get_scoped_opportunity_or_404(db, opp_id, ctx)
        recalculate_opportunity_aggregates(db, opp)
        active_lines = [ln for ln in opp.line_items if ln.is_active]
        alloc_map = {
            a.line_item_id: a
            for a in db.scalars(
                select(OpportunityExportCostAllocation).where(
                    OpportunityExportCostAllocation.opportunity_id == opp.id
                )
            ).all()
        }
        total_cost = _q4(Decimal(str(opp.estimated_export_cost_usd or 0)))
        total_alloc = _q4(
            sum((Decimal(str(ln.allocated_export_cost_usd or 0)) for ln in active_lines), Decimal("0.0000"))
        )
        unalloc = _q4(total_cost - total_alloc)
        warning: str | None = None
        if unalloc > Decimal("0"):
            warning = f"Còn {format(unalloc, 'f')} USD chi phí xuất khẩu chưa được phân bổ vào dòng sản phẩm."
        elif unalloc < Decimal("0"):
            warning = f"Tổng chi phí phân bổ đang vượt quá tổng chi phí xuất khẩu {format(-unalloc, 'f')} USD."
        return ExportCostAllocationSummaryOut(
            total_export_cost_usd=total_cost,
            total_allocated_usd=total_alloc,
            unallocated_usd=unalloc,
            is_balanced=(unalloc == Decimal("0")),
            warning_message=warning,
            allocations=[
                {
                    "line_item_id": str(ln.id),
                    "line_no": ln.line_no,
                    "product_name": ln.product_name,
                    "allocated_amount_usd": format(ln.allocated_export_cost_usd, "f"),
                    "allocation_note": (
                        alloc_map[ln.id].allocation_note if ln.id in alloc_map else None
                    ),
                }
                for ln in active_lines
            ],
        )

    @classmethod
    def update_cost_allocations(
        cls,
        db: Session,
        opp_id: UUID,
        ctx: AccessContext,
        payload: ExportCostAllocationsUpdate,
    ) -> ExportCostAllocationSummaryOut:
        opp = OpportunityService.get_scoped_opportunity_or_404(db, opp_id, ctx)
        OpportunityService.ensure_can_mutate_opportunity(opp, ctx)

        active_lines = {
            ln.id: ln
            for ln in db.scalars(
                select(OpportunityLineItem).where(
                    OpportunityLineItem.opportunity_id == opp.id,
                    OpportunityLineItem.is_active.is_(True),
                )
            ).all()
        }
        before_snapshot = [
            {
                "line_item_id": str(ln.id),
                "allocated_amount_usd": format(ln.allocated_export_cost_usd, "f"),
            }
            for ln in active_lines.values()
        ]

        now = datetime.now(UTC)
        seen_ids: set[UUID] = set()
        for entry in payload.allocations:
            if entry.line_item_id not in active_lines:
                raise ValidationAppError(
                    "INVALID_LINE_ITEM",
                    f"Dòng sản phẩm '{entry.line_item_id}' không tồn tại hoặc đã gỡ bỏ.",
                )
            if entry.line_item_id in seen_ids:
                raise ValidationAppError(
                    "DUPLICATE_LINE_ITEM_ALLOCATION",
                    "Mỗi dòng sản phẩm chỉ được khai báo 1 dòng phân bổ chi phí.",
                )
            seen_ids.add(entry.line_item_id)
            amt = _q4(entry.allocated_amount_usd)
            active_lines[entry.line_item_id].allocated_export_cost_usd = amt

            existing = db.scalar(
                select(OpportunityExportCostAllocation).where(
                    OpportunityExportCostAllocation.opportunity_id == opp.id,
                    OpportunityExportCostAllocation.line_item_id == entry.line_item_id,
                )
            )
            if existing is None:
                db.add(
                    OpportunityExportCostAllocation(
                        opportunity_id=opp.id,
                        line_item_id=entry.line_item_id,
                        department_id=opp.department_id,
                        allocated_amount_usd=amt,
                        allocation_note=entry.allocation_note.strip()
                        if entry.allocation_note
                        else None,
                        updated_by_user_id=ctx.user_id,
                        updated_at=now,
                    )
                )
            else:
                existing.allocated_amount_usd = amt
                existing.allocation_note = (
                    entry.allocation_note.strip() if entry.allocation_note else None
                )
                existing.updated_by_user_id = ctx.user_id
                existing.updated_at = now

        db.flush()
        recalculate_opportunity_aggregates(db, opp)

        after_snapshot = [
            {
                "line_item_id": str(ln.id),
                "allocated_amount_usd": format(ln.allocated_export_cost_usd, "f"),
            }
            for ln in active_lines.values()
        ]
        db.add(
            OpportunityExportCostAllocationHistory(
                opportunity_id=opp.id,
                department_id=opp.department_id,
                before_allocations=before_snapshot,
                after_allocations=after_snapshot,
                reason=payload.reason.strip(),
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
            entity_type="opportunity_export_cost_allocation",
            entity_id=opp.id,
            action="opportunity_export_cost.allocated",
            before_data={"allocations": before_snapshot},
            after_data={"allocations": after_snapshot},
            reason=payload.reason.strip(),
        )
        db.commit()
        return cls.get_cost_allocation_summary(db, opp.id, ctx)

    # ---------------- Custom FX Rate Request & Approval (Section 30 & Decision B6) ----------------

    @classmethod
    def create_fx_rate_request(
        cls,
        db: Session,
        opp_id: UUID,
        ctx: AccessContext,
        payload: FxRateRequestCreate,
    ) -> FxRateRequestOut:
        opp = OpportunityService.get_scoped_opportunity_or_404(db, opp_id, ctx)
        OpportunityService.ensure_can_mutate_opportunity(opp, ctx)

        from_ccy = payload.from_currency.strip().upper()
        if from_ccy == "USD":
            raise ValidationAppError("USD_BASE_CURRENCY", "USD là đồng tiền báo cáo chuẩn (tỷ giá cố định = 1).")

        sys_rate, _ = CatalogService.get_latest_exchange_rate(db, from_ccy, "USD")
        deviation_pct = (
            abs(payload.proposed_rate - sys_rate) * Decimal("100") / sys_rate
        ).quantize(QUANT_6)

        max_dev_setting = db.get(SystemSetting, "fx.dept_mgr_max_deviation_pct")
        max_dev = Decimal("3.00")
        if max_dev_setting and isinstance(max_dev_setting.value_json, dict):
            try:
                max_dev = Decimal(str(max_dev_setting.value_json.get("value", "3.00")))
            except Exception:
                max_dev = Decimal("3.00")

        req_approver = (
            UserRole.DEPT_MANAGER.value
            if deviation_pct <= max_dev
            else UserRole.DIRECTOR.value
        )
        now = datetime.now(UTC)
        req = OpportunityFxRateRequest(
            opportunity_id=opp.id,
            department_id=opp.department_id,
            from_currency=from_ccy,
            to_currency="USD",
            system_rate_snapshot=sys_rate,
            proposed_rate=payload.proposed_rate.quantize(QUANT_6),
            deviation_pct=deviation_pct,
            required_approver_role=req_approver,
            reason=payload.reason.strip(),
            proposed_by_user_id=ctx.user_id,
            proposed_at=now,
            decision_status="pending",
        )
        db.add(req)
        db.flush()
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=opp.department_id,
            module_name="02-opportunity",
            entity_type="opportunity_fx_rate_request",
            entity_id=req.id,
            action="opportunity_fx_rate.requested",
            after_data={
                "from_currency": from_ccy,
                "system_rate": format(sys_rate, "f"),
                "proposed_rate": format(req.proposed_rate, "f"),
                "deviation_pct": format(deviation_pct, "f"),
                "required_approver_role": req_approver,
            },
            reason=req.reason,
        )
        db.commit()
        db.refresh(req)
        return cls._to_fx_request_out(db, req)

    @classmethod
    def list_fx_rate_requests(
        cls,
        db: Session,
        ctx: AccessContext,
        *,
        decision_status: str | None = None,
        opportunity_id: UUID | None = None,
    ) -> list[FxRateRequestOut]:
        OpportunityService.ensure_business_read_allowed(ctx)
        stmt = select(OpportunityFxRateRequest)
        if ctx.role == UserRole.SALES_REP:
            opp_sub = select(Opportunity.id).where(
                Opportunity.department_id == ctx.department_id,
                Opportunity.owner_user_id == ctx.user_id,
            )
            stmt = stmt.where(OpportunityFxRateRequest.opportunity_id.in_(opp_sub))
        elif ctx.role == UserRole.DEPT_MANAGER:
            stmt = stmt.where(OpportunityFxRateRequest.department_id == ctx.department_id)
        elif ctx.allowed_department_ids is not None:
            if not ctx.allowed_department_ids:
                return []
            stmt = stmt.where(
                OpportunityFxRateRequest.department_id.in_(ctx.allowed_department_ids)
            )
        if decision_status:
            stmt = stmt.where(OpportunityFxRateRequest.decision_status == decision_status)
        if opportunity_id:
            stmt = stmt.where(OpportunityFxRateRequest.opportunity_id == opportunity_id)
        rows = list(
            db.scalars(stmt.order_by(OpportunityFxRateRequest.proposed_at.desc())).all()
        )
        return [cls._to_fx_request_out(db, r) for r in rows]

    @classmethod
    def decide_fx_rate_request(
        cls,
        db: Session,
        request_id: UUID,
        ctx: AccessContext,
        payload: FxRateRequestDecide,
    ) -> FxRateRequestOut:
        req = db.get(OpportunityFxRateRequest, request_id)
        if req is None:
            raise NotFoundError("FX_REQUEST_NOT_FOUND", "Không tìm thấy đề xuất tỷ giá riêng.")

        if req.required_approver_role == UserRole.DIRECTOR.value:
            if not ctx.has_director_authority(req.department_id):
                raise ForbiddenError(
                    "FORBIDDEN_DIRECTOR_FX_APPROVAL",
                    "Đề xuất tỷ giá riêng vượt biên độ thẩm quyền Trưởng phòng; bắt buộc trình Giám đốc phê duyệt (Quyết định B6).",
                )
        else:
            is_dept_mgr = (
                ctx.role == UserRole.DEPT_MANAGER and ctx.department_id == req.department_id
            )
            if not (is_dept_mgr or ctx.has_director_authority(req.department_id)):
                if ctx.role == UserRole.DEPT_MANAGER:
                    raise NotFoundError("FX_REQUEST_NOT_FOUND", "Không tìm thấy đề xuất tỷ giá riêng.")
                raise ForbiddenError(
                    "FORBIDDEN_FX_APPROVAL",
                    "Chỉ Trưởng phòng quản lý phòng này (hoặc Giám đốc) mới có quyền phê duyệt tỷ giá riêng.",
                )

        if req.decision_status != "pending":
            raise ConflictError("FX_REQUEST_ALREADY_DECIDED", "Đề xuất tỷ giá riêng đã được xử lý.")

        opp = db.get(Opportunity, req.opportunity_id)
        if opp is None:
            raise NotFoundError("OPPORTUNITY_NOT_FOUND", "Không tìm thấy Opportunity.")

        now = datetime.now(UTC)
        req.decision_status = payload.decision
        req.decided_by_user_id = ctx.user_id
        req.decided_at = now
        req.decision_note = payload.decision_note.strip() if payload.decision_note else None

        if payload.decision == "approved":
            opp.custom_exchange_rate = req.proposed_rate
            opp.custom_exchange_rate_currency = req.from_currency
            opp.custom_exchange_rate_approved_by = ctx.user_id
            opp.custom_exchange_rate_approved_at = now
            # Recalculate active export costs using this currency as well
            for cost in db.scalars(
                select(OpportunityExportCostItem).where(
                    OpportunityExportCostItem.opportunity_id == opp.id,
                    OpportunityExportCostItem.is_active.is_(True),
                    OpportunityExportCostItem.original_currency_code == req.from_currency,
                )
            ).all():
                cost.exchange_rate_to_usd = req.proposed_rate
                cost.rate_effective_date = now.date()
                cost.amount_usd = _q4(Decimal(str(cost.original_amount)) * req.proposed_rate)
            db.flush()
            recalculate_opportunity_aggregates(db, opp)

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=opp.department_id,
            module_name="02-opportunity",
            entity_type="opportunity_fx_rate_request",
            entity_id=req.id,
            action=f"opportunity_fx_rate.{payload.decision}",
            after_data={
                "from_currency": req.from_currency,
                "proposed_rate": format(req.proposed_rate, "f"),
                "decision": payload.decision,
            },
            reason=req.decision_note or req.reason,
        )
        db.commit()
        db.refresh(req)
        return cls._to_fx_request_out(db, req)

    # ---------------- Estimated Profit Versions & Comparison (Sections 30-32) ----------------

    @classmethod
    def create_profit_version(
        cls,
        db: Session,
        opp_id: UUID,
        ctx: AccessContext,
        payload: ProfitVersionCreateRequest,
    ) -> ProfitVersionOut:
        """Create immutable Estimated Profit snapshot locking exact FX rates (Sections 30-31)."""
        opp = OpportunityService.get_scoped_opportunity_or_404(db, opp_id, ctx)
        OpportunityService.ensure_can_mutate_opportunity(opp, ctx)
        recalculate_opportunity_aggregates(db, opp)

        if not opp.is_profit_calculable or opp.estimated_profit_usd is None:
            raise ValidationAppError(
                "PROFIT_NOT_CALCULABLE",
                "Chưa đủ cơ sở tính toán Estimated Profit (cần nhập đầy đủ doanh thu và giá mua dự kiến cho mọi dòng sản phẩm đang hoạt động).",
            )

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
                select(OpportunityExportCostItem)
                .where(
                    OpportunityExportCostItem.opportunity_id == opp.id,
                    OpportunityExportCostItem.is_active.is_(True),
                )
                .order_by(OpportunityExportCostItem.created_at.asc())
            ).all()
        )

        unalloc = _q4(
            Decimal(str(opp.estimated_export_cost_usd))
            - Decimal(str(opp.allocated_export_cost_usd))
        )
        if payload.submit_for_confirmation and unalloc != Decimal("0"):
            raise ValidationAppError(
                "UNBALANCED_EXPORT_COST_ALLOCATION",
                f"Tổng chi phí xuất khẩu phân bổ chưa khớp (lệch {format(unalloc, 'f')} USD). Vui lòng phân bổ đủ trước khi gửi xác nhận.",
            )

        prev_version = db.scalar(
            select(OpportunityProfitVersion)
            .where(OpportunityProfitVersion.opportunity_id == opp.id)
            .order_by(OpportunityProfitVersion.version_no.desc())
        )
        next_ver_no = (prev_version.version_no + 1) if prev_version else 1

        fx_snapshot: dict[str, Any] = {}
        for ln in active_lines:
            fx_snapshot[ln.currency_code] = {
                "rate_to_usd": format(ln.exchange_rate_to_usd, "f"),
                "effective_date": ln.rate_effective_date.isoformat()
                if ln.rate_effective_date
                else None,
                "is_custom_rate": bool(
                    opp.custom_exchange_rate_currency == ln.currency_code
                    and opp.custom_exchange_rate is not None
                ),
            }
        for c in active_costs:
            fx_snapshot[c.original_currency_code] = {
                "rate_to_usd": format(c.exchange_rate_to_usd, "f"),
                "effective_date": c.rate_effective_date.isoformat(),
                "is_custom_rate": bool(
                    opp.custom_exchange_rate_currency == c.original_currency_code
                    and opp.custom_exchange_rate is not None
                ),
            }

        now = datetime.now(UTC)
        ver = OpportunityProfitVersion(
            opportunity_id=opp.id,
            department_id=opp.department_id,
            version_no=next_ver_no,
            estimated_revenue_usd=opp.estimated_revenue_usd or Decimal("0.0000"),
            estimated_purchasing_cost_usd=opp.estimated_purchasing_cost_usd or Decimal("0.0000"),
            estimated_export_cost_usd=opp.estimated_export_cost_usd,
            estimated_profit_usd=opp.estimated_profit_usd,
            unallocated_export_cost_usd=unalloc,
            line_items_snapshot=[_line_item_snapshot(ln) for ln in active_lines],
            export_costs_snapshot=[
                {
                    "id": str(c.id),
                    "cost_category_code": c.cost_category_code,
                    "cost_name": c.cost_name,
                    "original_currency_code": c.original_currency_code,
                    "original_amount": format(c.original_amount, "f"),
                    "exchange_rate_to_usd": format(c.exchange_rate_to_usd, "f"),
                    "rate_effective_date": c.rate_effective_date.isoformat(),
                    "amount_usd": format(c.amount_usd, "f"),
                    "service_provider": c.service_provider,
                }
                for c in active_costs
            ],
            exchange_rates_snapshot=fx_snapshot,
            adjustment_reason=payload.adjustment_reason.strip(),
            confirmation_status="submitted" if payload.submit_for_confirmation else "draft",
            created_by_user_id=ctx.user_id,
            created_at=now,
        )
        db.add(ver)
        opp.current_profit_version_no = next_ver_no
        opp.updated_by_user_id = ctx.user_id
        opp.updated_at = now
        db.flush()

        # Section 39: Trigger immediate profit-drop alert if Estimated Profit dropped significantly vs previous version
        if prev_version is not None and prev_version.estimated_profit_usd > Decimal("0"):
            drop_usd = prev_version.estimated_profit_usd - ver.estimated_profit_usd
            drop_pct = (drop_usd * Decimal("100")) / prev_version.estimated_profit_usd
            pct_threshold = _get_decimal_threshold(
                db, opp.department_id, "opp.alert.profit_drop_pct", Decimal("15.00")
            )
            usd_threshold = _get_decimal_threshold(
                db, opp.department_id, "opp.alert.profit_drop_usd", Decimal("1000.0000")
            )
            if drop_usd > Decimal("0") and (drop_pct >= pct_threshold or drop_usd >= usd_threshold):
                cls._emit_profit_drop_alert(
                    db, opp, prev_version, ver, drop_usd, drop_pct, now
                )

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=opp.department_id,
            module_name="02-opportunity",
            entity_type="opportunity_profit_version",
            entity_id=ver.id,
            action="opportunity_profit_version.created",
            after_data={
                "version_no": ver.version_no,
                "estimated_profit_usd": format(ver.estimated_profit_usd, "f"),
                "confirmation_status": ver.confirmation_status,
            },
            reason=ver.adjustment_reason,
        )
        db.commit()
        db.refresh(ver)
        return cls._to_profit_version_out(db, ver)

    @staticmethod
    def _emit_profit_drop_alert(
        db: Session,
        opp: Opportunity,
        prev_v: OpportunityProfitVersion,
        new_v: OpportunityProfitVersion,
        drop_usd: Decimal,
        drop_pct: Decimal,
        now: datetime,
    ) -> None:
        dept = db.get(Department, opp.department_id)
        mgr_id = db.scalar(
            select(User.id).where(
                User.department_id == opp.department_id,
                User.role == UserRole.DEPT_MANAGER.value,
                User.is_active.is_(True),
            )
        )
        assignee = mgr_id or opp.owner_user_id or new_v.created_by_user_id
        alert = OpportunityAlert(
            alert_type="opp_profit_dropped",
            dedup_key=f"opp_profit_drop:{opp.id}:v{new_v.version_no}",
            department_id=opp.department_id,
            group_id=dept.group_id if dept else None,
            opportunity_id=opp.id,
            target_entity_id=new_v.id,
            title=f"Estimated Profit giảm mạnh — {opp.opportunity_code}",
            message=(
                f"Phiên bản v{new_v.version_no} giảm {format(_q4(drop_usd), 'f')} USD "
                f"({format(drop_pct.quantize(Decimal('0.01')), 'f')}%) so với v{prev_v.version_no} "
                f"({format(prev_v.estimated_profit_usd, 'f')} → {format(new_v.estimated_profit_usd, 'f')} USD)."
            ),
            current_level=UserRole.DEPT_MANAGER.value,
            assigned_to_user_id=assignee,
            status=AlertStatus.NEW.value,
            escalation_count=0,
            due_at=now + timedelta(days=3),
            created_at=now,
            updated_at=now,
        )
        db.add(alert)
        db.flush()
        db.add(
            OpportunityAlertHistory(
                alert_id=alert.id,
                event_type="created",
                to_status=AlertStatus.NEW.value,
                to_level=UserRole.DEPT_MANAGER.value,
                assigned_to_user_id=assignee,
                note=alert.message,
                acted_at=now,
            )
        )

    @classmethod
    def list_profit_versions(
        cls, db: Session, opp_id: UUID, ctx: AccessContext
    ) -> list[ProfitVersionOut]:
        opp = OpportunityService.get_scoped_opportunity_or_404(db, opp_id, ctx)
        rows = list(
            db.scalars(
                select(OpportunityProfitVersion)
                .where(OpportunityProfitVersion.opportunity_id == opp.id)
                .order_by(OpportunityProfitVersion.version_no.desc())
            ).all()
        )
        return [cls._to_profit_version_out(db, r) for r in rows]

    @classmethod
    def compare_profit_versions(
        cls,
        db: Session,
        opp_id: UUID,
        ctx: AccessContext,
        *,
        version_a: int,
        version_b: int,
    ) -> dict[str, Any]:
        opp = OpportunityService.get_scoped_opportunity_or_404(db, opp_id, ctx)
        va = db.scalar(
            select(OpportunityProfitVersion).where(
                OpportunityProfitVersion.opportunity_id == opp.id,
                OpportunityProfitVersion.version_no == version_a,
            )
        )
        vb = db.scalar(
            select(OpportunityProfitVersion).where(
                OpportunityProfitVersion.opportunity_id == opp.id,
                OpportunityProfitVersion.version_no == version_b,
            )
        )
        if va is None or vb is None:
            raise NotFoundError("PROFIT_VERSION_NOT_FOUND", "Không tìm thấy phiên bản Estimated Profit để so sánh.")
        delta_rev = _q4(vb.estimated_revenue_usd - va.estimated_revenue_usd)
        delta_pur = _q4(vb.estimated_purchasing_cost_usd - va.estimated_purchasing_cost_usd)
        delta_exp = _q4(vb.estimated_export_cost_usd - va.estimated_export_cost_usd)
        delta_profit = _q4(vb.estimated_profit_usd - va.estimated_profit_usd)
        delta_pct = (
            format((delta_profit * Decimal("100") / va.estimated_profit_usd).quantize(Decimal("0.01")), "f")
            if va.estimated_profit_usd != Decimal("0")
            else None
        )
        return {
            "opportunity_id": str(opp.id),
            "opportunity_code": opp.opportunity_code,
            "version_a": cls._to_profit_version_out(db, va).model_dump(mode="json"),
            "version_b": cls._to_profit_version_out(db, vb).model_dump(mode="json"),
            "deltas": {
                "revenue_usd": format(delta_rev, "f"),
                "purchasing_cost_usd": format(delta_pur, "f"),
                "export_cost_usd": format(delta_exp, "f"),
                "profit_usd": format(delta_profit, "f"),
                "profit_delta_pct": delta_pct,
            },
        }

    @classmethod
    def confirm_profit_version(
        cls,
        db: Session,
        version_id: UUID,
        ctx: AccessContext,
        payload: ProfitVersionConfirmRequest,
    ) -> ProfitVersionOut:
        """Dept Manager reviews, requests adjustment, or confirms Estimated Profit (independent of Quotation approval; Section 32)."""
        ver = db.get(OpportunityProfitVersion, version_id)
        if ver is None:
            raise NotFoundError("PROFIT_VERSION_NOT_FOUND", "Không tìm thấy phiên bản Estimated Profit.")
        is_dept_mgr = (
            ctx.role == UserRole.DEPT_MANAGER and ctx.department_id == ver.department_id
        )
        if not (is_dept_mgr or ctx.has_director_authority(ver.department_id)):
            if ctx.role == UserRole.DEPT_MANAGER:
                raise NotFoundError("PROFIT_VERSION_NOT_FOUND", "Không tìm thấy phiên bản Estimated Profit.")
            raise ForbiddenError(
                "FORBIDDEN_CONFIRM_PROFIT",
                "Chỉ Trưởng phòng quản lý phòng này (hoặc Giám đốc) được xác nhận hoặc yêu cầu điều chỉnh Estimated Profit.",
            )
        if payload.decision == "confirmed" and ver.unallocated_export_cost_usd != Decimal("0"):
            raise ValidationAppError(
                "UNBALANCED_EXPORT_COST_ALLOCATION",
                f"Phiên bản còn {format(ver.unallocated_export_cost_usd, 'f')} USD chi phí xuất khẩu chưa khớp phân bổ; không thể xác nhận.",
            )

        now = datetime.now(UTC)
        ver.confirmation_status = payload.decision
        ver.confirmed_by_user_id = ctx.user_id
        ver.confirmed_at = now
        ver.confirmation_note = payload.note.strip()

        opp = db.get(Opportunity, ver.opportunity_id)
        if opp is not None and payload.decision == "confirmed":
            opp.profit_confirmed_by_user_id = ctx.user_id
            opp.profit_confirmed_at = now

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=ver.department_id,
            module_name="02-opportunity",
            entity_type="opportunity_profit_version",
            entity_id=ver.id,
            action=f"opportunity_profit_version.{payload.decision}",
            after_data={
                "version_no": ver.version_no,
                "estimated_profit_usd": format(ver.estimated_profit_usd, "f"),
                "confirmation_status": ver.confirmation_status,
            },
            reason=ver.confirmation_note,
        )
        db.commit()
        db.refresh(ver)
        return cls._to_profit_version_out(db, ver)

    @staticmethod
    def _to_fx_request_out(db: Session, r: OpportunityFxRateRequest) -> FxRateRequestOut:
        opp = db.get(Opportunity, r.opportunity_id)
        proposer = db.get(User, r.proposed_by_user_id)
        return FxRateRequestOut(
            id=r.id,
            opportunity_id=r.opportunity_id,
            opportunity_code=opp.opportunity_code if opp else None,
            department_id=r.department_id,
            from_currency=r.from_currency,
            to_currency=r.to_currency,
            system_rate_snapshot=r.system_rate_snapshot,
            proposed_rate=r.proposed_rate,
            deviation_pct=r.deviation_pct,
            required_approver_role=r.required_approver_role,
            reason=r.reason,
            proposed_by_user_id=r.proposed_by_user_id,
            proposed_by_name=proposer.full_name if proposer else None,
            proposed_at=r.proposed_at,
            decision_status=r.decision_status,
            decided_by_user_id=r.decided_by_user_id,
            decided_at=r.decided_at,
            decision_note=r.decision_note,
        )

    @staticmethod
    def _to_profit_version_out(db: Session, v: OpportunityProfitVersion) -> ProfitVersionOut:
        creator = db.get(User, v.created_by_user_id)
        return ProfitVersionOut(
            id=v.id,
            opportunity_id=v.opportunity_id,
            version_no=v.version_no,
            estimated_revenue_usd=v.estimated_revenue_usd,
            estimated_purchasing_cost_usd=v.estimated_purchasing_cost_usd,
            estimated_export_cost_usd=v.estimated_export_cost_usd,
            estimated_profit_usd=v.estimated_profit_usd,
            unallocated_export_cost_usd=v.unallocated_export_cost_usd,
            line_items_snapshot=v.line_items_snapshot,
            export_costs_snapshot=v.export_costs_snapshot,
            exchange_rates_snapshot=v.exchange_rates_snapshot,
            adjustment_reason=v.adjustment_reason,
            confirmation_status=v.confirmation_status,
            confirmed_by_user_id=v.confirmed_by_user_id,
            confirmed_at=v.confirmed_at,
            confirmation_note=v.confirmation_note,
            created_by_user_id=v.created_by_user_id,
            created_by_name=creator.full_name if creator else None,
            created_at=v.created_at,
        )
