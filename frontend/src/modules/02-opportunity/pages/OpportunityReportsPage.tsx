import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Download, FileBarChart2, FileText, X } from "lucide-react";

import {
  exportOpportunityReportBlob,
  fetchOpportunityReport,
  type OpportunityReportFilters,
} from "@/modules/02-opportunity/api";
import {
  METRIC_GROUP_LABELS,
  OPPORTUNITY_STAGES_ORDER,
  OPPORTUNITY_STAGE_LABELS,
  type OpportunityMetricGroup,
} from "@/modules/02-opportunity/types";
import { ApiClientError, apiFetch } from "@/shared/api/client";
import { useAuth } from "@/shared/auth/AuthContext";
import { TabBar } from "@/shared/components/TabBar";
import type { Country, Department, ProductGroup, SalesGroup } from "@/shared/types/api";
import { formatNumberVi } from "@/shared/utils/format";

const PERIOD_OPTIONS = [
  { value: "this_month", label: "Tháng này" },
  { value: "last_month", label: "Tháng trước" },
  { value: "this_quarter", label: "Quý này" },
  { value: "last_quarter", label: "Quý trước" },
  { value: "this_year", label: "Năm nay" },
  { value: "custom", label: "Tùy chọn ngày" },
];

const REPORT_KEY_LABELS: Record<string, string> = {
  new_opportunities: "Số cơ hội mới",
  total_in_scope: "Tổng cơ hội trong phạm vi",
  total_opportunities: "Tổng cơ hội",
  on_hold_count: "Đang tạm hoãn (On Hold)",
  department_code: "Mã phòng",
  pipeline_stage: "Mã giai đoạn",
  label: "Giai đoạn Pipeline",
  count: "Số lượng",
  category: "Phân loại kết quả",
  metric: "Chỉ tiêu",
  value: "Giá trị",
  estimated_revenue_usd: "Doanh thu dự kiến (USD)",
  estimated_profit_usd: "Lợi nhuận dự kiến (USD)",
  actual_order_profit_usd: "Lợi nhuận thực đơn hàng (USD)",
  variance_usd: "Chênh lệch Thực tế - Dự kiến (USD)",
  confirmed_order_count: "Số đơn hàng đã xác nhận",
  total_created: "Tổng cơ hội phát sinh",
  won_full_deposit: "Won đủ Deposit",
  won_director_override: "Won ngoại lệ (Director Override)",
  won_total: "Tổng Won",
  lost_total: "Tổng Lost",
  conversion_closed_pct: "Tỷ lệ chốt trên tổng đã đóng (%)",
  conversion_full_deposit_pct: "Tỷ lệ chốt đủ Deposit (%)",
  with_substantive_activity: "Cơ hội có tương tác thực chất",
  total_next_actions: "Tổng Next Action",
  completed_next_actions: "Next Action đã hoàn thành",
  completed_on_time: "Hoàn thành đúng hạn",
  on_time_rate_pct: "Tỷ lệ hoàn thành đúng hạn (%)",
  overdue_open_next_actions: "Next Action quá hạn chưa xong",
};

function labelForKey(key: string): string {
  return REPORT_KEY_LABELS[key] ?? key;
}

export function OpportunityReportsPage() {
  const { user } = useAuth();
  const [metricGroup, setMetricGroup] = useState<OpportunityMetricGroup>("profit_comparison");
  const [filters, setFilters] = useState<OpportunityReportFilters>({
    period: "this_month",
    compare_previous: true,
  });
  const [banner, setBanner] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  const groupsQuery = useQuery({
    queryKey: ["catalogs", "groups"],
    queryFn: () => apiFetch<SalesGroup[]>("/catalogs/groups"),
  });
  const deptsQuery = useQuery({
    queryKey: ["catalogs", "departments"],
    queryFn: () => apiFetch<Department[]>("/catalogs/departments"),
  });
  const countriesQuery = useQuery({
    queryKey: ["catalogs", "countries"],
    queryFn: () => apiFetch<Country[]>("/catalogs/countries?active_only=true"),
  });
  const pgQuery = useQuery({
    queryKey: ["catalogs", "product-groups"],
    queryFn: () => apiFetch<ProductGroup[]>("/catalogs/product-groups?active_only=true"),
  });

  const reportQuery = useQuery({
    queryKey: ["opportunity-report", metricGroup, filters],
    queryFn: () => fetchOpportunityReport(metricGroup, filters),
  });

  const canExport =
    user?.role === "director" ||
    Boolean(user?.can_export_reports) ||
    user?.active_delegations.some(
      (d) => d.access_level === "read_and_export" || d.access_level === "full_director_authority"
    );

  async function handleExport(fmt: "xlsx" | "pdf") {
    try {
      const blob = await exportOpportunityReportBlob(metricGroup, fmt, filters);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `vietdelta-opp-${metricGroup}.${fmt}`;
      a.click();
      URL.revokeObjectURL(url);
      setBanner({ type: "ok", text: `Đã xuất báo cáo định dạng ${fmt.toUpperCase()}.` });
    } catch (e) {
      setBanner({
        type: "err",
        text: e instanceof ApiClientError ? e.message : "Xuất báo cáo thất bại.",
      });
    }
  }

  const data = reportQuery.data as Record<string, unknown> | undefined;
  const rows = (data?.rows ?? []) as Array<Record<string, unknown>>;
  const summary = (data?.summary ?? {}) as Record<string, unknown>;

  return (
    <div className="space-y-3">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
        <div>
          <h1 className="text-lg sm:text-xl font-bold text-slate-900 flex items-center gap-2">
            <FileBarChart2 className="h-5 w-5 text-brand-600" />
            Báo cáo Quản trị Cơ hội (6 nhóm chỉ số · 12 bộ lọc)
          </h1>
          <p className="text-xs text-slate-500">
            Phục vụ đánh giá & điều hành kinh doanh — chưa tự động chuyển thành KPI tính thưởng; cấm tính trùng lợi nhuận đơn hàng
          </p>
        </div>
        {canExport && (
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => handleExport("xlsx")}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-700"
            >
              <Download className="h-3.5 w-3.5" /> Xuất Excel
            </button>
            <button
              type="button"
              onClick={() => handleExport("pdf")}
              className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 hover:bg-brand-700 px-3 py-1.5 text-xs font-medium text-white"
            >
              <FileText className="h-3.5 w-3.5" /> Xuất PDF
            </button>
          </div>
        )}
      </div>

      {banner && (
        <div
          className={`rounded-lg border px-3.5 py-2 text-xs flex items-center justify-between ${
            banner.type === "ok"
              ? "bg-emerald-50 border-emerald-200 text-emerald-800"
              : "bg-red-50 border-red-200 text-red-700"
          }`}
        >
          <span>{banner.text}</span>
          <button type="button" onClick={() => setBanner(null)}>
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      <TabBar
        activeId={metricGroup}
        onChange={setMetricGroup}
        items={(Object.keys(METRIC_GROUP_LABELS) as OpportunityMetricGroup[]).map((k) => ({
          id: k,
          label: METRIC_GROUP_LABELS[k],
        }))}
      />

      {/* 12-Filter Panel */}
      <div className="bg-white rounded-xl border border-slate-200 p-3 grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-2 text-xs">
        <select
          value={filters.period}
          onChange={(e) => setFilters((f) => ({ ...f, period: e.target.value }))}
          className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5"
        >
          {PERIOD_OPTIONS.map((p) => (
            <option key={p.value} value={p.value}>
              {p.label}
            </option>
          ))}
        </select>
        {filters.period === "custom" && (
          <>
            <input
              type="date"
              value={filters.date_from ?? ""}
              onChange={(e) => setFilters((f) => ({ ...f, date_from: e.target.value }))}
              className="rounded-lg border border-slate-300 px-2 py-1.5"
            />
            <input
              type="date"
              value={filters.date_to ?? ""}
              onChange={(e) => setFilters((f) => ({ ...f, date_to: e.target.value }))}
              className="rounded-lg border border-slate-300 px-2 py-1.5"
            />
          </>
        )}
        {(user?.role === "director" || user?.has_director_authority) && (
          <select
            value={filters.group_id ?? ""}
            onChange={(e) => setFilters((f) => ({ ...f, group_id: e.target.value || undefined }))}
            className="rounded-lg border border-slate-300 bg-white px-2 py-1.5"
          >
            <option value="">Tất cả Nhóm</option>
            {(groupsQuery.data ?? []).map((g) => (
              <option key={g.id} value={g.id}>
                {g.name}
              </option>
            ))}
          </select>
        )}
        {user?.role !== "sales_rep" && user?.role !== "dept_manager" && (
          <select
            value={filters.department_id ?? ""}
            onChange={(e) =>
              setFilters((f) => ({ ...f, department_id: e.target.value || undefined }))
            }
            className="rounded-lg border border-slate-300 bg-white px-2 py-1.5"
          >
            <option value="">Tất cả Phòng</option>
            {(deptsQuery.data ?? []).map((d) => (
              <option key={d.id} value={d.id}>
                Phòng {d.code}
              </option>
            ))}
          </select>
        )}
        <select
          value={filters.country_code ?? ""}
          onChange={(e) => setFilters((f) => ({ ...f, country_code: e.target.value || undefined }))}
          className="rounded-lg border border-slate-300 bg-white px-2 py-1.5"
        >
          <option value="">Tất cả Quốc gia</option>
          {(countriesQuery.data ?? []).map((c) => (
            <option key={c.code} value={c.code}>
              {c.code} — {c.name}
            </option>
          ))}
        </select>
        <select
          value={filters.product_group_id ?? ""}
          onChange={(e) =>
            setFilters((f) => ({ ...f, product_group_id: e.target.value || undefined }))
          }
          className="rounded-lg border border-slate-300 bg-white px-2 py-1.5"
        >
          <option value="">Tất cả Nhóm SP</option>
          {(pgQuery.data ?? []).map((pg) => (
            <option key={pg.id} value={pg.id}>
              {pg.name}
            </option>
          ))}
        </select>
        <select
          value={filters.pipeline_stage ?? ""}
          onChange={(e) =>
            setFilters((f) => ({ ...f, pipeline_stage: e.target.value || undefined }))
          }
          className="rounded-lg border border-slate-300 bg-white px-2 py-1.5"
        >
          <option value="">Tất cả Giai đoạn</option>
          {OPPORTUNITY_STAGES_ORDER.map((st) => (
            <option key={st} value={st}>
              {OPPORTUNITY_STAGE_LABELS[st]}
            </option>
          ))}
        </select>
        <select
          value={filters.priority ?? ""}
          onChange={(e) => setFilters((f) => ({ ...f, priority: e.target.value || undefined }))}
          className="rounded-lg border border-slate-300 bg-white px-2 py-1.5"
        >
          <option value="">Tất cả Ưu tiên</option>
          <option value="A">Mức A</option>
          <option value="B">Mức B</option>
          <option value="C">Mức C</option>
        </select>
        <select
          value={filters.outcome_status ?? ""}
          onChange={(e) =>
            setFilters((f) => ({ ...f, outcome_status: e.target.value || undefined }))
          }
          className="rounded-lg border border-slate-300 bg-white px-2 py-1.5"
        >
          <option value="">Tất cả Kết quả</option>
          <option value="active">Đang theo đuổi</option>
          <option value="won_full_deposit">Won đủ Deposit</option>
          <option value="won_director_override">Won ngoại lệ</option>
          <option value="lost">Thất bại (Lost)</option>
          <option value="on_hold">Tạm hoãn</option>
        </select>
        <input
          value={filters.estimated_profit_min ?? ""}
          onChange={(e) =>
            setFilters((f) => ({ ...f, estimated_profit_min: e.target.value || undefined }))
          }
          placeholder="LN dự kiến từ (USD)"
          className="rounded-lg border border-slate-300 px-2.5 py-1.5"
        />
        <input
          value={filters.actual_order_profit_min ?? ""}
          onChange={(e) =>
            setFilters((f) => ({ ...f, actual_order_profit_min: e.target.value || undefined }))
          }
          placeholder="LN thực từ (USD)"
          className="rounded-lg border border-slate-300 px-2.5 py-1.5"
        />
        <label className="inline-flex items-center gap-1.5 text-slate-700 px-1">
          <input
            type="checkbox"
            checked={Boolean(filters.compare_previous)}
            onChange={(e) => setFilters((f) => ({ ...f, compare_previous: e.target.checked }))}
          />
          So sánh kỳ trước
        </label>
      </div>

      {/* Summary & Table Output */}
      {reportQuery.isLoading ? (
        <div className="bg-white rounded-xl border border-slate-200 p-10 text-center text-xs text-slate-500">
          Đang tổng hợp báo cáo...
        </div>
      ) : (
        <div className="space-y-3">
          <div className="bg-white rounded-xl border border-slate-200 p-4">
            <h2 className="text-sm font-semibold text-slate-900 mb-3">
              Tổng hợp chỉ số — {METRIC_GROUP_LABELS[metricGroup]}
            </h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              {Object.entries(summary).map(([k, val]) => {
                if (val && typeof val === "object" && "current" in (val as Record<string, unknown>)) {
                  const v = val as Record<string, unknown>;
                  return (
                    <div key={k} className="rounded-lg border border-slate-200 bg-slate-50/70 p-3 text-xs">
                      <p className="text-slate-500 font-medium">{labelForKey(k)}</p>
                      <p className="text-lg font-bold text-slate-900 mt-1 tabular-nums">
                        {formatNumberVi(String(v.current ?? 0))}
                      </p>
                      {v.previous !== null && v.previous !== undefined && (
                        <p className="text-[11px] text-slate-500 mt-0.5 tabular-nums">
                          Kỳ trước: {formatNumberVi(String(v.previous))} (
                          {String(v.delta_pct ?? "0")}%)
                        </p>
                      )}
                    </div>
                  );
                }
                if (val && typeof val === "object") {
                  return (
                    <div key={k} className="rounded-lg border border-slate-200 bg-slate-50/70 p-3 text-xs sm:col-span-2">
                      <p className="font-semibold text-slate-800 mb-1">
                        {k === "current" ? "Kỳ hiện tại" : k === "previous" ? "Kỳ trước" : k}
                      </p>
                      <div className="grid grid-cols-2 gap-1 text-[11px]">
                        {Object.entries(val as Record<string, unknown>).map(([sk, sv]) => (
                          <div key={sk} className="flex justify-between gap-2">
                            <span className="text-slate-500">{labelForKey(sk)}:</span>
                            <strong className="tabular-nums">{String(sv ?? "—")}</strong>
                          </div>
                        ))}
                      </div>
                    </div>
                  );
                }
                return (
                  <div key={k} className="rounded-lg border border-slate-200 bg-slate-50/70 p-3 text-xs">
                    <p className="text-slate-500 font-medium">{labelForKey(k)}</p>
                    <p className="text-lg font-bold text-slate-900 mt-1 tabular-nums">
                      {formatNumberVi(String(val ?? 0))}
                    </p>
                  </div>
                );
              })}
            </div>
          </div>

          <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
            <div className="overflow-x-auto">
              {(() => {
                const visibleCols =
                  rows.length > 0
                    ? Object.keys(rows[0]).filter(
                        (col) => !(col === "pipeline_stage" && "label" in rows[0])
                      )
                    : [];
                return (
                  <table className="w-full text-xs text-left">
                    <thead className="crm-thead">
                      <tr>
                        {visibleCols.length > 0 ? (
                          visibleCols.map((col) => (
                            <th key={col} className="px-3 py-2">
                              {labelForKey(col)}
                            </th>
                          ))
                        ) : (
                          <th className="px-3 py-2">Chi tiết</th>
                        )}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {rows.length === 0 ? (
                        <tr>
                          <td className="px-4 py-8 text-center text-slate-400">
                            Không có dữ liệu chi tiết trong kỳ đã chọn.
                          </td>
                        </tr>
                      ) : (
                        rows.map((r, idx) => (
                          <tr key={idx} className="hover:bg-slate-50">
                            {visibleCols.map((ck) => {
                              const cv = r[ck];
                              return (
                                <td key={ck} className="px-3 py-2 tabular-nums">
                                  {ck.includes("usd")
                                    ? formatNumberVi(String(cv ?? "0"))
                                    : String(cv ?? "—")}
                                </td>
                              );
                            })}
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                );
              })()}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
