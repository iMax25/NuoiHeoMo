import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowRight,
  BarChart3,
  Briefcase,
  Building2,
  CalendarClock,
  CheckCircle2,
  Clock,
  Globe2,
  Layers,
  Package,
  PieChart,
  ShieldAlert,
  Sparkles,
  Table2,
  TrendingUp,
  Users,
} from "lucide-react";

import { fetchNextActions } from "@/modules/01-buyer/api";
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
import { formatNumberVi } from "@/shared/utils/format";

interface ChartItemApi {
  key: string;
  label: string;
  value: number;
}

interface MonthlyTrendApi {
  month: string;
  new_buyers: number;
  substantive_buyers: number;
}

interface DashboardChartsApi {
  status_distribution?: ChartItemApi[];
  potential_distribution?: ChartItemApi[];
  source_distribution?: ChartItemApi[];
  market_distribution?: ChartItemApi[];
  monthly_trend?: MonthlyTrendApi[];
}

type DashboardTab = "overview" | "trend_market" | "comparison" | "governance";

export interface DashboardPageProps {
  embedded?: boolean;
  data?: Record<string, unknown>;
}

const KPI_META: Record<
  string,
  { label: string; accent: string; iconBg: string; suffix?: string }
> = {
  tasks_today: {
    label: "Việc cần làm hôm nay",
    accent: "text-blue-700",
    iconBg: "bg-blue-50 text-blue-600",
  },
  overdue_tasks: {
    label: "Công việc quá hạn",
    accent: "text-red-600",
    iconBg: "bg-red-50 text-red-600",
  },
  total_my_buyers: {
    label: "Khách hàng phụ trách",
    accent: "text-slate-900",
    iconBg: "bg-brand-50 text-brand-600",
  },
  newly_assigned_buyers: {
    label: "Khách mới (7 ngày)",
    accent: "text-emerald-700",
    iconBg: "bg-emerald-50 text-emerald-600",
  },
  buyers_without_substantive_interaction: {
    label: "Chưa thực chất",
    accent: "text-amber-700",
    iconBg: "bg-amber-50 text-amber-600",
  },
  developing_buyers: {
    label: "Đang phát triển",
    accent: "text-indigo-700",
    iconBg: "bg-indigo-50 text-indigo-600",
  },
  total_buyers: {
    label: "Tổng khách hàng",
    accent: "text-slate-900",
    iconBg: "bg-brand-50 text-brand-600",
  },
  new_buyers_30d: {
    label: "Mới (30 ngày)",
    accent: "text-blue-700",
    iconBg: "bg-blue-50 text-blue-600",
  },
  buyers_with_substantive_interaction: {
    label: "Tương tác thực chất",
    accent: "text-emerald-700",
    iconBg: "bg-emerald-50 text-emerald-600",
  },
  substantive_buyers: {
    label: "Tương tác thực chất",
    accent: "text-emerald-700",
    iconBg: "bg-emerald-50 text-emerald-600",
  },
  unattended_buyers: {
    label: "Chưa chăm sóc",
    accent: "text-amber-700",
    iconBg: "bg-amber-50 text-amber-600",
  },
  unassigned_buyers: {
    label: "Chưa phân công",
    accent: "text-orange-700",
    iconBg: "bg-orange-50 text-orange-600",
  },
  pending_reassignment_buyers: {
    label: "Chờ phân công lại",
    accent: "text-purple-700",
    iconBg: "bg-purple-50 text-purple-600",
  },
  churn_risk_buyers: {
    label: "Nguy cơ mất khách",
    accent: "text-rose-700",
    iconBg: "bg-rose-50 text-rose-600",
  },
  cross_dept_duplicates_in_group: {
    label: "Trùng liên phòng",
    accent: "text-amber-700",
    iconBg: "bg-amber-50 text-amber-600",
  },
  cross_department_duplicates: {
    label: "Trùng liên phòng",
    accent: "text-amber-700",
    iconBg: "bg-amber-50 text-amber-600",
  },
  open_disputes_in_group: {
    label: "Tranh chấp mở",
    accent: "text-red-600",
    iconBg: "bg-red-50 text-red-600",
  },
  open_disputes: {
    label: "Tranh chấp mở",
    accent: "text-red-600",
    iconBg: "bg-red-50 text-red-600",
  },
  open_alerts_in_group: {
    label: "Cảnh báo mở",
    accent: "text-orange-700",
    iconBg: "bg-orange-50 text-orange-600",
  },
  open_governance_alerts: {
    label: "Cảnh báo mở",
    accent: "text-orange-700",
    iconBg: "bg-orange-50 text-orange-600",
  },
  transacted_buyers: {
    label: "Đã giao dịch",
    accent: "text-emerald-700",
    iconBg: "bg-emerald-50 text-emerald-600",
  },
  conversion_rate_pct: {
    label: "Tỷ lệ chuyển đổi",
    accent: "text-indigo-700",
    iconBg: "bg-indigo-50 text-indigo-600",
    suffix: "%",
  },
};

const GOVERNANCE_ALERT_LABELS: Record<string, { label: string; color: string }> = {
  overdue_next_actions: { label: "Việc chăm sóc quá hạn", color: "#ef4444" },
  stalled_opportunities: { label: "Cơ hội kinh doanh đình trệ", color: "#f97316" },
  priority_risk_buyers: { label: "Nguy cơ mất quyền ưu tiên", color: "#f59e0b" },
  intra_department_duplicates: { label: "Khách hàng trùng trong phòng", color: "#8b5cf6" },
  pending_approvals: { label: "Đề xuất chờ Trưởng phòng duyệt", color: "#3b82f6" },
};

const STATUS_COLORS: Record<string, string> = {
  newly_recorded: "#94a3b8",
  approaching: "#3b82f6",
  developing_relationship: "#6366f1",
  has_opportunity: "#10b981",
  paused: "#f59e0b",
  stopped: "#ef4444",
};

const POTENTIAL_COLORS: Record<string, string> = {
  A: "#10b981",
  B: "#3b82f6",
  C: "#f59e0b",
  unclassified: "#94a3b8",
};

const VIEW_LABELS: Record<string, string> = {
  sales_rep: "Nhân viên Kinh doanh",
  dept_manager: "Trưởng phòng",
  group_manager: "Trưởng nhóm",
  director: "Giám đốc (Toàn công ty)",
};

const BREAKDOWN_PAGE_SIZE = 5;

export function DashboardPage({
  embedded = false,
  data: preloadedData,
}: DashboardPageProps = {}) {
  const { user } = useAuth();
  const deptPageSize = useDefaultPageSize();
  const [activeTab, setActiveTab] = useState<DashboardTab>("overview");
  const [breakdownTab, setBreakdownTab] = useState<"market" | "source">("market");
  const [breakdownPage, setBreakdownPage] = useState(1);

  // Comparison tab controls
  const [compareScope, setCompareScope] = useState<"groups" | "departments">("departments");
  const [compareMode, setCompareMode] = useState<"chart" | "table">("chart");
  const [groupFilter, setGroupFilter] = useState<string>("ALL");
  const [deptPage, setDeptPage] = useState(1);

  const canView =
    user !== null &&
    user.role !== "it_admin" &&
    !(user.role === "director_assistant" && user.active_delegations.length === 0);

  const dashboardQuery = useQuery({
    queryKey: ["dashboard", "unified", user?.user_id],
    queryFn: fetchUnifiedDashboard,
    enabled: canView && preloadedData === undefined,
  });

  const data = preloadedData ?? dashboardQuery.data?.buyer;
  const view = String(data?.view ?? "");

  const todayIso = new Date().toISOString().slice(0, 10);
  const dueTasksQuery = useQuery({
    queryKey: ["dashboard", "due-next-actions", user?.user_id, view, todayIso],
    queryFn: () =>
      fetchNextActions({
        due_on_or_before: todayIso,
        assigned_to_me: view === "sales_rep",
      }),
    enabled: !embedded && canView && (view === "sales_rep" || view === "dept_manager"),
  });
  const dueTasks = dueTasksQuery.data ?? [];

  // Reset active tab safely if switching role view hides current tab
  useEffect(() => {
    setDeptPage(1);
    setGroupFilter("ALL");
    if (view === "director") {
      setCompareScope("groups");
    } else if (view === "group_manager") {
      setCompareScope("departments");
    }
    if (
      (activeTab === "comparison" && view !== "director" && view !== "group_manager") ||
      (activeTab === "governance" && view !== "dept_manager")
    ) {
      setActiveTab("overview");
    }
  }, [view, activeTab]);

  if (!canView) {
    return (
      <div className="rounded-xl bg-amber-50 border border-amber-200 p-5 flex items-start gap-3 text-sm text-amber-900">
        <ShieldAlert className="h-5 w-5 text-amber-600 shrink-0 mt-0.5" />
        <div>
          <p className="font-semibold">
            {"Không có màn hình tổng quan kinh doanh cho vai trò hiện tại"}
          </p>
          <p className="text-xs mt-1 text-amber-800">
            {"Vui lòng dùng mục Quản trị hệ thống hoặc yêu cầu Giám đốc cấp quyền ủy quyền."}
          </p>
        </div>
      </div>
    );
  }

  if (dashboardQuery.isError) {
    return (
      <div className="rounded-xl bg-red-50 border border-red-200 p-5 text-sm text-red-700">
        {"Không thể tải dữ liệu màn hình tổng quan. Vui lòng thử tải lại trang."}
      </div>
    );
  }

  if (dashboardQuery.isLoading || !data) {
    return (
      <div className="space-y-4 animate-pulse">
        <div className="h-9 w-64 bg-slate-200 rounded-lg" />
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="h-20 bg-white border border-slate-200 rounded-xl" />
          ))}
        </div>
        <div className="h-80 bg-white border border-slate-200 rounded-xl" />
      </div>
    );
  }

  const DASHBOARD_TITLES: Record<string, string> = {
    sales_rep: "Công việc của tôi",
    dept_manager: "Tình hình kinh doanh phòng",
    group_manager: "Tình hình kinh doanh nhóm",
    director: "Tình hình kinh doanh toàn công ty",
  };
  const title = DASHBOARD_TITLES[view] ?? String(data.title ?? "Tổng quan");
  const primarySection = (data.kpis ??
    data.buyer_metrics ??
    data.summary ??
    data.company_summary ??
    {}) as Record<string, unknown>;
  const governanceAlerts = (data.governance_alerts ?? null) as Record<string, number> | null;
  const deptComparison = (data.department_comparison ?? null) as Array<Record<string, unknown>> | null;
  const groupComparison = (data.group_comparison ?? null) as Array<Record<string, unknown>> | null;
  const charts = (data.charts ?? {}) as DashboardChartsApi;
  const opportunities = (data.opportunities ?? data.opportunity_pipeline ?? null) as Record<
    string,
    unknown
  > | null;
  const businessResults = (data.business_results ?? null) as Record<string, unknown> | null;

  const statusData: ChartDatum[] = (charts.status_distribution ?? []).map((item) => ({
    ...item,
    color: STATUS_COLORS[item.key] ?? "#3b82f6",
  }));

  const potentialData: ChartDatum[] = (charts.potential_distribution ?? []).map((item) => ({
    ...item,
    color: POTENTIAL_COLORS[item.key] ?? "#94a3b8",
  }));

  const fullBreakdownData: ChartDatum[] =
    breakdownTab === "market"
      ? (charts.market_distribution ?? [])
      : (charts.source_distribution ?? []);
  const breakdownTotalPages = Math.max(1, Math.ceil(fullBreakdownData.length / BREAKDOWN_PAGE_SIZE));
  const safeBreakdownPage = Math.min(breakdownPage, breakdownTotalPages);
  const pagedBreakdownData = fullBreakdownData.slice(
    (safeBreakdownPage - 1) * BREAKDOWN_PAGE_SIZE,
    safeBreakdownPage * BREAKDOWN_PAGE_SIZE
  );

  const trendData = (charts.monthly_trend ?? []).map((m) => ({
    label: m.month,
    primary: m.new_buyers,
    secondary: m.substantive_buyers,
  }));

  const governanceChartData: ChartDatum[] = governanceAlerts
    ? Object.entries(governanceAlerts).map(([key, val]) => ({
        key,
        label: GOVERNANCE_ALERT_LABELS[key]?.label ?? key.replace(/_/g, " "),
        value: Number(val ?? 0),
        color: GOVERNANCE_ALERT_LABELS[key]?.color ?? "#f59e0b",
      }))
    : [];

  const comparisonSeries = [
    { key: "total_buyers", label: "Tổng khách hàng", color: "#3b82f6" },
    { key: "new_buyers_30d", label: "Mới (30 ngày)", color: "#06b6d4" },
    { key: "substantive_buyers", label: "Thực chất", color: "#10b981" },
    { key: "overdue_next_actions", label: "Quá hạn chăm sóc", color: "#ef4444" },
  ];

  const groupChartData = (groupComparison ?? []).map((g) => ({
    label: String(g.group_name ?? g.group_code),
    subLabel: `${String(g.department_count ?? 0)} phòng`,
    values: {
      total_buyers: Number(g.total_buyers ?? 0),
      new_buyers_30d: Number(g.new_buyers_30d ?? 0),
      substantive_buyers: Number(g.substantive_buyers ?? 0),
      overdue_next_actions: Number(g.overdue_next_actions ?? 0),
    },
  }));

  const filteredDepts = (deptComparison ?? []).filter(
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
    values: {
      total_buyers: Number(d.total_buyers ?? 0),
      new_buyers_30d: Number(d.new_buyers_30d ?? 0),
      substantive_buyers: Number(d.substantive_buyers ?? 0),
      overdue_next_actions: Number(d.overdue_next_actions ?? 0),
    },
  }));

  const getKpiIcon = (key: string) => {
    if (
      key.includes("overdue") ||
      key.includes("alert") ||
      key.includes("dispute") ||
      key.includes("churn")
    ) {
      return AlertTriangle;
    }
    if (
      key.includes("without") ||
      key.includes("today") ||
      key.includes("pending") ||
      key.includes("unattended")
    ) {
      return Clock;
    }
    if (key.includes("substantive") || key.includes("transacted") || key.includes("developing")) {
      return CheckCircle2;
    }
    if (key.includes("conversion") || key.includes("new_buyers") || key.includes("newly")) {
      return TrendingUp;
    }
    if (key.includes("duplicate")) {
      return Layers;
    }
    return Users;
  };

  const getKpiLink = (key: string): string | null => {
    if (key === "overdue_tasks") return "/buyers?overdue_only=true";
    if (key === "total_my_buyers" || key === "total_buyers" || key === "newly_assigned_buyers" || key === "new_buyers_30d") {
      return "/buyers";
    }
    if (key === "unassigned_buyers") return "/buyers?assignment_status=unassigned";
    if (key === "pending_reassignment_buyers") return "/buyers?assignment_status=pending_reassignment";
    if (key.includes("alert")) return "/buyers/alerts";
    if (key.includes("dispute") || key.includes("duplicate")) return "/buyers/duplicates";
    return null;
  };

  const WARNING_KPI_KEYS = new Set([
    "overdue_tasks",
    "buyers_without_substantive_interaction",
    "unattended_buyers",
    "unassigned_buyers",
    "pending_reassignment_buyers",
    "churn_risk_buyers",
    "cross_dept_duplicates_in_group",
    "cross_department_duplicates",
    "open_disputes_in_group",
    "open_disputes",
    "open_alerts_in_group",
    "open_governance_alerts",
  ]);
  const kpiEntries = Object.entries(primarySection);
  const kpiGridCols =
    kpiEntries.length === 6 ? "grid-cols-2 sm:grid-cols-3" : "grid-cols-2 sm:grid-cols-4";

  const hasComparison = Boolean(
    (groupComparison && groupComparison.length > 0) ||
      (deptComparison && deptComparison.length > 0)
  );
  const hasGovernance = Boolean(governanceAlerts);

  const tabs: Array<{ id: DashboardTab; label: string; icon: typeof PieChart }> = [
    { id: "overview", label: "Trạng thái & Tiềm năng", icon: PieChart },
    { id: "trend_market", label: "Xu hướng & Thị trường", icon: TrendingUp },
  ];
  if (hasComparison) {
    tabs.push({
      id: "comparison",
      label: groupComparison
        ? "So sánh Nhóm & Phòng"
        : "So sánh các Phòng",
      icon: Building2,
    });
  }
  if (hasGovernance) {
    tabs.push({
      id: "governance",
      label: "Cảnh báo phòng",
      icon: AlertTriangle,
    });
  }

  return (
    <div className="space-y-3">
      {/* Compact Header (hidden when embedded in UnifiedDashboardPage) */}
      {!embedded && (
        <div>
          <h1 className="text-lg sm:text-xl font-bold text-slate-900 flex items-center gap-2">
            <BarChart3 className="h-5 w-5 text-brand-600" />
            {"Tổng quan"} — {title}
          </h1>
          <p className="text-xs text-slate-500">
            Góc nhìn: <strong>{VIEW_LABELS[view] ?? view}</strong> · Dữ liệu cô lập theo quyền truy cập.
          </p>
        </div>
      )}

      {/* Compact KPI Strip — fits in 1-2 tight rows with drill-down & zero-warning neutralization */}
      <div className={`grid ${kpiGridCols} gap-2.5`}>
        {kpiEntries.map(([k, v]) => {
          const meta = KPI_META[k] ?? {
            label: k.replace(/_/g, " "),
            accent: "text-slate-900",
            iconBg: "bg-slate-100 text-slate-600",
          };
          const Icon = getKpiIcon(k);
          const numericVal = Number(v ?? 0);
          const isZeroWarning = WARNING_KPI_KEYS.has(k) && numericVal === 0;
          const accentClass = isZeroWarning ? "text-slate-500" : meta.accent;
          const iconBgClass = isZeroWarning ? "bg-slate-100 text-slate-400" : meta.iconBg;
          const drillTo = getKpiLink(k);
          const displayVal =
            typeof v === "number" || typeof v === "string" ? formatNumberVi(v) : "0";

          const cardInner = (
            <>
              <div className="min-w-0">
                <p className="text-[11px] font-medium text-slate-500 truncate">
                  {meta.label}
                </p>
                <p className={`text-lg font-bold leading-tight mt-0.5 tabular-nums ${accentClass}`}>
                  {displayVal}
                  {meta.suffix ?? ""}
                </p>
              </div>
              <span className={`p-1.5 rounded-lg shrink-0 ${iconBgClass}`}>
                <Icon className="h-4 w-4" />
              </span>
            </>
          );

          if (drillTo) {
            return (
              <Link
                key={k}
                to={drillTo}
                className="bg-white rounded-xl border border-slate-200 hover:border-brand-300 hover:shadow-sm px-3 py-2 flex items-center justify-between gap-2 transition-all"
              >
                {cardInner}
              </Link>
            );
          }

          return (
            <div
              key={k}
              className="bg-white rounded-xl border border-slate-200 px-3 py-2 flex items-center justify-between gap-2"
            >
              {cardInner}
            </div>
          );
        })}
      </div>

      {/* Actionable Daily Agenda: Next Actions Due Today & Overdue (CRO P0-1; unified agenda shown on Tab 1 when embedded) */}
      {!embedded && (view === "sales_rep" || view === "dept_manager") && (
        <section className="bg-white rounded-xl border border-slate-200 p-3.5 space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-1.5">
              <CalendarClock className="h-4 w-4 text-brand-600" />
              Việc chăm sóc hôm nay & Quá hạn
              <span className="rounded-full bg-brand-50 text-brand-700 px-2 py-0.5 text-[11px] font-semibold tabular-nums">
                {dueTasks.length}
              </span>
            </h2>
            <Link
              to="/buyers?overdue_only=true"
              className="inline-flex items-center gap-1 text-xs font-medium text-brand-700 hover:underline"
            >
              Xem khách hàng quá hạn
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
          {dueTasks.length === 0 ? (
            <p className="text-xs text-slate-500 py-2">
              Không có việc chăm sóc nào đến hạn hôm nay hoặc quá hạn.
            </p>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2">
              {dueTasks.slice(0, 6).map((na) => (
                <Link
                  key={na.id}
                  to={`/buyers/${na.buyer_id}`}
                  className={`rounded-lg border p-2.5 hover:shadow-sm transition-all flex flex-col justify-between gap-1.5 ${
                    na.is_overdue
                      ? "bg-red-50/50 border-red-200 hover:border-red-300"
                      : "bg-slate-50/70 border-slate-200 hover:border-brand-300"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2 text-[11px]">
                    <span className="font-semibold text-brand-800 truncate">
                      {na.buyer_code ? `${na.buyer_code} · ` : ""}
                      {na.buyer_display_name ?? na.buyer_id}
                    </span>
                    <span
                      className={`shrink-0 rounded-full px-2 py-0.5 font-semibold tabular-nums ${
                        na.is_overdue
                          ? "bg-red-100 text-red-700"
                          : "bg-blue-100 text-blue-700"
                      }`}
                    >
                      {na.is_overdue ? "Quá hạn" : "Hôm nay"} ·{" "}
                      {new Date(`${na.due_date}T00:00:00`).toLocaleDateString("vi-VN")}
                    </span>
                  </div>
                  <p className="text-xs text-slate-700 line-clamp-2">{na.action_description}</p>
                </Link>
              ))}
            </div>
          )}
        </section>
      )}

      {/* Dashboard Section Tabs + Module 2/5 Compact Status Pills */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200">
        <TabBar
          items={tabs}
          activeId={activeTab}
          onChange={setActiveTab}
          className="border-b-0"
        />

        {!embedded && (opportunities || businessResults) && (
          <div className="hidden xl:flex items-center gap-2 text-[11px] text-slate-500 pb-1.5">
            {opportunities && (
              <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 border border-slate-200 px-2.5 py-1">
                <Briefcase className="h-3 w-3 text-slate-400" />
                {"Phân hệ 2 (Cơ hội)"}:{" "}
                {Boolean(opportunities.connected)
                  ? "Đã kết nối"
                  : "Chờ kết nối"}
              </span>
            )}
            {businessResults && (
              <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 border border-slate-200 px-2.5 py-1">
                <Package className="h-3 w-3 text-slate-400" />
                {"Phân hệ 5 (Đơn hàng)"}:{" "}
                {Boolean(businessResults.connected)
                  ? "Đã kết nối"
                  : "Chờ kết nối"}
              </span>
            )}
          </div>
        )}
      </div>

      {/* TAB 1: Overview — Buyer Status Funnel + Potential Donut */}
      {activeTab === "overview" && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <section className="lg:col-span-7 bg-white rounded-xl border border-slate-200 p-4 space-y-3">
            <div>
              <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
                <TrendingUp className="h-4 w-4 text-brand-600" />
                {"Phễu trạng thái phát triển khách hàng"}
              </h2>
              <p className="text-xs text-slate-500">
                {"Phân bổ khách hàng trong phạm vi theo 6 giai đoạn chăm sóc"}
              </p>
            </div>
            <HorizontalBarChart data={statusData} />
          </section>

          <section className="lg:col-span-5 bg-white rounded-xl border border-slate-200 p-4 space-y-3">
            <div>
              <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-emerald-600" />
                {"Cơ cấu mức tiềm năng (A / B / C)"}
              </h2>
              <p className="text-xs text-slate-500">
                {"Tỷ trọng hồ sơ đã được Trưởng phòng xác nhận tiềm năng"}
              </p>
            </div>
            <DonutChart data={potentialData} centerLabel={"Tổng khách hàng"} />
          </section>
        </div>
      )}

      {/* TAB 2: Trend & Market/Source Breakdown (with Pagination) */}
      {activeTab === "trend_market" && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <section className="lg:col-span-7 bg-white rounded-xl border border-slate-200 p-4 space-y-3">
            <div>
              <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
                <BarChart3 className="h-4 w-4 text-blue-600" />
                {"Xu hướng phát triển khách hàng (6 tháng gần nhất)"}
              </h2>
              <p className="text-xs text-slate-500">
                {"So sánh số khách hàng mới tạo và số hồ sơ đạt tương tác thực chất theo tháng"}
              </p>
            </div>
            <TrendAreaChart
              data={trendData}
              primaryLabel={"Khách hàng mới tạo"}
              secondaryLabel={"Đạt tương tác thực chất"}
            />
          </section>

          <section className="lg:col-span-5 bg-white rounded-xl border border-slate-200 p-4 flex flex-col justify-between gap-3">
            <div className="space-y-3">
              <div className="flex items-center justify-between gap-2">
                <div>
                  <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
                    <Globe2 className="h-4 w-4 text-sky-600" />
                    {breakdownTab === "market"
                      ? "Thị trường / Khu vực"
                      : "Nguồn khách hàng"}
                  </h2>
                  <p className="text-xs text-slate-500">
                    {"Hiển thị"} {pagedBreakdownData.length}/{fullBreakdownData.length}{" "}
                    {"nhóm"}
                  </p>
                </div>
                <div className="inline-flex rounded-lg bg-slate-100 p-0.5 text-xs shrink-0">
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
                    {"Thị trường"}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setBreakdownTab("source");
                      setBreakdownPage(1);
                    }}
                    className={`px-2.5 py-1 rounded-md font-medium ${
                      breakdownTab === "source"
                        ? "bg-white text-slate-900 shadow-sm"
                        : "text-slate-500 hover:text-slate-800"
                    }`}
                  >
                    {"Nguồn"}
                  </button>
                </div>
              </div>

              <HorizontalBarChart
                data={pagedBreakdownData}
                emptyText={"Chưa có khách hàng nào để thống kê."}
              />
            </div>

            <PaginationBar
              page={safeBreakdownPage}
              totalPages={breakdownTotalPages}
              totalItems={fullBreakdownData.length}
              pageSize={BREAKDOWN_PAGE_SIZE}
              itemLabel={"nhóm"}
              onPageChange={setBreakdownPage}
            />
          </section>
        </div>
      )}

      {/* TAB 3: Group & Department Comparison (Paginated 7 depts/page — fits 1 screen) */}
      {activeTab === "comparison" && hasComparison && (
        <section className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
                <Building2 className="h-4 w-4 text-brand-600" />
                {compareScope === "groups" && groupComparison
                  ? "So sánh Nhóm kinh doanh (Nhóm A vs Nhóm B)"
                  : `So sánh các Phòng kinh doanh (${filteredDepts.length} phòng)`}
              </h2>
              <p className="text-xs text-slate-500">
                {"Đối chiếu tổng khách hàng, tăng trưởng 30 ngày, tương tác thực chất và việc chăm sóc quá hạn"}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {groupComparison && groupComparison.length > 0 && deptComparison && (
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
                    {"Theo Nhóm"}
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
                    {"Theo Phòng"}
                  </button>
                </div>
              )}

              {compareScope === "departments" && groupComparison && groupComparison.length > 1 && (
                <select
                  aria-label="Lọc theo nhóm"
                  value={groupFilter}
                  onChange={(e) => {
                    setGroupFilter(e.target.value);
                    setDeptPage(1);
                  }}
                  className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700"
                >
                  <option value="ALL">Tất cả nhóm</option>
                  {groupComparison.map((g) => (
                    <option key={String(g.group_code)} value={String(g.group_code)}>
                      {String(g.group_name)}
                    </option>
                  ))}
                </select>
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
                  {"Biểu đồ"}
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
                  {"Bảng"}
                </button>
              </div>
            </div>
          </div>

          {/* Group Comparison View */}
          {compareScope === "groups" && groupComparison && (
            <>
              {compareMode === "chart" ? (
                <GroupedBarChart data={groupChartData} series={comparisonSeries} />
              ) : (
                <div className="overflow-x-auto rounded-xl border border-slate-200 overflow-hidden">
                  <table className="w-full text-xs text-left">
                    <thead className="crm-thead">
                      <tr>
                        <th className="px-3 text-left">Nhóm</th>
                        <th className="px-3 text-right">Số phòng</th>
                        <th className="px-3 text-right">Tổng khách hàng</th>
                        <th className="px-3 text-right">Mới (30 ngày)</th>
                        <th className="px-3 text-right">Thực chất</th>
                        <th className="px-3 text-right">Quá hạn chăm sóc</th>
                      </tr>
                    </thead>
                    <tbody>
                      {groupComparison.map((g) => (
                        <tr key={String(g.group_id)}>
                          <td className="px-3 py-2 font-semibold text-slate-900">
                            {String(g.group_name)}
                          </td>
                          <td className="px-3 py-2 text-right tabular-nums text-slate-700">
                            {formatNumberVi(Number(g.department_count ?? 0))}
                          </td>
                          <td className="px-3 py-2 text-right tabular-nums font-semibold text-slate-900">
                            {formatNumberVi(Number(g.total_buyers ?? 0))}
                          </td>
                          <td className="px-3 py-2 text-right tabular-nums text-slate-700">
                            {formatNumberVi(Number(g.new_buyers_30d ?? 0))}
                          </td>
                          <td className="px-3 py-2 text-right tabular-nums font-medium text-emerald-700">
                            {formatNumberVi(Number(g.substantive_buyers ?? 0))}
                          </td>
                          <td className="px-3 py-2 text-right tabular-nums font-semibold text-red-600">
                            {formatNumberVi(Number(g.overdue_next_actions ?? 0))}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                    {groupComparison.length > 0 && (
                      <tfoot className="crm-tfoot">
                        <tr>
                          <td className="px-3 text-left">Tổng cộng</td>
                          <td className="px-3 text-right tabular-nums">
                            {formatNumberVi(
                              groupComparison.reduce((s, g) => s + Number(g.department_count ?? 0), 0)
                            )}
                          </td>
                          <td className="px-3 text-right tabular-nums">
                            {formatNumberVi(
                              groupComparison.reduce((s, g) => s + Number(g.total_buyers ?? 0), 0)
                            )}
                          </td>
                          <td className="px-3 text-right tabular-nums">
                            {formatNumberVi(
                              groupComparison.reduce((s, g) => s + Number(g.new_buyers_30d ?? 0), 0)
                            )}
                          </td>
                          <td className="px-3 text-right tabular-nums text-emerald-800">
                            {formatNumberVi(
                              groupComparison.reduce(
                                (s, g) => s + Number(g.substantive_buyers ?? 0),
                                0
                              )
                            )}
                          </td>
                          <td className="px-3 text-right tabular-nums text-red-700">
                            {formatNumberVi(
                              groupComparison.reduce(
                                (s, g) => s + Number(g.overdue_next_actions ?? 0),
                                0
                              )
                            )}
                          </td>
                        </tr>
                      </tfoot>
                    )}
                  </table>
                </div>
              )}
            </>
          )}

          {/* Department Comparison View (Paginated 7 per page) */}
          {compareScope === "departments" && deptComparison && (
            <>
              {compareMode === "chart" ? (
                <GroupedBarChart data={pagedDeptChartData} series={comparisonSeries} />
              ) : (
                <div className="rounded-xl border border-slate-200 overflow-hidden">
                  <TableScrollArea maxHeightClassName="max-h-[calc(100vh-370px)]">
                    <table className="w-full text-xs text-left">
                      <thead className="sticky top-0 z-10 crm-thead">
                        <tr>
                          <th className="px-3 text-center w-20">Phòng</th>
                          <th className="px-3 text-left">Nhóm</th>
                          <th className="px-3 text-right">Tổng khách hàng</th>
                          <th className="px-3 text-right">Mới (30 ngày)</th>
                          <th className="px-3 text-right">Thực chất</th>
                          <th className="px-3 text-right">Chưa giao</th>
                          <th className="px-3 text-right">Quá hạn chăm sóc</th>
                        </tr>
                      </thead>
                      <tbody>
                        {pagedDepts.map((d) => (
                          <tr key={String(d.department_id)}>
                            <td className="px-3 py-1.5 text-center font-mono font-semibold text-slate-900">
                              {String(d.department_code)}
                            </td>
                            <td className="px-3 py-1.5 text-slate-700">
                              {String(
                                d.group_name ??
                                  String(d.group_code ?? "").replace(/^GROUP_/, "Nhóm ")
                              )}
                            </td>
                            <td className="px-3 py-1.5 text-right tabular-nums font-semibold text-slate-900">
                              {formatNumberVi(Number(d.total_buyers ?? 0))}
                            </td>
                            <td className="px-3 py-1.5 text-right tabular-nums text-slate-700">
                              {formatNumberVi(Number(d.new_buyers_30d ?? 0))}
                            </td>
                            <td className="px-3 py-1.5 text-right tabular-nums font-medium text-emerald-700">
                              {formatNumberVi(Number(d.substantive_buyers ?? 0))}
                            </td>
                            <td className="px-3 py-1.5 text-right tabular-nums text-slate-700">
                              {formatNumberVi(Number(d.unassigned_buyers ?? 0))}
                            </td>
                            <td className="px-3 py-1.5 text-right tabular-nums font-semibold text-red-600">
                              {formatNumberVi(Number(d.overdue_next_actions ?? 0))}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                      {filteredDepts.length > 0 && (
                        <tfoot className="sticky bottom-0 z-10 crm-tfoot">
                          <tr>
                            <td className="px-3 text-center">—</td>
                            <td className="px-3 text-left">
                              Tổng cộng ({formatNumberVi(filteredDepts.length)} phòng)
                            </td>
                            <td className="px-3 text-right tabular-nums">
                              {formatNumberVi(
                                filteredDepts.reduce((s, d) => s + Number(d.total_buyers ?? 0), 0)
                              )}
                            </td>
                            <td className="px-3 text-right tabular-nums">
                              {formatNumberVi(
                                filteredDepts.reduce((s, d) => s + Number(d.new_buyers_30d ?? 0), 0)
                              )}
                            </td>
                            <td className="px-3 text-right tabular-nums text-emerald-800">
                              {formatNumberVi(
                                filteredDepts.reduce(
                                  (s, d) => s + Number(d.substantive_buyers ?? 0),
                                  0
                                )
                              )}
                            </td>
                            <td className="px-3 text-right tabular-nums">
                              {formatNumberVi(
                                filteredDepts.reduce(
                                  (s, d) => s + Number(d.unassigned_buyers ?? 0),
                                  0
                                )
                              )}
                            </td>
                            <td className="px-3 text-right tabular-nums text-red-700">
                              {formatNumberVi(
                                filteredDepts.reduce(
                                  (s, d) => s + Number(d.overdue_next_actions ?? 0),
                                  0
                                )
                              )}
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

      {/* TAB 4 (Dept Manager): Governance Alerts */}
      {activeTab === "governance" && governanceAlerts && (
        <section className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
          <div>
            <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 text-amber-600" />
              Biểu đồ Cảnh báo quản trị phòng
            </h2>
            <p className="text-xs text-slate-500">
              Các điểm rủi ro cần Trưởng phòng theo dõi và xử lý ưu tiên
            </p>
          </div>
          <HorizontalBarChart data={governanceChartData} showPercentOfTotal={false} />
        </section>
      )}
    </div>
  );
}
