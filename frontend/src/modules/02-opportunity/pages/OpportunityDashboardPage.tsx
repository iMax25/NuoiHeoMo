import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  ArrowRight,
  BarChart3,
  Briefcase,
  Building2,
  CheckCircle2,
  Clock,
  DollarSign,
  Globe2,
  Package,
  PieChart,
  Sparkles,
  Table2,
  TrendingUp,
  Users,
} from "lucide-react";

import { fetchUnifiedDashboard } from "@/shared/api/dashboard";
import { useAuth } from "@/shared/auth/AuthContext";
import {
  ChartDatum,
  DonutChart,
  GroupedBarChart,
  HorizontalBarChart,
  TrendAreaChart,
} from "@/shared/components/Charts";
import {
  PaginationBar,
  TableScrollArea,
  useDefaultPageSize,
} from "@/shared/components/PaginationBar";
import { TabBar } from "@/shared/components/TabBar";
import { formatNumberVi, sumDecimalStrings } from "@/shared/utils/format";

type OppDashTab = "overview" | "trend_breakdown" | "comparison" | "alerts";

export interface OpportunityDashboardPageProps {
  embedded?: boolean;
  data?: Record<string, unknown>;
}

interface ChartItemApi {
  key: string;
  label: string;
  value: number;
}

interface MonthlyTrendApi {
  month: string;
  new_opportunities: number;
  won_opportunities?: number;
  estimated_profit_usd: string;
  actual_order_profit_usd: string;
}

interface OppDashboardChartsApi {
  priority_distribution?: ChartItemApi[];
  outcome_distribution?: ChartItemApi[];
  product_group_distribution?: ChartItemApi[];
  market_distribution?: ChartItemApi[];
  monthly_trend?: MonthlyTrendApi[];
  alert_breakdown?: ChartItemApi[];
}

const STAGE_COLORS: Record<string, string> = {
  identified_need: "#64748b",
  inquiry_rfq_received: "#0ea5e9",
  sourcing_costing: "#6366f1",
  quotation_sent: "#8b5cf6",
  negotiation: "#f59e0b",
  won: "#10b981",
  lost: "#ef4444",
};

const PRIORITY_COLORS: Record<string, string> = {
  A: "#10b981",
  B: "#3b82f6",
  C: "#f59e0b",
  unclassified: "#94a3b8",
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
  dept_manager: "Trưởng phòng",
  group_manager: "Trưởng nhóm",
  director: "Giám đốc (Toàn công ty)",
};

const BREAKDOWN_PAGE_SIZE = 5;

function formatCompactUsdTick(value: number): string {
  if (Math.abs(value) >= 1_000_000) return `${(value / 1_000_000).toFixed(1)}M`;
  if (Math.abs(value) >= 1_000) return `${Math.round(value / 1_000)}k`;
  return String(Math.round(value));
}

function parseDisplayChartNum(val: unknown): number {
  const n = Number(String(val ?? "0"));
  return Number.isFinite(n) ? Math.max(0, n) : 0;
}

export function OpportunityDashboardPage({
  embedded = false,
  data: preloadedData,
}: OpportunityDashboardPageProps = {}) {
  const { user } = useAuth();
  const deptPageSize = useDefaultPageSize();

  const [activeTab, setActiveTab] = useState<OppDashTab>("overview");

  // Sub-toggles mirroring /dashboard
  const [donutMode, setDonutMode] = useState<"priority" | "outcome">("priority");
  const [trendMode, setTrendMode] = useState<"volume" | "profit">("volume");
  const [breakdownTab, setBreakdownTab] = useState<"product" | "market">("product");
  const [breakdownPage, setBreakdownPage] = useState(1);

  // Comparison tab controls
  const [compareScope, setCompareScope] = useState<"groups" | "departments">("groups");
  const [compareMode, setCompareMode] = useState<"chart" | "table">("chart");
  const [compareMetric, setCompareMetric] = useState<"volume" | "profit">("volume");
  const [groupFilter, setGroupFilter] = useState<string>("ALL");
  const [deptPage, setDeptPage] = useState(1);

  const dashQuery = useQuery({
    queryKey: ["dashboard", "unified", user?.user_id],
    queryFn: fetchUnifiedDashboard,
    enabled: preloadedData === undefined,
  });

  const data = preloadedData ?? dashQuery.data?.opportunity;
  const view = String(data?.view ?? "");

  useEffect(() => {
    setDeptPage(1);
    setGroupFilter("ALL");
    if (view === "director") {
      setCompareScope("groups");
    } else if (view === "group_manager") {
      setCompareScope("departments");
    }
    if (activeTab === "comparison" && view === "sales_rep") {
      setActiveTab("overview");
    }
  }, [view, activeTab]);

  if (dashQuery.isError) {
    return (
      <div className="rounded-xl bg-red-50 border border-red-200 p-5 text-sm text-red-700">
        Không thể tải dữ liệu Tổng quan Cơ hội kinh doanh. Vui lòng thử tải lại trang.
      </div>
    );
  }

  if (dashQuery.isLoading || !data) {
    return (
      <div className="space-y-4 animate-pulse">
        <div className="h-9 w-72 bg-slate-200 rounded-lg" />
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="h-20 bg-white border border-slate-200 rounded-xl" />
          ))}
        </div>
        <div className="h-80 bg-white border border-slate-200 rounded-xl" />
      </div>
    );
  }

  const kpis = (data.kpis ?? {}) as Record<string, unknown>;
  const stageRows = (data.pipeline_by_stage ?? []) as Array<{
    stage: string;
    label: string;
    count: number;
  }>;
  const staffRows = (data.staff_performance ?? []) as Array<Record<string, unknown>>;
  const deptRows = (data.department_comparison ?? []) as Array<Record<string, unknown>>;
  const groupRows = (data.group_comparison ?? []) as Array<Record<string, unknown>>;
  const charts = (data.charts ?? {}) as OppDashboardChartsApi;
  const trendRows: MonthlyTrendApi[] =
    charts.monthly_trend ?? ((data.monthly_trend ?? []) as MonthlyTrendApi[]);

  // Build compact KPI Strip matching /dashboard's clean card rhythm
  interface KpiCardItem {
    key: string;
    label: string;
    value: string;
    sub?: string;
    accent: string;
    iconBg: string;
    icon: typeof Briefcase;
    to?: string;
  }

  const kpiCards: KpiCardItem[] =
    view === "sales_rep"
      ? [
          {
            key: "assigned",
            label: "Cơ hội phụ trách",
            value: formatNumberVi(Number(kpis.total_assigned_opportunities ?? 0)),
            sub: `Đang mở: ${String(kpis.active_opportunities ?? 0)} · Tạm hoãn: ${String(kpis.on_hold_opportunities ?? 0)}`,
            accent: "text-slate-900",
            iconBg: "bg-brand-50 text-brand-600",
            icon: Briefcase,
            to: "/opportunities",
          },
          {
            key: "est_profit",
            label: "LN dự kiến (USD)",
            value: formatNumberVi(String(kpis.estimated_profit_usd ?? "0")),
            sub: `Báo giá chờ duyệt: ${String(kpis.pending_quotations ?? 0)}`,
            accent: "text-indigo-700",
            iconBg: "bg-indigo-50 text-indigo-600",
            icon: DollarSign,
            to: "/opportunities",
          },
          {
            key: "actual_profit",
            label: "LN thực đơn hàng (USD)",
            value: formatNumberVi(String(kpis.actual_order_profit_usd ?? "0")),
            sub: kpis.kpi_target_usd
              ? `KPI ${String(kpis.kpi_period ?? "")}: ${String(kpis.kpi_completion_pct ?? "0")}% / ${formatNumberVi(String(kpis.kpi_target_usd))} USD`
              : "Đơn đã xác nhận · Chưa thiết lập KPI",
            accent: "text-emerald-700",
            iconBg: "bg-emerald-50 text-emerald-600",
            icon: TrendingUp,
            to: "/export-orders",
          },
          {
            key: "won",
            label: "Thành công (Won)",
            value: formatNumberVi(
              Number(kpis.won_full_deposit_count ?? 0) + Number(kpis.won_override_count ?? 0)
            ),
            sub: `Đủ cọc: ${String(kpis.won_full_deposit_count ?? 0)} · Ngoại lệ: ${String(kpis.won_override_count ?? 0)}`,
            accent: "text-emerald-700",
            iconBg: "bg-emerald-50 text-emerald-600",
            icon: CheckCircle2,
            to: "/opportunities",
          },
          {
            key: "open_na",
            label: "Next Action mở",
            value: formatNumberVi(Number(kpis.open_next_actions ?? 0)),
            accent: "text-blue-700",
            iconBg: "bg-blue-50 text-blue-600",
            icon: Clock,
            to: "/opportunities",
          },
          {
            key: "overdue_na",
            label: "Next Action quá hạn",
            value: formatNumberVi(Number(kpis.overdue_next_actions ?? 0)),
            accent: Number(kpis.overdue_next_actions ?? 0) > 0 ? "text-red-600" : "text-slate-500",
            iconBg:
              Number(kpis.overdue_next_actions ?? 0) > 0
                ? "bg-red-50 text-red-600"
                : "bg-slate-100 text-slate-400",
            icon: AlertTriangle,
            to: "/alerts?tab=opportunity",
          },
        ]
      : [
          {
            key: "total",
            label: "Tổng cơ hội",
            value: formatNumberVi(Number(kpis.total_opportunities ?? 0)),
            sub: `Chuyển đổi thực tế: ${String(kpis.conversion_rate_pct ?? "0")}%`,
            accent: "text-slate-900",
            iconBg: "bg-brand-50 text-brand-600",
            icon: Briefcase,
            to: "/opportunities",
          },
          {
            key: "est_rev",
            label: "Doanh thu dự kiến (USD)",
            value: formatNumberVi(String(kpis.estimated_revenue_usd ?? "0")),
            accent: "text-blue-700",
            iconBg: "bg-blue-50 text-blue-600",
            icon: BarChart3,
            to: "/opportunities/reports",
          },
          {
            key: "est_profit",
            label: "LN dự kiến (USD)",
            value: formatNumberVi(String(kpis.estimated_profit_usd ?? "0")),
            accent: "text-indigo-700",
            iconBg: "bg-indigo-50 text-indigo-600",
            icon: DollarSign,
            to: "/opportunities/reports",
          },
          {
            key: "actual_profit",
            label: "LN thực đơn hàng (USD)",
            value: formatNumberVi(String(kpis.actual_order_profit_usd ?? "0")),
            sub: kpis.kpi_target_usd
              ? `KPI ${String(kpis.kpi_period ?? "")}: ${String(kpis.kpi_completion_pct ?? "0")}% / ${formatNumberVi(String(kpis.kpi_target_usd))} USD`
              : "Không tính trùng đơn",
            accent: "text-emerald-700",
            iconBg: "bg-emerald-50 text-emerald-600",
            icon: TrendingUp,
            to: "/export-orders",
          },
          {
            key: "won_full",
            label: "Won đủ Deposit",
            value: formatNumberVi(Number(kpis.won_full_deposit_count ?? 0)),
            accent: "text-emerald-700",
            iconBg: "bg-emerald-50 text-emerald-600",
            icon: CheckCircle2,
            to: "/opportunities",
          },
          {
            key: "won_override",
            label: "Won ngoại lệ (GĐ duyệt)",
            value: formatNumberVi(Number(kpis.won_override_count ?? 0)),
            accent: Number(kpis.won_override_count ?? 0) > 0 ? "text-purple-700" : "text-slate-500",
            iconBg:
              Number(kpis.won_override_count ?? 0) > 0
                ? "bg-purple-50 text-purple-600"
                : "bg-slate-100 text-slate-400",
            icon: Sparkles,
            to: "/opportunities/approvals",
          },
          {
            key: "lost",
            label: "Thất bại (Lost)",
            value: formatNumberVi(Number(kpis.lost_count ?? 0)),
            accent: Number(kpis.lost_count ?? 0) > 0 ? "text-red-600" : "text-slate-500",
            iconBg:
              Number(kpis.lost_count ?? 0) > 0
                ? "bg-red-50 text-red-600"
                : "bg-slate-100 text-slate-400",
            icon: AlertTriangle,
            to: "/opportunities",
          },
          {
            key: "alerts",
            label: view === "dept_manager" ? "Cảnh báo mở" : "Cảnh báo & Duyệt",
            value:
              view === "dept_manager"
                ? formatNumberVi(Number(kpis.open_alerts ?? 0))
                : formatNumberVi(
                    (charts.alert_breakdown ?? []).reduce((s, a) => s + Number(a.value ?? 0), 0)
                  ),
            sub:
              view === "dept_manager"
                ? `NA quá hạn: ${String(kpis.overdue_next_actions ?? 0)}`
                : "Đang theo dõi",
            accent: "text-amber-700",
            iconBg: "bg-amber-50 text-amber-600",
            icon: Clock,
            to: "/alerts?tab=opportunity",
          },
        ];

  // Chart datasets
  const stageChartData: ChartDatum[] = stageRows.map((s) => ({
    key: s.stage,
    label: s.label,
    value: s.count,
    color: STAGE_COLORS[s.stage] ?? "#3b82f6",
  }));

  const priorityData: ChartDatum[] = (charts.priority_distribution ?? []).map((item) => ({
    ...item,
    color: PRIORITY_COLORS[item.key] ?? "#94a3b8",
  }));

  const outcomeData: ChartDatum[] = (charts.outcome_distribution ?? []).map((item) => ({
    ...item,
    color: OUTCOME_COLORS[item.key] ?? "#3b82f6",
  }));

  const donutData = donutMode === "priority" ? priorityData : outcomeData;

  const fullBreakdownData: ChartDatum[] =
    breakdownTab === "product"
      ? (charts.product_group_distribution ?? [])
      : (charts.market_distribution ?? []);
  const breakdownTotalPages = Math.max(1, Math.ceil(fullBreakdownData.length / BREAKDOWN_PAGE_SIZE));
  const safeBreakdownPage = Math.min(breakdownPage, breakdownTotalPages);
  const pagedBreakdownData = fullBreakdownData.slice(
    (safeBreakdownPage - 1) * BREAKDOWN_PAGE_SIZE,
    safeBreakdownPage * BREAKDOWN_PAGE_SIZE
  );

  const trendVolumeData = trendRows.map((t) => ({
    label: t.month,
    primary: t.new_opportunities,
    secondary: Number(t.won_opportunities ?? 0),
  }));

  const trendProfitData = trendRows.map((t) => ({
    label: t.month,
    primary: parseDisplayChartNum(t.estimated_profit_usd),
    secondary: parseDisplayChartNum(t.actual_order_profit_usd),
  }));

  const alertChartData: ChartDatum[] = (charts.alert_breakdown ?? []).map((item) => ({
    ...item,
    color: ALERT_COLORS[item.key] ?? "#f59e0b",
  }));

  // Comparison series & data (Volume vs Profit USD)
  const volumeSeries = [
    { key: "total", label: "Tổng cơ hội", color: "#3b82f6" },
    { key: "won_full", label: "Won đủ cọc", color: "#10b981" },
    { key: "won_ov", label: "Won ngoại lệ", color: "#8b5cf6" },
    { key: "lost", label: "Thất bại (Lost)", color: "#ef4444" },
  ];
  const profitSeries = [
    { key: "est_profit", label: "LN dự kiến (USD)", color: "#6366f1" },
    { key: "actual_profit", label: "LN thực tế (USD)", color: "#10b981" },
  ];
  const activeCompSeries = compareMetric === "volume" ? volumeSeries : profitSeries;

  const mapRowToValues = (r: Record<string, unknown>): Record<string, number> =>
    compareMetric === "volume"
      ? {
          total: Number(r.total_opportunities ?? 0),
          won_full: Number(r.won_full_deposit ?? 0),
          won_ov: Number(r.won_override ?? 0),
          lost: Number(r.lost_count ?? 0),
        }
      : {
          est_profit: parseDisplayChartNum(r.estimated_profit_usd),
          actual_profit: parseDisplayChartNum(r.actual_order_profit_usd),
        };

  const groupChartData = groupRows.map((g) => ({
    label: String(g.group_name ?? g.group_code),
    subLabel: g.department_count !== undefined ? `${String(g.department_count)} phòng` : undefined,
    values: mapRowToValues(g),
  }));

  const filteredDepts = deptRows.filter(
    (d) => groupFilter === "ALL" || String(d.group_code) === groupFilter
  );
  const deptTotalPages = Math.max(1, Math.ceil(filteredDepts.length / deptPageSize));
  const safeDeptPage = Math.min(deptPage, deptTotalPages);
  const pagedDepts = filteredDepts.slice(
    (safeDeptPage - 1) * deptPageSize,
    safeDeptPage * deptPageSize
  );
  const pagedDeptChartData = pagedDepts.map((d) => ({
    label: String(d.department_code),
    subLabel: String(d.group_code ?? "").replace("GROUP_", "Nhóm "),
    values: mapRowToValues(d),
  }));

  const staffChartData = staffRows.map((s) => ({
    label: String(s.full_name ?? "—").split(" ").slice(-2).join(" "),
    subLabel: `${String(s.total_opportunities ?? 0)} cơ hội`,
    values: mapRowToValues(s),
  }));

  const hasComparison =
    view !== "sales_rep" && (groupRows.length > 0 || deptRows.length > 0 || staffRows.length > 0);
  const totalOpenAlerts = alertChartData.reduce((s, a) => s + a.value, 0);

  const tabs: Array<{ id: OppDashTab; label: string; icon: typeof PieChart; count?: number }> = [
    { id: "overview", label: "Pipeline & Cơ cấu", icon: PieChart },
    { id: "trend_breakdown", label: "Xu hướng & Sản phẩm", icon: TrendingUp },
  ];
  if (hasComparison) {
    tabs.push({
      id: "comparison",
      label:
        view === "dept_manager"
          ? "So sánh Nhân viên"
          : groupRows.length > 0
            ? "So sánh Nhóm & Phòng"
            : "So sánh các Phòng",
      icon: view === "dept_manager" ? Users : Building2,
    });
  }
  tabs.push({
    id: "alerts",
    label: "Cảnh báo cơ hội",
    icon: AlertTriangle,
    count: totalOpenAlerts > 0 ? totalOpenAlerts : undefined,
  });

  return (
    <div className="space-y-3">
      {/* Compact Header (hidden when embedded in UnifiedDashboardPage) */}
      {!embedded && (
        <div>
          <h1 className="text-lg sm:text-xl font-bold text-slate-900 flex items-center gap-2">
            <BarChart3 className="h-5 w-5 text-brand-600" />
            {String(data.title ?? "Phân tích Cơ hội & Đơn hàng")}
          </h1>
          <p className="text-xs text-slate-500">
            Góc nhìn: <strong>{VIEW_LABELS[view] ?? view}</strong> · Tách bạch Won đủ Deposit vs Won ngoại lệ & Lợi nhuận dự kiến vs Thực tế (không dùng Win Probability %).
          </p>
        </div>
      )}

      {/* Compact KPI Strip matching /dashboard */}
      <div
        className={`grid ${
          kpiCards.length === 6 ? "grid-cols-2 sm:grid-cols-3" : "grid-cols-2 sm:grid-cols-4"
        } gap-2.5`}
      >
        {kpiCards.map((card) => {
          const Icon = card.icon;
          const inner = (
            <>
              <div className="min-w-0">
                <p className="text-[11px] font-medium text-slate-500 truncate">{card.label}</p>
                <p className={`text-lg font-bold leading-tight mt-0.5 tabular-nums ${card.accent}`}>
                  {card.value}
                </p>
                {card.sub && (
                  <p className="text-[10px] text-slate-500 truncate mt-0.5">{card.sub}</p>
                )}
              </div>
              <span className={`p-1.5 rounded-lg shrink-0 ${card.iconBg}`}>
                <Icon className="h-4 w-4" />
              </span>
            </>
          );
          return card.to ? (
            <Link
              key={card.key}
              to={card.to}
              className="bg-white rounded-xl border border-slate-200 hover:border-brand-300 hover:shadow-sm px-3 py-2 flex items-center justify-between gap-2 transition-all"
            >
              {inner}
            </Link>
          ) : (
            <div
              key={card.key}
              className="bg-white rounded-xl border border-slate-200 px-3 py-2 flex items-center justify-between gap-2"
            >
              {inner}
            </div>
          );
        })}
      </div>

      {/* Dashboard Section Tabs */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200">
        <TabBar
          items={tabs}
          activeId={activeTab}
          onChange={setActiveTab}
          className="border-b-0"
        />
        <div className="hidden xl:flex items-center gap-2 text-[11px] text-slate-500 pb-1.5">
          <Link
            to="/export-orders"
            className="inline-flex items-center gap-1 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-800 px-2.5 py-1 hover:bg-emerald-100"
          >
            <Package className="h-3 w-3" />
            Đơn hàng & LN thực: Đã kết nối
          </Link>
        </div>
      </div>

      {/* TAB 1: Pipeline 7-Stage Funnel + Priority / Outcome Donut */}
      {activeTab === "overview" && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <section className="lg:col-span-7 bg-white rounded-xl border border-slate-200 p-4 space-y-3">
            <div>
              <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
                <TrendingUp className="h-4 w-4 text-brand-600" />
                Phễu Pipeline Cơ hội (7 giai đoạn)
              </h2>
              <p className="text-xs text-slate-500">
                Phân bổ số lượng cơ hội trong phạm vi qua 7 bước bán hàng xuất khẩu
              </p>
            </div>
            <HorizontalBarChart
              data={stageChartData}
              emptyText="Chưa có cơ hội kinh doanh nào trong phạm vi."
            />
          </section>

          <section className="lg:col-span-5 bg-white rounded-xl border border-slate-200 p-4 space-y-3">
            <div className="flex items-start justify-between gap-2">
              <div>
                <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
                  <Sparkles className="h-4 w-4 text-emerald-600" />
                  {donutMode === "priority"
                    ? "Cơ cấu mức ưu tiên (A / B / C)"
                    : "Cơ cấu kết quả Won / Lost / Tạm hoãn"}
                </h2>
                <p className="text-xs text-slate-500">
                  {donutMode === "priority"
                    ? "Tỷ trọng cơ hội đã được Trưởng phòng duyệt ưu tiên"
                    : "Tách bạch Won đủ Deposit và Won ngoại lệ Giám đốc"}
                </p>
              </div>
              <div className="inline-flex rounded-lg bg-slate-100 p-0.5 text-xs shrink-0">
                <button
                  type="button"
                  onClick={() => setDonutMode("priority")}
                  className={`px-2 py-1 rounded-md font-medium ${
                    donutMode === "priority"
                      ? "bg-white text-slate-900 shadow-sm"
                      : "text-slate-500 hover:text-slate-800"
                  }`}
                >
                  Ưu tiên
                </button>
                <button
                  type="button"
                  onClick={() => setDonutMode("outcome")}
                  className={`px-2 py-1 rounded-md font-medium ${
                    donutMode === "outcome"
                      ? "bg-white text-slate-900 shadow-sm"
                      : "text-slate-500 hover:text-slate-800"
                  }`}
                >
                  Kết quả
                </button>
              </div>
            </div>
            <DonutChart
              data={donutData}
              centerLabel="Tổng cơ hội"
              emptyText="Chưa có cơ hội trong phạm vi hiện tại."
            />
          </section>
        </div>
      )}

      {/* TAB 2: 6-Month Trend (Volume or Profit USD) + Product Group / Market Breakdown */}
      {activeTab === "trend_breakdown" && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <section className="lg:col-span-7 bg-white rounded-xl border border-slate-200 p-4 space-y-3">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
                  <BarChart3 className="h-4 w-4 text-blue-600" />
                  Xu hướng 6 tháng gần nhất
                </h2>
                <p className="text-xs text-slate-500">
                  {trendMode === "volume"
                    ? "So sánh số cơ hội mới tạo và số cơ hội chốt Thành công (Won) theo tháng"
                    : "Đối chiếu Lợi nhuận dự kiến (Estimated Profit) và Lợi nhuận thực đơn hàng (USD)"}
                </p>
              </div>
              <div className="inline-flex rounded-lg bg-slate-100 p-0.5 text-xs shrink-0">
                <button
                  type="button"
                  onClick={() => setTrendMode("volume")}
                  className={`px-2.5 py-1 rounded-md font-medium ${
                    trendMode === "volume"
                      ? "bg-white text-slate-900 shadow-sm"
                      : "text-slate-500 hover:text-slate-800"
                  }`}
                >
                  Số lượng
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

            {trendMode === "volume" ? (
              <TrendAreaChart
                data={trendVolumeData}
                primaryLabel="Cơ hội mới tạo"
                secondaryLabel="Chốt thành công (Won)"
                primaryColor="#3b82f6"
                secondaryColor="#10b981"
              />
            ) : (
              <TrendAreaChart
                data={trendProfitData}
                primaryLabel="LN dự kiến (USD)"
                secondaryLabel="LN thực tế (USD)"
                primaryColor="#6366f1"
                secondaryColor="#10b981"
                valueFormatter={(v) => `${formatNumberVi(Math.round(v))} USD`}
                tickFormatter={formatCompactUsdTick}
              />
            )}

            {trendRows.length > 0 && (
              <div className="overflow-x-auto rounded-lg border border-slate-200">
                <table className="w-full text-[11px] text-left">
                  <thead className="crm-thead">
                    <tr>
                      <th className="px-2.5">Tháng</th>
                      <th className="px-2.5 text-right">Cơ hội mới</th>
                      <th className="px-2.5 text-right">Chốt Won</th>
                      <th className="px-2.5 text-right">LN dự kiến (USD)</th>
                      <th className="px-2.5 text-right">LN thực tế (USD)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {trendRows.map((t) => (
                      <tr key={t.month}>
                        <td className="px-2.5 py-1.5 font-medium text-slate-800">{t.month}</td>
                        <td className="px-2.5 py-1.5 text-right tabular-nums">{t.new_opportunities}</td>
                        <td className="px-2.5 py-1.5 text-right tabular-nums text-emerald-700 font-medium">
                          {t.won_opportunities ?? 0}
                        </td>
                        <td className="px-2.5 py-1.5 text-right tabular-nums text-indigo-700">
                          {formatNumberVi(t.estimated_profit_usd)}
                        </td>
                        <td className="px-2.5 py-1.5 text-right tabular-nums text-emerald-700 font-semibold">
                          {formatNumberVi(t.actual_order_profit_usd)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <section className="lg:col-span-5 bg-white rounded-xl border border-slate-200 p-4 flex flex-col justify-between gap-3">
            <div className="space-y-3">
              <div className="flex items-center justify-between gap-2">
                <div>
                  <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
                    <Globe2 className="h-4 w-4 text-sky-600" />
                    {breakdownTab === "product" ? "Nhóm sản phẩm" : "Thị trường / Khu vực"}
                  </h2>
                  <p className="text-xs text-slate-500">
                    Hiển thị {pagedBreakdownData.length}/{fullBreakdownData.length} nhóm
                  </p>
                </div>
                <div className="inline-flex rounded-lg bg-slate-100 p-0.5 text-xs shrink-0">
                  <button
                    type="button"
                    onClick={() => {
                      setBreakdownTab("product");
                      setBreakdownPage(1);
                    }}
                    className={`px-2.5 py-1 rounded-md font-medium ${
                      breakdownTab === "product"
                        ? "bg-white text-slate-900 shadow-sm"
                        : "text-slate-500 hover:text-slate-800"
                    }`}
                  >
                    Sản phẩm
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setBreakdownTab("market");
                      setBreakdownPage(1);
                    }}
                    className={`px-2.5 py-1 rounded-md font-medium ${
                      breakdownTab === "market"
                        ? "bg-white text-slate-900 shadow-sm"
                        : "text-slate-500 hover:text-slate-800"
                    }`}
                  >
                    Thị trường
                  </button>
                </div>
              </div>

              <HorizontalBarChart
                data={pagedBreakdownData}
                emptyText="Chưa có cơ hội nào để thống kê."
              />
            </div>

            <PaginationBar
              page={safeBreakdownPage}
              totalPages={breakdownTotalPages}
              totalItems={fullBreakdownData.length}
              pageSize={BREAKDOWN_PAGE_SIZE}
              itemLabel="nhóm"
              onPageChange={setBreakdownPage}
            />
          </section>
        </div>
      )}

      {/* TAB 3: Group / Department / Staff Comparison (Chart <-> Table Toggle, Volume <-> Profit USD) */}
      {activeTab === "comparison" && hasComparison && (
        <section className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
                {view === "dept_manager" ? (
                  <Users className="h-4 w-4 text-brand-600" />
                ) : (
                  <Building2 className="h-4 w-4 text-brand-600" />
                )}
                {view === "dept_manager"
                  ? `So sánh hiệu quả Nhân viên trong phòng (${staffRows.length} nhân sự)`
                  : compareScope === "groups" && groupRows.length > 0
                    ? "So sánh Nhóm kinh doanh (Nhóm A vs Nhóm B)"
                    : `So sánh các Phòng kinh doanh (${filteredDepts.length} phòng)`}
              </h2>
              <p className="text-xs text-slate-500">
                Đối chiếu số cơ hội, kết quả Won đủ Deposit / ngoại lệ và Lợi nhuận dự kiến vs Thực tế (USD)
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {view !== "dept_manager" && groupRows.length > 0 && deptRows.length > 0 && (
                <div className="inline-flex rounded-lg bg-slate-100 p-0.5 text-xs">
                  <button
                    type="button"
                    onClick={() => setCompareScope("groups")}
                    className={`px-2.5 py-1 rounded-md font-medium ${
                      compareScope === "groups"
                        ? "bg-white text-slate-900 shadow-sm"
                        : "text-slate-500 hover:text-slate-800"
                    }`}
                  >
                    Theo Nhóm
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setCompareScope("departments");
                      setDeptPage(1);
                    }}
                    className={`px-2.5 py-1 rounded-md font-medium ${
                      compareScope === "departments"
                        ? "bg-white text-slate-900 shadow-sm"
                        : "text-slate-500 hover:text-slate-800"
                    }`}
                  >
                    Theo Phòng
                  </button>
                </div>
              )}

              {view !== "dept_manager" &&
                compareScope === "departments" &&
                groupRows.length > 1 && (
                  <select
                    name="opportunity_dashboard_page_group_filter_1"
                    aria-label="Lọc theo nhóm"
                    value={groupFilter}
                    onChange={(e) => {
                      setGroupFilter(e.target.value);
                      setDeptPage(1);
                    }}
                    className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700"
                  >
                    <option value="ALL">Tất cả nhóm</option>
                    {groupRows.map((g) => (
                      <option key={String(g.group_code)} value={String(g.group_code)}>
                        {String(g.group_name)}
                      </option>
                    ))}
                  </select>
                )}

              {compareMode === "chart" && (
                <div className="inline-flex rounded-lg bg-slate-100 p-0.5 text-xs">
                  <button
                    type="button"
                    onClick={() => setCompareMetric("volume")}
                    className={`px-2.5 py-1 rounded-md font-medium ${
                      compareMetric === "volume"
                        ? "bg-white text-slate-900 shadow-sm"
                        : "text-slate-500 hover:text-slate-800"
                    }`}
                  >
                    Số lượng
                  </button>
                  <button
                    type="button"
                    onClick={() => setCompareMetric("profit")}
                    className={`px-2.5 py-1 rounded-md font-medium ${
                      compareMetric === "profit"
                        ? "bg-white text-slate-900 shadow-sm"
                        : "text-slate-500 hover:text-slate-800"
                    }`}
                  >
                    Lợi nhuận (USD)
                  </button>
                </div>
              )}

              <div className="inline-flex rounded-lg bg-slate-100 p-0.5 text-xs">
                <button
                  type="button"
                  onClick={() => setCompareMode("chart")}
                  className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-md font-medium ${
                    compareMode === "chart"
                      ? "bg-white text-slate-900 shadow-sm"
                      : "text-slate-500 hover:text-slate-800"
                  }`}
                >
                  <BarChart3 className="h-3 w-3" />
                  Biểu đồ
                </button>
                <button
                  type="button"
                  onClick={() => setCompareMode("table")}
                  className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-md font-medium ${
                    compareMode === "table"
                      ? "bg-white text-slate-900 shadow-sm"
                      : "text-slate-500 hover:text-slate-800"
                  }`}
                >
                  <Table2 className="h-3 w-3" />
                  Bảng
                </button>
              </div>
            </div>
          </div>

          {/* 3A: Staff Performance (Dept Manager) */}
          {view === "dept_manager" && (
            compareMode === "chart" ? (
              <GroupedBarChart
                data={staffChartData}
                series={activeCompSeries}
                valueFormatter={
                  compareMetric === "profit"
                    ? (v) => `${formatNumberVi(Math.round(v))} USD`
                    : undefined
                }
                tickFormatter={compareMetric === "profit" ? formatCompactUsdTick : undefined}
                emptyText="Chưa có dữ liệu nhân viên trong phòng."
              />
            ) : (
              <div className="overflow-x-auto rounded-xl border border-slate-200">
                <table className="w-full text-xs text-left">
                  <thead className="crm-thead">
                    <tr>
                      <th className="px-3">Nhân viên</th>
                      <th className="px-3 text-right">Cơ hội</th>
                      <th className="px-3 text-right">Won đủ cọc</th>
                      <th className="px-3 text-right">Won ngoại lệ</th>
                      <th className="px-3 text-right">Lost</th>
                      <th className="px-3 text-right">LN dự kiến (USD)</th>
                      <th className="px-3 text-right">LN thực tế (USD)</th>
                      <th className="px-3 text-right">KPI tháng (USD)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {staffRows.map((s) => (
                      <tr key={String(s.user_id)}>
                        <td className="px-3 py-2 font-medium text-slate-900">{String(s.full_name)}</td>
                        <td className="px-3 py-2 text-right tabular-nums">{String(s.total_opportunities)}</td>
                        <td className="px-3 py-2 text-right tabular-nums text-emerald-700">{String(s.won_full_deposit)}</td>
                        <td className="px-3 py-2 text-right tabular-nums text-purple-700">{String(s.won_override)}</td>
                        <td className="px-3 py-2 text-right tabular-nums text-red-600">{String(s.lost_count)}</td>
                        <td className="px-3 py-2 text-right tabular-nums text-indigo-700">
                          {formatNumberVi(String(s.estimated_profit_usd))}
                        </td>
                        <td className="px-3 py-2 text-right tabular-nums text-emerald-700 font-semibold">
                          {formatNumberVi(String(s.actual_order_profit_usd))}
                        </td>
                        <td className="px-3 py-2 text-right tabular-nums text-slate-700">
                          {s.kpi_target_usd ? (
                            <span>
                              <strong>{String(s.kpi_completion_pct ?? "0")}%</strong>{" "}
                              <span className="text-[10px] text-slate-400">
                                ({formatNumberVi(String(s.kpi_target_usd))})
                              </span>
                            </span>
                          ) : (
                            <span className="text-slate-400">—</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                  {staffRows.length > 0 && (
                    <tfoot className="crm-tfoot">
                      <tr>
                        <td className="px-3">Tổng cộng</td>
                        <td className="px-3 text-right tabular-nums">
                          {formatNumberVi(
                            staffRows.reduce((a, r) => a + Number(r.total_opportunities ?? 0), 0)
                          )}
                        </td>
                        <td className="px-3 text-right tabular-nums text-emerald-800">
                          {formatNumberVi(
                            staffRows.reduce((a, r) => a + Number(r.won_full_deposit ?? 0), 0)
                          )}
                        </td>
                        <td className="px-3 text-right tabular-nums">
                          {formatNumberVi(
                            staffRows.reduce((a, r) => a + Number(r.won_override ?? 0), 0)
                          )}
                        </td>
                        <td className="px-3 text-right tabular-nums text-red-700">
                          {formatNumberVi(
                            staffRows.reduce((a, r) => a + Number(r.lost_count ?? 0), 0)
                          )}
                        </td>
                        <td className="px-3 text-right tabular-nums text-indigo-800">
                          {formatNumberVi(
                            sumDecimalStrings(staffRows.map((r) => String(r.estimated_profit_usd ?? "0")))
                          )}
                        </td>
                        <td className="px-3 text-right tabular-nums text-emerald-800">
                          {formatNumberVi(
                            sumDecimalStrings(staffRows.map((r) => String(r.actual_order_profit_usd ?? "0")))
                          )}
                        </td>
                        <td className="px-3 text-right tabular-nums">
                          {kpis.kpi_target_usd
                            ? `${String(kpis.kpi_completion_pct ?? "0")}%`
                            : "—"}
                        </td>
                      </tr>
                    </tfoot>
                  )}
                </table>
              </div>
            )
          )}

          {/* 3B: Group Comparison (Director) */}
          {view !== "dept_manager" && compareScope === "groups" && groupRows.length > 0 && (
            compareMode === "chart" ? (
              <GroupedBarChart
                data={groupChartData}
                series={activeCompSeries}
                valueFormatter={
                  compareMetric === "profit"
                    ? (v) => `${formatNumberVi(Math.round(v))} USD`
                    : undefined
                }
                tickFormatter={compareMetric === "profit" ? formatCompactUsdTick : undefined}
              />
            ) : (
              <div className="overflow-x-auto rounded-xl border border-slate-200">
                <table className="w-full text-xs text-left">
                  <thead className="crm-thead">
                    <tr>
                      <th className="px-3">Nhóm</th>
                      <th className="px-3 text-right">Cơ hội</th>
                      <th className="px-3 text-right">Won đủ cọc</th>
                      <th className="px-3 text-right">Won ngoại lệ</th>
                      <th className="px-3 text-right">Lost</th>
                      <th className="px-3 text-right">Chuyển đổi</th>
                      <th className="px-3 text-right">LN dự kiến (USD)</th>
                      <th className="px-3 text-right">LN thực tế (USD)</th>
                      <th className="px-3 text-right">KPI tháng (USD)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {groupRows.map((g) => (
                      <tr key={String(g.group_id)}>
                        <td className="px-3 py-2 font-semibold text-slate-900">{String(g.group_name)}</td>
                        <td className="px-3 py-2 text-right tabular-nums">{String(g.total_opportunities)}</td>
                        <td className="px-3 py-2 text-right tabular-nums text-emerald-700 font-medium">{String(g.won_full_deposit)}</td>
                        <td className="px-3 py-2 text-right tabular-nums text-purple-700">{String(g.won_override)}</td>
                        <td className="px-3 py-2 text-right tabular-nums text-red-600">{String(g.lost_count)}</td>
                        <td className="px-3 py-2 text-right tabular-nums">{String(g.conversion_rate_pct)}%</td>
                        <td className="px-3 py-2 text-right tabular-nums text-indigo-700">
                          {formatNumberVi(String(g.estimated_profit_usd))}
                        </td>
                        <td className="px-3 py-2 text-right tabular-nums text-emerald-700 font-semibold">
                          {formatNumberVi(String(g.actual_order_profit_usd))}
                        </td>
                        <td className="px-3 py-2 text-right tabular-nums text-slate-700">
                          {g.kpi_target_usd ? (
                            <span>
                              <strong>{String(g.kpi_completion_pct ?? "0")}%</strong>{" "}
                              <span className="text-[10px] text-slate-400">
                                ({formatNumberVi(String(g.kpi_target_usd))})
                              </span>
                            </span>
                          ) : (
                            <span className="text-slate-400">—</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                  <tfoot className="crm-tfoot">
                    <tr>
                      <td className="px-3">Tổng cộng</td>
                      <td className="px-3 text-right tabular-nums">
                        {formatNumberVi(
                          groupRows.reduce((a, r) => a + Number(r.total_opportunities ?? 0), 0)
                        )}
                      </td>
                      <td className="px-3 text-right tabular-nums text-emerald-800">
                        {formatNumberVi(
                          groupRows.reduce((a, r) => a + Number(r.won_full_deposit ?? 0), 0)
                        )}
                      </td>
                      <td className="px-3 text-right tabular-nums">
                        {formatNumberVi(
                          groupRows.reduce((a, r) => a + Number(r.won_override ?? 0), 0)
                        )}
                      </td>
                      <td className="px-3 text-right tabular-nums text-red-700">
                        {formatNumberVi(
                          groupRows.reduce((a, r) => a + Number(r.lost_count ?? 0), 0)
                        )}
                      </td>
                      <td className="px-3 text-right">—</td>
                      <td className="px-3 text-right tabular-nums text-indigo-800">
                        {formatNumberVi(
                          sumDecimalStrings(groupRows.map((r) => String(r.estimated_profit_usd ?? "0")))
                        )}
                      </td>
                      <td className="px-3 text-right tabular-nums text-emerald-800">
                        {formatNumberVi(
                          sumDecimalStrings(groupRows.map((r) => String(r.actual_order_profit_usd ?? "0")))
                        )}
                      </td>
                      <td className="px-3 text-right tabular-nums">
                        {kpis.kpi_target_usd
                          ? `${String(kpis.kpi_completion_pct ?? "0")}%`
                          : "—"}
                      </td>
                    </tr>
                  </tfoot>
                </table>
              </div>
            )
          )}

          {/* 3C: Department Comparison (Paginated) */}
          {view !== "dept_manager" && compareScope === "departments" && deptRows.length > 0 && (
            <>
              {compareMode === "chart" ? (
                <GroupedBarChart
                  data={pagedDeptChartData}
                  series={activeCompSeries}
                  valueFormatter={
                    compareMetric === "profit"
                      ? (v) => `${formatNumberVi(Math.round(v))} USD`
                      : undefined
                  }
                  tickFormatter={compareMetric === "profit" ? formatCompactUsdTick : undefined}
                />
              ) : (
                <div className="rounded-xl border border-slate-200 overflow-hidden">
                  <TableScrollArea maxHeightClassName="max-h-[calc(100vh-370px)]">
                    <table className="w-full text-xs text-left">
                      <thead className="sticky top-0 z-10 crm-thead">
                        <tr>
                          <th className="px-3 text-center w-20">Phòng</th>
                          <th className="px-3 text-left">Nhóm</th>
                          <th className="px-3 text-right">Cơ hội</th>
                          <th className="px-3 text-right">Won đủ cọc</th>
                          <th className="px-3 text-right">Won ngoại lệ</th>
                          <th className="px-3 text-right">Lost</th>
                          <th className="px-3 text-right">LN dự kiến (USD)</th>
                          <th className="px-3 text-right">LN thực tế (USD)</th>
                          <th className="px-3 text-right">KPI tháng (USD)</th>
                        </tr>
                      </thead>
                      <tbody>
                        {pagedDepts.map((d) => (
                          <tr key={String(d.department_id)}>
                            <td className="px-3 py-1.5 text-center font-mono font-semibold text-brand-700">
                              {String(d.department_code)}
                            </td>
                            <td className="px-3 py-1.5 text-slate-700">
                              {String(
                                d.group_name ||
                                  String(d.group_code ?? "").replace(/^GROUP_/, "Nhóm ")
                              )}
                            </td>
                            <td className="px-3 py-1.5 text-right tabular-nums font-semibold">
                              {String(d.total_opportunities)}
                            </td>
                            <td className="px-3 py-1.5 text-right tabular-nums text-emerald-700">
                              {String(d.won_full_deposit)}
                            </td>
                            <td className="px-3 py-1.5 text-right tabular-nums text-purple-700">
                              {String(d.won_override)}
                            </td>
                            <td className="px-3 py-1.5 text-right tabular-nums text-red-600">
                              {String(d.lost_count)}
                            </td>
                            <td className="px-3 py-1.5 text-right tabular-nums text-indigo-700">
                              {formatNumberVi(String(d.estimated_profit_usd))}
                            </td>
                            <td className="px-3 py-1.5 text-right tabular-nums text-emerald-700 font-semibold">
                              {formatNumberVi(String(d.actual_order_profit_usd))}
                            </td>
                            <td className="px-3 py-1.5 text-right tabular-nums text-slate-700">
                              {d.kpi_target_usd ? (
                                <span>
                                  <strong>{String(d.kpi_completion_pct ?? "0")}%</strong>{" "}
                                  <span className="text-[10px] text-slate-400">
                                    ({formatNumberVi(String(d.kpi_target_usd))})
                                  </span>
                                </span>
                              ) : (
                                <span className="text-slate-400">—</span>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                      {filteredDepts.length > 0 && (
                        <tfoot className="sticky bottom-0 z-10 crm-tfoot">
                          <tr>
                            <td className="px-3 text-center">—</td>
                            <td className="px-3">Tổng cộng ({filteredDepts.length} phòng)</td>
                            <td className="px-3 text-right tabular-nums">
                              {formatNumberVi(
                                filteredDepts.reduce((a, r) => a + Number(r.total_opportunities ?? 0), 0)
                              )}
                            </td>
                            <td className="px-3 text-right tabular-nums text-emerald-800">
                              {formatNumberVi(
                                filteredDepts.reduce((a, r) => a + Number(r.won_full_deposit ?? 0), 0)
                              )}
                            </td>
                            <td className="px-3 text-right tabular-nums">
                              {formatNumberVi(
                                filteredDepts.reduce((a, r) => a + Number(r.won_override ?? 0), 0)
                              )}
                            </td>
                            <td className="px-3 text-right tabular-nums text-red-700">
                              {formatNumberVi(
                                filteredDepts.reduce((a, r) => a + Number(r.lost_count ?? 0), 0)
                              )}
                            </td>
                            <td className="px-3 text-right tabular-nums text-indigo-800">
                              {formatNumberVi(
                                sumDecimalStrings(
                                  filteredDepts.map((r) => String(r.estimated_profit_usd ?? "0"))
                                )
                              )}
                            </td>
                            <td className="px-3 text-right tabular-nums text-emerald-800">
                              {formatNumberVi(
                                sumDecimalStrings(
                                  filteredDepts.map((r) => String(r.actual_order_profit_usd ?? "0"))
                                )
                              )}
                            </td>
                            <td className="px-3 text-right tabular-nums">
                              {kpis.kpi_target_usd
                                ? `${String(kpis.kpi_completion_pct ?? "0")}%`
                                : "—"}
                            </td>
                          </tr>
                        </tfoot>
                      )}
                    </table>
                  </TableScrollArea>
                </div>
              )}

              <PaginationBar
                page={safeDeptPage}
                totalPages={deptTotalPages}
                totalItems={filteredDepts.length}
                pageSize={deptPageSize}
                itemLabel="phòng"
                onPageChange={setDeptPage}
              />
            </>
          )}
        </section>
      )}

      {/* TAB 4: 5 Opportunity Alert Groups Breakdown */}
      {activeTab === "alerts" && (
        <section className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
                <AlertTriangle className="h-4 w-4 text-amber-600" />
                Biểu đồ 5 nhóm Cảnh báo Cơ hội đang mở
              </h2>
              <p className="text-xs text-slate-500">
                Cảnh báo phát sinh dựa trên hoạt động thực chất, tiến độ Pipeline và biến động lợi nhuận
              </p>
            </div>
            <Link
              to="/alerts?tab=opportunity"
              className="inline-flex items-center gap-1 text-xs font-medium text-brand-700 hover:underline"
            >
              Mở danh sách cảnh báo chi tiết
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
          <HorizontalBarChart data={alertChartData} showPercentOfTotal={false} />
        </section>
      )}
    </div>
  );
}
