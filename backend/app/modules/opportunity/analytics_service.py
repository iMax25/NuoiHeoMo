"""Phase M2-7: 4 Role Dashboards, 6 Management Metric Groups (12 Filters), Zero Double-Counting & Excel/PDF Exports."""

from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal
from io import BytesIO
from typing import Any
from uuid import UUID
from xml.sax.saxutils import escape as xml_escape

from openpyxl import Workbook
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.excel_utils import sanitize_excel_row
from app.core.exceptions import ForbiddenError, ValidationAppError
from app.core.pdf_utils import get_unicode_pdf_fonts
from app.core.schemas import PeriodFilterParams
from app.core.timezone import business_now, business_today
from app.modules.buyer.public_service import BuyerPublicService
from app.modules.export_order.public_service import ExportOrderPublicService
from app.modules.opportunity.alerts_service import OPEN_ALERT_STATUSES
from app.modules.opportunity.models import (
    Opportunity,
    OpportunityAlert,
    OpportunityLineItem,
    OpportunityNextAction,
    OpportunityOrderLink,
    OpportunityQuotation,
)
from app.modules.opportunity.service import OpportunityService, _q4
from app.shared.audit import AuditService
from app.shared.auth.context import AccessContext, _as_utc
from app.shared.enums import (
    OpportunityNextActionStatus,
    OpportunityStage,
    OpportunityWonType,
    QuotationStatus,
    UserRole,
)
from app.shared.kpi import KpiTargetService, calc_kpi_completion_pct, current_kpi_period
from app.shared.models import (
    Country,
    Department,
    MarketRegion,
    ProductGroup,
    RoleExportPolicy,
    SalesGroup,
    User,
)

METRIC_GROUPS = {
    "new_opportunities",
    "pipeline_by_stage",
    "actual_conversion_rate",
    "estimated_revenue",
    "profit_comparison",
    "engagement_and_next_actions",
}
STAGE_LABELS = {
    "identified_need": "Đã xác định nhu cầu",
    "inquiry_rfq_received": "Đã nhận RFQ / Yêu cầu báo giá",
    "sourcing_costing": "Tìm nguồn & Tính giá",
    "quotation_sent": "Đã gửi báo giá",
    "negotiation": "Đang đàm phán",
    "won": "Thành công (Won)",
    "lost": "Thất bại (Lost)",
}


def _pct(num: Decimal | int, den: Decimal | int) -> str:
    d_num = Decimal(str(num))
    d_den = Decimal(str(den))
    if d_den == Decimal("0"):
        return "0.00"
    return format((d_num * Decimal("100") / d_den).quantize(Decimal("0.01")), "f")


def _calc_decimal_delta(curr: Decimal, prev: Decimal | None) -> dict[str, Any]:
    if prev is None:
        return {"current": format(_q4(curr), "f"), "previous": None, "delta": None, "delta_pct": None}
    delta = _q4(curr - prev)
    pct_str = (
        "100.00" if (prev == Decimal("0") and curr > Decimal("0"))
        else ("0.00" if prev == Decimal("0") else _pct(delta, prev))
    )
    return {
        "current": format(_q4(curr), "f"),
        "previous": format(_q4(prev), "f"),
        "delta": format(delta, "f"),
        "delta_pct": pct_str,
    }


def _calc_int_delta(curr: int, prev: int | None) -> dict[str, Any]:
    if prev is None:
        return {"current": curr, "previous": None, "delta": None, "delta_pct": None}
    delta = curr - prev
    pct_str = "100.00" if (prev == 0 and curr > 0) else ("0.00" if prev == 0 else _pct(delta, prev))
    return {"current": curr, "previous": prev, "delta": delta, "delta_pct": pct_str}


class OpportunityAnalyticsService:
    # ---------------- Export Permission Helpers (Decision B4) ----------------

    @staticmethod
    def ensure_can_export_opportunity_excel(db: Session, ctx: AccessContext) -> None:
        if ctx.role == UserRole.IT_ADMIN:
            raise ForbiddenError("FORBIDDEN_IT_EXPORT", "IT không có quyền xuất dữ liệu Opportunity.")
        if ctx.role == UserRole.DIRECTOR:
            return
        if ctx.role == UserRole.DIRECTOR_ASSISTANT:
            if not ctx.can_export_via_delegation():
                raise ForbiddenError(
                    "FORBIDDEN_DELEGATION_EXPORT",
                    "Quyết định ủy quyền hiện tại không bao gồm quyền xuất dữ liệu.",
                )
            return
        policy = db.get(RoleExportPolicy, ctx.role.value)
        if policy is None or not policy.can_export_opportunity_excel:
            raise ForbiddenError(
                "FORBIDDEN_OPPORTUNITY_EXPORT_POLICY",
                "Chính sách xuất dữ liệu hiện tại không cho phép vai trò của bạn xuất danh sách Opportunity.",
            )

    @staticmethod
    def ensure_can_export_reports(db: Session, ctx: AccessContext) -> None:
        if ctx.role == UserRole.IT_ADMIN:
            raise ForbiddenError("FORBIDDEN_IT_EXPORT", "IT không xuất báo cáo kinh doanh.")
        if ctx.role == UserRole.DIRECTOR:
            return
        if ctx.role == UserRole.DIRECTOR_ASSISTANT:
            if not ctx.can_export_via_delegation():
                raise ForbiddenError(
                    "FORBIDDEN_DELEGATION_EXPORT",
                    "Quyết định ủy quyền hiện tại không bao gồm quyền xuất báo cáo.",
                )
            return
        policy = db.get(RoleExportPolicy, ctx.role.value)
        if policy is None or not policy.can_export_reports:
            raise ForbiddenError(
                "FORBIDDEN_REPORT_EXPORT_POLICY",
                "Chính sách hiện tại không cho phép vai trò của bạn xuất báo cáo Opportunity.",
            )

    # ---------------- 4 Role Dashboards (Section 40; NO Win Probability %) ----------------

    @classmethod
    def get_dashboard(
        cls, db: Session, ctx: AccessContext, role_view: str
    ) -> dict[str, Any]:
        OpportunityService.ensure_business_read_allowed(ctx)
        resolved = role_view
        if resolved == "auto":
            if ctx.role == UserRole.DIRECTOR_ASSISTANT:
                resolved = "director" if ctx.allowed_department_ids is None else "dept_manager"
            else:
                resolved = ctx.role.value

        if resolved == "director" and not (
            ctx.role == UserRole.DIRECTOR
            or (ctx.role == UserRole.DIRECTOR_ASSISTANT and ctx.allowed_department_ids is None)
        ):
            raise ForbiddenError("FORBIDDEN_DASHBOARD_VIEW", "Chỉ Giám đốc xem được Dashboard toàn công ty.")
        if resolved == "group_manager":
            ok_grp = ctx.role in {UserRole.GROUP_MANAGER, UserRole.DIRECTOR} or (
                ctx.role == UserRole.DIRECTOR_ASSISTANT
                and (
                    ctx.allowed_department_ids is None
                    or any(d.scope_type.value == "groups" for d in ctx.active_delegations)
                )
            )
            if not ok_grp:
                raise ForbiddenError("FORBIDDEN_DASHBOARD_VIEW", "Không có quyền xem Dashboard cấp nhóm.")
        if resolved == "dept_manager" and ctx.role == UserRole.SALES_REP:
            raise ForbiddenError("FORBIDDEN_DASHBOARD_VIEW", "Nhân viên không xem Dashboard toàn phòng.")

        opps = list(
            db.scalars(
                OpportunityService.apply_visibility_scope(
                    select(Opportunity).options(selectinload(Opportunity.line_items)), ctx
                )
            ).all()
        )
        # Distinct confirmed Orders via 05-export-order Public Service -> GUARANTEES ZERO DOUBLE-COUNTING!
        orders = ExportOrderPublicService.list_confirmed_orders_in_scope(db, ctx)

        now = datetime.now(UTC)
        now_biz = business_now(now)
        today = business_today(now)
        kpi_period = current_kpi_period(now)
        kpi_targets = KpiTargetService.get_resolved_period_targets(db, kpi_period)

        def _is_in_kpi_period(conf_date) -> bool:
            return f"{conf_date.year:04d}-{conf_date.month:02d}" == kpi_period

        pg_map = {p.id: p.name for p in db.scalars(select(ProductGroup)).all()}
        country_to_region = {c.code: c.market_region_id for c in db.scalars(select(Country)).all()}
        region_map = {r.id: r.name for r in db.scalars(select(MarketRegion)).all()}
        buyer_batch = (
            BuyerPublicService.get_buyers_batch(db, list({o.buyer_id for o in opps}), ctx)
            if opps
            else {}
        )

        # Last 6 calendar months keys in Asia/Ho_Chi_Minh (UTC+7)
        month_keys: list[tuple[int, int]] = []
        yr, mo = now_biz.year, now_biz.month
        for _ in range(6):
            month_keys.append((yr, mo))
            mo -= 1
            if mo == 0:
                mo = 12
                yr -= 1
        month_keys.reverse()

        def _stage_breakdown(subset: list[Opportunity]) -> list[dict[str, Any]]:
            cnt = Counter(o.pipeline_stage for o in subset)
            return [
                {"stage": st, "label": STAGE_LABELS[st], "count": cnt.get(st, 0)}
                for st in STAGE_LABELS
            ]

        def _build_charts(
            subset_opps: list[Opportunity],
            subset_orders: list[Any],
            alert_dept_ids: set[UUID] | None = None,
            alert_assignee_id: UUID | None = None,
        ) -> dict[str, Any]:
            # 1. Priority distribution (A / B / C / Unclassified)
            prio_cnt = Counter((o.priority or "unclassified") for o in subset_opps)
            priority_distribution = [
                {"key": "A", "label": "Ưu tiên A", "value": prio_cnt.get("A", 0)},
                {"key": "B", "label": "Ưu tiên B", "value": prio_cnt.get("B", 0)},
                {"key": "C", "label": "Ưu tiên C", "value": prio_cnt.get("C", 0)},
                {
                    "key": "unclassified",
                    "label": "Chưa phân loại",
                    "value": prio_cnt.get("unclassified", 0),
                },
            ]

            # 2. Outcome distribution (Active / On Hold / Won Full Deposit / Won Override / Lost)
            out_active = sum(
                1 for o in subset_opps if o.pipeline_stage not in {"won", "lost"} and not o.is_on_hold
            )
            out_hold = sum(
                1 for o in subset_opps if o.pipeline_stage not in {"won", "lost"} and o.is_on_hold
            )
            out_wf = sum(
                1
                for o in subset_opps
                if o.pipeline_stage == "won" and o.won_type == OpportunityWonType.FULL_DEPOSIT.value
            )
            out_wo = sum(
                1
                for o in subset_opps
                if o.pipeline_stage == "won" and o.won_type == OpportunityWonType.DIRECTOR_OVERRIDE.value
            )
            out_lost = sum(1 for o in subset_opps if o.pipeline_stage == "lost")
            outcome_distribution = [
                {"key": "active", "label": "Đang theo đuổi", "value": out_active},
                {"key": "on_hold", "label": "Tạm hoãn (On Hold)", "value": out_hold},
                {"key": "won_full_deposit", "label": "Won đủ Deposit", "value": out_wf},
                {"key": "won_director_override", "label": "Won ngoại lệ (Giám đốc)", "value": out_wo},
                {"key": "lost", "label": "Thất bại (Lost)", "value": out_lost},
            ]

            # 3. Product Group distribution (distinct opportunities per ProductGroup)
            pg_cnt: Counter[str] = Counter()
            for o in subset_opps:
                pg_ids = {li.product_group_id for li in o.line_items if li.is_active}
                for pid in pg_ids:
                    pg_cnt[str(pid)] += 1
            product_group_distribution = [
                {"key": pid, "label": pg_map.get(UUID(pid), "Nhóm khác"), "value": cnt}
                for pid, cnt in pg_cnt.most_common()
            ]

            # 4. Market / Region distribution
            mkt_cnt: Counter[str] = Counter()
            for o in subset_opps:
                b_dto = buyer_batch.get(o.buyer_id)
                cc = (o.destination_country_code or (b_dto.country_code if b_dto else None) or "").upper()
                reg_id = country_to_region.get(cc)
                reg_name = region_map.get(reg_id, "Chưa xác định") if reg_id else "Chưa xác định"
                mkt_cnt[reg_name] += 1
            market_distribution = [
                {"key": name, "label": name, "value": cnt}
                for name, cnt in mkt_cnt.most_common()
            ]

            # 5. 6-month trend (volume + profit USD)
            trend_rows: list[dict[str, Any]] = []
            for y_k, m_k in month_keys:
                m_opps = [
                    o
                    for o in subset_opps
                    if business_now(_as_utc(o.created_at)).year == y_k
                    and business_now(_as_utc(o.created_at)).month == m_k
                ]
                m_won = [
                    o
                    for o in subset_opps
                    if o.pipeline_stage == "won"
                    and o.won_at is not None
                    and business_now(_as_utc(o.won_at)).year == y_k
                    and business_now(_as_utc(o.won_at)).month == m_k
                ]
                m_orders = [
                    od
                    for od in subset_orders
                    if od.confirmation_date.year == y_k and od.confirmation_date.month == m_k
                ]
                trend_rows.append(
                    {
                        "month": f"{m_k:02d}/{y_k}",
                        "new_opportunities": len(m_opps),
                        "won_opportunities": len(m_won),
                        "estimated_profit_usd": format(
                            _q4(
                                sum(
                                    (
                                        Decimal(str(o.estimated_profit_usd or 0))
                                        for o in m_opps
                                        if o.pipeline_stage != "lost"
                                    ),
                                    Decimal("0.0000"),
                                )
                            ),
                            "f",
                        ),
                        "actual_order_profit_usd": format(
                            _q4(
                                sum(
                                    (od.actual_order_profit_usd for od in m_orders),
                                    Decimal("0.0000"),
                                )
                            ),
                            "f",
                        ),
                    }
                )

            # 6. Open Alert breakdown by category
            alert_stmt = select(OpportunityAlert.alert_type).where(
                OpportunityAlert.status.in_(OPEN_ALERT_STATUSES)
            )
            if alert_assignee_id is not None:
                alert_stmt = alert_stmt.where(OpportunityAlert.assigned_to_user_id == alert_assignee_id)
            elif alert_dept_ids is not None:
                if alert_dept_ids:
                    alert_stmt = alert_stmt.where(OpportunityAlert.department_id.in_(alert_dept_ids))
                else:
                    alert_stmt = alert_stmt.where(OpportunityAlert.id.is_(None))
            alert_cnt = Counter(db.scalars(alert_stmt).all())
            alert_breakdown = [
                {
                    "key": "opp_no_substantive_activity",
                    "label": "Không có tương tác thực chất",
                    "value": alert_cnt.get("opp_no_substantive_activity", 0),
                },
                {
                    "key": "opp_next_action_overdue",
                    "label": "Next Action quá hạn / sắp đến hạn",
                    "value": alert_cnt.get("opp_next_action_overdue", 0)
                    + alert_cnt.get("opp_next_action_due", 0),
                },
                {
                    "key": "opp_stage_stalled",
                    "label": "Giai đoạn Pipeline đứng yên quá lâu",
                    "value": alert_cnt.get("opp_stage_stalled", 0),
                },
                {
                    "key": "opp_profit_dropped",
                    "label": "Lợi nhuận dự kiến giảm mạnh",
                    "value": alert_cnt.get("opp_profit_dropped", 0),
                },
                {
                    "key": "opp_pending_approval_overdue",
                    "label": "Đề xuất / Báo giá chờ duyệt quá hạn",
                    "value": alert_cnt.get("opp_pending_approval_overdue", 0),
                },
            ]

            return {
                "priority_distribution": priority_distribution,
                "outcome_distribution": outcome_distribution,
                "product_group_distribution": product_group_distribution,
                "market_distribution": market_distribution,
                "monthly_trend": trend_rows,
                "alert_breakdown": alert_breakdown,
            }

        if resolved == "sales_rep":
            my_opps = [o for o in opps if o.owner_user_id == ctx.user_id]
            my_opp_ids = [o.id for o in my_opps]
            open_nas = (
                list(
                    db.scalars(
                        select(OpportunityNextAction).where(
                            OpportunityNextAction.responsible_user_id == ctx.user_id,
                            OpportunityNextAction.status.in_(
                                [
                                    OpportunityNextActionStatus.NOT_STARTED.value,
                                    OpportunityNextActionStatus.IN_PROGRESS.value,
                                ]
                            ),
                        )
                    ).all()
                )
                if my_opp_ids
                else []
            )
            pending_quots = (
                len(
                    db.scalars(
                        select(OpportunityQuotation.id).where(
                            OpportunityQuotation.opportunity_id.in_(my_opp_ids),
                            OpportunityQuotation.approval_status.in_(
                                [
                                    QuotationStatus.PENDING_DEPT_APPROVAL.value,
                                    QuotationStatus.PENDING_GROUP_REVIEW.value,
                                    QuotationStatus.PENDING_DIRECTOR_APPROVAL.value,
                                ]
                            ),
                        )
                    ).all()
                )
                if my_opp_ids
                else 0
            )
            est_profit = _q4(
                sum(
                    (
                        Decimal(str(o.estimated_profit_usd or 0))
                        for o in my_opps
                        if o.pipeline_stage not in {OpportunityStage.LOST.value}
                    ),
                    Decimal("0.0000"),
                )
            )
            my_orders = [od for od in orders if od.owner_user_id == ctx.user_id]
            my_actual_profit = _q4(
                sum((od.actual_order_profit_usd for od in my_orders), Decimal("0.0000"))
            )
            my_kpi_actual = _q4(
                sum(
                    (od.actual_order_profit_usd for od in my_orders if _is_in_kpi_period(od.confirmation_date)),
                    Decimal("0.0000"),
                )
            )
            my_kpi_target = kpi_targets["sales_reps"].get(ctx.user_id)
            my_kpi_pct = calc_kpi_completion_pct(my_kpi_actual, my_kpi_target)
            sales_charts = _build_charts(my_opps, my_orders, alert_assignee_id=ctx.user_id)
            return {
                "view": "sales_rep",
                "title": "Tổng quan Cơ hội kinh doanh — Nhân viên kinh doanh",
                "kpis": {
                    "total_assigned_opportunities": len(my_opps),
                    "active_opportunities": sum(
                        1 for o in my_opps if o.pipeline_stage not in {"won", "lost"} and not o.is_on_hold
                    ),
                    "on_hold_opportunities": sum(1 for o in my_opps if o.is_on_hold),
                    "open_next_actions": len(open_nas),
                    "overdue_next_actions": sum(1 for n in open_nas if n.due_date < today),
                    "pending_quotations": pending_quots,
                    "estimated_profit_usd": format(est_profit, "f"),
                    "actual_order_profit_usd": format(my_actual_profit, "f"),
                    "kpi_period": kpi_period,
                    "kpi_target_usd": format(my_kpi_target, "f") if my_kpi_target is not None else None,
                    "kpi_actual_usd": format(my_kpi_actual, "f"),
                    "kpi_completion_pct": my_kpi_pct,
                    "won_full_deposit_count": sum(
                        1 for o in my_opps if o.pipeline_stage == "won" and o.won_type == OpportunityWonType.FULL_DEPOSIT.value
                    ),
                    "won_override_count": sum(
                        1 for o in my_opps if o.pipeline_stage == "won" and o.won_type == OpportunityWonType.DIRECTOR_OVERRIDE.value
                    ),
                },
                "pipeline_by_stage": _stage_breakdown(my_opps),
                "charts": sales_charts,
            }

        # Shared summary metrics for Dept Mgr / Group Mgr / Director
        won_full = [
            o for o in opps if o.pipeline_stage == "won" and o.won_type == OpportunityWonType.FULL_DEPOSIT.value
        ]
        won_override = [
            o for o in opps if o.pipeline_stage == "won" and o.won_type == OpportunityWonType.DIRECTOR_OVERRIDE.value
        ]
        lost_list = [o for o in opps if o.pipeline_stage == "lost"]
        total_won = len(won_full) + len(won_override)
        closed_total = total_won + len(lost_list)

        est_rev_total = _q4(
            sum(
                (Decimal(str(o.estimated_revenue_usd or 0)) for o in opps if o.pipeline_stage != "lost"),
                Decimal("0.0000"),
            )
        )
        est_profit_total = _q4(
            sum(
                (Decimal(str(o.estimated_profit_usd or 0)) for o in opps if o.pipeline_stage != "lost"),
                Decimal("0.0000"),
            )
        )
        # Actual Order Profit computed strictly from distinct confirmed export_orders (ZERO double-counting!)
        actual_profit_total = _q4(
            sum((o.actual_order_profit_usd for o in orders), Decimal("0.0000"))
        )

        if resolved == "dept_manager":
            if ctx.department_id is not None:
                dept_ids: set[UUID] | None = {ctx.department_id}
            elif ctx.allowed_department_ids is None:
                dept_ids = None
            else:
                dept_ids = set(ctx.allowed_department_ids)

            if dept_ids is not None and not dept_ids:
                open_alerts = 0
                overdue_nas = 0
            else:
                alert_q = select(OpportunityAlert.id).where(
                    OpportunityAlert.status.in_(OPEN_ALERT_STATUSES)
                )
                na_q = select(OpportunityNextAction.id).where(
                    OpportunityNextAction.status.in_(
                        [
                            OpportunityNextActionStatus.NOT_STARTED.value,
                            OpportunityNextActionStatus.IN_PROGRESS.value,
                        ]
                    ),
                    OpportunityNextAction.due_date < today,
                )
                if dept_ids is not None:
                    alert_q = alert_q.where(OpportunityAlert.department_id.in_(dept_ids))
                    na_q = na_q.where(OpportunityNextAction.department_id.in_(dept_ids))
                open_alerts = len(db.scalars(alert_q).all())
                overdue_nas = len(db.scalars(na_q).all())
            staff_ids = {o.owner_user_id for o in opps if o.owner_user_id is not None} | {
                ord_dto.owner_user_id for ord_dto in orders
            }
            staff_users = (
                {u.id: u.full_name for u in db.scalars(select(User).where(User.id.in_(staff_ids))).all()}
                if staff_ids
                else {}
            )
            staff_perf = []
            for uid in sorted(staff_ids, key=lambda x: staff_users.get(x, "")):
                s_opps = [o for o in opps if o.owner_user_id == uid]
                s_orders = [od for od in orders if od.owner_user_id == uid]
                s_kpi_actual = _q4(
                    sum(
                        (od.actual_order_profit_usd for od in s_orders if _is_in_kpi_period(od.confirmation_date)),
                        Decimal("0.0000"),
                    )
                )
                s_kpi_target = kpi_targets["sales_reps"].get(uid)
                staff_perf.append(
                    {
                        "user_id": str(uid),
                        "full_name": staff_users.get(uid, ""),
                        "total_opportunities": len(s_opps),
                        "won_full_deposit": sum(
                            1 for o in s_opps if o.pipeline_stage == "won" and o.won_type == "full_deposit"
                        ),
                        "won_override": sum(
                            1 for o in s_opps if o.pipeline_stage == "won" and o.won_type == "director_override"
                        ),
                        "lost_count": sum(1 for o in s_opps if o.pipeline_stage == "lost"),
                        "estimated_profit_usd": format(
                            _q4(
                                sum(
                                    (Decimal(str(o.estimated_profit_usd or 0)) for o in s_opps if o.pipeline_stage != "lost"),
                                    Decimal("0.0000"),
                                )
                            ),
                            "f",
                        ),
                        "actual_order_profit_usd": format(
                            _q4(sum((od.actual_order_profit_usd for od in s_orders), Decimal("0.0000"))),
                            "f",
                        ),
                        "kpi_target_usd": format(s_kpi_target, "f") if s_kpi_target is not None else None,
                        "kpi_actual_usd": format(s_kpi_actual, "f"),
                        "kpi_completion_pct": calc_kpi_completion_pct(s_kpi_actual, s_kpi_target),
                    }
                )
            dept_kpi_actual = _q4(
                sum(
                    (od.actual_order_profit_usd for od in orders if _is_in_kpi_period(od.confirmation_date)),
                    Decimal("0.0000"),
                )
            )
            dept_kpi_target: Decimal | None = None
            if dept_ids is not None:
                found_targets = [
                    kpi_targets["departments"][did]
                    for did in dept_ids
                    if did in kpi_targets["departments"]
                ]
                if found_targets:
                    dept_kpi_target = _q4(sum(found_targets, Decimal("0.0000")))
            else:
                dept_kpi_target = kpi_targets["company"]
            dept_charts = _build_charts(opps, orders, alert_dept_ids=dept_ids)
            return {
                "view": "dept_manager",
                "title": "Tổng quan Cơ hội kinh doanh — Trưởng phòng kinh doanh",
                "kpis": {
                    "total_opportunities": len(opps),
                    "estimated_revenue_usd": format(est_rev_total, "f"),
                    "estimated_profit_usd": format(est_profit_total, "f"),
                    "actual_order_profit_usd": format(actual_profit_total, "f"),
                    "kpi_period": kpi_period,
                    "kpi_target_usd": format(dept_kpi_target, "f") if dept_kpi_target is not None else None,
                    "kpi_actual_usd": format(dept_kpi_actual, "f"),
                    "kpi_completion_pct": calc_kpi_completion_pct(dept_kpi_actual, dept_kpi_target),
                    "won_full_deposit_count": len(won_full),
                    "won_override_count": len(won_override),
                    "lost_count": len(lost_list),
                    "conversion_rate_pct": _pct(total_won, closed_total),
                    "open_alerts": open_alerts,
                    "overdue_next_actions": overdue_nas,
                },
                "pipeline_by_stage": _stage_breakdown(opps),
                "staff_performance": staff_perf,
                "charts": dept_charts,
            }

        # Department comparison (shared by Group Manager & Director — dynamically compares active departments)
        depts = list(
            db.scalars(
                select(Department)
                .where(Department.is_active.is_(True))
                .order_by(Department.code.asc())
            ).all()
        )
        groups = {g.id: g for g in db.scalars(select(SalesGroup)).all()}
        if ctx.allowed_department_ids is not None:
            depts = [d for d in depts if d.id in ctx.allowed_department_ids]

        dept_comparison = []
        for d in depts:
            d_opps = [o for o in opps if o.department_id == d.id]
            d_orders = [od for od in orders if od.department_id == d.id]
            d_won_full = sum(
                1 for o in d_opps if o.pipeline_stage == "won" and o.won_type == "full_deposit"
            )
            d_won_ov = sum(
                1 for o in d_opps if o.pipeline_stage == "won" and o.won_type == "director_override"
            )
            d_lost = sum(1 for o in d_opps if o.pipeline_stage == "lost")
            d_kpi_actual = _q4(
                sum(
                    (od.actual_order_profit_usd for od in d_orders if _is_in_kpi_period(od.confirmation_date)),
                    Decimal("0.0000"),
                )
            )
            d_kpi_target = kpi_targets["departments"].get(d.id)
            dept_comparison.append(
                {
                    "department_id": str(d.id),
                    "department_code": d.code,
                    "department_name": d.name,
                    "group_code": groups[d.group_id].code if d.group_id in groups else "",
                    "group_name": groups[d.group_id].name if d.group_id in groups else "",
                    "total_opportunities": len(d_opps),
                    "won_full_deposit": d_won_full,
                    "won_override": d_won_ov,
                    "lost_count": d_lost,
                    "conversion_rate_pct": _pct(d_won_full + d_won_ov, d_won_full + d_won_ov + d_lost),
                    "estimated_revenue_usd": format(
                        _q4(
                            sum(
                                (Decimal(str(o.estimated_revenue_usd or 0)) for o in d_opps if o.pipeline_stage != "lost"),
                                Decimal("0.0000"),
                            )
                        ),
                        "f",
                    ),
                    "estimated_profit_usd": format(
                        _q4(
                            sum(
                                (Decimal(str(o.estimated_profit_usd or 0)) for o in d_opps if o.pipeline_stage != "lost"),
                                Decimal("0.0000"),
                            )
                        ),
                        "f",
                    ),
                    "actual_order_profit_usd": format(
                        _q4(sum((od.actual_order_profit_usd for od in d_orders), Decimal("0.0000"))),
                        "f",
                    ),
                    "kpi_target_usd": format(d_kpi_target, "f") if d_kpi_target is not None else None,
                    "kpi_actual_usd": format(d_kpi_actual, "f"),
                    "kpi_completion_pct": calc_kpi_completion_pct(d_kpi_actual, d_kpi_target),
                }
            )

        if resolved == "group_manager":
            grp_dept_ids = {d.id for d in depts}
            grp_kpi_actual = _q4(
                sum(
                    (od.actual_order_profit_usd for od in orders if _is_in_kpi_period(od.confirmation_date)),
                    Decimal("0.0000"),
                )
            )
            target_gids = (
                [ctx.group_id] if ctx.group_id is not None else sorted({d.group_id for d in depts})
            )
            grp_targets_found = [
                kpi_targets["groups"][gid]
                for gid in target_gids
                if gid in kpi_targets["groups"]
            ]
            grp_kpi_target = (
                _q4(sum(grp_targets_found, Decimal("0.0000"))) if grp_targets_found else None
            )
            grp_charts = _build_charts(opps, orders, alert_dept_ids=grp_dept_ids)
            return {
                "view": "group_manager",
                "title": "Tổng quan Cơ hội kinh doanh — Trưởng nhóm kinh doanh",
                "kpis": {
                    "total_opportunities": len(opps),
                    "estimated_revenue_usd": format(est_rev_total, "f"),
                    "estimated_profit_usd": format(est_profit_total, "f"),
                    "actual_order_profit_usd": format(actual_profit_total, "f"),
                    "kpi_period": kpi_period,
                    "kpi_target_usd": format(grp_kpi_target, "f") if grp_kpi_target is not None else None,
                    "kpi_actual_usd": format(grp_kpi_actual, "f"),
                    "kpi_completion_pct": calc_kpi_completion_pct(grp_kpi_actual, grp_kpi_target),
                    "won_full_deposit_count": len(won_full),
                    "won_override_count": len(won_override),
                    "lost_count": len(lost_list),
                    "conversion_rate_pct": _pct(total_won, closed_total),
                },
                "pipeline_by_stage": _stage_breakdown(opps),
                "department_comparison": dept_comparison,
                "charts": grp_charts,
            }

        # Director: Company-wide + Group A vs Group B + 6-month Growth Trend
        group_comparison = []
        for g in sorted(groups.values(), key=lambda x: x.code):
            g_depts = {d.id for d in depts if d.group_id == g.id}
            g_opps = [o for o in opps if o.department_id in g_depts]
            g_orders = [od for od in orders if od.department_id in g_depts]
            g_wf = sum(1 for o in g_opps if o.pipeline_stage == "won" and o.won_type == "full_deposit")
            g_wo = sum(1 for o in g_opps if o.pipeline_stage == "won" and o.won_type == "director_override")
            g_lost = sum(1 for o in g_opps if o.pipeline_stage == "lost")
            g_kpi_actual = _q4(
                sum(
                    (od.actual_order_profit_usd for od in g_orders if _is_in_kpi_period(od.confirmation_date)),
                    Decimal("0.0000"),
                )
            )
            g_kpi_target = kpi_targets["groups"].get(g.id)
            group_comparison.append(
                {
                    "group_id": str(g.id),
                    "group_code": g.code,
                    "group_name": g.name,
                    "department_count": len(g_depts),
                    "total_opportunities": len(g_opps),
                    "won_full_deposit": g_wf,
                    "won_override": g_wo,
                    "lost_count": g_lost,
                    "conversion_rate_pct": _pct(g_wf + g_wo, g_wf + g_wo + g_lost),
                    "estimated_revenue_usd": format(
                        _q4(
                            sum(
                                (Decimal(str(o.estimated_revenue_usd or 0)) for o in g_opps if o.pipeline_stage != "lost"),
                                Decimal("0.0000"),
                            )
                        ),
                        "f",
                    ),
                    "estimated_profit_usd": format(
                        _q4(
                            sum(
                                (Decimal(str(o.estimated_profit_usd or 0)) for o in g_opps if o.pipeline_stage != "lost"),
                                Decimal("0.0000"),
                            )
                        ),
                        "f",
                    ),
                    "actual_order_profit_usd": format(
                        _q4(sum((od.actual_order_profit_usd for od in g_orders), Decimal("0.0000"))),
                        "f",
                    ),
                    "kpi_target_usd": format(g_kpi_target, "f") if g_kpi_target is not None else None,
                    "kpi_actual_usd": format(g_kpi_actual, "f"),
                    "kpi_completion_pct": calc_kpi_completion_pct(g_kpi_actual, g_kpi_target),
                }
            )

        dir_kpi_actual = _q4(
            sum(
                (od.actual_order_profit_usd for od in orders if _is_in_kpi_period(od.confirmation_date)),
                Decimal("0.0000"),
            )
        )
        dir_kpi_target = kpi_targets["company"]
        dir_charts = _build_charts(opps, orders, alert_dept_ids=None)
        monthly_trend = dir_charts["monthly_trend"]

        return {
            "view": "director",
            "title": "Tổng quan Cơ hội kinh doanh — Ban Giám đốc (Toàn công ty)",
            "kpis": {
                "total_opportunities": len(opps),
                "estimated_revenue_usd": format(est_rev_total, "f"),
                "estimated_profit_usd": format(est_profit_total, "f"),
                "actual_order_profit_usd": format(actual_profit_total, "f"),
                "kpi_period": kpi_period,
                "kpi_target_usd": format(dir_kpi_target, "f") if dir_kpi_target is not None else None,
                "kpi_actual_usd": format(dir_kpi_actual, "f"),
                "kpi_completion_pct": calc_kpi_completion_pct(dir_kpi_actual, dir_kpi_target),
                "won_full_deposit_count": len(won_full),
                "won_override_count": len(won_override),
                "lost_count": len(lost_list),
                "conversion_rate_pct": _pct(total_won, closed_total),
            },
            "pipeline_by_stage": _stage_breakdown(opps),
            "group_comparison": group_comparison,
            "department_comparison": dept_comparison,
            "monthly_trend": monthly_trend,
            "charts": dir_charts,
        }

    # ---------------- 6 Management Metric Groups & 12 Filters (Sections 41-42) ----------------

    @classmethod
    def get_report(
        cls,
        db: Session,
        ctx: AccessContext,
        metric_group: str,
        params: PeriodFilterParams,
        *,
        group_id: UUID | None = None,
        department_id: UUID | None = None,
        owner_user_id: UUID | None = None,
        buyer_id: UUID | None = None,
        country_code: str | None = None,
        product_group_id: UUID | None = None,
        pipeline_stage: str | None = None,
        priority: str | None = None,
        outcome_status: str | None = None,
        estimated_profit_min: Decimal | None = None,
        estimated_profit_max: Decimal | None = None,
        actual_order_profit_min: Decimal | None = None,
        actual_order_profit_max: Decimal | None = None,
    ) -> dict[str, Any]:
        OpportunityService.ensure_business_read_allowed(ctx)
        if metric_group not in METRIC_GROUPS:
            raise ValidationAppError("INVALID_METRIC_GROUP", f"Nhóm chỉ số '{metric_group}' không hợp lệ.")

        if ctx.role == UserRole.DIRECTOR_ASSISTANT:
            ok_rep, rep_scope = ctx.allowed_departments_for_report(metric_group, require_export=False)
            if not ok_rep:
                raise ForbiddenError("FORBIDDEN_REPORT_TYPE", "Quyết định ủy quyền không bao gồm nhóm báo cáo này.")
        else:
            rep_scope = ctx.allowed_department_ids

        # Resolve filtered department_ids
        dept_filter: frozenset[UUID] | None = rep_scope
        if group_id is not None:
            g_depts = set(
                db.scalars(select(Department.id).where(Department.group_id == group_id)).all()
            )
            dept_filter = frozenset(g_depts) if dept_filter is None else frozenset(dept_filter & g_depts)
        if department_id is not None:
            dept_filter = (
                frozenset({department_id})
                if (dept_filter is None or department_id in dept_filter)
                else frozenset()
            )

        stmt = OpportunityService.apply_visibility_scope(
            select(Opportunity).options(selectinload(Opportunity.line_items)), ctx
        )
        if dept_filter is not None:
            if not dept_filter:
                stmt = stmt.where(Opportunity.id.is_(None))
            else:
                stmt = stmt.where(Opportunity.department_id.in_(dept_filter))
        if owner_user_id is not None:
            stmt = stmt.where(Opportunity.owner_user_id == owner_user_id)
        if buyer_id is not None:
            stmt = stmt.where(Opportunity.buyer_id == buyer_id)
        if country_code:
            stmt = stmt.where(Opportunity.destination_country_code == country_code.strip().upper())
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
        if outcome_status == "won_full_deposit":
            stmt = stmt.where(
                Opportunity.pipeline_stage == "won",
                Opportunity.won_type == OpportunityWonType.FULL_DEPOSIT.value,
            )
        elif outcome_status == "won_director_override":
            stmt = stmt.where(
                Opportunity.pipeline_stage == "won",
                Opportunity.won_type == OpportunityWonType.DIRECTOR_OVERRIDE.value,
            )
        elif outcome_status == "lost":
            stmt = stmt.where(Opportunity.pipeline_stage == "lost")
        elif outcome_status == "on_hold":
            stmt = stmt.where(Opportunity.is_on_hold.is_(True))
        elif outcome_status == "active":
            stmt = stmt.where(
                Opportunity.pipeline_stage.not_in(["won", "lost"]),
                Opportunity.is_on_hold.is_(False),
            )
        if estimated_profit_min is not None:
            stmt = stmt.where(Opportunity.estimated_profit_usd >= estimated_profit_min)
        if estimated_profit_max is not None:
            stmt = stmt.where(Opportunity.estimated_profit_usd <= estimated_profit_max)

        all_opps = list(db.scalars(stmt).all())
        if actual_order_profit_min is not None or actual_order_profit_max is not None:
            opp_alloc_map: dict[UUID, Decimal] = {}
            for lk in db.scalars(
                select(OpportunityOrderLink).where(
                    OpportunityOrderLink.opportunity_id.in_([o.id for o in all_opps]),
                    OpportunityOrderLink.is_active.is_(True),
                )
            ).all() if all_opps else []:
                opp_alloc_map[lk.opportunity_id] = _q4(
                    opp_alloc_map.get(lk.opportunity_id, Decimal("0.0000"))
                    + Decimal(str(lk.allocated_profit_usd))
                )
            filtered_opps = []
            for o in all_opps:
                ap = opp_alloc_map.get(o.id, Decimal("0.0000"))
                if actual_order_profit_min is not None and ap < actual_order_profit_min:
                    continue
                if actual_order_profit_max is not None and ap > actual_order_profit_max:
                    continue
                filtered_opps.append(o)
            all_opps = filtered_opps

        win = params.resolve_utc_window()

        def _in_win(dt: datetime, start: datetime, end: datetime) -> bool:
            u = _as_utc(dt)
            return start <= u < end

        curr_opps = [o for o in all_opps if _in_win(o.created_at, win.start_utc, win.end_utc)]
        prev_opps = (
            [o for o in all_opps if _in_win(o.created_at, win.prev_start_utc, win.prev_end_utc)]
            if (win.prev_start_utc and win.prev_end_utc)
            else None
        )

        # Distinct confirmed Export Orders in period (ZERO double-counting!)
        curr_orders = ExportOrderPublicService.list_confirmed_orders_in_scope(
            db,
            ctx,
            department_ids=dept_filter,
            owner_user_id=owner_user_id,
            buyer_id=buyer_id,
            product_group_id=product_group_id,
            date_from=win.start_utc.date(),
            date_to=win.end_utc.date(),
        )
        prev_orders = (
            ExportOrderPublicService.list_confirmed_orders_in_scope(
                db,
                ctx,
                department_ids=dept_filter,
                owner_user_id=owner_user_id,
                buyer_id=buyer_id,
                product_group_id=product_group_id,
                date_from=win.prev_start_utc.date(),
                date_to=win.prev_end_utc.date(),
            )
            if (win.prev_start_utc and win.prev_end_utc)
            else None
        )

        # Apply actual_order_profit min/max filter to orders too if set
        if actual_order_profit_min is not None:
            curr_orders = [o for o in curr_orders if o.actual_order_profit_usd >= actual_order_profit_min]
            if prev_orders is not None:
                prev_orders = [o for o in prev_orders if o.actual_order_profit_usd >= actual_order_profit_min]
        if actual_order_profit_max is not None:
            curr_orders = [o for o in curr_orders if o.actual_order_profit_usd <= actual_order_profit_max]
            if prev_orders is not None:
                prev_orders = [o for o in prev_orders if o.actual_order_profit_usd <= actual_order_profit_max]

        base: dict[str, Any] = {
            "metric_group": metric_group,
            "period": params.period,
            "window": {
                "start_utc": win.start_utc.isoformat().replace("+00:00", "Z"),
                "end_utc": win.end_utc.isoformat().replace("+00:00", "Z"),
                "prev_start_utc": (
                    win.prev_start_utc.isoformat().replace("+00:00", "Z")
                    if win.prev_start_utc
                    else None
                ),
                "prev_end_utc": (
                    win.prev_end_utc.isoformat().replace("+00:00", "Z")
                    if win.prev_end_utc
                    else None
                ),
            },
            "currency_code": "USD",
            "note": "Các chỉ số phục vụ quản trị & đánh giá, chưa tự động chuyển thành KPI tính thưởng (Mục 42).",
        }

        if metric_group == "new_opportunities":
            depts = {d.id: d.code for d in db.scalars(select(Department)).all()}
            by_dept = Counter(depts.get(o.department_id, "") for o in curr_opps)
            base["summary"] = {
                "new_opportunities": _calc_int_delta(
                    len(curr_opps), len(prev_opps) if prev_opps is not None else None
                ),
                "total_in_scope": len(all_opps),
            }
            base["rows"] = [
                {"department_code": k, "new_opportunities": v}
                for k, v in sorted(by_dept.items())
            ]
            return base

        if metric_group == "pipeline_by_stage":
            cnt = Counter(o.pipeline_stage for o in all_opps)
            base["summary"] = {
                "total_opportunities": len(all_opps),
                "on_hold_count": sum(1 for o in all_opps if o.is_on_hold),
            }
            base["rows"] = [
                {
                    "pipeline_stage": st,
                    "label": STAGE_LABELS[st],
                    "count": cnt.get(st, 0),
                    "estimated_revenue_usd": format(
                        _q4(
                            sum(
                                (Decimal(str(o.estimated_revenue_usd or 0)) for o in all_opps if o.pipeline_stage == st),
                                Decimal("0.0000"),
                            )
                        ),
                        "f",
                    ),
                    "estimated_profit_usd": format(
                        _q4(
                            sum(
                                (Decimal(str(o.estimated_profit_usd or 0)) for o in all_opps if o.pipeline_stage == st),
                                Decimal("0.0000"),
                            )
                        ),
                        "f",
                    ),
                }
                for st in STAGE_LABELS
            ]
            return base

        if metric_group == "actual_conversion_rate":
            def _conv(subset: list[Opportunity]) -> dict[str, Any]:
                wf = sum(1 for o in subset if o.pipeline_stage == "won" and o.won_type == "full_deposit")
                wo = sum(1 for o in subset if o.pipeline_stage == "won" and o.won_type == "director_override")
                lo = sum(1 for o in subset if o.pipeline_stage == "lost")
                tot_w = wf + wo
                return {
                    "total_created": len(subset),
                    "won_full_deposit": wf,
                    "won_director_override": wo,
                    "won_total": tot_w,
                    "lost_total": lo,
                    "conversion_closed_pct": _pct(tot_w, tot_w + lo),
                    "conversion_full_deposit_pct": _pct(wf, tot_w + lo),
                }

            base["summary"] = {
                "current": _conv(curr_opps),
                "previous": _conv(prev_opps) if prev_opps is not None else None,
            }
            base["rows"] = [
                {"category": "Won đủ Deposit", "count": base["summary"]["current"]["won_full_deposit"]},
                {"category": "Won ngoại lệ (Director Override)", "count": base["summary"]["current"]["won_director_override"]},
                {"category": "Lost", "count": base["summary"]["current"]["lost_total"]},
            ]
            return base

        if metric_group == "estimated_revenue":
            c_rev = _q4(
                sum(
                    (Decimal(str(o.estimated_revenue_usd or 0)) for o in curr_opps if o.pipeline_stage != "lost"),
                    Decimal("0.0000"),
                )
            )
            p_rev = (
                _q4(
                    sum(
                        (Decimal(str(o.estimated_revenue_usd or 0)) for o in prev_opps if o.pipeline_stage != "lost"),
                        Decimal("0.0000"),
                    )
                )
                if prev_opps is not None
                else None
            )
            base["summary"] = {"estimated_revenue_usd": _calc_decimal_delta(c_rev, p_rev)}
            depts = {d.id: d.code for d in db.scalars(select(Department)).all()}
            by_dept: dict[str, Decimal] = {}
            for o in curr_opps:
                if o.pipeline_stage == "lost":
                    continue
                dk = depts.get(o.department_id, "")
                by_dept[dk] = _q4(by_dept.get(dk, Decimal("0.0000")) + Decimal(str(o.estimated_revenue_usd or 0)))
            base["rows"] = [
                {"department_code": k, "estimated_revenue_usd": format(v, "f")}
                for k, v in sorted(by_dept.items())
            ]
            return base

        if metric_group == "profit_comparison":
            # Strictly separates Estimated Profit vs Actual Order Profit (distinct orders -> zero double-counting!)
            c_est = _q4(
                sum(
                    (Decimal(str(o.estimated_profit_usd or 0)) for o in curr_opps if o.pipeline_stage != "lost"),
                    Decimal("0.0000"),
                )
            )
            p_est = (
                _q4(
                    sum(
                        (Decimal(str(o.estimated_profit_usd or 0)) for o in prev_opps if o.pipeline_stage != "lost"),
                        Decimal("0.0000"),
                    )
                )
                if prev_opps is not None
                else None
            )
            c_act = _q4(sum((od.actual_order_profit_usd for od in curr_orders), Decimal("0.0000")))
            p_act = (
                _q4(sum((od.actual_order_profit_usd for od in prev_orders), Decimal("0.0000")))
                if prev_orders is not None
                else None
            )
            depts = {d.id: d.code for d in db.scalars(select(Department)).all()}
            dept_keys = sorted(
                {depts.get(o.department_id, "") for o in curr_opps}
                | {depts.get(od.department_id, "") for od in curr_orders}
            )
            rows = []
            for dk in dept_keys:
                d_est = _q4(
                    sum(
                        (
                            Decimal(str(o.estimated_profit_usd or 0))
                            for o in curr_opps
                            if depts.get(o.department_id, "") == dk and o.pipeline_stage != "lost"
                        ),
                        Decimal("0.0000"),
                    )
                )
                d_act = _q4(
                    sum(
                        (
                            od.actual_order_profit_usd
                            for od in curr_orders
                            if depts.get(od.department_id, "") == dk
                        ),
                        Decimal("0.0000"),
                    )
                )
                rows.append(
                    {
                        "department_code": dk,
                        "estimated_profit_usd": format(d_est, "f"),
                        "actual_order_profit_usd": format(d_act, "f"),
                        "variance_usd": format(_q4(d_act - d_est), "f"),
                    }
                )
            base["summary"] = {
                "estimated_profit_usd": _calc_decimal_delta(c_est, p_est),
                "actual_order_profit_usd": _calc_decimal_delta(c_act, p_act),
                "confirmed_order_count": len(curr_orders),
            }
            base["rows"] = rows
            return base

        # engagement_and_next_actions
        opp_ids = [o.id for o in all_opps]
        nas = (
            list(
                db.scalars(
                    select(OpportunityNextAction).where(
                        OpportunityNextAction.opportunity_id.in_(opp_ids)
                    )
                ).all()
            )
            if opp_ids
            else []
        )
        today = business_today()
        completed = [n for n in nas if n.status == OpportunityNextActionStatus.COMPLETED.value]
        on_time = [
            n
            for n in completed
            if n.completed_at is not None and business_today(n.completed_at) <= n.due_date
        ]
        overdue_open = [
            n
            for n in nas
            if n.status in {OpportunityNextActionStatus.NOT_STARTED.value, OpportunityNextActionStatus.IN_PROGRESS.value}
            and n.due_date < today
        ]
        with_substantive = sum(1 for o in all_opps if o.last_substantive_activity_at is not None)
        base["summary"] = {
            "total_opportunities": len(all_opps),
            "with_substantive_activity": with_substantive,
            "total_next_actions": len(nas),
            "completed_next_actions": len(completed),
            "completed_on_time": len(on_time),
            "on_time_rate_pct": _pct(len(on_time), len(completed)),
            "overdue_open_next_actions": len(overdue_open),
        }
        base["rows"] = [
            {"metric": "Cơ hội có tương tác thực chất", "value": with_substantive},
            {"metric": "Next Action hoàn thành đúng hạn", "value": len(on_time)},
            {"metric": "Next Action quá hạn đang mở", "value": len(overdue_open)},
        ]
        return base

    # ---------------- Exports (Excel & PDF with ExportLog & AuditLog; Section 43) ----------------

    @classmethod
    def export_opportunities_excel_with_count(
        cls, db: Session, ctx: AccessContext
    ) -> tuple[bytes, UUID, int]:
        cls.ensure_can_export_opportunity_excel(db, ctx)
        opps = list(
            db.scalars(
                OpportunityService.apply_visibility_scope(select(Opportunity), ctx).order_by(
                    Opportunity.created_at.desc()
                )
            ).all()
        )
        buyer_map = BuyerPublicService.get_buyers_batch(db, [o.buyer_id for o in opps], ctx)
        depts = {d.id: d.code for d in db.scalars(select(Department)).all()}
        users = {u.id: u.full_name for u in db.scalars(select(User)).all()}

        wb = Workbook()
        ws = wb.active
        assert ws is not None
        ws.title = "Opportunities"
        headers = [
            "Opportunity Code",
            "Opportunity Name",
            "Phòng",
            "Buyer Code",
            "Buyer",
            "Nhân viên phụ trách",
            "Pipeline Stage",
            "On Hold",
            "Won Type",
            "Priority",
            "Estimated Revenue (USD)",
            "Estimated Purchasing (USD)",
            "Estimated Export Cost (USD)",
            "Estimated Profit (USD)",
        ]
        ws.append(sanitize_excel_row(headers))
        for o in opps:
            b = buyer_map.get(o.buyer_id)
            row = [
                o.opportunity_code,
                o.opportunity_name,
                depts.get(o.department_id, ""),
                b.buyer_code if b else "",
                b.display_name if b else "",
                users.get(o.owner_user_id, "") if o.owner_user_id else "",
                STAGE_LABELS.get(o.pipeline_stage, o.pipeline_stage),
                "Có" if o.is_on_hold else "Không",
                o.won_type or "",
                o.priority or "",
                format(o.estimated_revenue_usd, "f") if o.estimated_revenue_usd is not None else "",
                format(o.estimated_purchasing_cost_usd, "f") if o.estimated_purchasing_cost_usd is not None else "",
                format(o.estimated_export_cost_usd, "f"),
                format(o.estimated_profit_usd, "f") if o.estimated_profit_usd is not None else "Chưa đủ cơ sở",
            ]
            ws.append(sanitize_excel_row(row))

        buf = BytesIO()
        wb.save(buf)
        xlsx_bytes = buf.getvalue()

        log_id = BuyerPublicService.record_export_log(
            db,
            ctx=ctx,
            export_kind="opportunity_data",
            report_type="opportunity_list",
            file_format="xlsx",
            scope_summary={
                "role": ctx.role.value,
                "data_scope": ctx.data_scope_label,
                "row_count": len(opps),
            },
            row_count=len(opps),
        )
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=ctx.department_id,
            module_name="02-opportunity",
            entity_type="opportunity_export",
            entity_id=log_id,
            action="opportunity.exported_excel",
            after_data={"row_count": len(opps), "file_format": "xlsx"},
        )
        db.commit()
        return xlsx_bytes, log_id, len(opps)

    @classmethod
    def export_opportunities_excel(
        cls, db: Session, ctx: AccessContext
    ) -> tuple[bytes, UUID]:
        xlsx_bytes, log_id, _ = cls.export_opportunities_excel_with_count(db, ctx)
        return xlsx_bytes, log_id

    @classmethod
    def export_report_with_count(
        cls,
        db: Session,
        ctx: AccessContext,
        metric_group: str,
        file_format: str,
        params: PeriodFilterParams,
        **filters: Any,
    ) -> tuple[bytes, UUID, int]:
        cls.ensure_can_export_reports(db, ctx)
        fmt = file_format.strip().lower()
        if fmt not in {"xlsx", "pdf"}:
            raise ValidationAppError("INVALID_FORMAT", "Chỉ hỗ trợ xuất định dạng xlsx hoặc pdf.")
        data = cls.get_report(db, ctx, metric_group, params, **filters)
        rows: list[dict[str, Any]] = list(data.get("rows") or [])

        if fmt == "xlsx":
            wb = Workbook()
            ws = wb.active
            assert ws is not None
            ws.title = metric_group[:31]
            if rows:
                cols = list(rows[0].keys())
                ws.append(sanitize_excel_row(cols))
                for r in rows:
                    ws.append(sanitize_excel_row([str(r.get(c, "")) for c in cols]))
            else:
                ws.append(["Không có dữ liệu trong kỳ lọc"])
            buf = BytesIO()
            wb.save(buf)
            content = buf.getvalue()
        else:
            reg_font, bold_font = get_unicode_pdf_fonts()
            buf = BytesIO()
            doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=30, rightMargin=30, topMargin=30, bottomMargin=30)
            styles = getSampleStyleSheet()
            t_style = ParagraphStyle("RT", parent=styles["Title"], fontName=bold_font, fontSize=14)
            n_style = ParagraphStyle("RN", parent=styles["Normal"], fontName=reg_font, fontSize=9)
            b_style = ParagraphStyle("RB", parent=styles["Normal"], fontName=bold_font, fontSize=9)
            elems = [
                Paragraph(f"BÁO CÁO QUẢN TRỊ OPPORTUNITY — {xml_escape(metric_group.upper())}", t_style),
                Spacer(1, 6),
                Paragraph(f"Kỳ báo cáo: {xml_escape(params.period)} | Đồng tiền chuẩn: USD", n_style),
                Spacer(1, 10),
            ]
            if rows:
                cols = list(rows[0].keys())
                tbl_data = [[Paragraph(f"<b>{xml_escape(str(c))}</b>", b_style) for c in cols]]
                for r in rows:
                    tbl_data.append([Paragraph(xml_escape(str(r.get(c, ""))), n_style) for c in cols])
                tbl = Table(tbl_data)
                tbl.setStyle(
                    TableStyle(
                        [
                            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e3a5f")),
                            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                            ("TOPPADDING", (0, 0), (-1, -1), 4),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                        ]
                    )
                )
                elems.append(tbl)
            else:
                elems.append(Paragraph("Không có dữ liệu trong kỳ lọc.", n_style))
            doc.build(elems)
            content = buf.getvalue()

        log_id = BuyerPublicService.record_export_log(
            db,
            ctx=ctx,
            export_kind="opportunity_report",
            report_type=metric_group,
            file_format=fmt,
            scope_summary={"role": ctx.role.value, "period": params.period, "metric_group": metric_group},
            row_count=len(rows),
        )
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=ctx.department_id,
            module_name="02-opportunity",
            entity_type="opportunity_report_export",
            entity_id=log_id,
            action=f"opportunity_report.exported_{fmt}",
            after_data={"metric_group": metric_group, "row_count": len(rows)},
        )
        db.commit()
        return content, log_id, len(rows)

    @classmethod
    def export_report(
        cls,
        db: Session,
        ctx: AccessContext,
        metric_group: str,
        file_format: str,
        params: PeriodFilterParams,
        **filters: Any,
    ) -> tuple[bytes, UUID]:
        content, log_id, _ = cls.export_report_with_count(
            db, ctx, metric_group, file_format, params, **filters
        )
        return content, log_id
