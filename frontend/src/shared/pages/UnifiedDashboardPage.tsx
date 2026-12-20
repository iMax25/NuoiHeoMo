import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  BarChart3,
  Briefcase,
  Building2,
  CheckCircle2,
  Clock,
  DollarSign,
  Layers,
  LayoutDashboard,
  ShieldAlert,
  Sparkles,
  TrendingUp,
  Users,
} from "lucide-react";

import { DashboardPage } from "@/modules/01-buyer/pages/DashboardPage";
import { OpportunityDashboardPage } from "@/modules/02-opportunity/pages/OpportunityDashboardPage";
import { fetchUnifiedDashboard } from "@/shared/api/dashboard";
import { useAuth } from "@/shared/auth/AuthContext";
import {
  ChartDatum,
  DonutChart,
  GroupedBarChart,
  HorizontalBarChart,
  MiniSparkline,
  SemiCircleGauge,
  TrendAreaChart,
} from "@/shared/components/Charts";
import { TabBar } from "@/shared/components/TabBar";
import { formatNumberVi } from "@/shared/utils/format";

type UnifiedTab = "overview" | "buyer" | "opportunity";

interface ChartItemApi {
  key: string;
  label: string;
  value: number;
}

const BUYER_STATUS_COLORS: Record<string, string> = {
  newly_recorded: "#94a3b8",
  approaching: "#3366f0",
  developing_relationship: "#6366f1",
  has_opportunity: "#10b981",
  paused: "#f59e0b",
  stopped: "#ef4444",
};

const OPP_STAGE_COLORS: Record<string, string> = {
  identified_need: "#64748b",
  inquiry_rfq_received: "#0ea5e9",
  sourcing_costing: "#6366f1",
  quotation_sent: "#8b5cf6",
  negotiation: "#f59e0b",
  won: "#10b981",
  lost: "#ef4444",
};

const OUTCOME_COLORS: Record<string, string> = {
  active: "#3366f0",
  on_hold: "#f59e0b",
  won_full_deposit: "#10b981",
  won_director_override: "#8b5cf6",
  lost: "#ef4444",
};

const ALERT_COLORS: Record<string, string> = {
  opp_no_substantive_activity: "#f59e0b",
  opp_next_action_overdue: "#ef4444",
  opp_stage_stalled: "#f97316",
  opp_profit_dropped: "#8b5cf6",
  opp_pending_approval_overdue: "#3366f0",
};

const VIEW_LABELS: Record<string, string> = {
  sales_rep: "Nhân viên Kinh doanh",
  dept_manager: "Trưởng phòng kinh doanh",
  group_manager: "Trưởng nhóm kinh doanh",
  director: "Ban Giám đốc (Toàn công ty)",
};

function formatCompactUsdTick(value: number): string {
  if (Math.abs(value) >= 1_000_000) return `${(value / 1_000_000).toFixed(1)}M`;
  if (Math.abs(value) >= 1_000) return `${Math.round(value / 1_000)}k`;
  return String(Math.round(value));
}

function parseChartNum(val: unknown): number {
  const n = Number(String(val ?? "0"));
  return Number.isFinite(n) ? Math.max(0, n) : 0;
}

function parseUnifiedTab(raw: string | null): UnifiedTab {
  if (raw === "buyer" || raw === "opportunity") return raw;
  return "overview";
}

export function UnifiedDashboardPage() {
  const { user } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const activeTab = parseUnifiedTab(searchParams.get("tab"));

  const [trendMode, setTrendMode] = useState<"acquisition" | "profit">("acquisition");
  const [rightCardMode, setRightCardMode] = useState<"gauge" | "primary" | "secondary">("gauge");

  function handleTabChange(nextTab: UnifiedTab) {
    const next = new URLSearchParams(searchParams);
    if (nextTab === "overview") {
      next.delete("tab");
    } else {
      next.set("tab", nextTab);
    }
    setSearchParams(next, { replace: true });
  }

  const canView =
    user !== null &&
    user.role !== "it_admin" &&
    !(user.role === "director_assistant" && user.active_delegations.length === 0);

  // Single unified HTTP request powers all 3 tabs + due agenda + cross-module charts
  const unifiedQuery = useQuery({
    queryKey: ["dashboard", "unified", user?.user_id],
    queryFn: fetchUnifiedDashboard,
    enabled: canView,
    staleTime: 60_000,
  });

  const unified = unifiedQuery.data;
  const buyerData = unified?.buyer;
  const oppData = unified?.opportunity;

  const resolvedView = useMemo(() => {
    if (unified?.view) return unified.view;
    if (user?.role === "director_assistant") {
      return user.allowed_department_ids === null ? "director" : "dept_manager";
    }
    return user?.role ?? "";
  }, [unified?.view, user]);

  if (!canView) {
    return (
      <div className="rounded-2xl bg-amber-50 border border-amber-200 p-5 flex items-start gap-3 text-sm text-amber-900">
        <ShieldAlert className="h-5 w-5 text-amber-600 shrink-0 mt-0.5" />
        <div>
          <p className="font-semibold">
            Không có màn hình tổng quan kinh doanh cho vai trò hiện tại
          </p>
          <p className="text-xs mt-1 text-amber-800">
            Vui lòng sử dụng menu Quản trị & Nhật ký hoặc yêu cầu Giám đốc cấp quyền ủy quyền.
          </p>
        </div>
      </div>
    );
  }

  const topTabs: Array<{ id: UnifiedTab; label: string; icon: typeof LayoutDashboard }> = [
    { id: "overview", label: "Tổng hợp toàn diện", icon: LayoutDashboard },
    { id: "buyer", label: "Phân tích Khách hàng", icon: Users },
    { id: "opportunity", label: "Phân tích Cơ hội & Đơn hàng", icon: Briefcase },
  ];

  // Extract Overview Data from the single unified response
  const buyerPrimary = (buyerData?.kpis ??
    buyerData?.buyer_metrics ??
    buyerData?.summary ??
    buyerData?.company_summary ??
    {}) as Record<string, unknown>;
  const buyerGov = (buyerData?.governance_alerts ?? {}) as Record<string, unknown>;
  const buyerBusinessResults = (buyerData?.business_results ?? {}) as Record<string, unknown>;
  const buyerCharts = (buyerData?.charts ?? {}) as {
    status_distribution?: ChartItemApi[];
  };

  const oppKpis = (oppData?.kpis ?? {}) as Record<string, unknown>;
  const oppStages = (oppData?.pipeline_by_stage ?? []) as Array<{
    stage: string;
    label: string;
    count: number;
  }>;
  const oppCharts = (oppData?.charts ?? {}) as {
    outcome_distribution?: ChartItemApi[];
    alert_breakdown?: ChartItemApi[];
  };

  const buyerOpenAlertsTotal = unified?.cross_module.buyer_open_alerts ?? 0;
  const oppOpenAlertsTotal = unified?.cross_module.opportunity_open_alerts ?? 0;
  const totalOpenAlerts = unified?.cross_module.total_open_alerts ?? 0;

  const buyerPendingApprovals =
    unified?.cross_module.buyer_pending_approvals ?? Number(buyerGov.pending_approvals ?? 0);
  const oppPendingApprovals = unified?.cross_module.opportunity_pending_approvals ?? 0;
  const orderPendingApprovals = unified?.cross_module.export_order_pending_approvals ?? 0;
  const oppAndOrderPendingApprovals = oppPendingApprovals + orderPendingApprovals;
  const totalPendingApprovals =
    unified?.cross_module.total_pending_approvals ??
    buyerPendingApprovals + oppAndOrderPendingApprovals;
  const deptOverdueTotal =
    Number(buyerGov.overdue_next_actions ?? 0) + Number(oppKpis.overdue_next_actions ?? 0);
  const deptOverdueAndApprovals = deptOverdueTotal + totalPendingApprovals;

  const wonFullCount = Number(oppKpis.won_full_deposit_count ?? 0);
  const wonOverrideCount = Number(oppKpis.won_override_count ?? 0);
  const totalWonCount = wonFullCount + wonOverrideCount;
  const totalOrdersCount =
    buyerBusinessResults.total_orders !== undefined
      ? Number(buyerBusinessResults.total_orders)
      : null;

  // Cross-module chart datasets pre-computed by backend
  const mergedTrend = unified?.cross_module.merged_monthly_trend ?? [];
  const acquisitionTrendData = mergedTrend.map((row) => ({
    label: row.month,
    primary: row.new_buyers,
    secondary: row.new_opportunities,
  }));
  const profitTrendData = mergedTrend.map((row) => ({
    label: row.month,
    primary: parseChartNum(row.estimated_profit_usd),
    secondary: parseChartNum(row.actual_order_profit_usd),
  }));

  const buyerSparkValues = mergedTrend.map((r) => r.new_buyers);
  const oppSparkValues = mergedTrend.map((r) => r.new_opportunities);
  const actualProfitSparkValues = mergedTrend.map((r) => parseChartNum(r.actual_order_profit_usd));

  const sixMonthNewBuyers = mergedTrend.reduce((acc, r) => acc + r.new_buyers, 0);
  const sixMonthNewOpps = mergedTrend.reduce((acc, r) => acc + r.new_opportunities, 0);

  // Substantive engagement health gauge (exact ratio from backend totals)
  const totalBuyersCount =
    resolvedView === "sales_rep"
      ? Number(buyerPrimary.total_my_buyers ?? 0)
      : Number(buyerPrimary.total_buyers ?? 0);
  const substantiveBuyersCount =
    resolvedView === "sales_rep"
      ? Math.max(
          0,
          totalBuyersCount - Number(buyerPrimary.buyers_without_substantive_interaction ?? 0)
        )
      : Number(
          buyerPrimary.substantive_buyers ??
            buyerPrimary.buyers_with_substantive_interaction ??
            0
        );
  const substantiveRatePct =
    totalBuyersCount > 0 ? Math.round((substantiveBuyersCount / totalBuyersCount) * 100) : 0;

  interface ExecutiveKpi {
    key: string;
    label: string;
    value: string;
    sub?: string;
    accent: string;
    iconBg: string;
    icon: typeof Users;
    to: string;
    hero?: boolean;
    sparkline?: { values: number[]; variant: "bar" | "line"; color: string };
  }

  const executiveKpis: ExecutiveKpi[] =
    resolvedView === "sales_rep"
      ? [
          {
            key: "my_buyers",
            label: "Khách hàng phụ trách",
            value: formatNumberVi(Number(buyerPrimary.total_my_buyers ?? 0)),
            sub: `Đang phát triển: ${formatNumberVi(Number(buyerPrimary.developing_buyers ?? 0))} · Chưa thực chất: ${formatNumberVi(Number(buyerPrimary.buyers_without_substantive_interaction ?? 0))}`,
            accent: "text-slate-900",
            iconBg: "bg-brand-50 text-brand-600",
            icon: Users,
            to: "/buyers",
            sparkline: { values: buyerSparkValues, variant: "bar", color: "#3366f0" },
          },
          {
            key: "my_opps",
            label: "Cơ hội đang mở",
            value: formatNumberVi(Number(oppKpis.active_opportunities ?? 0)),
            sub: `Tổng phụ trách: ${formatNumberVi(Number(oppKpis.total_assigned_opportunities ?? 0))} · Tạm hoãn: ${formatNumberVi(Number(oppKpis.on_hold_opportunities ?? 0))}`,
            accent: "text-slate-900",
            iconBg: "bg-sky-50 text-sky-600",
            icon: Briefcase,
            to: "/opportunities",
            sparkline: { values: oppSparkValues, variant: "line", color: "#64748b" },
          },
          {
            key: "actual_profit",
            label: "LN thực đơn hàng (USD)",
            value: formatNumberVi(String(oppKpis.actual_order_profit_usd ?? "0")),
            sub: oppKpis.kpi_target_usd
              ? `KPI ${String(oppKpis.kpi_period ?? "")}: ${String(oppKpis.kpi_completion_pct ?? "0")}% / ${formatNumberVi(String(oppKpis.kpi_target_usd))} USD`
              : `Won: ${formatNumberVi(wonFullCount)} đủ cọc · ${formatNumberVi(wonOverrideCount)} ngoại lệ`,
            accent: "text-white",
            iconBg: "bg-white/15 text-white",
            icon: TrendingUp,
            to: "/export-orders",
            hero: true,
            sparkline: { values: actualProfitSparkValues, variant: "line", color: "#ffffff" },
          },
          {
            key: "est_profit",
            label: "LN dự kiến (USD)",
            value: formatNumberVi(String(oppKpis.estimated_profit_usd ?? "0")),
            sub: `Báo giá chờ duyệt: ${formatNumberVi(Number(oppKpis.pending_quotations ?? 0))}`,
            accent: "text-indigo-700",
            iconBg: "bg-indigo-50 text-indigo-600",
            icon: DollarSign,
            to: "/opportunities",
          },
          {
            key: "buyer_tasks",
            label: "Chăm sóc KH (Hôm nay / Quá hạn)",
            value: formatNumberVi(
              Number(buyerPrimary.tasks_today ?? 0) + Number(buyerPrimary.overdue_tasks ?? 0)
            ),
            sub: `Quá hạn: ${formatNumberVi(Number(buyerPrimary.overdue_tasks ?? 0))} · Hôm nay: ${formatNumberVi(Number(buyerPrimary.tasks_today ?? 0))}`,
            accent: Number(buyerPrimary.overdue_tasks ?? 0) > 0 ? "text-red-600" : "text-slate-900",
            iconBg:
              Number(buyerPrimary.overdue_tasks ?? 0) > 0
                ? "bg-red-50 text-red-600"
                : "bg-slate-100 text-slate-500",
            icon: Clock,
            to: "/alerts?tab=todo",
          },
          {
            key: "opp_tasks",
            label: "Next Action Cơ hội",
            value: formatNumberVi(Number(oppKpis.open_next_actions ?? 0)),
            sub: `Quá hạn: ${formatNumberVi(Number(oppKpis.overdue_next_actions ?? 0))}`,
            accent:
              Number(oppKpis.overdue_next_actions ?? 0) > 0 ? "text-red-600" : "text-slate-900",
            iconBg:
              Number(oppKpis.overdue_next_actions ?? 0) > 0
                ? "bg-red-50 text-red-600"
                : "bg-slate-100 text-slate-500",
            icon: AlertTriangle,
            to: "/alerts?tab=todo",
          },
        ]
      : [
          {
            key: "total_buyers",
            label: "Tổng khách hàng",
            value: formatNumberVi(Number(buyerPrimary.total_buyers ?? 0)),
            sub:
              buyerPrimary.unique_master_buyers !== undefined
                ? `Master duy nhất: ${formatNumberVi(Number(buyerPrimary.unique_master_buyers ?? 0))} · Đa phòng: ${formatNumberVi(Number(buyerPrimary.multi_department_masters ?? 0))} · Mới 30 ngày: ${formatNumberVi(Number(buyerPrimary.new_buyers_30d ?? 0))}`
                : `Mới 30 ngày: ${formatNumberVi(Number(buyerPrimary.new_buyers_30d ?? 0))} · Thực chất: ${formatNumberVi(substantiveBuyersCount)}`,
            accent: "text-slate-900",
            iconBg: "bg-brand-50 text-brand-600",
            icon: Users,
            to: "/buyers",
            sparkline: { values: buyerSparkValues, variant: "bar", color: "#3366f0" },
          },
          {
            key: "total_opps",
            label: "Tổng cơ hội",
            value: formatNumberVi(Number(oppKpis.total_opportunities ?? 0)),
            sub: `Chuyển đổi: ${String(oppKpis.conversion_rate_pct ?? "0")}% · Lost: ${formatNumberVi(Number(oppKpis.lost_count ?? 0))}`,
            accent: "text-slate-900",
            iconBg: "bg-sky-50 text-sky-600",
            icon: Briefcase,
            to: "/opportunities",
            sparkline: { values: oppSparkValues, variant: "line", color: "#64748b" },
          },
          {
            key: "est_profit",
            label: "LN dự kiến (USD)",
            value: formatNumberVi(String(oppKpis.estimated_profit_usd ?? "0")),
            sub: `DT dự kiến: ${formatNumberVi(String(oppKpis.estimated_revenue_usd ?? "0"))} USD`,
            accent: "text-indigo-700",
            iconBg: "bg-indigo-50 text-indigo-600",
            icon: DollarSign,
            to: "/opportunities/reports",
          },
          {
            key: "actual_profit",
            label: "LN thực đơn hàng (USD)",
            value: formatNumberVi(String(oppKpis.actual_order_profit_usd ?? "0")),
            sub: oppKpis.kpi_target_usd
              ? `KPI ${String(oppKpis.kpi_period ?? "")}: ${String(oppKpis.kpi_completion_pct ?? "0")}% · Chỉ tiêu ${formatNumberVi(String(oppKpis.kpi_target_usd))} USD`
              : totalOrdersCount !== null
                ? `${formatNumberVi(totalOrdersCount)} đơn xác nhận · Không tính trùng`
                : "Đơn xác nhận · Không tính trùng",
            accent: "text-white",
            iconBg: "bg-white/15 text-white",
            icon: TrendingUp,
            to: "/export-orders",
            hero: true,
            sparkline: { values: actualProfitSparkValues, variant: "line", color: "#ffffff" },
          },
          {
            key: "est_revenue",
            label: "Doanh thu dự kiến (USD)",
            value: formatNumberVi(String(oppKpis.estimated_revenue_usd ?? "0")),
            sub: "Tổng cơ hội chưa Lost",
            accent: "text-sky-700",
            iconBg: "bg-sky-50 text-sky-600",
            icon: BarChart3,
            to: "/opportunities/reports",
          },
          {
            key: "won_total",
            label: "Chốt thành công (Won)",
            value: formatNumberVi(totalWonCount),
            sub: `Đủ Deposit: ${formatNumberVi(wonFullCount)} · Ngoại lệ GĐ: ${formatNumberVi(wonOverrideCount)}`,
            accent: totalWonCount > 0 ? "text-emerald-700" : "text-slate-700",
            iconBg:
              totalWonCount > 0
                ? "bg-emerald-50 text-emerald-600"
                : "bg-slate-100 text-slate-400",
            icon: CheckCircle2,
            to: "/opportunities",
          },
          {
            key: "all_alerts",
            label: "Tổng cảnh báo mở",
            value: formatNumberVi(totalOpenAlerts),
            sub: `Khách hàng: ${formatNumberVi(buyerOpenAlertsTotal)} · Cơ hội: ${formatNumberVi(oppOpenAlertsTotal)}`,
            accent: totalOpenAlerts > 0 ? "text-amber-700" : "text-slate-600",
            iconBg:
              totalOpenAlerts > 0
                ? "bg-amber-50 text-amber-600"
                : "bg-slate-100 text-slate-400",
            icon: AlertTriangle,
            to: "/alerts",
          },
          resolvedView === "dept_manager"
            ? {
                key: "dept_overdue_approvals",
                label: "Quá hạn & Chờ duyệt phòng",
                value: formatNumberVi(deptOverdueAndApprovals),
                sub: `Quá hạn: ${formatNumberVi(deptOverdueTotal)} · Chờ duyệt: ${formatNumberVi(totalPendingApprovals)}`,
                accent: deptOverdueAndApprovals > 0 ? "text-red-600" : "text-slate-600",
                iconBg:
                  deptOverdueAndApprovals > 0
                    ? "bg-red-50 text-red-600"
                    : "bg-slate-100 text-slate-400",
                icon: Clock,
                to:
                  totalPendingApprovals === 0 && deptOverdueTotal > 0
                    ? "/alerts?tab=todo"
                    : buyerPendingApprovals === 0 && oppAndOrderPendingApprovals > 0
                      ? "/opportunities/approvals"
                      : "/buyers/approvals",
              }
            : {
                key: "cross_dept_duplicates",
                label: "Quan sát trùng liên phòng",
                value: formatNumberVi(
                  Number(
                    buyerPrimary.cross_department_duplicates ??
                      buyerPrimary.cross_dept_duplicates_in_group ??
                      0
                  )
                ),
                sub: "Chỉ phục vụ quan sát có hệ thống (xử lý nội bộ)",
                accent:
                  Number(
                    buyerPrimary.cross_department_duplicates ??
                      buyerPrimary.cross_dept_duplicates_in_group ??
                      0
                  ) > 0
                    ? "text-amber-700"
                    : "text-slate-600",
                iconBg:
                  Number(
                    buyerPrimary.cross_department_duplicates ??
                      buyerPrimary.cross_dept_duplicates_in_group ??
                      0
                  ) > 0
                    ? "bg-amber-50 text-amber-600"
                    : "bg-slate-100 text-slate-400",
                icon: Layers,
                to: "/alerts?tab=duplicates",
              },
        ];

  const buyerStatusData: ChartDatum[] = (buyerCharts.status_distribution ?? []).map((item) => ({
    ...item,
    color: BUYER_STATUS_COLORS[item.key] ?? "#3366f0",
  }));

  const oppStageData: ChartDatum[] = oppStages.map((st) => ({
    key: st.stage,
    label: st.label,
    value: st.count,
    color: OPP_STAGE_COLORS[st.stage] ?? "#3366f0",
  }));

  const outcomeDonutData: ChartDatum[] = (oppCharts.outcome_distribution ?? []).map((item) => ({
    ...item,
    color: OUTCOME_COLORS[item.key] ?? "#3366f0",
  }));

  const oppAlertChartData: ChartDatum[] = (oppCharts.alert_breakdown ?? []).map((item) => ({
    ...item,
    color: ALERT_COLORS[item.key] ?? "#f59e0b",
  }));

  const groupCrossRows = unified?.cross_module.group_cross_comparison ?? [];
  const hasGroupCrossCompare = resolvedView === "director" && groupCrossRows.length > 0;
  const crossGroupChartData = groupCrossRows.map((g) => ({
    label: g.group_name,
    subLabel: `${g.department_count} phòng`,
    values: {
      buyers: g.total_buyers,
      opps: g.total_opportunities,
      won: g.won_total,
    },
  }));

  const crossGroupSeries = [
    { key: "buyers", label: "Khách hàng", color: "#3366f0" },
    { key: "opps", label: "Cơ hội", color: "#6366f1" },
    { key: "won", label: "Chốt Won", color: "#10b981" },
  ];

  const loadingSkeleton = (
    <div className="space-y-4 animate-pulse">
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
        {[1, 2, 3, 4, 5, 6, 7, 8].map((i) => (
          <div key={i} className="h-24 bg-white border border-slate-200/70 rounded-2xl shadow-bento" />
        ))}
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-7 h-72 bg-white border border-slate-200/70 rounded-2xl shadow-bento" />
        <div className="lg:col-span-5 h-72 bg-white border border-slate-200/70 rounded-2xl shadow-bento" />
      </div>
    </div>
  );

  return (
    <div className="space-y-4">
      {/* Bento Greeting + Perspective Header */}
      <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-2">
        <div className="min-w-0">
          <h1 className="text-xl sm:text-2xl font-bold text-slate-900 tracking-tight">
            Xin chào, {user?.full_name ?? "bạn"}!
          </h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Góc nhìn: <strong className="text-slate-700">{VIEW_LABELS[resolvedView] ?? resolvedView}</strong> · Hợp nhất Khách hàng → Cơ hội → Đơn hàng & Lợi nhuận thực tế (USD).
          </p>
        </div>
        <TabBar
          variant="segmented"
          items={topTabs}
          activeId={activeTab}
          onChange={handleTabChange}
          className="bg-white/90 shadow-bento p-1 rounded-xl border-slate-200/80"
        />
      </div>

      {unifiedQuery.isError ? (
        <div className="rounded-2xl bg-red-50 border border-red-200 p-5 text-sm text-red-700">
          Không thể tải dữ liệu Tổng quan hợp nhất. Vui lòng thử tải lại trang.
        </div>
      ) : unifiedQuery.isLoading || !unified || !buyerData || !oppData ? (
        loadingSkeleton
      ) : (
        <>
          {/* TAB 1: Tổng hợp toàn diện (Bento Grid Layout) */}
          {activeTab === "overview" && (
            <div className="space-y-4">
              {/* Row 1: Bento KPI Strip with Signature Viet Delta Blue Hero Card */}
              <div
                className={`grid ${
                  executiveKpis.length === 6
                    ? "grid-cols-1 sm:grid-cols-2 lg:grid-cols-3"
                    : "grid-cols-1 sm:grid-cols-2 lg:grid-cols-4"
                } gap-3.5`}
              >
                {executiveKpis.map((card) => {
                  const Icon = card.icon;
                  if (card.hero) {
                    return (
                      <Link
                        key={card.key}
                        to={card.to}
                        className="group relative overflow-hidden rounded-2xl bg-gradient-to-br from-brand-600 via-brand-600 to-brand-700 text-white p-4 shadow-bento hover:shadow-bento-hover transition-all flex items-center justify-between gap-3"
                      >
                        <div className="min-w-0 space-y-1 z-10">
                          <p className="text-[11px] font-medium text-brand-100 truncate">
                            {card.label}
                          </p>
                          <p className="text-xl sm:text-2xl font-bold leading-tight tabular-nums tracking-tight">
                            {card.value}
                          </p>
                          {card.sub && (
                            <p className="text-[11px] text-brand-100/90 truncate">{card.sub}</p>
                          )}
                        </div>
                        {card.sparkline ? (
                          <div className="shrink-0 opacity-95">
                            <MiniSparkline
                              values={card.sparkline.values}
                              variant={card.sparkline.variant}
                              color={card.sparkline.color}
                              className="w-20 h-11"
                            />
                          </div>
                        ) : (
                          <span className="p-2.5 rounded-xl bg-white/15 shrink-0">
                            <Icon className="h-5 w-5" />
                          </span>
                        )}
                      </Link>
                    );
                  }

                  return (
                    <Link
                      key={card.key}
                      to={card.to}
                      className="bento-card-interactive p-4 flex items-center justify-between gap-3"
                    >
                      <div className="min-w-0 space-y-1">
                        <div className="flex items-center gap-2">
                          <span className={`p-1.5 rounded-lg shrink-0 ${card.iconBg}`}>
                            <Icon className="h-3.5 w-3.5" />
                          </span>
                          <p className="text-xs font-medium text-slate-500 truncate">
                            {card.label}
                          </p>
                        </div>
                        <p
                          className={`text-xl font-bold leading-tight tabular-nums tracking-tight ${card.accent}`}
                        >
                          {card.value}
                        </p>
                        {card.sub && (
                          <p className="text-[11px] text-slate-500 truncate">{card.sub}</p>
                        )}
                      </div>
                      {card.sparkline && (
                        <div className="shrink-0">
                          <MiniSparkline
                            values={card.sparkline.values}
                            variant={card.sparkline.variant}
                            color={card.sparkline.color}
                            className="w-20 h-10"
                          />
                        </div>
                      )}
                    </Link>
                  );
                })}
              </div>

              {/* Row 2: Bento Primary Analytics — Smooth 6-Month Trend (7 cols) + Health Gauge / Breakdown (5 cols) */}
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
                <section className="lg:col-span-7 bento-card p-5 space-y-4">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                        <TrendingUp className="h-4 w-4 text-brand-600" />
                        Xu hướng 6 tháng hợp nhất
                      </h2>
                      <p className="text-xs text-slate-500 mt-0.5">
                        {trendMode === "acquisition"
                          ? "So sánh nhịp phát triển Khách hàng mới và Cơ hội kinh doanh theo tháng"
                          : "Đối chiếu Lợi nhuận dự kiến và Lợi nhuận thực đơn hàng xuất khẩu (USD)"}
                      </p>
                    </div>
                    <div className="inline-flex rounded-xl bg-[#F4F7FE] p-1 text-xs shrink-0 border border-slate-200/70">
                      <button
                        type="button"
                        onClick={() => setTrendMode("acquisition")}
                        className={`px-2.5 py-1 rounded-lg font-medium transition-all ${
                          trendMode === "acquisition"
                            ? "bg-white text-brand-700 shadow-xs font-semibold"
                            : "text-slate-500 hover:text-slate-800"
                        }`}
                      >
                        KH & Cơ hội mới
                      </button>
                      <button
                        type="button"
                        onClick={() => setTrendMode("profit")}
                        className={`px-2.5 py-1 rounded-lg font-medium transition-all ${
                          trendMode === "profit"
                            ? "bg-white text-brand-700 shadow-xs font-semibold"
                            : "text-slate-500 hover:text-slate-800"
                        }`}
                      >
                        Lợi nhuận (USD)
                      </button>
                    </div>
                  </div>

                  {/* Bento inset metric callouts */}
                  <div className="grid grid-cols-2 gap-3">
                    <div className="rounded-xl bg-[#F8FAFF] border border-slate-200/60 px-3.5 py-2.5">
                      <p className="text-[11px] font-medium text-slate-500">
                        {trendMode === "acquisition" ? "Khách hàng mới (6 tháng)" : "LN dự kiến hiện tại"}
                      </p>
                      <p className="text-base sm:text-lg font-bold text-slate-900 tabular-nums mt-0.5">
                        {trendMode === "acquisition"
                          ? formatNumberVi(sixMonthNewBuyers)
                          : `${formatNumberVi(String(oppKpis.estimated_profit_usd ?? "0"))} USD`}
                      </p>
                    </div>
                    <div className="rounded-xl bg-[#F8FAFF] border border-slate-200/60 px-3.5 py-2.5">
                      <p className="text-[11px] font-medium text-slate-500">
                        {trendMode === "acquisition" ? "Cơ hội mới (6 tháng)" : "LN thực đơn hàng"}
                      </p>
                      <p className="text-base sm:text-lg font-bold text-brand-700 tabular-nums mt-0.5">
                        {trendMode === "acquisition"
                          ? formatNumberVi(sixMonthNewOpps)
                          : `${formatNumberVi(String(oppKpis.actual_order_profit_usd ?? "0"))} USD`}
                      </p>
                    </div>
                  </div>

                  {trendMode === "acquisition" ? (
                    <TrendAreaChart
                      data={acquisitionTrendData}
                      primaryLabel="Khách hàng mới"
                      secondaryLabel="Cơ hội mới"
                      primaryColor="#3366f0"
                      secondaryColor="#6366f1"
                    />
                  ) : (
                    <TrendAreaChart
                      data={profitTrendData}
                      primaryLabel="LN dự kiến (USD)"
                      secondaryLabel="LN thực tế (USD)"
                      primaryColor="#6366f1"
                      secondaryColor="#10b981"
                      valueFormatter={(v) => `${formatNumberVi(Math.round(v))} USD`}
                      tickFormatter={formatCompactUsdTick}
                    />
                  )}
                </section>

                <section className="lg:col-span-5 bento-card p-5 flex flex-col justify-between space-y-4">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="min-w-0">
                      <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                        {rightCardMode === "gauge" ? (
                          <Activity className="h-4 w-4 text-brand-600" />
                        ) : rightCardMode === "primary" && hasGroupCrossCompare ? (
                          <Building2 className="h-4 w-4 text-brand-600" />
                        ) : rightCardMode === "secondary" && !hasGroupCrossCompare ? (
                          <AlertTriangle className="h-4 w-4 text-amber-600" />
                        ) : (
                          <Sparkles className="h-4 w-4 text-emerald-600" />
                        )}
                        {rightCardMode === "gauge"
                          ? "Hiệu quả tương tác thực chất"
                          : rightCardMode === "primary"
                            ? hasGroupCrossCompare
                              ? "So sánh Nhóm A vs Nhóm B"
                              : "Cơ cấu kết quả Cơ hội"
                            : hasGroupCrossCompare
                              ? "Cơ cấu kết quả Cơ hội"
                              : "Cảnh báo Cơ hội đang mở"}
                      </h2>
                      <p className="text-xs text-slate-500 mt-0.5">
                        {rightCardMode === "gauge"
                          ? "Tỷ lệ Buyer đã phát sinh tương tác 2 chiều thực chất"
                          : rightCardMode === "primary" && hasGroupCrossCompare
                            ? "Đối chiếu Khách hàng, Cơ hội & lượt chốt Won"
                            : rightCardMode === "secondary" && !hasGroupCrossCompare
                              ? "Phân bổ 5 nhóm cảnh báo rủi ro đang mở"
                              : "Tách bạch Won đủ Deposit và Won ngoại lệ Giám đốc"}
                      </p>
                    </div>

                    <div className="inline-flex rounded-xl bg-[#F4F7FE] p-0.5 text-[11px] shrink-0 border border-slate-200/70">
                      <button
                        type="button"
                        onClick={() => setRightCardMode("gauge")}
                        className={`px-2 py-1 rounded-lg font-medium transition-all ${
                          rightCardMode === "gauge"
                            ? "bg-white text-brand-700 shadow-xs font-semibold"
                            : "text-slate-500 hover:text-slate-800"
                        }`}
                      >
                        Hiệu suất
                      </button>
                      <button
                        type="button"
                        onClick={() => setRightCardMode("primary")}
                        className={`px-2 py-1 rounded-lg font-medium transition-all ${
                          rightCardMode === "primary"
                            ? "bg-white text-brand-700 shadow-xs font-semibold"
                            : "text-slate-500 hover:text-slate-800"
                        }`}
                      >
                        {hasGroupCrossCompare ? "Theo Nhóm" : "Kết quả"}
                      </button>
                      <button
                        type="button"
                        onClick={() => setRightCardMode("secondary")}
                        className={`px-2 py-1 rounded-lg font-medium transition-all ${
                          rightCardMode === "secondary"
                            ? "bg-white text-brand-700 shadow-xs font-semibold"
                            : "text-slate-500 hover:text-slate-800"
                        }`}
                      >
                        {hasGroupCrossCompare ? "Kết quả" : "Cảnh báo"}
                      </button>
                    </div>
                  </div>

                  {rightCardMode === "gauge" ? (
                    <div className="flex-1 flex flex-col items-center justify-center py-2 space-y-4">
                      <div className="text-center">
                        <p className="text-xs text-slate-500">Buyer có tương tác thực chất</p>
                        <p className="text-2xl font-bold text-brand-700 tabular-nums mt-0.5">
                          {formatNumberVi(substantiveBuyersCount)}
                          <span className="text-base font-semibold text-slate-400">
                            /{formatNumberVi(totalBuyersCount)}
                          </span>
                        </p>
                      </div>
                      <SemiCircleGauge
                        percent={substantiveRatePct}
                        label="Tỷ lệ chăm sóc thực chất"
                        color="#3366f0"
                      />
                      <div className="w-full grid grid-cols-3 gap-2 pt-2 border-t border-slate-100 text-center tabular-nums">
                        <div>
                          <p className="text-[11px] text-slate-400">Won đủ cọc</p>
                          <p className="text-sm font-bold text-emerald-700">
                            {formatNumberVi(wonFullCount)}
                          </p>
                        </div>
                        <div>
                          <p className="text-[11px] text-slate-400">Ngoại lệ GĐ</p>
                          <p className="text-sm font-bold text-violet-700">
                            {formatNumberVi(wonOverrideCount)}
                          </p>
                        </div>
                        <div>
                          <p className="text-[11px] text-slate-400">Cảnh báo mở</p>
                          <p
                            className={`text-sm font-bold ${
                              totalOpenAlerts > 0 ? "text-amber-700" : "text-slate-700"
                            }`}
                          >
                            {formatNumberVi(totalOpenAlerts)}
                          </p>
                        </div>
                      </div>
                    </div>
                  ) : rightCardMode === "primary" ? (
                    hasGroupCrossCompare ? (
                      <GroupedBarChart data={crossGroupChartData} series={crossGroupSeries} />
                    ) : (
                      <DonutChart
                        data={outcomeDonutData}
                        centerLabel="Tổng cơ hội"
                        emptyText="Chưa có cơ hội trong phạm vi."
                      />
                    )
                  ) : hasGroupCrossCompare ? (
                    <DonutChart
                      data={outcomeDonutData}
                      centerLabel="Tổng cơ hội"
                      emptyText="Chưa có cơ hội trong phạm vi."
                    />
                  ) : (
                    <HorizontalBarChart
                      data={oppAlertChartData}
                      showPercentOfTotal={false}
                      emptyText="Không có cảnh báo cơ hội đang mở."
                    />
                  )}
                </section>
              </div>

              {/* Row 3: Dual Funnel Bento Row — Buyer Funnel vs Opportunity Pipeline */}
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
                <section className="lg:col-span-6 bento-card p-5 space-y-3.5">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                        <Users className="h-4 w-4 text-brand-600" />
                        Phễu trạng thái Khách hàng (6 bước)
                      </h2>
                      <p className="text-xs text-slate-500 mt-0.5">
                        Tiến độ phát triển hồ sơ Buyer trong phạm vi quản lý
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => handleTabChange("buyer")}
                      className="inline-flex items-center gap-1 text-xs font-semibold text-brand-700 hover:underline shrink-0"
                    >
                      Chi tiết
                      <ArrowRight className="h-3.5 w-3.5" />
                    </button>
                  </div>
                  <HorizontalBarChart
                    data={buyerStatusData}
                    emptyText="Chưa có khách hàng trong phạm vi."
                  />
                </section>

                <section className="lg:col-span-6 bento-card p-5 space-y-3.5">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                        <Briefcase className="h-4 w-4 text-indigo-600" />
                        Phễu Pipeline Cơ hội (7 giai đoạn)
                      </h2>
                      <p className="text-xs text-slate-500 mt-0.5">
                        Phân bổ cơ hội thương mại qua 7 bước bán hàng xuất khẩu
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => handleTabChange("opportunity")}
                      className="inline-flex items-center gap-1 text-xs font-semibold text-brand-700 hover:underline shrink-0"
                    >
                      Chi tiết
                      <ArrowRight className="h-3.5 w-3.5" />
                    </button>
                  </div>
                  <HorizontalBarChart
                    data={oppStageData}
                    emptyText="Chưa có cơ hội kinh doanh trong phạm vi."
                  />
                </section>
              </div>
            </div>
          )}

          {/* TAB 2: Phân tích Khách hàng (01-buyer embedded, reuses unified payload) */}
          {activeTab === "buyer" && <DashboardPage embedded data={buyerData} />}

          {/* TAB 3: Phân tích Cơ hội & Đơn hàng (02-opportunity embedded, reuses unified payload) */}
          {activeTab === "opportunity" && (
            <OpportunityDashboardPage embedded data={oppData} />
          )}
        </>
      )}
    </div>
  );
}
