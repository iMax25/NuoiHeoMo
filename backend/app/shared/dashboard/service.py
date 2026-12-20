"""Cross-module Unified Dashboard Composition Service.

Strictly follows the Modular Monolith boundary (AGENTS.md):
- Never reads, writes, or JOINs any module's database tables directly.
- Composes data exclusively through each module's public service (`BuyerPublicService`, `OpportunityPublicService`).
- Locked strictly to the authenticated user's own role perspective (`auto`).
"""

from typing import Any

from sqlalchemy.orm import Session

from app.core.timezone import business_today
from app.modules.buyer.public_service import BuyerPublicService
from app.modules.export_order.public_service import ExportOrderPublicService
from app.modules.opportunity.public_service import OpportunityPublicService
from app.shared.auth.context import AccessContext


class UnifiedDashboardService:
    @classmethod
    def get_unified_dashboard(cls, db: Session, ctx: AccessContext) -> dict[str, Any]:
        buyer_data = BuyerPublicService.get_dashboard_snapshot(db, ctx, "auto")
        opp_data = OpportunityPublicService.get_dashboard_snapshot(db, ctx, "auto")

        view = str(buyer_data.get("view") or opp_data.get("view") or "")
        today = business_today()

        # 1. Unified Daily Agenda (only for operational perspectives: sales_rep & dept_manager)
        due_items: list[dict[str, Any]] = []
        buyer_due_count = 0
        opp_due_count = 0
        if view in {"sales_rep", "dept_manager"}:
            assigned_only = view == "sales_rep"
            buyer_due = BuyerPublicService.list_due_next_actions(
                db, ctx, due_on_or_before=today, assigned_to_me=assigned_only
            )
            opp_due = OpportunityPublicService.list_due_next_actions(
                db, ctx, due_on_or_before=today, assigned_to_me=assigned_only
            )
            buyer_due_count = len(buyer_due)
            opp_due_count = len(opp_due)

            for na in buyer_due:
                code = na.get("buyer_code")
                name = na.get("buyer_display_name") or str(na.get("buyer_id") or "")
                due_items.append(
                    {
                        "id": f"buyer-{na['id']}",
                        "next_action_id": str(na["id"]),
                        "kind": "buyer",
                        "entity_id": str(na["buyer_id"]),
                        "title": f"{code} · {name}" if code else name,
                        "description": str(na.get("action_description") or ""),
                        "due_date": str(na.get("due_date") or ""),
                        "is_overdue": bool(na.get("is_overdue")),
                        "assigned_user_id": (
                            str(na["assigned_user_id"]) if na.get("assigned_user_id") else None
                        ),
                        "assigned_user_name": na.get("assigned_user_name"),
                        "priority": None,
                    }
                )

            for na in opp_due:
                code = na.get("opportunity_code")
                name = na.get("opportunity_name") or str(na.get("opportunity_id") or "")
                due_items.append(
                    {
                        "id": f"opp-{na['id']}",
                        "next_action_id": str(na["id"]),
                        "kind": "opportunity",
                        "entity_id": str(na["opportunity_id"]),
                        "title": f"{code} · {name}" if code else name,
                        "description": str(na.get("action_description") or ""),
                        "due_date": str(na.get("due_date") or ""),
                        "is_overdue": bool(na.get("is_overdue")),
                        "assigned_user_id": (
                            str(na["responsible_user_id"])
                            if na.get("responsible_user_id")
                            else None
                        ),
                        "assigned_user_name": na.get("responsible_user_name"),
                        "priority": na.get("priority"),
                    }
                )

            due_items.sort(key=lambda item: (not item["is_overdue"], item["due_date"]))

        # 2. Cross-module 6-month merged trend
        buyer_charts = buyer_data.get("charts") or {}
        opp_charts = opp_data.get("charts") or {}
        buyer_trend_list = buyer_charts.get("monthly_trend") or []
        opp_trend_list = opp_charts.get("monthly_trend") or []

        buyer_trend_map = {str(r["month"]): r for r in buyer_trend_list}
        opp_trend_map = {str(r["month"]): r for r in opp_trend_list}
        month_order = (
            [str(r["month"]) for r in opp_trend_list]
            if opp_trend_list
            else [str(r["month"]) for r in buyer_trend_list]
        )

        merged_monthly_trend = []
        for month in month_order:
            b_row = buyer_trend_map.get(month, {})
            o_row = opp_trend_map.get(month, {})
            merged_monthly_trend.append(
                {
                    "month": month,
                    "new_buyers": int(b_row.get("new_buyers", 0)),
                    "new_opportunities": int(o_row.get("new_opportunities", 0)),
                    "estimated_profit_usd": str(o_row.get("estimated_profit_usd", "0.0000")),
                    "actual_order_profit_usd": str(o_row.get("actual_order_profit_usd", "0.0000")),
                }
            )

        # 3. Cross-module Group A vs Group B comparison (Director perspective)
        buyer_groups = buyer_data.get("group_comparison") or []
        opp_groups = opp_data.get("group_comparison") or []
        opp_group_map = {
            str(g.get("group_code") or g.get("group_id")): g for g in opp_groups
        }
        group_cross_comparison = []
        for bg in buyer_groups:
            gkey = str(bg.get("group_code") or bg.get("group_id"))
            og = opp_group_map.get(gkey, {})
            group_cross_comparison.append(
                {
                    "group_id": str(bg.get("group_id", "")),
                    "group_code": str(bg.get("group_code", "")),
                    "group_name": str(bg.get("group_name", gkey)),
                    "department_count": int(bg.get("department_count", 0)),
                    "total_buyers": int(bg.get("total_buyers", 0)),
                    "total_opportunities": int(og.get("total_opportunities", 0)),
                    "won_total": int(og.get("won_full_deposit", 0))
                    + int(og.get("won_override", 0)),
                    "estimated_profit_usd": str(og.get("estimated_profit_usd", "0.0000")),
                    "actual_order_profit_usd": str(og.get("actual_order_profit_usd", "0.0000")),
                }
            )

        # 4. Exact open alert totals across Buyer & Opportunity (matches /alerts & /opportunity-alerts 1-to-1 for every role)
        buyer_gov = buyer_data.get("governance_alerts") or {}
        buyer_open_alerts = BuyerPublicService.count_open_alerts(db, ctx)
        opp_open_alerts = OpportunityPublicService.count_open_alerts(db, ctx)

        # 5. Unified pending approvals across M1 (Buyer), M2 (Opportunity), and M5 (Export Order)
        buyer_pending_approvals = int(buyer_gov.get("pending_approvals", 0))
        opp_pending_breakdown = OpportunityPublicService.count_pending_approvals(db, ctx)
        opp_pending_approvals = int(opp_pending_breakdown["total"])
        order_pending_approvals = ExportOrderPublicService.count_pending_profit_adjustments(
            db, ctx
        )
        total_pending_approvals = (
            buyer_pending_approvals + opp_pending_approvals + order_pending_approvals
        )

        return {
            "view": view,
            "buyer": buyer_data,
            "opportunity": opp_data,
            "due_agenda": {
                "buyer_count": buyer_due_count,
                "opportunity_count": opp_due_count,
                "total_count": len(due_items),
                "items": due_items,
            },
            "cross_module": {
                "merged_monthly_trend": merged_monthly_trend,
                "group_cross_comparison": group_cross_comparison,
                "buyer_open_alerts": buyer_open_alerts,
                "opportunity_open_alerts": opp_open_alerts,
                "total_open_alerts": buyer_open_alerts + opp_open_alerts,
                "buyer_pending_approvals": buyer_pending_approvals,
                "opportunity_pending_approvals": opp_pending_approvals,
                "export_order_pending_approvals": order_pending_approvals,
                "total_pending_approvals": total_pending_approvals,
                "opportunity_pending_breakdown": opp_pending_breakdown,
            },
        }
