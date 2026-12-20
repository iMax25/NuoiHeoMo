import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Download, FileBarChart2, FileText } from "lucide-react";

import { exportReportBlob, fetchReport } from "@/modules/01-buyer/api";
import {
  BUYER_SOURCE_LABELS,
  BUYER_STATUS_LABELS,
  BUYER_TYPE_LABELS,
  LIFECYCLE_STAGE_LABELS,
  REPORT_TYPE_LABELS,
  SPECIAL_CLASSIFICATION_LABELS,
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
import type { BuyerSourceCatalog, BuyerTypeCatalog } from "@/shared/types/api";
import { formatNumberVi, sumDecimalStrings } from "@/shared/utils/format";

const REPORT_KEY_LABELS: Record<string, string> = {
  total_buyers: "Tổng khách hàng",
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
  transacted_buyer: "Đã giao dịch (≥ 1 đơn)",
  repeat_buyer: "Tái giao dịch (≥ 2 đơn)",
  churn_risk_count: "Nguy cơ mất khách",
  connected_module_5: "Kết nối Phân hệ 5",
  total_orders: "Tổng số đơn hàng",
  total_order_profit: "Tổng lợi nhuận đơn hàng",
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
  const pageSize = useDefaultPageSize();
  const [reportType, setReportType] = useState<ReportType>("buyer_database");
  const [period, setPeriod] = useState<ReportPeriod>("this_month");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [dimensionFilter, setDimensionFilter] = useState<string>("all");
  const [rowPage, setRowPage] = useState(1);
  const [exportErr, setExportErr] = useState<string | null>(null);
  const [exporting, setExporting] = useState<"xlsx" | "pdf" | null>(null);
  const canExportReports = Boolean(user?.can_export_reports);

  const reportQuery = useQuery({
    queryKey: ["reports", user?.user_id, reportType, period, dateFrom, dateTo],
    queryFn: () =>
      fetchReport(reportType, {
        period,
        date_from: period === "custom" ? dateFrom : undefined,
        date_to: period === "custom" ? dateTo : undefined,
        compare_previous: true,
      }),
    enabled: period !== "custom" || (Boolean(dateFrom) && Boolean(dateTo)),
  });

  const buyerSourcesQuery = useQuery({
    queryKey: ["catalogs", "buyer-sources"],
    queryFn: () => apiFetch<BuyerSourceCatalog[]>("/catalogs/buyer-sources"),
  });
  const buyerTypesQuery = useQuery({
    queryKey: ["catalogs", "buyer-types"],
    queryFn: () => apiFetch<BuyerTypeCatalog[]>("/catalogs/buyer-types"),
  });

  const sourceMap = new Map((buyerSourcesQuery.data ?? []).map((s) => [s.code, s.name]));
  const typeMap = new Map((buyerTypesQuery.data ?? []).map((t) => [t.code, t.name]));

  const labelForKey = (k: string) => REPORT_KEY_LABELS[k] ?? k.replace(/_/g, " ");

  function formatMetricValue(key: string, val: unknown): string {
    if (key === "connected_module_5") {
      return val ? "Đã kết nối" : "Chờ kết nối Phân hệ 5";
    }
    if (key === "currency_code") return String(val ?? "USD");
    if (typeof val === "number" || (typeof val === "string" && /^-?\d+(\.\d+)?$/.test(val.trim()))) {
      return formatNumberVi(val);
    }
    return String(val ?? "0");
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
    setExportErr(null);
    setExporting(fmt);
    try {
      const blob = await exportReportBlob(reportType, {
        file_format: fmt,
        period,
        date_from: period === "custom" ? dateFrom : undefined,
        date_to: period === "custom" ? dateTo : undefined,
        compare_previous: true,
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `vietdelta-${reportType}.${fmt}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setExportErr(err instanceof ApiClientError ? err.message : "Xuất báo cáo thất bại.");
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
            Lọc theo kỳ, so sánh kỳ trước và xuất dữ liệu đúng phạm vi quyền
          </span>
        </div>
        {canExportReports && (
          <div className="flex gap-2 shrink-0">
            <button
              type="button"
              disabled={exporting !== null}
              onClick={() => void handleExport("xlsx")}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white px-3 py-1.5 text-xs font-medium"
            >
              <Download className="h-3.5 w-3.5" />
              {exporting === "xlsx" ? "Đang xuất..." : "Xuất bảng tính"}
            </button>
            <button
              type="button"
              disabled={exporting !== null}
              onClick={() => void handleExport("pdf")}
              className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-white px-3 py-1.5 text-xs font-medium"
            >
              <FileText className="h-3.5 w-3.5" />
              {exporting === "pdf" ? "Đang xuất..." : "Xuất tệp PDF"}
            </button>
          </div>
        )}
      </div>

      {exportErr && (
        <div className="shrink-0 rounded-lg bg-red-50 border border-red-200 px-3 py-2 text-xs text-red-700">
          {exportErr}
        </div>
      )}

      {/* Compact Single-Row Controls + Dimension Filter */}
      <div className="shrink-0 bg-white rounded-xl border border-slate-200 p-2.5 flex flex-wrap items-center gap-2">
        <select
          id="report-type-select"
          aria-label="Chọn nhóm báo cáo"
          value={reportType}
          onChange={(e) => {
            setReportType(e.target.value as ReportType);
            setDimensionFilter("all");
            setRowPage(1);
          }}
          className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white min-w-[275px]"
        >
          {(Object.entries(REPORT_TYPE_LABELS) as [ReportType, string][]).map(([k, label]) => (
            <option key={k} value={k}>
              {label}
            </option>
          ))}
        </select>

        <select
          id="report-period-select"
          aria-label="Chọn kỳ thời gian báo cáo"
          value={period}
          onChange={(e) => {
            setPeriod(e.target.value as ReportPeriod);
            setRowPage(1);
          }}
          className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white min-w-[165px]"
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
              aria-label="Từ ngày"
              type="date"
              value={dateFrom}
              onChange={(e) => setDateFrom(e.target.value)}
              className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
            />
            <input
              id="report-date-to"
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
