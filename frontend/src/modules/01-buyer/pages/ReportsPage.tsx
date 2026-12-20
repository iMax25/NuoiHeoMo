import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Download, FileBarChart2, FileText } from "lucide-react";

import {
  exportReportBlob,
  fetchDepartmentAssignees,
  fetchReport,
  type ReportFilterParams,
} from "@/modules/01-buyer/api";
import {
  ASSIGNMENT_STATUS_LABELS,
  BUYER_SOURCE_LABELS,
  BUYER_STATUS_LABELS,
  BUYER_TYPE_LABELS,
  LIFECYCLE_STAGE_LABELS,
  REPORT_TYPE_LABELS,
  SPECIAL_CLASSIFICATION_LABELS,
  type AssignmentStatus,
  type BuyerStatus,
  type LifecycleStage,
  type ReportPeriod,
  type ReportType,
  type SpecialClassification,
} from "@/modules/01-buyer/types";
import { ApiClientError, apiFetch } from "@/shared/api/client";
import { useAuth } from "@/shared/auth/AuthContext";
import { PaginationBar, useDefaultPageSize } from "@/shared/components/PaginationBar";
import { TabBar } from "@/shared/components/TabBar";
import { useToast } from "@/shared/components/ToastProvider";
import type {
  BuyerSourceCatalog,
  BuyerTypeCatalog,
  Country,
  Department,
  MarketRegion,
  ProductGroup,
  SalesGroup,
} from "@/shared/types/api";
import { formatNumberVi, sumDecimalStrings } from "@/shared/utils/format";

const REPORT_KEY_LABELS: Record<string, string> = {
  total_buyers: "Tổng khách hàng",
  unique_master_buyers: "Tổng Master Buyer duy nhất",
  new_buyers: "Khách hàng mới trong kỳ",
  new_buyers_in_period: "Khách hàng mới trong kỳ",
  substantive_interactions: "Tương tác thực chất trong kỳ",
  assigned: "Đã phân công",
  unassigned: "Chưa phân công",
  pending_reassignment: "Chờ phân công lại",
  reassignments_in_period: "Điều chuyển trong kỳ",
  graded_in_period: "Xếp hạng trong kỳ",
  potential_A: "Tiềm năng nhóm A",
  potential_B: "Tiềm năng nhóm B",
  potential_C: "Tiềm năng nhóm C",
  unranked: "Chưa xếp hạng",
  new_buyer: "Khách hàng mới (0 đơn)",
  transacted_buyer: "Giao dịch 1 lần (= 1 đơn)",
  repeat_buyer: "Tái giao dịch (≥ 2 đơn)",
  ever_transacted_buyers: "Tổng đã giao dịch (≥ 1 đơn)",
  conversion_rate_pct: "Tỷ lệ chuyển đổi (%)",
  churn_risk_count: "Nguy cơ mất khách",
  connected_module_5: "Kết nối Phân hệ 5",
  total_orders: "Tổng số đơn hàng",
  total_order_profit: "Tổng lợi nhuận đơn hàng",
  kpi_period: "Kỳ chỉ tiêu KPI",
  kpi_target_usd: "Chỉ tiêu KPI (USD)",
  kpi_completion_pct: "Tỷ lệ đạt KPI (%)",
  currency_code: "Đơn vị tiền tệ",
  // Table columns
  dimension: "Phân nhóm",
  label: "Nội dung",
  count: "Số lượng",
  orders: "Số đơn hàng",
  profit: "Lợi nhuận",
  currency: "Tiền tệ",
};

const DIMENSION_LABELS: Record<string, string> = {
  country: "Quốc gia",
  market_region: "Thị trường",
  buyer_source: "Nguồn khách hàng",
  buyer_type: "Loại khách hàng",
  product_interest: "Sản phẩm quan tâm",
  status: "Trạng thái",
  special_classification: "Phân loại đặc biệt",
  department: "Phòng kinh doanh",
  owner: "Người phụ trách",
  potential_level: "Mức tiềm năng",
  lifecycle_stage: "Vòng đời khách hàng",
  buyer: "Khách hàng",
};

const NUMERIC_COLS = new Set(["count", "orders", "profit"]);
const CENTER_COLS = new Set(["currency"]);

export function ReportsPage() {
  const { user } = useAuth();
  const toast = useToast();
  const pageSize = useDefaultPageSize();
  const [reportType, setReportType] = useState<ReportType>("buyer_database");
  const [period, setPeriod] = useState<ReportPeriod>("this_month");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [groupId, setGroupId] = useState("");
  const [departmentId, setDepartmentId] = useState("");
  const [ownerUserId, setOwnerUserId] = useState("");
  const [marketRegionId, setMarketRegionId] = useState("");
  const [countryCode, setCountryCode] = useState("");
  const [buyerSource, setBuyerSource] = useState("");
  const [buyerType, setBuyerType] = useState("");
  const [productGroupId, setProductGroupId] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [potentialLevel, setPotentialLevel] = useState("");
  const [assignmentStatus, setAssignmentStatus] = useState("");

  const [dimensionFilter, setDimensionFilter] = useState<string>("all");
  const [rowPage, setRowPage] = useState(1);
  const [exporting, setExporting] = useState<"xlsx" | "pdf" | null>(null);
  const canExportReports = Boolean(user?.can_export_reports);
  const isCustomDateIncomplete = period === "custom" && (!dateFrom || !dateTo);

  const canFilterGroup = Boolean(
    user &&
      (user.role === "director" ||
        (user.role === "director_assistant" && user.allowed_department_ids === null))
  );
  const canFilterDepartment = Boolean(
    user &&
      (user.role === "director" ||
        user.role === "group_manager" ||
        (user.role === "director_assistant" && user.active_delegations.length > 0))
  );
  const canFilterOwner = Boolean(user && user.role !== "sales_rep");

  const activeFilters: ReportFilterParams = useMemo(
    () => ({
      period,
      date_from: period === "custom" ? dateFrom : undefined,
      date_to: period === "custom" ? dateTo : undefined,
      compare_previous: true,
      group_id: groupId || undefined,
      department_id: departmentId || undefined,
      owner_user_id: ownerUserId || undefined,
      market_region_id: marketRegionId || undefined,
      country_code: countryCode || undefined,
      buyer_source: buyerSource || undefined,
      buyer_type: buyerType || undefined,
      product_group_id: productGroupId || undefined,
      status: statusFilter || undefined,
      potential_level: potentialLevel || undefined,
      assignment_status: assignmentStatus || undefined,
    }),
    [
      period,
      dateFrom,
      dateTo,
      groupId,
      departmentId,
      ownerUserId,
      marketRegionId,
      countryCode,
      buyerSource,
      buyerType,
      productGroupId,
      statusFilter,
      potentialLevel,
      assignmentStatus,
    ]
  );

  const hasExtraFilters = Boolean(
    groupId ||
      departmentId ||
      ownerUserId ||
      marketRegionId ||
      countryCode ||
      buyerSource ||
      buyerType ||
      productGroupId ||
      statusFilter ||
      potentialLevel ||
      assignmentStatus
  );

  function resetExtraFilters() {
    setGroupId("");
    setDepartmentId("");
    setOwnerUserId("");
    setMarketRegionId("");
    setCountryCode("");
    setBuyerSource("");
    setBuyerType("");
    setProductGroupId("");
    setStatusFilter("");
    setPotentialLevel("");
    setAssignmentStatus("");
    setRowPage(1);
  }

  const reportQuery = useQuery({
    queryKey: ["reports", user?.user_id, reportType, activeFilters],
    queryFn: () => fetchReport(reportType, activeFilters),
    enabled: period !== "custom" || (Boolean(dateFrom) && Boolean(dateTo)),
  });

  const groupsQuery = useQuery({
    queryKey: ["catalogs", "groups"],
    queryFn: () => apiFetch<SalesGroup[]>("/catalogs/groups"),
    enabled: canFilterGroup,
  });
  const departmentsQuery = useQuery({
    queryKey: ["catalogs", "departments"],
    queryFn: () => apiFetch<Department[]>("/catalogs/departments"),
    enabled: canFilterDepartment,
  });
  const assigneesQuery = useQuery({
    queryKey: ["buyers", "report-assignees", departmentId || "all"],
    queryFn: () => fetchDepartmentAssignees(departmentId || null, true),
    enabled: canFilterOwner,
  });
  const marketRegionsQuery = useQuery({
    queryKey: ["catalogs", "market-regions"],
    queryFn: () => apiFetch<MarketRegion[]>("/catalogs/market-regions"),
  });
  const countriesQuery = useQuery({
    queryKey: ["catalogs", "countries"],
    queryFn: () => apiFetch<Country[]>("/catalogs/countries"),
  });
  const productGroupsQuery = useQuery({
    queryKey: ["catalogs", "product-groups"],
    queryFn: () => apiFetch<ProductGroup[]>("/catalogs/product-groups"),
  });
  const buyerSourcesQuery = useQuery({
    queryKey: ["catalogs", "buyer-sources"],
    queryFn: () => apiFetch<BuyerSourceCatalog[]>("/catalogs/buyer-sources"),
  });
  const buyerTypesQuery = useQuery({
    queryKey: ["catalogs", "buyer-types"],
    queryFn: () => apiFetch<BuyerTypeCatalog[]>("/catalogs/buyer-types"),
  });

  const visibleDepartments = useMemo(() => {
    const all = departmentsQuery.data ?? [];
    const scoped =
      !user || user.allowed_department_ids === null
        ? all
        : all.filter((d) => user.allowed_department_ids?.includes(d.id));
    return groupId ? scoped.filter((d) => d.group_id === groupId) : scoped;
  }, [departmentsQuery.data, user, groupId]);

  const sortedCountries = useMemo(
    () =>
      [...(countriesQuery.data ?? [])].sort((a, b) =>
        a.name.localeCompare(b.name, "vi")
      ),
    [countriesQuery.data]
  );

  const sourceMap = new Map((buyerSourcesQuery.data ?? []).map((s) => [s.code, s.name]));
  const typeMap = new Map((buyerTypesQuery.data ?? []).map((t) => [t.code, t.name]));

  const labelForKey = (k: string) => REPORT_KEY_LABELS[k] ?? k.replace(/_/g, " ");

  function formatMetricValue(key: string, val: unknown): string {
    if (key === "connected_module_5") {
      return val ? "Đã kết nối" : "Chờ kết nối Phân hệ 5";
    }
    if (key === "currency_code") return String(val ?? "USD");
    if (key === "kpi_period") return val ? String(val) : "—";
    if (val === null || val === undefined) {
      return key === "kpi_target_usd" || key === "kpi_completion_pct"
        ? "Chưa cấu hình"
        : "0";
    }
    if (key.endsWith("_pct")) {
      return `${formatNumberVi(val as string | number)}%`;
    }
    if (
      typeof val === "number" ||
      (typeof val === "string" && /^-?\d+(\.\d+)?$/.test(val.trim()))
    ) {
      return formatNumberVi(val);
    }
    return String(val);
  }

  function formatCellValue(col: string, val: unknown, row: Record<string, unknown>): string {
    if (NUMERIC_COLS.has(col)) {
      return formatNumberVi(val as string | number | null | undefined);
    }
    const str = String(val ?? "");
    if (col === "dimension") {
      return DIMENSION_LABELS[str] ?? str;
    }
    if (col === "label") {
      const dim = String(row.dimension ?? "");
      if (str === "unspecified") return "Chưa xác định";
      if (dim === "buyer_source") return sourceMap.get(str) ?? BUYER_SOURCE_LABELS[str] ?? str;
      if (dim === "buyer_type") return typeMap.get(str) ?? BUYER_TYPE_LABELS[str] ?? str;
      if (dim === "status") return BUYER_STATUS_LABELS[str as BuyerStatus] ?? str;
      if (dim === "special_classification") {
        return SPECIAL_CLASSIFICATION_LABELS[str as SpecialClassification] ?? str;
      }
      if (dim === "lifecycle_stage") {
        return LIFECYCLE_STAGE_LABELS[str as LifecycleStage] ?? str;
      }
    }
    return str;
  }

  async function handleExport(fmt: "xlsx" | "pdf") {
    setExporting(fmt);
    try {
      const blob = await exportReportBlob(reportType, {
        ...activeFilters,
        file_format: fmt,
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `vietdelta-${reportType}.${fmt}`;
      a.click();
      URL.revokeObjectURL(url);
      toast.success(`Đã xuất báo cáo định dạng ${fmt.toUpperCase()}.`);
    } catch (err) {
      toast.error(err instanceof ApiClientError ? err.message : "Xuất báo cáo thất bại.");
    } finally {
      setExporting(null);
    }
  }

  const report = reportQuery.data;

  const uniqueDimensions = useMemo(() => {
    const seen: string[] = [];
    for (const r of report?.rows ?? []) {
      const d = String(r.dimension ?? "");
      if (d && !seen.includes(d)) seen.push(d);
    }
    return seen;
  }, [report?.rows]);

  const effectiveDim =
    dimensionFilter !== "all" && uniqueDimensions.includes(dimensionFilter)
      ? dimensionFilter
      : uniqueDimensions.length > 1
        ? uniqueDimensions[0]
        : "all";

  const filteredRows = useMemo(() => {
    const all = report?.rows ?? [];
    if (effectiveDim === "all") return all;
    return all.filter((r) => String(r.dimension ?? "") === effectiveDim);
  }, [report?.rows, effectiveDim]);

  const totalPages = Math.max(1, Math.ceil(filteredRows.length / pageSize));
  const safePage = Math.min(rowPage, totalPages);
  const pagedRows = filteredRows.slice((safePage - 1) * pageSize, safePage * pageSize);

  const columns = report?.rows[0] ? Object.keys(report.rows[0]) : [];
  const hasNumericTotal = columns.some((c) => NUMERIC_COLS.has(c)) && filteredRows.length > 0;

  return (
    <div className="space-y-3">
      {/* Compact Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
        <div className="flex flex-wrap items-baseline gap-2">
          <h1 className="text-lg sm:text-xl font-bold text-slate-900 flex items-center gap-2">
            <FileBarChart2 className="h-5 w-5 text-brand-600" />
            6 Nhóm Báo cáo Quản trị Khách hàng
          </h1>
          <span className="text-xs text-slate-500">
            Lọc đa tiêu chí theo kỳ, so sánh kỳ trước và xuất dữ liệu đúng phạm vi quyền
          </span>
        </div>
        {canExportReports && (
          <div className="flex gap-2 shrink-0">
            <button
              type="button"
              disabled={exporting !== null || isCustomDateIncomplete}
              title={
                isCustomDateIncomplete
                  ? "Vui lòng chọn đầy đủ Từ ngày và Đến ngày trước khi xuất"
                  : undefined
              }
              onClick={() => void handleExport("xlsx")}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 disabled:cursor-not-allowed text-white px-3 py-1.5 text-xs font-medium"
            >
              <Download className="h-3.5 w-3.5" />
              {exporting === "xlsx" ? "Đang xuất..." : "Xuất Excel"}
            </button>
            <button
              type="button"
              disabled={exporting !== null || isCustomDateIncomplete}
              title={
                isCustomDateIncomplete
                  ? "Vui lòng chọn đầy đủ Từ ngày và Đến ngày trước khi xuất"
                  : undefined
              }
              onClick={() => void handleExport("pdf")}
              className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 disabled:opacity-50 disabled:cursor-not-allowed text-white px-3 py-1.5 text-xs font-medium"
            >
              <FileText className="h-3.5 w-3.5" />
              {exporting === "pdf" ? "Đang xuất..." : "Xuất PDF"}
            </button>
          </div>
        )}
      </div>

      {/* Multi-Criteria Filter Bar (Spec Section XIX) */}
      <div className="shrink-0 bg-white rounded-xl border border-slate-200 p-2.5 space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <select
            id="report-type-select"
            name="report_type"
            aria-label="Chọn nhóm báo cáo"
            value={reportType}
            onChange={(e) => {
              setReportType(e.target.value as ReportType);
              setDimensionFilter("all");
              setRowPage(1);
            }}
            className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white min-w-[265px]"
          >
            {(Object.entries(REPORT_TYPE_LABELS) as [ReportType, string][]).map(([k, label]) => (
              <option key={k} value={k}>
                {label}
              </option>
            ))}
          </select>

          <select
            id="report-period-select"
            name="period"
            aria-label="Chọn kỳ thời gian báo cáo"
            value={period}
            onChange={(e) => {
              setPeriod(e.target.value as ReportPeriod);
              setRowPage(1);
            }}
            className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white min-w-[155px]"
          >
            <option value="today">Hôm nay</option>
            <option value="this_week">Tuần này</option>
            <option value="this_month">Tháng này</option>
            <option value="this_quarter">Quý này</option>
            <option value="this_year">Năm nay</option>
            <option value="custom">Tùy chọn khoảng ngày</option>
          </select>

          {period === "custom" && (
            <>
              <input
                id="report-date-from"
                name="date_from"
                aria-label="Từ ngày"
                type="date"
                value={dateFrom}
                onChange={(e) => setDateFrom(e.target.value)}
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
              <input
                id="report-date-to"
                name="date_to"
                aria-label="Đến ngày"
                type="date"
                value={dateTo}
                onChange={(e) => setDateTo(e.target.value)}
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
              {(!dateFrom || !dateTo) && (
                <span className="text-[11px] text-amber-700">
                  Vui lòng chọn đầy đủ Từ ngày và Đến ngày để xem báo cáo.
                </span>
              )}
            </>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2 pt-1.5 border-t border-slate-100">
          {canFilterGroup && (groupsQuery.data ?? []).length > 0 && (
            <select
              id="report-filter-group"
              aria-label="Lọc theo nhóm kinh doanh"
              value={groupId}
              onChange={(e) => {
                setGroupId(e.target.value);
                setDepartmentId("");
                setOwnerUserId("");
                setRowPage(1);
              }}
              className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs bg-white"
            >
              <option value="">Tất cả nhóm</option>
              {(groupsQuery.data ?? []).map((g) => (
                <option key={g.id} value={g.id}>
                  {g.name}
                </option>
              ))}
            </select>
          )}

          {canFilterDepartment && visibleDepartments.length > 0 && (
            <select
              id="report-filter-department"
              aria-label="Lọc theo phòng kinh doanh"
              value={departmentId}
              onChange={(e) => {
                setDepartmentId(e.target.value);
                setOwnerUserId("");
                setRowPage(1);
              }}
              className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs bg-white"
            >
              <option value="">Tất cả phòng</option>
              {visibleDepartments.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.code} — {d.name}
                </option>
              ))}
            </select>
          )}

          {canFilterOwner && (
            <select
              id="report-filter-owner"
              aria-label="Lọc theo nhân viên phụ trách"
              value={ownerUserId}
              onChange={(e) => {
                setOwnerUserId(e.target.value);
                setRowPage(1);
              }}
              className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs bg-white"
            >
              <option value="">Tất cả phụ trách</option>
              {(assigneesQuery.data ?? []).map((u) => (
                <option key={u.user_id} value={u.user_id}>
                  {u.full_name}
                </option>
              ))}
            </select>
          )}

          <select
            id="report-filter-region"
            aria-label="Lọc theo khu vực thị trường"
            value={marketRegionId}
            onChange={(e) => {
              setMarketRegionId(e.target.value);
              setRowPage(1);
            }}
            className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs bg-white"
          >
            <option value="">Tất cả thị trường</option>
            {(marketRegionsQuery.data ?? []).map((r) => (
              <option key={r.id} value={r.id}>
                {r.name}
              </option>
            ))}
          </select>

          <select
            id="report-filter-country"
            aria-label="Lọc theo quốc gia"
            value={countryCode}
            onChange={(e) => {
              setCountryCode(e.target.value);
              setRowPage(1);
            }}
            className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs bg-white"
          >
            <option value="">Tất cả quốc gia</option>
            {sortedCountries.map((c) => (
              <option key={c.code} value={c.code}>
                {c.name} ({c.code})
              </option>
            ))}
          </select>

          <select
            id="report-filter-product"
            aria-label="Lọc theo nhóm sản phẩm"
            value={productGroupId}
            onChange={(e) => {
              setProductGroupId(e.target.value);
              setRowPage(1);
            }}
            className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs bg-white"
          >
            <option value="">Tất cả sản phẩm</option>
            {(productGroupsQuery.data ?? []).map((pg) => (
              <option key={pg.id} value={pg.id}>
                {pg.name}
              </option>
            ))}
          </select>

          <select
            id="report-filter-source"
            aria-label="Lọc theo nguồn khách hàng"
            value={buyerSource}
            onChange={(e) => {
              setBuyerSource(e.target.value);
              setRowPage(1);
            }}
            className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs bg-white"
          >
            <option value="">Tất cả nguồn</option>
            {(buyerSourcesQuery.data ?? []).map((s) => (
              <option key={s.code} value={s.code}>
                {s.name}
              </option>
            ))}
          </select>

          <select
            id="report-filter-type"
            aria-label="Lọc theo loại khách hàng"
            value={buyerType}
            onChange={(e) => {
              setBuyerType(e.target.value);
              setRowPage(1);
            }}
            className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs bg-white"
          >
            <option value="">Tất cả loại khách</option>
            {(buyerTypesQuery.data ?? []).map((t) => (
              <option key={t.code} value={t.code}>
                {t.name}
              </option>
            ))}
          </select>

          <select
            id="report-filter-status"
            aria-label="Lọc theo trạng thái"
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setRowPage(1);
            }}
            className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs bg-white"
          >
            <option value="">Tất cả trạng thái</option>
            {(Object.entries(BUYER_STATUS_LABELS) as [BuyerStatus, string][]).map(
              ([k, label]) => (
                <option key={k} value={k}>
                  {label}
                </option>
              )
            )}
          </select>

          <select
            id="report-filter-potential"
            aria-label="Lọc theo tiềm năng"
            value={potentialLevel}
            onChange={(e) => {
              setPotentialLevel(e.target.value);
              setRowPage(1);
            }}
            className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs bg-white"
          >
            <option value="">Tất cả tiềm năng</option>
            <option value="A">Tiềm năng A</option>
            <option value="B">Tiềm năng B</option>
            <option value="C">Tiềm năng C</option>
          </select>

          {canFilterOwner && (
            <select
              id="report-filter-assignment"
              aria-label="Lọc theo tình trạng phân công"
              value={assignmentStatus}
              onChange={(e) => {
                setAssignmentStatus(e.target.value);
                setRowPage(1);
              }}
              className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs bg-white"
            >
              <option value="">Tất cả phân công</option>
              {(
                Object.entries(ASSIGNMENT_STATUS_LABELS) as [
                  AssignmentStatus,
                  string,
                ][]
              ).map(([k, label]) => (
                <option key={k} value={k}>
                  {label}
                </option>
              ))}
            </select>
          )}

          {hasExtraFilters && (
            <button
              type="button"
              onClick={resetExtraFilters}
              className="rounded-lg border border-slate-200 bg-slate-50 hover:bg-slate-100 text-slate-600 px-2.5 py-1.5 text-xs font-medium"
            >
              Xóa lọc
            </button>
          )}
        </div>
      </div>

      {/* Unified Primary TabBar for Multi-Dimension Reports */}
      {uniqueDimensions.length > 1 && (
        <TabBar
          className="shrink-0"
          activeId={effectiveDim}
          onChange={(dim) => {
            setDimensionFilter(dim);
            setRowPage(1);
          }}
          items={uniqueDimensions.map((dim) => ({
            id: dim,
            label: DIMENSION_LABELS[dim] ?? dim,
            count: (report?.rows ?? []).filter((r) => String(r.dimension ?? "") === dim).length,
          }))}
        />
      )}

      {reportQuery.isError && (
        <div className="shrink-0 rounded-xl bg-red-50 border border-red-200 px-4 py-3 text-sm text-red-700">
          {reportQuery.error instanceof ApiClientError
            ? reportQuery.error.message
            : "Không thể tải dữ liệu báo cáo. Vui lòng kiểm tra bộ lọc thời gian hoặc quyền truy cập."}
        </div>
      )}

      {reportQuery.isLoading && (
        <div className="shrink-0 bg-white rounded-xl border border-slate-200 p-8 text-center text-sm text-slate-500">
          Đang tổng hợp dữ liệu báo cáo...
        </div>
      )}

      {/* Metrics & Flex-Fill Table (never causes outer page scroll) */}
      {report && (
        <>
          <div className="shrink-0 grid grid-cols-2 lg:grid-cols-4 gap-2">
            {Object.entries(report.metrics).map(([k, v]) => {
              const isDeltaObj =
                typeof v === "object" && v !== null && "current" in (v as Record<string, unknown>);
              const obj = v as Record<string, unknown>;
              return (
                <div key={k} className="bg-white rounded-xl border border-slate-200 px-3 py-2">
                  <p className="text-[11px] uppercase text-slate-500 truncate">{labelForKey(k)}</p>
                  {isDeltaObj ? (
                    <div className="mt-0.5 flex items-baseline gap-2">
                      <p className="text-base font-bold text-slate-900 tabular-nums">
                        {formatNumberVi(obj.current as string | number)}
                      </p>
                      <p className="text-[11px] text-slate-500 truncate tabular-nums">
                        Kỳ trước: {formatNumberVi(obj.previous as string | number)} (
                        {formatNumberVi((obj.delta_pct as string | number) ?? "0")}%)
                      </p>
                    </div>
                  ) : (
                    <p className="text-base font-bold text-slate-900 mt-0.5 truncate tabular-nums">
                      {formatMetricValue(k, v)}
                    </p>
                  )}
                </div>
              );
            })}
          </div>

          <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="crm-thead">
                  <tr>
                    <th className="px-3 w-12 text-center">STT</th>
                    {columns.length > 0 ? (
                      columns.map((col) => (
                        <th
                          key={col}
                          className={`px-3 whitespace-nowrap ${
                            NUMERIC_COLS.has(col)
                              ? "text-right"
                              : CENTER_COLS.has(col)
                                ? "text-center"
                                : "text-left"
                          }`}
                        >
                          {labelForKey(col)}
                        </th>
                      ))
                    ) : (
                      <th className="px-3 text-left">Kết quả</th>
                    )}
                  </tr>
                </thead>
                <tbody>
                  {pagedRows.length === 0 ? (
                    <tr className="crm-empty-row">
                      <td
                        colSpan={Math.max(columns.length + 1, 2)}
                        className="px-4 py-10 text-sm text-slate-500 text-center"
                      >
                        Không có dữ liệu trong kỳ/phạm vi này.
                      </td>
                    </tr>
                  ) : (
                    pagedRows.map((row, idx) => (
                      <tr key={idx}>
                        <td className="px-3 py-1.5 text-center text-slate-400 tabular-nums">
                          {(safePage - 1) * pageSize + idx + 1}
                        </td>
                        {columns.map((col, cIdx) => (
                          <td
                            key={cIdx}
                            className={`px-3 py-1.5 whitespace-nowrap ${
                              NUMERIC_COLS.has(col)
                                ? "text-right font-semibold text-slate-900 tabular-nums"
                                : CENTER_COLS.has(col)
                                  ? "text-center text-slate-600"
                                  : "text-left text-slate-700"
                            }`}
                          >
                            {formatCellValue(col, row[col], row)}
                          </td>
                        ))}
                      </tr>
                    ))
                  )}
                </tbody>
                {hasNumericTotal && (
                  <tfoot className="sticky bottom-0 z-10 crm-tfoot">
                    <tr>
                      <td className="px-3 text-center">—</td>
                      {columns.map((col, idx) => {
                        if (idx === 0) {
                          return (
                            <td key={col} className="px-3 text-left">
                              Tổng cộng ({formatNumberVi(filteredRows.length)} dòng)
                            </td>
                          );
                        }
                        if (NUMERIC_COLS.has(col)) {
                          const totalStr = sumDecimalStrings(
                            filteredRows.map((r) => r[col] as string | number | null | undefined)
                          );
                          return (
                            <td key={col} className="px-3 text-right tabular-nums">
                              {formatNumberVi(totalStr)}
                            </td>
                          );
                        }
                        if (col === "currency") {
                          return (
                            <td key={col} className="px-3 text-center">
                              {String(filteredRows[0]?.currency ?? "USD")}
                            </td>
                          );
                        }
                        return <td key={col} className="px-3" />;
                      })}
                    </tr>
                  </tfoot>
                )}
              </table>
            </div>
            {filteredRows.length > 0 && (
              <div className="shrink-0 px-3 pb-2 bg-white">
                <PaginationBar
                  page={safePage}
                  totalPages={totalPages}
                  totalItems={filteredRows.length}
                  pageSize={pageSize}
                  itemLabel="dòng báo cáo"
                  onPageChange={setRowPage}
                />
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}
