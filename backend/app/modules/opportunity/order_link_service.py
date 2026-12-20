"""Phase M2-6: Many-to-Many Opportunity-Order Links & Manual Actual Order Profit Allocation (Sections 33-36)."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, ValidationAppError
from app.modules.export_order.public_service import ExportOrderPublicService
from app.modules.opportunity.models import (
    Opportunity,
    OpportunityOrderLink,
    OpportunityOrderLinkHistory,
)
from app.modules.opportunity.schemas import (
    OpportunityOrderLinkCreate,
    OpportunityOrderLinkOut,
    OrderProfitAllocationsPut,
)
from app.modules.opportunity.service import OpportunityService, _q4
from app.shared.audit import AuditService
from app.shared.auth.context import AccessContext


def _next_link_code(db: Session) -> str:
    count = db.scalar(select(func.count()).select_from(OpportunityOrderLink)) or 0
    return f"VD-LNK-{int(count) + 1:06d}"


class OpportunityOrderLinkService:
    @classmethod
    def link_order_to_opportunity(
        cls,
        db: Session,
        opp_id: UUID,
        ctx: AccessContext,
        payload: OpportunityOrderLinkCreate,
    ) -> OpportunityOrderLinkOut:
        """Link an Export Order (from 05-export-order) to an Opportunity (supports 1-N and N-1; Section 33)."""
        opp = OpportunityService.get_scoped_opportunity_or_404(db, opp_id, ctx)
        OpportunityService.ensure_can_mutate_opportunity(opp, ctx)

        # Verify Order strictly via 05-export-order Public Service (zero direct JOINs)
        order_dto = ExportOrderPublicService.get_order_summary(db, payload.order_id, ctx)

        # Anti-double-counting & Partition rule (Section 36): Order and Opportunity MUST belong to same dept & Buyer
        if order_dto.department_id != opp.department_id:
            raise ValidationAppError(
                "CROSS_DEPARTMENT_ORDER_LINK",
                "Không được liên kết Order và Opportunity thuộc hai phòng kinh doanh khác nhau (cấm ghi nhận trùng lợi nhuận liên phòng).",
            )
        if order_dto.buyer_id != opp.buyer_id:
            raise ValidationAppError(
                "ORDER_BUYER_MISMATCH",
                "Order và Opportunity liên kết phải thuộc cùng một hồ sơ Buyer.",
            )

        existing = db.scalar(
            select(OpportunityOrderLink).where(
                OpportunityOrderLink.opportunity_id == opp.id,
                OpportunityOrderLink.order_id == order_dto.id,
                OpportunityOrderLink.is_active.is_(True),
            )
        )
        if existing is not None:
            raise ConflictError("ORDER_ALREADY_LINKED", "Order này đã được liên kết với Opportunity.")

        other_links = list(
            db.scalars(
                select(OpportunityOrderLink).where(
                    OpportunityOrderLink.order_id == order_dto.id,
                    OpportunityOrderLink.is_active.is_(True),
                )
            ).all()
        )
        now = datetime.now(UTC)
        if payload.allocated_profit_usd is not None:
            alloc_val = _q4(payload.allocated_profit_usd)
        elif not other_links:
            # First and only Opportunity linked to this Order -> default 100% of Order profit
            alloc_val = order_dto.actual_order_profit_usd
        else:
            alloc_val = Decimal("0.0000")

        total_after = _q4(
            sum((Decimal(str(lk.allocated_profit_usd)) for lk in other_links), Decimal("0.0000"))
            + alloc_val
        )
        is_balanced = total_after == order_dto.actual_order_profit_usd
        status_val = "balanced_confirmed" if (is_balanced and not other_links) else "pending"

        # If this is now a multi-Opportunity order and sum no longer matches, downgrade prior links to pending
        if not is_balanced:
            for lk in other_links:
                lk.allocation_status = "pending"
                lk.updated_at = now

        link = OpportunityOrderLink(
            link_code=_next_link_code(db),
            department_id=opp.department_id,
            opportunity_id=opp.id,
            order_id=order_dto.id,
            allocated_profit_usd=alloc_val,
            allocation_note=payload.allocation_note.strip() if payload.allocation_note else None,
            allocation_status=status_val,
            is_active=True,
            created_by_user_id=ctx.user_id,
            updated_by_user_id=ctx.user_id,
            created_at=now,
            updated_at=now,
        )
        db.add(link)
        db.flush()

        db.add(
            OpportunityOrderLinkHistory(
                order_id=order_dto.id,
                department_id=opp.department_id,
                action="linked",
                after_data={
                    "link_code": link.link_code,
                    "opportunity_id": str(opp.id),
                    "allocated_profit_usd": format(link.allocated_profit_usd, "f"),
                },
                reason=link.allocation_note or "Liên kết Opportunity với Order",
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
            entity_type="opportunity_order_link",
            entity_id=link.id,
            action="opportunity_order.linked",
            after_data={
                "link_code": link.link_code,
                "opportunity_id": str(opp.id),
                "order_id": str(order_dto.id),
                "allocated_profit_usd": format(link.allocated_profit_usd, "f"),
            },
        )
        db.commit()
        db.refresh(link)
        return cls._to_link_out(db, link, ctx)

    @classmethod
    def list_links_for_opportunity(
        cls, db: Session, opp_id: UUID, ctx: AccessContext
    ) -> list[OpportunityOrderLinkOut]:
        opp = OpportunityService.get_scoped_opportunity_or_404(db, opp_id, ctx)
        rows = list(
            db.scalars(
                select(OpportunityOrderLink)
                .where(
                    OpportunityOrderLink.opportunity_id == opp.id,
                    OpportunityOrderLink.is_active.is_(True),
                )
                .order_by(OpportunityOrderLink.created_at.desc())
            ).all()
        )
        return [cls._to_link_out(db, r, ctx) for r in rows]

    @classmethod
    def list_links_for_order(
        cls, db: Session, order_id: UUID, ctx: AccessContext
    ) -> dict[str, Any]:
        order_dto = ExportOrderPublicService.get_order_summary(db, order_id, ctx)
        rows = list(
            db.scalars(
                select(OpportunityOrderLink)
                .where(
                    OpportunityOrderLink.order_id == order_dto.id,
                    OpportunityOrderLink.is_active.is_(True),
                )
                .order_by(OpportunityOrderLink.created_at.asc())
            ).all()
        )
        total_alloc = _q4(
            sum((Decimal(str(r.allocated_profit_usd)) for r in rows), Decimal("0.0000"))
        )
        diff = _q4(order_dto.actual_order_profit_usd - total_alloc)
        return {
            "order_id": str(order_dto.id),
            "order_code": order_dto.order_code,
            "actual_order_profit_usd": format(order_dto.actual_order_profit_usd, "f"),
            "total_allocated_usd": format(total_alloc, "f"),
            "difference_usd": format(diff, "f"),
            "is_balanced": diff == Decimal("0"),
            "links": [cls._to_link_out(db, r, ctx).model_dump(mode="json") for r in rows],
        }

    @classmethod
    def allocate_order_profit(
        cls,
        db: Session,
        order_id: UUID,
        ctx: AccessContext,
        payload: OrderProfitAllocationsPut,
    ) -> dict[str, Any]:
        """
        Section 34 & 46E: Manual Actual Order Profit allocation across Opportunities linked to an Order.
        STRICT RULE: Sum of allocated profit MUST equal Actual Order Profit exactly; block completion on any mismatch!
        """
        order_dto = ExportOrderPublicService.get_order_summary(db, order_id, ctx)
        active_links = {
            r.opportunity_id: r
            for r in db.scalars(
                select(OpportunityOrderLink).where(
                    OpportunityOrderLink.order_id == order_dto.id,
                    OpportunityOrderLink.is_active.is_(True),
                )
            ).all()
        }
        if not active_links:
            raise ValidationAppError(
                "NO_OPPORTUNITIES_LINKED",
                "Đơn hàng chưa liên kết với Opportunity nào để phân bổ lợi nhuận.",
            )

        # Verify caller has mutate rights on every linked opportunity
        seen_opps: set[UUID] = set()
        for entry in payload.allocations:
            if entry.opportunity_id not in active_links:
                raise ValidationAppError(
                    "OPPORTUNITY_NOT_LINKED_TO_ORDER",
                    f"Opportunity '{entry.opportunity_id}' chưa liên kết với đơn hàng {order_dto.order_code}.",
                )
            if entry.opportunity_id in seen_opps:
                raise ValidationAppError(
                    "DUPLICATE_OPPORTUNITY_ALLOCATION",
                    "Mỗi Opportunity chỉ được phân bổ 1 dòng trên cùng đơn hàng.",
                )
            seen_opps.add(entry.opportunity_id)
            opp = OpportunityService.get_scoped_opportunity_or_404(db, entry.opportunity_id, ctx)
            OpportunityService.ensure_can_mutate_opportunity(opp, ctx)

        if len(seen_opps) != len(active_links):
            raise ValidationAppError(
                "INCOMPLETE_ALLOCATION_SET",
                "Phải khai báo phân bổ đầy đủ cho toàn bộ các Opportunity đang liên kết với đơn hàng này.",
            )

        total_proposed = _q4(
            sum((_q4(e.allocated_profit_usd) for e in payload.allocations), Decimal("0.0000"))
        )
        expected_total = _q4(order_dto.actual_order_profit_usd)
        diff = _q4(expected_total - total_proposed)

        if payload.confirm_complete and diff != Decimal("0"):
            raise ValidationAppError(
                "PROFIT_ALLOCATION_MISMATCH",
                f"Tổng lợi nhuận phân bổ ({format(total_proposed, 'f')} USD) không khớp với Actual Order Profit của đơn hàng ({format(expected_total, 'f')} USD, lệch {format(diff, 'f')} USD). Không thể xác nhận hoàn tất phân bổ (Mục 34).",
            )

        before_snap = [
            {
                "opportunity_id": str(lk.opportunity_id),
                "allocated_profit_usd": format(lk.allocated_profit_usd, "f"),
                "allocation_status": lk.allocation_status,
            }
            for lk in active_links.values()
        ]
        now = datetime.now(UTC)
        new_status = "balanced_confirmed" if (payload.confirm_complete and diff == Decimal("0")) else "pending"
        for entry in payload.allocations:
            lk = active_links[entry.opportunity_id]
            lk.allocated_profit_usd = _q4(entry.allocated_profit_usd)
            lk.allocation_note = entry.allocation_note.strip() if entry.allocation_note else None
            lk.allocation_status = new_status
            lk.updated_by_user_id = ctx.user_id
            lk.updated_at = now

        after_snap = [
            {
                "opportunity_id": str(lk.opportunity_id),
                "allocated_profit_usd": format(lk.allocated_profit_usd, "f"),
                "allocation_status": lk.allocation_status,
            }
            for lk in active_links.values()
        ]
        db.add(
            OpportunityOrderLinkHistory(
                order_id=order_dto.id,
                department_id=order_dto.department_id,
                action="profit_allocated",
                before_data={"allocations": before_snap},
                after_data={"allocations": after_snap},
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
            department_id=order_dto.department_id,
            module_name="02-opportunity",
            entity_type="opportunity_order_link",
            entity_id=order_dto.id,
            action="opportunity_order.profit_allocated",
            before_data={"allocations": before_snap},
            after_data={"allocations": after_snap, "status": new_status},
            reason=payload.reason.strip(),
        )
        db.commit()
        return cls.list_links_for_order(db, order_dto.id, ctx)

    @staticmethod
    def _to_link_out(
        db: Session, r: OpportunityOrderLink, ctx: AccessContext
    ) -> OpportunityOrderLinkOut:
        opp = db.get(Opportunity, r.opportunity_id)
        order_map = ExportOrderPublicService.get_orders_batch(db, [r.order_id], ctx)
        odto = order_map.get(r.order_id)
        return OpportunityOrderLinkOut(
            id=r.id,
            link_code=r.link_code,
            department_id=r.department_id,
            opportunity_id=r.opportunity_id,
            opportunity_code=opp.opportunity_code if opp else None,
            opportunity_name=opp.opportunity_name if opp else None,
            order_id=r.order_id,
            order_code=odto.order_code if odto else None,
            order_confirmation_date=odto.confirmation_date if odto else None,
            order_actual_profit_usd=odto.actual_order_profit_usd if odto else None,
            order_profit_status=odto.profit_confirmation_status if odto else None,
            allocated_profit_usd=_q4(Decimal(str(r.allocated_profit_usd))),
            allocation_note=r.allocation_note,
            allocation_status=r.allocation_status,
            is_active=r.is_active,
            created_at=r.created_at,
        )
