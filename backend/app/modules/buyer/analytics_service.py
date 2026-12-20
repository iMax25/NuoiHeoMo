"""Phase 6: 4 Role Dashboards (Section XVIII) & 6 Report Groups with Excel/PDF Export (Section XIX)."""

from collections import Counter
from datetime import UTC, datetime, timedelta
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
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.excel_utils import sanitize_excel_row
from app.core.exceptions import ForbiddenError, ValidationAppError
from app.core.pdf_utils import get_unicode_pdf_fonts
from app.core.schemas import PeriodFilterParams
from app.core.timezone import business_now, business_today
from app.modules.buyer.alerts_service import OPEN_ALERT_STATUSES, _get_int_setting
from app.modules.buyer.models import (
    Alert,
    Buyer,
    BuyerActivity,
    BuyerAssignmentHistory,
    BuyerDuplicateFlag,
    BuyerNextAction,
    BuyerPotentialProposal,
    BuyerProductInterest,
    BuyerStatusRequest,
    ExportLog,
)
from app.modules.buyer.ports import (
    compute_lifecycle_stage,
    get_opportunity_read_port,
    get_order_history_read_port,
)
from app.modules.buyer.service import BuyerService
from app.shared.audit import AuditService
from app.shared.auth.context import AccessContext, _as_utc
from app.shared.enums import InteractionQuality, LifecycleStage, UserRole
from app.shared.models import (
    BuyerSourceCatalog,
    Country,
    Department,
    MarketRegion,
    ProductGroup,
    RoleExportPolicy,
    SalesGroup,
    User,
)

REPORT_TYPES = {
    "buyer_database",
    "buyer_development",
    "buyer_ownership",
    "buyer_potential",
    "customer_retention",
    "buyer_performance",
}


def _calc_delta(current: int, previous: int | None) -> dict[str, Any]:
    if previous is None:
        return {"current": current, "previous": None, "delta": None, "delta_pct": None}
    delta = current - previous
    if previous == 0:
        pct = "100.00" if current > 0 else "0.00"
    else:
        pct = format((Decimal(delta) * Decimal("100")) / Decimal(previous), ".2f")
    return {"current": current, "previous": previous, "delta": delta, "delta_pct": pct}


class BuyerAnalyticsService:
    # ---------------- 4 Role Dashboards (Section XVIII) ----------------

    @staticmethod
    def _build_dashboard_charts(
        db: Session, buyers: list[Buyer], now: datetime
    ) -> dict[str, Any]:
        status_defs = [
            ("newly_recorded", "Mới ghi nhận"),
            ("approaching", "Đang tiếp cận"),
            ("developing_relationship", "Đang phát triển quan hệ"),
            ("has_opportunity", "Có cơ hội kinh doanh"),
            ("paused", "Tạm ngưng theo đuổi"),
            ("stopped", "Ngừng khai thác"),
        ]
        status_counter = Counter(b.status for b in buyers)
        status_distribution = [
            {"key": key, "label": label, "value": status_counter.get(key, 0)}
            for key, label in status_defs
        ]

        potential_defs = [
            ("A", "Tiềm năng A (Cao)"),
            ("B", "Tiềm năng B (Trung bình)"),
            ("C", "Tiềm năng C (Thấp)"),
            ("unclassified", "Chưa phân loại"),
        ]
        potential_counter = Counter(b.potential_level or "unclassified" for b in buyers)
        potential_distribution = [
            {"key": key, "label": label, "value": potential_counter.get(key, 0)}
            for key, label in potential_defs
        ]

        source_labels = {
            s.code: s.name for s in db.scalars(select(BuyerSourceCatalog)).all()
        }
        source_counter = Counter(b.buyer_source for b in buyers)
        source_distribution = [
            {
                "key": key,
                "label": source_labels.get(key, key.replace("_", " ").title()),
                "value": count,
            }
            for key, count in source_counter.most_common(8)
        ]

        regions = {r.id: r for r in db.scalars(select(MarketRegion)).all()}
        market_counter = Counter(b.market_region_id for b in buyers)
        market_distribution = [
            {
                "key": regions[rid].code if rid in regions else str(rid),
                "label": regions[rid].name if rid in regions else "Khác",
                "value": count,
            }
            for rid, count in market_counter.most_common(8)
        ]

        # Last 6 calendar months trend (Asia/Ho_Chi_Minh UTC+7)
        now_biz = business_now(now)
        month_keys: list[tuple[int, int]] = []
        y, m = now_biz.year, now_biz.month
        for _ in range(6):
            month_keys.append((y, m))
            m -= 1
            if m == 0:
                m = 12
                y -= 1
        month_keys.reverse()

        created_by_month: Counter[tuple[int, int]] = Counter()
        substantive_by_month: Counter[tuple[int, int]] = Counter()
        for b in buyers:
            c_at = business_now(_as_utc(b.created_at))
            created_by_month[(c_at.year, c_at.month)] += 1
            if b.last_substantive_interaction_at is not None:
                s_at = business_now(_as_utc(b.last_substantive_interaction_at))
                substantive_by_month[(s_at.year, s_at.month)] += 1

        monthly_trend = [
            {
                "month": f"{mo:02d}/{yr}",
                "new_buyers": created_by_month.get((yr, mo), 0),
                "substantive_buyers": substantive_by_month.get((yr, mo), 0),
            }
            for yr, mo in month_keys
        ]

        return {
            "status_distribution": status_distribution,
            "potential_distribution": potential_distribution,
            "source_distribution": source_distribution,
            "market_distribution": market_distribution,
            "monthly_trend": monthly_trend,
        }

    @classmethod
    def get_dashboard(
        cls, db: Session, ctx: AccessContext, role_view: str
    ) -> dict[str, Any]:
        BuyerService._ensure_business_read_allowed(ctx)

        resolved_view = role_view
        if resolved_view == "auto":
            if ctx.role == UserRole.DIRECTOR_ASSISTANT:
                resolved_view = (
                    "director" if ctx.allowed_department_ids is None else "dept_manager"
                )
            else:
                resolved_view = ctx.role.value

        # Enforce role hierarchy on dashboard views
        if resolved_view == "director" and not (
            ctx.role == UserRole.DIRECTOR
            or (ctx.role == UserRole.DIRECTOR_ASSISTANT and ctx.allowed_department_ids is None)
        ):
            raise ForbiddenError("FORBIDDEN_DASHBOARD_VIEW", "Chỉ Giám đốc (hoặc Trợ lý được ủy quyền toàn công ty) xem được Dashboard toàn công ty.")
        if resolved_view == "group_manager":
            has_group_scope = (
                ctx.role in {UserRole.GROUP_MANAGER, UserRole.DIRECTOR}
                or (
                    ctx.role == UserRole.DIRECTOR_ASSISTANT
                    and (
                        ctx.allowed_department_ids is None
                        or any(d.scope_type.value == "groups" for d in ctx.active_delegations)
                    )
                )
            )
            if not has_group_scope:
                raise ForbiddenError("FORBIDDEN_DASHBOARD_VIEW", "Không có quyền xem Dashboard cấp nhóm.")
        if resolved_view == "dept_manager" and ctx.role == UserRole.SALES_REP:
            raise ForbiddenError("FORBIDDEN_DASHBOARD_VIEW", "Nhân viên không có quyền xem Dashboard toàn phòng.")

        buyers = list(
            db.scalars(BuyerService._apply_visibility_scope(select(Buyer), ctx)).all()
        )
        now = datetime.now(UTC)
        today = business_today(now)
        unattended_days = _get_int_setting(db, "alert.unattended_buyer_days", 7)
        priority_days = _get_int_setting(db, "alert.priority_risk_no_substantive_days", 30)
        churn_days = _get_int_setting(db, "alert.churn_risk_no_order_days", 180)

        opp_port = get_opportunity_read_port()
        order_port = get_order_history_read_port()
        pipeline = opp_port.get_pipeline_metrics(ctx.allowed_department_ids)
        business_perf = order_port.get_business_performance_metrics(ctx.allowed_department_ids)
        churn_candidates = order_port.get_churn_risk_candidates(churn_days, ctx.allowed_department_ids)

        if resolved_view == "sales_rep":
            # BUG-12 (1) & H-02: Filter strictly to Buyers owned by the current user (not entire company/dept)
            my_buyers = [b for b in buyers if b.owner_user_id == ctx.user_id]
            my_buyer_ids = [b.id for b in my_buyers]
            my_pending_nas = (
                db.scalars(
                    select(BuyerNextAction).where(
                        BuyerNextAction.assigned_user_id == ctx.user_id,
                        BuyerNextAction.buyer_id.in_(my_buyer_ids),
                        BuyerNextAction.status == "pending",
                    )
                ).all()
                if my_buyer_ids
                else []
            )
            my_charts = cls._build_dashboard_charts(db, my_buyers, now)
            tasks_today = sum(1 for n in my_pending_nas if n.due_date == today)
            overdue_tasks = sum(1 for n in my_pending_nas if n.due_date < today)
            newly_assigned = sum(
                1 for b in my_buyers if (now - _as_utc(b.created_at)) <= timedelta(days=7)
            )
            no_substantive = sum(1 for b in my_buyers if b.last_substantive_interaction_at is None)
            developing = sum(
                1 for b in my_buyers if b.status in {"approaching", "developing_relationship", "has_opportunity"}
            )
            return {
                "view": "sales_rep",
                "title": "Công việc của tôi",
                "kpis": {
                    "tasks_today": tasks_today,
                    "overdue_tasks": overdue_tasks,
                    "total_my_buyers": len(my_buyers),
                    "newly_assigned_buyers": newly_assigned,
                    "buyers_without_substantive_interaction": no_substantive,
                    "developing_buyers": developing,
                },
                "opportunities": {
                    "connected": pipeline.connected,
                    "stage_counts": pipeline.stage_counts,
                    "message": None if pipeline.connected else "Chờ kết nối Module 2 — Quản lý Opportunity.",
                },
                "charts": my_charts,
            }

        charts = cls._build_dashboard_charts(db, buyers, now)

        # Shared counts for dept_manager / group_manager / director
        unattended_count = sum(
            1
            for b in buyers
            if b.status not in {"paused", "stopped"}
            and b.special_classification is None
            and b.last_interaction_at is None
            and (now - _as_utc(b.created_at)) >= timedelta(days=unattended_days)
        )
        priority_risk_count = sum(
            1
            for b in buyers
            if b.owner_user_id is not None
            and b.status not in {"paused", "stopped"}
            and b.special_classification is None
            and (
                now
                - _as_utc(b.last_substantive_interaction_at or b.created_at)
            )
            >= timedelta(days=priority_days)
        )
        substantive_buyers = sum(1 for b in buyers if b.last_substantive_interaction_at is not None)
        unassigned_buyers = sum(1 for b in buyers if b.assignment_status == "unassigned")
        pending_reassign_buyers = sum(
            1 for b in buyers if b.assignment_status == "pending_reassignment"
        )
        new_buyers_30d = sum(
            1 for b in buyers if (now - _as_utc(b.created_at)) <= timedelta(days=30)
        )

        if resolved_view == "dept_manager":
            # BUG-12 (3): Use allowed_department_ids (supports dept-scoped Director Assistant where ctx.department_id is None)
            if ctx.department_id is not None:
                dept_filter_ids: list[UUID] | None = [ctx.department_id]
            elif ctx.allowed_department_ids is None:
                dept_filter_ids = None
            else:
                dept_filter_ids = list(ctx.allowed_department_ids)

            if dept_filter_ids is not None and not dept_filter_ids:
                overdue_na_count = 0
                intra_dup_count = 0
                pending_status_approvals = 0
                pending_potential_approvals = 0
            else:
                na_stmt = select(func.count()).where(
                    BuyerNextAction.status == "pending",
                    BuyerNextAction.due_date < today,
                )
                dup_stmt = select(func.count()).where(
                    BuyerDuplicateFlag.scope == "intra_department",
                    BuyerDuplicateFlag.status == "open",
                )
                st_stmt = select(func.count()).where(
                    BuyerStatusRequest.decision_status == "pending",
                )
                pot_stmt = select(func.count()).where(
                    BuyerPotentialProposal.decision_status == "pending",
                )
                if dept_filter_ids is not None:
                    na_stmt = na_stmt.where(BuyerNextAction.department_id.in_(dept_filter_ids))
                    dup_stmt = dup_stmt.where(BuyerDuplicateFlag.department_a_id.in_(dept_filter_ids))
                    st_stmt = st_stmt.where(BuyerStatusRequest.department_id.in_(dept_filter_ids))
                    pot_stmt = pot_stmt.where(BuyerPotentialProposal.department_id.in_(dept_filter_ids))

                overdue_na_count = db.scalar(na_stmt) or 0
                intra_dup_count = db.scalar(dup_stmt) or 0
                pending_status_approvals = db.scalar(st_stmt) or 0
                pending_potential_approvals = db.scalar(pot_stmt) or 0
            return {
                "view": "dept_manager",
                "title": "Tình hình kinh doanh phòng",
                "business_results": {
                    "connected": business_perf.connected,
                    "total_orders": business_perf.total_orders,
                    "total_order_profit": format(business_perf.total_order_profit, "f"),
                    "kpi_period": business_perf.kpi_period,
                    "kpi_target_usd": (
                        format(business_perf.kpi_target_usd, "f")
                        if business_perf.kpi_target_usd is not None
                        else None
                    ),
                    "kpi_completion_pct": (
                        format(business_perf.kpi_completion_pct, "f")
                        if business_perf.kpi_completion_pct is not None
                        else None
                    ),
                    "currency_code": business_perf.currency_code,
                    "message": None if business_perf.connected else "Chờ kết nối Module 5 — Quản lý đơn hàng xuất khẩu.",
                },
                "buyer_metrics": {
                    "total_buyers": len(buyers),
                    "new_buyers_30d": new_buyers_30d,
                    "buyers_with_substantive_interaction": substantive_buyers,
                    "unattended_buyers": unattended_count,
                    "unassigned_buyers": unassigned_buyers,
                    "pending_reassignment_buyers": pending_reassign_buyers,
                    "churn_risk_buyers": len(churn_candidates),
                },
                "opportunity_pipeline": {
                    "connected": pipeline.connected,
                    "stage_counts": pipeline.stage_counts,
                    "expected_value": format(pipeline.total_expected_value, "f"),
                    "expected_profit": format(pipeline.total_expected_profit, "f"),
                    "stalled_count": pipeline.stalled_count,
                    "currency_code": pipeline.currency_code,
                },
                "governance_alerts": {
                    "overdue_next_actions": overdue_na_count,
                    "stalled_opportunities": pipeline.stalled_count,
                    "priority_risk_buyers": priority_risk_count,
                    "intra_department_duplicates": intra_dup_count,
                    "pending_approvals": pending_status_approvals + pending_potential_approvals,
                },
                "charts": charts,
            }

        # Build department comparison table for group_manager and director
        dept_stmt = select(Department).where(Department.is_active.is_(True)).order_by(Department.code.asc())
        if ctx.allowed_department_ids is not None:
            dept_stmt = dept_stmt.where(Department.id.in_(ctx.allowed_department_ids))
        departments = list(db.scalars(dept_stmt).all())
        groups = {g.id: g for g in db.scalars(select(SalesGroup)).all()}

        buyers_by_dept: dict[UUID, list[Buyer]] = {d.id: [] for d in departments}
        for b in buyers:
            if b.department_id in buyers_by_dept:
                buyers_by_dept[b.department_id].append(b)

        dept_comparison = []
        for d in departments:
            d_buyers = buyers_by_dept[d.id]
            d_overdue = (
                db.scalar(
                    select(func.count()).where(
                        BuyerNextAction.department_id == d.id,
                        BuyerNextAction.status == "pending",
                        BuyerNextAction.due_date < today,
                    )
                )
                or 0
            )
            dept_comparison.append(
                {
                    "department_id": str(d.id),
                    "department_code": d.code,
                    "department_name": d.name,
                    "group_code": groups[d.group_id].code if d.group_id in groups else "",
                    "total_buyers": len(d_buyers),
                    "new_buyers_30d": sum(
                        1 for b in d_buyers if (now - _as_utc(b.created_at)) <= timedelta(days=30)
                    ),
                    "substantive_buyers": sum(
                        1 for b in d_buyers if b.last_substantive_interaction_at is not None
                    ),
                    "unassigned_buyers": sum(
                        1 for b in d_buyers if b.assignment_status != "assigned"
                    ),
                    "overdue_next_actions": d_overdue,
                }
            )

        if resolved_view == "group_manager":
            # BUG-12 (2) & H-03 (1): Never filter with group_id == None (which emits SQL IS NULL matching cross-group/director rows)
            if ctx.group_id is not None:
                target_group_ids = [ctx.group_id]
            else:
                target_group_ids = sorted({d.group_id for d in departments})

            if target_group_ids:
                cross_dup_group = (
                    db.scalar(
                        select(func.count()).where(
                            BuyerDuplicateFlag.scope == "cross_department_same_group",
                            BuyerDuplicateFlag.group_id.in_(target_group_ids),
                            BuyerDuplicateFlag.status == "monitoring",
                        )
                    )
                    or 0
                )
                open_alerts_group = (
                    db.scalar(
                        select(func.count()).where(
                            Alert.group_id.in_(target_group_ids),
                            Alert.status.in_(OPEN_ALERT_STATUSES),
                        )
                    )
                    or 0
                )
            else:
                cross_dup_group = 0
                open_alerts_group = 0
            unique_masters_group = len({b.buyer_master_id for b in buyers})
            master_dept_sets_group: dict[UUID, set[UUID]] = {}
            for b in buyers:
                master_dept_sets_group.setdefault(b.buyer_master_id, set()).add(b.department_id)
            multi_dept_masters_group = sum(
                1 for dset in master_dept_sets_group.values() if len(dset) >= 2
            )
            return {
                "view": "group_manager",
                "title": "Tình hình kinh doanh nhóm",
                "summary": {
                    "total_buyers": len(buyers),
                    "unique_master_buyers": unique_masters_group,
                    "multi_department_masters": multi_dept_masters_group,
                    "new_buyers_30d": new_buyers_30d,
                    "substantive_buyers": substantive_buyers,
                    "cross_dept_duplicates_in_group": cross_dup_group,
                    "open_alerts_in_group": open_alerts_group,
                },
                "department_comparison": dept_comparison,
                "business_results": {
                    "connected": business_perf.connected,
                    "total_order_profit": format(business_perf.total_order_profit, "f"),
                    "currency_code": business_perf.currency_code,
                },
                "opportunity_pipeline": {
                    "connected": pipeline.connected,
                    "stage_counts": pipeline.stage_counts,
                },
                "charts": charts,
            }

        # Director — Company-wide view
        group_comparison = []
        for g in sorted(groups.values(), key=lambda x: x.code):
            g_depts = [row for row in dept_comparison if row["group_code"] == g.code]
            group_comparison.append(
                {
                    "group_id": str(g.id),
                    "group_code": g.code,
                    "group_name": g.name,
                    "department_count": len(g_depts),
                    "total_buyers": sum(r["total_buyers"] for r in g_depts),
                    "new_buyers_30d": sum(r["new_buyers_30d"] for r in g_depts),
                    "substantive_buyers": sum(r["substantive_buyers"] for r in g_depts),
                    "overdue_next_actions": sum(r["overdue_next_actions"] for r in g_depts),
                }
            )

        lifecycle_counts = order_port.get_buyer_lifecycle_counts([b.id for b in buyers])
        transacted_count = sum(1 for c in lifecycle_counts.values() if c >= 1)
        conversion_pct = (
            format((Decimal(transacted_count) * Decimal("100")) / Decimal(len(buyers)), ".2f")
            if buyers
            else "0.00"
        )
        cross_dept_all = (
            db.scalar(
                select(func.count()).where(
                    BuyerDuplicateFlag.scope.in_(["cross_department_same_group", "cross_group"]),
                    BuyerDuplicateFlag.status == "monitoring",
                )
            )
            or 0
        )
        open_alerts_all = (
            db.scalar(select(func.count()).where(Alert.status.in_(OPEN_ALERT_STATUSES))) or 0
        )

        unique_masters_all = len({b.buyer_master_id for b in buyers})
        master_dept_sets_all: dict[UUID, set[UUID]] = {}
        for b in buyers:
            master_dept_sets_all.setdefault(b.buyer_master_id, set()).add(b.department_id)
        multi_dept_masters_all = sum(
            1 for dset in master_dept_sets_all.values() if len(dset) >= 2
        )

        return {
            "view": "director",
            "title": "Tình hình kinh doanh toàn công ty",
            "company_summary": {
                "total_buyers": len(buyers),
                "unique_master_buyers": unique_masters_all,
                "multi_department_masters": multi_dept_masters_all,
                "new_buyers_30d": new_buyers_30d,
                "substantive_buyers": substantive_buyers,
                "transacted_buyers": transacted_count,
                "conversion_rate_pct": conversion_pct,
                "cross_department_duplicates": cross_dept_all,
                "open_governance_alerts": open_alerts_all,
            },
            "group_comparison": group_comparison,
            "department_comparison": dept_comparison,
            "business_results": {
                "connected": business_perf.connected,
                "total_orders": business_perf.total_orders,
                "total_order_profit": format(business_perf.total_order_profit, "f"),
                "currency_code": business_perf.currency_code,
            },
            "opportunity_pipeline": {
                "connected": pipeline.connected,
                "stage_counts": pipeline.stage_counts,
                "expected_profit": format(pipeline.total_expected_profit, "f"),
            },
            "charts": charts,
        }

    # ---------------- 6 Report Groups (Section XIX) ----------------

    @classmethod
    def generate_report(
        cls,
        db: Session,
        ctx: AccessContext,
        report_type: str,
        period_params: PeriodFilterParams,
        *,
        require_export: bool = False,
        group_id: UUID | None = None,
        department_id: UUID | None = None,
        owner_user_id: UUID | None = None,
        country_code: str | None = None,
        market_region_id: UUID | None = None,
        buyer_source: str | None = None,
        buyer_type: str | None = None,
        product_group_id: UUID | None = None,
        status_filter: str | None = None,
        potential_level: str | None = None,
        assignment_status: str | None = None,
    ) -> dict[str, Any]:
        if report_type not in REPORT_TYPES:
            raise ValidationAppError(
                "INVALID_REPORT_TYPE",
                f"Loại báo cáo '{report_type}' không hợp lệ. Hỗ trợ: {', '.join(sorted(REPORT_TYPES))}.",
            )
        BuyerService._ensure_business_read_allowed(ctx)

        report_dept_scope: frozenset[UUID] | None = ctx.allowed_department_ids
        if ctx.role == UserRole.DIRECTOR_ASSISTANT:
            # H-03 (2): Resolve department scope strictly from grants authorizing THIS report_type (and export if required)
            allowed, report_dept_scope = ctx.allowed_departments_for_report(
                report_type, require_export=require_export
            )
            if not allowed:
                raise ForbiddenError(
                    "FORBIDDEN_REPORT_TYPE",
                    f"Quyết định ủy quyền không bao gồm quyền {'xuất ' if require_export else ''}nhóm báo cáo '{report_type}'.",
                )

        window = period_params.resolve_utc_window()
        stmt = BuyerService._apply_visibility_scope(
            select(Buyer).options(selectinload(Buyer.product_interests)), ctx
        )
        if ctx.role == UserRole.DIRECTOR_ASSISTANT and report_dept_scope is not None:
            if not report_dept_scope:
                stmt = stmt.where(Buyer.id.is_(None))
            else:
                stmt = stmt.where(Buyer.department_id.in_(report_dept_scope))

        effective_dept_scope: frozenset[UUID] | None = report_dept_scope
        if group_id is not None:
            group_dept_ids = frozenset(
                db.scalars(select(Department.id).where(Department.group_id == group_id)).all()
            )
            if effective_dept_scope is None:
                effective_dept_scope = group_dept_ids
            else:
                effective_dept_scope = effective_dept_scope & group_dept_ids
            if not effective_dept_scope:
                stmt = stmt.where(Buyer.id.is_(None))
            else:
                stmt = stmt.where(Buyer.department_id.in_(effective_dept_scope))

        if department_id is not None:
            dept_allowed = ctx.can_read_department(department_id) and (
                effective_dept_scope is None or department_id in effective_dept_scope
            )
            if not dept_allowed:
                effective_dept_scope = frozenset()
                stmt = stmt.where(Buyer.id.is_(None))
            else:
                effective_dept_scope = frozenset({department_id})
                stmt = stmt.where(Buyer.department_id == department_id)

        if owner_user_id is not None:
            stmt = stmt.where(Buyer.owner_user_id == owner_user_id)
        if country_code:
            stmt = stmt.where(Buyer.country_code == country_code.strip().upper())
        if market_region_id is not None:
            stmt = stmt.where(Buyer.market_region_id == market_region_id)
        if buyer_source:
            stmt = stmt.where(Buyer.buyer_source == buyer_source.strip().lower())
        if buyer_type:
            stmt = stmt.where(Buyer.buyer_type == buyer_type.strip().lower())
        if product_group_id is not None:
            stmt = stmt.where(
                Buyer.id.in_(
                    select(BuyerProductInterest.buyer_id).where(
                        BuyerProductInterest.product_group_id == product_group_id
                    )
                )
            )
        if status_filter:
            stmt = stmt.where(Buyer.status == status_filter)
        if potential_level:
            stmt = stmt.where(Buyer.potential_level == potential_level)
        if assignment_status:
            stmt = stmt.where(Buyer.assignment_status == assignment_status)

        buyers = list(db.scalars(stmt).all())
        buyer_ids = [b.id for b in buyers]

        depts = {d.id: d for d in db.scalars(select(Department)).all()}
        countries = {c.code: c for c in db.scalars(select(Country)).all()}
        regions = {r.id: r for r in db.scalars(select(MarketRegion)).all()}
        pgs = {p.id: p for p in db.scalars(select(ProductGroup)).all()}

        def in_window(dt: datetime, start: datetime, end: datetime) -> bool:
            u = _as_utc(dt)
            return start <= u < end

        curr_new = [b for b in buyers if in_window(b.created_at, window.start_utc, window.end_utc)]
        prev_new = (
            [b for b in buyers if in_window(b.created_at, window.prev_start_utc, window.prev_end_utc)]
            if window.prev_start_utc and window.prev_end_utc
            else None
        )

        rows: list[dict[str, Any]] = []
        metrics: dict[str, Any] = {}

        if report_type == "buyer_database":
            from app.modules.buyer.master_service import BuyerMasterService

            metrics = {
                "total_buyers": len(buyers),
                "new_buyers_in_period": _calc_delta(
                    len(curr_new), len(prev_new) if prev_new is not None else None
                ),
            }
            if BuyerMasterService.can_observe_master(ctx):
                metrics["unique_master_buyers"] = len({b.buyer_master_id for b in buyers})
            by_country = Counter(b.country_code for b in buyers)
            by_region = Counter(
                regions[b.market_region_id].name if b.market_region_id in regions else "Unknown"
                for b in buyers
            )
            by_source = Counter(b.buyer_source for b in buyers)
            by_type = Counter(b.buyer_type or "unspecified" for b in buyers)
            by_pg = Counter(
                pgs[link.product_group_id].name
                for b in buyers
                for link in b.product_interests
                if link.product_group_id in pgs
            )
            for cc, cnt in by_country.most_common():
                rows.append(
                    {
                        "dimension": "country",
                        "label": f"{countries[cc].name if cc in countries else cc} ({cc})",
                        "count": cnt,
                    }
                )
            for reg_name, cnt in by_region.most_common():
                rows.append({"dimension": "market_region", "label": reg_name, "count": cnt})
            for src, cnt in by_source.most_common():
                rows.append({"dimension": "buyer_source", "label": src, "count": cnt})
            for bt, cnt in by_type.most_common():
                rows.append({"dimension": "buyer_type", "label": bt, "count": cnt})
            for pg_name, cnt in by_pg.most_common():
                rows.append({"dimension": "product_interest", "label": pg_name, "count": cnt})

        elif report_type == "buyer_development":
            curr_sub_acts = (
                db.scalar(
                    select(func.count()).where(
                        BuyerActivity.buyer_id.in_(buyer_ids) if buyer_ids else False,
                        BuyerActivity.interaction_quality == InteractionQuality.SUBSTANTIVE.value,
                        BuyerActivity.occurred_at >= window.start_utc,
                        BuyerActivity.occurred_at < window.end_utc,
                    )
                )
                or 0
            )
            prev_sub_acts = (
                (
                    db.scalar(
                        select(func.count()).where(
                            BuyerActivity.buyer_id.in_(buyer_ids) if buyer_ids else False,
                            BuyerActivity.interaction_quality == InteractionQuality.SUBSTANTIVE.value,
                            BuyerActivity.occurred_at >= window.prev_start_utc,
                            BuyerActivity.occurred_at < window.prev_end_utc,
                        )
                    )
                    or 0
                )
                if window.prev_start_utc and window.prev_end_utc
                else None
            )
            metrics = {
                "new_buyers": _calc_delta(
                    len(curr_new), len(prev_new) if prev_new is not None else None
                ),
                "substantive_interactions": _calc_delta(curr_sub_acts, prev_sub_acts),
            }
            for status_val, cnt in Counter(b.status for b in buyers).most_common():
                rows.append({"dimension": "status", "label": status_val, "count": cnt})
            for sp_val, cnt in Counter(
                b.special_classification for b in buyers if b.special_classification
            ).most_common():
                rows.append({"dimension": "special_classification", "label": sp_val, "count": cnt})

        elif report_type == "buyer_ownership":
            reassigned_curr = (
                db.scalar(
                    select(func.count()).where(
                        BuyerAssignmentHistory.buyer_id.in_(buyer_ids) if buyer_ids else False,
                        BuyerAssignmentHistory.event_type.in_(["reassign", "revoke_priority"]),
                        BuyerAssignmentHistory.acted_at >= window.start_utc,
                        BuyerAssignmentHistory.acted_at < window.end_utc,
                    )
                )
                or 0
            )
            reassigned_prev = (
                (
                    db.scalar(
                        select(func.count()).where(
                            BuyerAssignmentHistory.buyer_id.in_(buyer_ids) if buyer_ids else False,
                            BuyerAssignmentHistory.event_type.in_(["reassign", "revoke_priority"]),
                            BuyerAssignmentHistory.acted_at >= window.prev_start_utc,
                            BuyerAssignmentHistory.acted_at < window.prev_end_utc,
                        )
                    )
                    or 0
                )
                if window.prev_start_utc and window.prev_end_utc
                else None
            )
            metrics = {
                "assigned": sum(1 for b in buyers if b.assignment_status == "assigned"),
                "unassigned": sum(1 for b in buyers if b.assignment_status == "unassigned"),
                "pending_reassignment": sum(
                    1 for b in buyers if b.assignment_status == "pending_reassignment"
                ),
                "reassignments_in_period": _calc_delta(reassigned_curr, reassigned_prev),
            }
            users = {
                u.id: u
                for u in db.scalars(
                    select(User).where(
                        User.id.in_({b.owner_user_id for b in buyers if b.owner_user_id})
                    )
                ).all()
            } if any(b.owner_user_id for b in buyers) else {}
            for dept_id, cnt in Counter(b.department_id for b in buyers).most_common():
                d = depts.get(dept_id)
                rows.append(
                    {
                        "dimension": "department",
                        "label": f"{d.code} — {d.name}" if d else str(dept_id),
                        "count": cnt,
                    }
                )
            for owner_id, cnt in Counter(b.owner_user_id for b in buyers).most_common():
                label = users[owner_id].full_name if owner_id in users else "Chưa phân công"
                rows.append({"dimension": "owner", "label": label, "count": cnt})

        elif report_type == "buyer_potential":
            decided_curr = (
                db.scalar(
                    select(func.count()).where(
                        BuyerPotentialProposal.buyer_id.in_(buyer_ids) if buyer_ids else False,
                        BuyerPotentialProposal.decision_status.in_(["approved", "adjusted"]),
                        BuyerPotentialProposal.decided_at >= window.start_utc,
                        BuyerPotentialProposal.decided_at < window.end_utc,
                    )
                )
                or 0
            )
            decided_prev = (
                (
                    db.scalar(
                        select(func.count()).where(
                            BuyerPotentialProposal.buyer_id.in_(buyer_ids) if buyer_ids else False,
                            BuyerPotentialProposal.decision_status.in_(["approved", "adjusted"]),
                            BuyerPotentialProposal.decided_at >= window.prev_start_utc,
                            BuyerPotentialProposal.decided_at < window.prev_end_utc,
                        )
                    )
                    or 0
                )
                if window.prev_start_utc and window.prev_end_utc
                else None
            )
            metrics = {
                "graded_in_period": _calc_delta(decided_curr, decided_prev),
                "potential_A": sum(1 for b in buyers if b.potential_level == "A"),
                "potential_B": sum(1 for b in buyers if b.potential_level == "B"),
                "potential_C": sum(1 for b in buyers if b.potential_level == "C"),
                "unranked": sum(1 for b in buyers if b.potential_level is None),
            }
            for lvl in ("A", "B", "C", None):
                rows.append(
                    {
                        "dimension": "potential_level",
                        "label": f"Nhóm {lvl}" if lvl else "Chưa xếp hạng",
                        "count": sum(1 for b in buyers if b.potential_level == lvl),
                    }
                )

        elif report_type == "customer_retention":
            order_port = get_order_history_read_port()
            counts = order_port.get_buyer_lifecycle_counts(buyer_ids)
            stage_counter = Counter(compute_lifecycle_stage(counts.get(b.id, 0)).value for b in buyers)
            churn_days = _get_int_setting(db, "alert.churn_risk_no_order_days", 180)
            churn_list = order_port.get_churn_risk_candidates(
                churn_days, effective_dept_scope, buyer_ids=buyer_ids
            )
            transacted_cnt = stage_counter.get(LifecycleStage.TRANSACTED_BUYER.value, 0)
            repeat_cnt = stage_counter.get(LifecycleStage.REPEAT_BUYER.value, 0)
            ever_transacted = transacted_cnt + repeat_cnt
            conversion_rate_pct = (
                format((Decimal(ever_transacted) * Decimal("100")) / Decimal(len(buyers)), ".2f")
                if buyers
                else "0.00"
            )
            metrics = {
                "new_buyer": stage_counter.get(LifecycleStage.NEW_BUYER.value, 0),
                "transacted_buyer": transacted_cnt,
                "repeat_buyer": repeat_cnt,
                "ever_transacted_buyers": ever_transacted,
                "conversion_rate_pct": conversion_rate_pct,
                "churn_risk_count": len(churn_list),
            }
            for st in (
                LifecycleStage.NEW_BUYER.value,
                LifecycleStage.TRANSACTED_BUYER.value,
                LifecycleStage.REPEAT_BUYER.value,
            ):
                rows.append({"dimension": "lifecycle_stage", "label": st, "count": stage_counter.get(st, 0)})

        elif report_type == "buyer_performance":
            order_port = get_order_history_read_port()
            date_from_biz = business_now(window.start_utc).date()
            date_to_biz = business_now(window.end_utc - timedelta(microseconds=1)).date()
            effective_owner_id = ctx.user_id if ctx.role == UserRole.SALES_REP else owner_user_id
            perf = order_port.get_business_performance_metrics(
                effective_dept_scope,
                buyer_ids=buyer_ids,
                owner_user_id=effective_owner_id,
                date_from=date_from_biz,
                date_to=date_to_biz,
                product_group_id=product_group_id,
                market_region_id=market_region_id,
            )
            metrics = {
                "connected_module_5": perf.connected,
                "total_orders": perf.total_orders,
                "total_order_profit": format(perf.total_order_profit, "f"),
                "kpi_period": perf.kpi_period,
                "kpi_target_usd": (
                    format(perf.kpi_target_usd, "f")
                    if perf.kpi_target_usd is not None
                    else None
                ),
                "kpi_completion_pct": (
                    format(perf.kpi_completion_pct, "f")
                    if perf.kpi_completion_pct is not None
                    else None
                ),
                "currency_code": perf.currency_code,
            }
            pg_filter_name = (
                pgs[product_group_id].name if product_group_id and product_group_id in pgs else None
            )
            reg_filter_name = (
                regions[market_region_id].name
                if market_region_id and market_region_id in regions
                else None
            )
            for b in buyers:
                oh = order_port.get_buyer_order_history(b.id, ctx)
                period_orders = [
                    o
                    for o in oh.orders
                    if date_from_biz <= o.confirmation_date <= date_to_biz
                    and (pg_filter_name is None or o.product_group == pg_filter_name)
                    and (reg_filter_name is None or o.market_region == reg_filter_name)
                ]
                period_profit = sum((o.order_profit for o in period_orders), Decimal("0.0000"))
                rows.append(
                    {
                        "dimension": "buyer",
                        "label": f"{b.buyer_code} — {b.display_name}",
                        "orders": len(period_orders),
                        "profit": format(period_profit, ".4f"),
                        "currency": oh.currency_code,
                    }
                )

        applied_filters = {
            k: str(v)
            for k, v in {
                "group_id": group_id,
                "department_id": department_id,
                "owner_user_id": owner_user_id,
                "country_code": country_code.strip().upper() if country_code else None,
                "market_region_id": market_region_id,
                "buyer_source": buyer_source.strip().lower() if buyer_source else None,
                "buyer_type": buyer_type.strip().lower() if buyer_type else None,
                "product_group_id": product_group_id,
                "status": status_filter,
                "potential_level": potential_level,
                "assignment_status": assignment_status,
            }.items()
            if v is not None
        }

        return {
            "report_type": report_type,
            "period": period_params.period,
            "start_utc": window.start_utc.isoformat().replace("+00:00", "Z"),
            "end_utc": window.end_utc.isoformat().replace("+00:00", "Z"),
            "compare_previous": period_params.compare_previous,
            "data_scope": ctx.data_scope_label,
            "filters": applied_filters,
            "metrics": metrics,
            "rows": rows,
        }

    # ---------------- Export Reports to Excel & PDF (Section XIX.2) ----------------

    @staticmethod
    def _ensure_can_export_reports(db: Session, ctx: AccessContext) -> None:
        if ctx.role == UserRole.IT_ADMIN:
            raise ForbiddenError("FORBIDDEN_IT_EXPORT", "IT không tự ý xuất báo cáo kinh doanh.")
        if ctx.role == UserRole.DIRECTOR:
            return
        if ctx.role == UserRole.DIRECTOR_ASSISTANT:
            if not ctx.can_export_via_delegation():
                raise ForbiddenError(
                    "FORBIDDEN_DELEGATION_EXPORT",
                    "Quyết định ủy quyền không bao gồm quyền xuất báo cáo.",
                )
            return
        policy = db.get(RoleExportPolicy, ctx.role.value)
        if policy is None or not policy.can_export_reports:
            raise ForbiddenError(
                "FORBIDDEN_REPORT_EXPORT_POLICY",
                "Vai trò hiện tại không được phép xuất báo cáo theo chính sách công ty.",
            )

    @classmethod
    def export_report(
        cls,
        db: Session,
        ctx: AccessContext,
        report_type: str,
        file_format: str,
        period_params: PeriodFilterParams,
        *,
        group_id: UUID | None = None,
        department_id: UUID | None = None,
        owner_user_id: UUID | None = None,
        country_code: str | None = None,
        market_region_id: UUID | None = None,
        buyer_source: str | None = None,
        buyer_type: str | None = None,
        product_group_id: UUID | None = None,
        status_filter: str | None = None,
        potential_level: str | None = None,
        assignment_status: str | None = None,
    ) -> tuple[bytes, ExportLog]:
        cls._ensure_can_export_reports(db, ctx)
        if file_format not in {"xlsx", "pdf"}:
            raise ValidationAppError("INVALID_FORMAT", "Định dạng xuất hỗ trợ: xlsx hoặc pdf.")

        report = cls.generate_report(
            db,
            ctx,
            report_type,
            period_params,
            require_export=True,
            group_id=group_id,
            department_id=department_id,
            owner_user_id=owner_user_id,
            country_code=country_code,
            market_region_id=market_region_id,
            buyer_source=buyer_source,
            buyer_type=buyer_type,
            product_group_id=product_group_id,
            status_filter=status_filter,
            potential_level=potential_level,
            assignment_status=assignment_status,
        )
        rows = report["rows"]

        if file_format == "xlsx":
            wb = Workbook()
            ws = wb.active
            ws.title = report_type[:31]
            ws.append(sanitize_excel_row(["Viet Delta CRM Report", report_type]))
            ws.append(
                sanitize_excel_row(["Period", report["period"], report["start_utc"], report["end_utc"]])
            )
            ws.append(sanitize_excel_row(["Scope", report["data_scope"]]))
            ws.append([])
            if rows:
                headers = list(rows[0].keys())
                ws.append(sanitize_excel_row(headers))
                for r in rows:
                    ws.append(sanitize_excel_row([str(r.get(h, "")) for h in headers]))
            else:
                ws.append(["dimension", "label", "count"])
            buf = BytesIO()
            wb.save(buf)
            content = buf.getvalue()
        else:
            font_regular, font_bold = get_unicode_pdf_fonts()
            buf = BytesIO()
            doc = SimpleDocTemplate(buf, pagesize=landscape(A4))
            base_styles = getSampleStyleSheet()
            title_style = ParagraphStyle(
                "VietDeltaTitle",
                parent=base_styles["Title"],
                fontName=font_bold,
                fontSize=15,
                leading=20,
            )
            normal_style = ParagraphStyle(
                "VietDeltaNormal",
                parent=base_styles["Normal"],
                fontName=font_regular,
                fontSize=9,
                leading=12,
            )
            cell_header_style = ParagraphStyle(
                "VietDeltaCellHeader",
                parent=normal_style,
                fontName=font_bold,
                textColor=colors.white,
                fontSize=8.5,
                leading=11,
            )
            cell_body_style = ParagraphStyle(
                "VietDeltaCellBody",
                parent=normal_style,
                fontName=font_regular,
                fontSize=8.5,
                leading=11,
            )
            elements: list[Any] = [
                Paragraph(
                    xml_escape(f"Viet Delta CRM — Báo cáo: {report_type}"),
                    title_style,
                ),
                Paragraph(
                    xml_escape(
                        f"Kỳ báo cáo: {report['period']} ({report['start_utc']} → {report['end_utc']}) | Phạm vi: {report['data_scope']}"
                    ),
                    normal_style,
                ),
                Spacer(1, 12),
            ]
            if rows:
                headers = list(rows[0].keys())
                header_cells = [Paragraph(xml_escape(str(h)), cell_header_style) for h in headers]
                body_rows = [
                    [Paragraph(xml_escape(str(r.get(h, ""))), cell_body_style) for h in headers]
                    for r in rows[:200]
                ]
                table_data = [header_cells, *body_rows]
            else:
                table_data = [
                    [Paragraph("Thông báo", cell_header_style)],
                    [Paragraph("Không có dữ liệu trong phạm vi và kỳ báo cáo đã chọn.", cell_body_style)],
                ]
            tbl = Table(table_data, repeatRows=1)
            tbl.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#152a7a")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTNAME", (0, 0), (-1, 0), font_bold),
                        ("FONTNAME", (0, 1), (-1, -1), font_regular),
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                        ("PADDING", (0, 0), (-1, -1), 5),
                    ]
                )
            )
            elements.append(tbl)
            doc.build(elements)
            content = buf.getvalue()

        scope_summary = {
            "data_scope": ctx.data_scope_label,
            "period": period_params.period,
            "start_utc": report["start_utc"],
            "end_utc": report["end_utc"],
            "filters": report.get("filters") or {},
        }
        log = ExportLog(
            exported_by_user_id=ctx.user_id,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=ctx.department_id,
            export_kind="report",
            report_type=report_type,
            file_format=file_format,
            scope_summary=scope_summary,
            row_count=len(rows),
            exported_at=datetime.now(UTC),
        )
        db.add(log)
        db.flush()

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=ctx.department_id,
            module_name="01-buyer",
            entity_type="export_log",
            entity_id=log.id,
            action="report.exported",
            after_data={
                "report_type": report_type,
                "file_format": file_format,
                "row_count": len(rows),
                "scope": scope_summary,
            },
        )
        db.commit()
        db.refresh(log)
        return content, log
