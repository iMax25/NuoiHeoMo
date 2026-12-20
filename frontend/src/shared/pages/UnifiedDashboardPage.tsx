import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import {
  AlertTriangle,
  ArrowRight,
  BarChart3,
  Briefcase,
  Building2,
  CalendarClock,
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
  approaching: "#3b82f6",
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
  active: "#3b82f6",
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
  opp_pending_approval_overdue: "#3b82f6",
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

  const [agendaFilter, setAgendaFilter] = useState<"all" | "buyer" | "opportunity">("all");
  const [trendMode, setTrendMode] = useState<"acquisition" | "profit">("acquisition");
  const [rightCardMode, setRightCardMode] = useState<"primary" | "secondary">("primary");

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

  const showAgenda = resolvedView === "sales_rep" || resolvedView === "dept_manager";
  const dueAgenda = unified?.due_agenda;
  const filteredAgenda = useMemo(() => {
    const items = dueAgenda?.items ?? [];
    if (agendaFilter === "all") return items;
    return items.filter((item) => item.kind === agendaFilter);
  }, [dueAgenda?.items, agendaFilter]);

  if (!canView) {
    return (
      <div className="rounded-xl bg-amber-50 border border-amber-200 p-5 flex items-start gap-3 text-sm text-amber-900">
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

  interface ExecutiveKpi {
    key: string;
    label: string;
    value: string;
    sub?: string;
    accent: string;
    iconBg: string;
    icon: typeof Users;
    to: string;
  }

  const wonFullCount = Number(oppKpis.won_full_deposit_count ?? 0);
  const wonOverrideCount = Number(oppKpis.won_override_count ?? 0);
  const totalWonCount = wonFullCount + wonOverrideCount;
  const totalOrdersCount =
    buyerBusinessResults.total_orders !== undefined
      ? Number(buyerBusinessResults.total_orders)
      : null;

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
          },
          {
            key: "my_opps",
            label: "Cơ hội đang mở",
            value: formatNumberVi(Number(oppKpis.active_opportunities ?? 0)),
            sub: `Tổng phụ trách: ${formatNumberVi(Number(oppKpis.total_assigned_opportunities ?? 0))} · Tạm hoãn: ${formatNumberVi(Number(oppKpis.on_hold_opportunities ?? 0))}`,
            accent: "text-blue-700",
            iconBg: "bg-blue-50 text-blue-600",
            icon: Briefcase,
            to: "/opportunities",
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
            key: "actual_profit",
            label: "LN thực đơn hàng (USD)",
            value: formatNumberVi(String(oppKpis.actual_order_profit_usd ?? "0")),
            sub: `Won: ${formatNumberVi(wonFullCount)} đủ cọc · ${formatNumberVi(wonOverrideCount)} ngoại lệ`,
            accent: "text-emerald-700",
            iconBg: "bg-emerald-50 text-emerald-600",
            icon: TrendingUp,
            to: "/export-orders",
          },
          {
            key: "buyer_tasks",
            label: "Chăm sóc KH (Hôm nay / Quá hạn)",
            value: formatNumberVi(
              Number(buyerPrimary.tasks_today ?? 0) + Number(buyerPrimary.overdue_tasks ?? 0)
            ),
            sub: `Quá hạn: ${formatNumberVi(Number(buyerPrimary.overdue_tasks ?? 0))} · Hôm nay: ${formatNumberVi(Number(buyerPrimary.tasks_today ?? 0))}`,
            accent: Number(buyerPrimary.overdue_tasks ?? 0) > 0 ? "text-red-600" : "text-slate-600",
            iconBg:
              Number(buyerPrimary.overdue_tasks ?? 0) > 0
                ? "bg-red-50 text-red-600"
                : "bg-slate-100 text-slate-400",
            icon: Clock,
            to: "/buyers?overdue_only=true",
          },
          {
            key: "opp_tasks",
            label: "Next Action Cơ hội",
            value: formatNumberVi(Number(oppKpis.open_next_actions ?? 0)),
            sub: `Quá hạn: ${formatNumberVi(Number(oppKpis.overdue_next_actions ?? 0))}`,
            accent: Number(oppKpis.overdue_next_actions ?? 0) > 0 ? "text-red-600" : "text-slate-600",
            iconBg:
              Number(oppKpis.overdue_next_actions ?? 0) > 0
                ? "bg-red-50 text-red-600"
                : "bg-slate-100 text-slate-400",
            icon: AlertTriangle,
            to: "/opportunities/alerts",
          },
        ]
      : [
          {
            key: "total_buyers",
            label: "Tổng khách hàng",
            value: formatNumberVi(Number(buyerPrimary.total_buyers ?? 0)),
            sub: `Mới 30 ngày: ${formatNumberVi(Number(buyerPrimary.new_buyers_30d ?? 0))} · Thực chất: ${formatNumberVi(Number(buyerPrimary.substantive_buyers ?? buyerPrimary.buyers_with_substantive_interaction ?? 0))}`,
            accent: "text-slate-900",
            iconBg: "bg-brand-50 text-brand-600",
            icon: Users,
            to: "/buyers",
          },
          {
            key: "total_opps",
            label: "Tổng cơ hội",
            value: formatNumberVi(Number(oppKpis.total_opportunities ?? 0)),
            sub: `Chuyển đổi thực tế: ${String(oppKpis.conversion_rate_pct ?? "0")}% · Lost: ${formatNumberVi(Number(oppKpis.lost_count ?? 0))}`,
            accent: "text-blue-700",
            iconBg: "bg-blue-50 text-blue-600",
            icon: Briefcase,
            to: "/opportunities",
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
            key: "est_profit",
            label: "LN dự kiến (USD)",
            value: formatNumberVi(String(oppKpis.estimated_profit_usd ?? "0")),
            sub: "Quy đổi chuẩn USD",
            accent: "text-indigo-700",
            iconBg: "bg-indigo-50 text-indigo-600",
            icon: DollarSign,
            to: "/opportunities/reports",
          },
          {
            key: "actual_profit",
            label: "LN thực đơn hàng (USD)",
            value: formatNumberVi(String(oppKpis.actual_order_profit_usd ?? "0")),
            sub:
              totalOrdersCount !== null
                ? `${formatNumberVi(totalOrdersCount)} đơn xác nhận · Không tính trùng`
                : "Đơn xác nhận · Không tính trùng",
            accent: "text-emerald-700",
            iconBg: "bg-emerald-50 text-emerald-600",
            icon: TrendingUp,
            to: "/export-orders",
          },
          {
            key: "won_total",
            label: "Chốt thành công (Won)",
            value: formatNumberVi(totalWonCount),
            sub: `Đủ Deposit: ${formatNumberVi(wonFullCount)} · Ngoại lệ GĐ: ${formatNumberVi(wonOverrideCount)}`,
            accent: totalWonCount > 0 ? "text-emerald-700" : "text-slate-600",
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
            accent: totalOpenAlerts > 0 ? "text-amber-700" : "text-slate-500",
            iconBg:
              totalOpenAlerts > 0
                ? "bg-amber-50 text-amber-600"
                : "bg-slate-100 text-slate-400",
            icon: AlertTriangle,
            to: oppOpenAlertsTotal > 0 ? "/opportunities/alerts" : "/buyers/alerts",
          },
          resolvedView === "dept_manager"
            ? {
                key: "dept_overdue_approvals",
                label: "Quá hạn & Chờ duyệt phòng",
                value: formatNumberVi(
                  Number(buyerGov.overdue_next_actions ?? 0) +
                    Number(oppKpis.overdue_next_actions ?? 0) +
                    Number(buyerGov.pending_approvals ?? 0)
                ),
                sub: `Quá hạn KH/CH: ${formatNumberVi(Number(buyerGov.overdue_next_actions ?? 0) + Number(oppKpis.overdue_next_actions ?? 0))} · Chờ duyệt: ${formatNumberVi(Number(buyerGov.pending_approvals ?? 0))}`,
                accent:
                  Number(buyerGov.overdue_next_actions ?? 0) +
                    Number(oppKpis.overdue_next_actions ?? 0) +
                    Number(buyerGov.pending_approvals ?? 0) >
                  0
                    ? "text-red-600"
                    : "text-slate-500",
                iconBg:
                  Number(buyerGov.overdue_next_actions ?? 0) +
                    Number(oppKpis.overdue_next_actions ?? 0) +
                    Number(buyerGov.pending_approvals ?? 0) >
                  0
                    ? "bg-red-50 text-red-600"
                    : "bg-slate-100 text-slate-400",
                icon: Clock,
                to: "/buyers/approvals",
              }
            : {
                key: "duplicates_disputes",
                label: "Trùng liên phòng & Tranh chấp",
                value: formatNumberVi(
                  Number(
                    buyerPrimary.cross_department_duplicates ??
                      buyerPrimary.cross_dept_duplicates_in_group ??
                      0
                  ) +
                    Number(
                      buyerPrimary.open_disputes ?? buyerPrimary.open_disputes_in_group ?? 0
                    )
                ),
                sub: `Trùng: ${formatNumberVi(Number(buyerPrimary.cross_department_duplicates ?? buyerPrimary.cross_dept_duplicates_in_group ?? 0))} · Tranh chấp mở: ${formatNumberVi(Number(buyerPrimary.open_disputes ?? buyerPrimary.open_disputes_in_group ?? 0))}`,
                accent:
                  Number(
                    buyerPrimary.cross_department_duplicates ??
                      buyerPrimary.cross_dept_duplicates_in_group ??
                      0
                  ) +
                    Number(
                      buyerPrimary.open_disputes ?? buyerPrimary.open_disputes_in_group ?? 0
                    ) >
                  0
                    ? "text-rose-700"
                    : "text-slate-500",
                iconBg:
                  Number(
                    buyerPrimary.cross_department_duplicates ??
                      buyerPrimary.cross_dept_duplicates_in_group ??
                      0
                  ) +
                    Number(
                      buyerPrimary.open_disputes ?? buyerPrimary.open_disputes_in_group ?? 0
                    ) >
                  0
                    ? "bg-rose-50 text-rose-600"
                    : "bg-slate-100 text-slate-400",
                icon: Layers,
                to: "/buyers/duplicates",
              },
        ];

  // Cross-module chart datasets pre-computed by backend
  const buyerStatusData: ChartDatum[] = (buyerCharts.status_distribution ?? []).map((item) => ({
    ...item,
    color: BUYER_STATUS_COLORS[item.key] ?? "#3b82f6",
  }));

  const oppStageData: ChartDatum[] = oppStages.map((st) => ({
    key: st.stage,
    label: st.label,
    value: st.count,
    color: OPP_STAGE_COLORS[st.stage] ?? "#3b82f6",
  }));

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

  const outcomeDonutData: ChartDatum[] = (oppCharts.outcome_distribution ?? []).map((item) => ({
    ...item,
    color: OUTCOME_COLORS[item.key] ?? "#3b82f6",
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
    { key: "buyers", label: "Khách hàng", color: "#3b82f6" },
    { key: "opps", label: "Cơ hội", color: "#6366f1" },
    { key: "won", label: "Chốt Won", color: "#10b981" },
  ];

  const loadingSkeleton = (
    <div className="space-y-4 animate-pulse">
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        {[1, 2, 3, 4, 5, 6, 7, 8].map((i) => (
          <div key={i} className="h-20 bg-white border border-slate-200 rounded-xl" />
        ))}
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="h-72 bg-white border border-slate-200 rounded-xl" />
        <div className="h-72 bg-white border border-slate-200 rounded-xl" />
      </div>
    </div>
  );

  return (
    <div className="space-y-3">
      {/* Shared Unified Header (locked strictly to logged-in user's role perspective) */}
      <div className="min-w-0">
        <h1 className="text-lg sm:text-xl font-bold text-slate-900 flex items-center gap-2">
          <LayoutDashboard className="h-5 w-5 text-brand-600 shrink-0" />
          Tổng quan hoạt động kinh doanh
        </h1>
        <p className="text-xs text-slate-500">
          Góc nhìn: <strong>{VIEW_LABELS[resolvedView] ?? resolvedView}</strong> · Hợp nhất Khách hàng → Cơ hội → Đơn hàng & Lợi nhuận thực tế (USD).
        </p>
      </div>

      {/* Primary Top-Level Tabs synced with ?tab=overview|buyer|opportunity */}
      <TabBar items={topTabs} activeId={activeTab} onChange={handleTabChange} />

      {unifiedQuery.isError ? (
        <div className="rounded-xl bg-red-50 border border-red-200 p-5 text-sm text-red-700">
          Không thể tải dữ liệu Tổng quan hợp nhất. Vui lòng thử tải lại trang.
        </div>
      ) : unifiedQuery.isLoading || !unified || !buyerData || !oppData ? (
        loadingSkeleton
      ) : (
        <>
          {/* TAB 1: Tổng hợp toàn diện */}
          {activeTab === "overview" && (
            <div className="space-y-4">
              {/* Executive Unified KPI Strip */}
              <div
                className={`grid ${
                  executiveKpis.length === 6
                    ? "grid-cols-2 sm:grid-cols-3"
                    : "grid-cols-2 sm:grid-cols-4"
                } gap-2.5`}
              >
                {executiveKpis.map((card) => {
                  const Icon = card.icon;
                  return (
                    <Link
                      key={card.key}
                      to={card.to}
                      className="bg-white rounded-xl border border-slate-200 hover:border-brand-300 hover:shadow-sm px-3 py-2 flex items-center justify-between gap-2 transition-all"
                    >
                      <div className="min-w-0">
                        <p className="text-[11px] font-medium text-slate-500 truncate">
                          {card.label}
                        </p>
                        <p
                          className={`text-lg font-bold leading-tight mt-0.5 tabular-nums ${card.accent}`}
                        >
                          {card.value}
                        </p>
                        {card.sub && (
                          <p className="text-[10px] text-slate-500 truncate mt-0.5">{card.sub}</p>
                        )}
                      </div>
                      <span className={`p-1.5 rounded-lg shrink-0 ${card.iconBg}`}>
                        <Icon className="h-4 w-4" />
                      </span>
                    </Link>
                  );
                })}
              </div>

              {/* Unified Daily Agenda (Sales Rep & Dept Manager) */}
              {showAgenda && dueAgenda && (
                <section className="bg-white rounded-xl border border-slate-200 p-3.5 space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-1.5">
                        <CalendarClock className="h-4 w-4 text-brand-600" />
                        Việc cần xử lý hôm nay & Quá hạn
                        <span className="rounded-full bg-brand-50 text-brand-700 px-2 py-0.5 text-[11px] font-semibold tabular-nums">
                          {dueAgenda.total_count}
                        </span>
                      </h2>

                      <div className="inline-flex rounded-lg bg-slate-100 p-0.5 text-[11px]">
                        <button
                          type="button"
                          onClick={() => setAgendaFilter("all")}
                          className={`px-2 py-0.5 rounded-md font-medium ${
                            agendaFilter === "all"
                              ? "bg-white text-slate-900 shadow-sm"
                              : "text-slate-500 hover:text-slate-800"
                          }`}
                        >
                          Tất cả ({dueAgenda.total_count})
                        </button>
                        <button
                          type="button"
                          onClick={() => setAgendaFilter("buyer")}
                          className={`px-2 py-0.5 rounded-md font-medium ${
                            agendaFilter === "buyer"
                              ? "bg-white text-slate-900 shadow-sm"
                              : "text-slate-500 hover:text-slate-800"
                          }`}
                        >
                          Khách hàng ({dueAgenda.buyer_count})
                        </button>
                        <button
                          type="button"
                          onClick={() => setAgendaFilter("opportunity")}
                          className={`px-2 py-0.5 rounded-md font-medium ${
                            agendaFilter === "opportunity"
                              ? "bg-white text-slate-900 shadow-sm"
                              : "text-slate-500 hover:text-slate-800"
                          }`}
                        >
                          Cơ hội ({dueAgenda.opportunity_count})
                        </button>
                      </div>
                    </div>

                    <div className="flex items-center gap-3 text-xs font-medium">
                      <Link
                        to="/buyers?overdue_only=true"
                        className="inline-flex items-center gap-1 text-brand-700 hover:underline"
                      >
                        KH quá hạn
                        <ArrowRight className="h-3.5 w-3.5" />
                      </Link>
                      <Link
                        to="/opportunities/alerts"
                        className="inline-flex items-center gap-1 text-indigo-700 hover:underline"
                      >
                        Cảnh báo Cơ hội
                        <ArrowRight className="h-3.5 w-3.5" />
                      </Link>
                    </div>
                  </div>

                  {filteredAgenda.length === 0 ? (
                    <p className="text-xs text-slate-500 py-2">
                      Không có đầu việc chăm sóc Khách hàng hoặc Next Action Cơ hội nào đến hạn hôm nay hay quá hạn.
                    </p>
                  ) : (
                    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2">
                      {filteredAgenda.slice(0, 6).map((item) => (
                        <Link
                          key={item.id}
                          to={
                            item.kind === "buyer"
                              ? `/buyers/${item.entity_id}`
                              : `/opportunities/${item.entity_id}`
                          }
                          className={`rounded-lg border p-2.5 hover:shadow-sm transition-all flex flex-col justify-between gap-1.5 ${
                            item.is_overdue
                              ? "bg-red-50/50 border-red-200 hover:border-red-300"
                              : "bg-slate-50/70 border-slate-200 hover:border-brand-300"
                          }`}
                        >
                          <div className="flex items-center justify-between gap-2 text-[11px]">
                            <div className="flex items-center gap-1.5 min-w-0">
                              <span
                                className={`shrink-0 rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                                  item.kind === "buyer"
                                    ? "bg-blue-100 text-blue-700"
                                    : "bg-indigo-100 text-indigo-700"
                                }`}
                              >
                                {item.kind === "buyer" ? "Khách hàng" : "Cơ hội"}
                              </span>
                              <span className="font-semibold text-brand-800 truncate">
                                {item.title}
                              </span>
                            </div>
                            <span
                              className={`shrink-0 rounded-full px-2 py-0.5 font-semibold tabular-nums ${
                                item.is_overdue
                                  ? "bg-red-100 text-red-700"
                                  : "bg-blue-100 text-blue-700"
                              }`}
                            >
                              {item.is_overdue ? "Quá hạn" : "Hôm nay"} ·{" "}
                              {new Date(`${item.due_date}T00:00:00`).toLocaleDateString("vi-VN")}
                            </span>
                          </div>
                          <p className="text-xs text-slate-700 line-clamp-2">{item.description}</p>
                        </Link>
                      ))}
                    </div>
                  )}
                </section>
              )}

              {/* Cross-Module Charts Row 1: Buyer Funnel vs Opportunity Pipeline */}
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
                <section className="lg:col-span-6 bg-white rounded-xl border border-slate-200 p-4 space-y-3">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
                        <Users className="h-4 w-4 text-brand-600" />
                        Phễu trạng thái Khách hàng (6 bước)
                      </h2>
                      <p className="text-xs text-slate-500">
                        Tiến độ phát triển hồ sơ Buyer trong phạm vi quản lý
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => handleTabChange("buyer")}
                      className="inline-flex items-center gap-1 text-xs font-medium text-brand-700 hover:underline shrink-0"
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

                <section className="lg:col-span-6 bg-white rounded-xl border border-slate-200 p-4 space-y-3">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
                        <Briefcase className="h-4 w-4 text-indigo-600" />
                        Phễu Pipeline Cơ hội (7 giai đoạn)
                      </h2>
                      <p className="text-xs text-slate-500">
                        Phân bổ cơ hội thương mại qua các bước bán hàng xuất khẩu
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => handleTabChange("opportunity")}
                      className="inline-flex items-center gap-1 text-xs font-medium text-brand-700 hover:underline shrink-0"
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

              {/* Cross-Module Charts Row 2: 6-Month Merged Trend + Group Comparison / Outcome & Alerts */}
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
                <section className="lg:col-span-7 bg-white rounded-xl border border-slate-200 p-4 space-y-3">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
                        <TrendingUp className="h-4 w-4 text-blue-600" />
                        Xu hướng 6 tháng hợp nhất
                      </h2>
                      <p className="text-xs text-slate-500">
                        {trendMode === "acquisition"
                          ? "So sánh tốc độ tạo mới Khách hàng và Cơ hội kinh doanh theo tháng"
                          : "Đối chiếu Lợi nhuận dự kiến và Lợi nhuận thực đơn hàng xuất khẩu (USD)"}
                      </p>
                    </div>
                    <div className="inline-flex rounded-lg bg-slate-100 p-0.5 text-xs shrink-0">
                      <button
                        type="button"
                        onClick={() => setTrendMode("acquisition")}
                        className={`px-2.5 py-1 rounded-md font-medium ${
                          trendMode === "acquisition"
                            ? "bg-white text-slate-900 shadow-sm"
                            : "text-slate-500 hover:text-slate-800"
                        }`}
                      >
                        KH & Cơ hội mới
                      </button>
                      <button
                        type="button"
                        onClick={() => setTrendMode("profit")}
                        className={`px-2.5 py-1 rounded-md font-medium ${
                          trendMode === "profit"
                            ? "bg-white text-slate-900 shadow-sm"
                            : "text-slate-500 hover:text-slate-800"
                        }`}
                      >
                        Lợi nhuận (USD)
                      </button>
                    </div>
                  </div>

                  {trendMode === "acquisition" ? (
                    <TrendAreaChart
                      data={acquisitionTrendData}
                      primaryLabel="Khách hàng mới"
                      secondaryLabel="Cơ hội mới"
                      primaryColor="#3b82f6"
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

                <section className="lg:col-span-5 bg-white rounded-xl border border-slate-200 p-4 space-y-3">
                  {hasGroupCrossCompare ? (
                    <>
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
                            {rightCardMode === "primary" ? (
                              <Building2 className="h-4 w-4 text-brand-600" />
                            ) : (
                              <Sparkles className="h-4 w-4 text-emerald-600" />
                            )}
                            {rightCardMode === "primary"
                              ? "So sánh nhanh Nhóm A vs Nhóm B"
                              : "Cơ cấu kết quả Cơ hội"}
                          </h2>
                          <p className="text-xs text-slate-500">
                            {rightCardMode === "primary"
                              ? "Đối chiếu số lượng Khách hàng, Cơ hội và lượt chốt Won giữa các nhóm"
                              : "Tách bạch Won đủ Deposit và Won ngoại lệ Giám đốc"}
                          </p>
                        </div>
                        <div className="inline-flex rounded-lg bg-slate-100 p-0.5 text-xs shrink-0">
                          <button
                            type="button"
                            onClick={() => setRightCardMode("primary")}
                            className={`px-2 py-1 rounded-md font-medium ${
                              rightCardMode === "primary"
                                ? "bg-white text-slate-900 shadow-sm"
                                : "text-slate-500 hover:text-slate-800"
                            }`}
                          >
                            Theo Nhóm
                          </button>
                          <button
                            type="button"
                            onClick={() => setRightCardMode("secondary")}
                            className={`px-2 py-1 rounded-md font-medium ${
                              rightCardMode === "secondary"
                                ? "bg-white text-slate-900 shadow-sm"
                                : "text-slate-500 hover:text-slate-800"
                            }`}
                          >
                            Kết quả
                          </button>
                        </div>
                      </div>

                      {rightCardMode === "primary" ? (
                        <GroupedBarChart
                          data={crossGroupChartData}
                          series={crossGroupSeries}
                        />
                      ) : (
                        <DonutChart
                          data={outcomeDonutData}
                          centerLabel="Tổng cơ hội"
                          emptyText="Chưa có cơ hội trong phạm vi."
                        />
                      )}
                    </>
                  ) : (
                    <>
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
                            {rightCardMode === "primary" ? (
                              <Sparkles className="h-4 w-4 text-emerald-600" />
                            ) : (
                              <AlertTriangle className="h-4 w-4 text-amber-600" />
                            )}
                            {rightCardMode === "primary"
                              ? "Cơ cấu kết quả Cơ hội"
                              : "Cảnh báo Cơ hội đang mở"}
                          </h2>
                          <p className="text-xs text-slate-500">
                            {rightCardMode === "primary"
                              ? "Tách bạch Won đủ Deposit, Won ngoại lệ, Đang mở và Tạm hoãn"
                              : "Phân bổ 5 nhóm cảnh báo rủi ro cần ưu tiên xử lý"}
                          </p>
                        </div>
                        <div className="inline-flex rounded-lg bg-slate-100 p-0.5 text-xs shrink-0">
                          <button
                            type="button"
                            onClick={() => setRightCardMode("primary")}
                            className={`px-2 py-1 rounded-md font-medium ${
                              rightCardMode === "primary"
                                ? "bg-white text-slate-900 shadow-sm"
                                : "text-slate-500 hover:text-slate-800"
                            }`}
                          >
                            Kết quả
                          </button>
                          <button
                            type="button"
                            onClick={() => setRightCardMode("secondary")}
                            className={`px-2 py-1 rounded-md font-medium ${
                              rightCardMode === "secondary"
                                ? "bg-white text-slate-900 shadow-sm"
                                : "text-slate-500 hover:text-slate-800"
                            }`}
                          >
                            Cảnh báo
                          </button>
                        </div>
                      </div>

                      {rightCardMode === "primary" ? (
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
                    </>
                  )}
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
