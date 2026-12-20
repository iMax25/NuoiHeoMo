import { Fragment, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { BellRing, ChevronDown, ChevronUp, History, RefreshCw, SlidersHorizontal } from "lucide-react";

import {
  fetchOpportunityAlertHistory,
  fetchOpportunityAlerts,
  triggerOpportunityAlertSweep,
  updateOpportunityAlertStatus,
} from "@/modules/02-opportunity/api";
import {
  OPP_ALERT_STATUS_LABELS,
  OPP_ALERT_TYPE_LABELS,
  type OpportunityAlertStatus,
} from "@/modules/02-opportunity/types";
import { ApiClientError } from "@/shared/api/client";
import { useAuth } from "@/shared/auth/AuthContext";
import { useToast } from "@/shared/components/ToastProvider";
import { ROLE_LABELS, type UserRole } from "@/shared/types/api";

const ALERT_EVENT_LABELS: Record<string, string> = {
  created: "Phát sinh cảnh báo",
  status_changed: "Cập nhật trạng thái",
  escalated: "Chuyển cấp xử lý",
  auto_completed: "Tự động hoàn thành",
  reassigned_hr_event: "Bàn giao do biến động nhân sự",
};

function AlertHistoryInlinePanel({ alertId }: { alertId: string }) {
  const historyQuery = useQuery({
    queryKey: ["opportunity-alert-history", alertId],
    queryFn: () => fetchOpportunityAlertHistory(alertId),
  });

  if (historyQuery.isLoading) {
    return (
      <p className="text-[11px] text-slate-500 py-1">
        Đang tải lịch sử chuyển trạng thái & chuyển cấp...
      </p>
    );
  }
  if (historyQuery.isError) {
    return (
      <p className="text-[11px] text-red-600 py-1">
        {historyQuery.error instanceof ApiClientError
          ? historyQuery.error.message
          : "Không thể tải lịch sử cảnh báo."}
      </p>
    );
  }
  const items = historyQuery.data ?? [];
  if (items.length === 0) {
    return <p className="text-[11px] text-slate-400 py-1">Chưa có lịch sử xử lý.</p>;
  }

  return (
    <div className="space-y-1.5">
      <p className="text-[11px] font-semibold text-slate-700 flex items-center gap-1">
        <History className="h-3.5 w-3.5 text-brand-600" />
        Lịch sử xử lý & chuyển cấp ({items.length})
      </p>
      <ul className="divide-y divide-slate-200/70 rounded-lg border border-slate-200 bg-white">
        {items.map((h) => {
          const fromSt = h.from_status
            ? (OPP_ALERT_STATUS_LABELS[h.from_status as OpportunityAlertStatus] ?? h.from_status)
            : null;
          const toSt = h.to_status
            ? (OPP_ALERT_STATUS_LABELS[h.to_status as OpportunityAlertStatus] ?? h.to_status)
            : null;
          const fromLvl = h.from_level
            ? (ROLE_LABELS[h.from_level as UserRole] ?? h.from_level)
            : null;
          const toLvl = h.to_level
            ? (ROLE_LABELS[h.to_level as UserRole] ?? h.to_level)
            : null;
          return (
            <li key={h.id} className="px-3 py-2 text-[11px] space-y-0.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold text-slate-800">
                  {ALERT_EVENT_LABELS[h.event_type] ?? h.event_type}
                  {fromSt && toSt && fromSt !== toSt ? `: ${fromSt} → ${toSt}` : toSt ? `: ${toSt}` : ""}
                  {fromLvl && toLvl && fromLvl !== toLvl ? ` · Cấp: ${fromLvl} → ${toLvl}` : ""}
                </span>
                <span className="text-slate-400 tabular-nums">
                  {new Date(h.acted_at).toLocaleString("vi-VN")}
                </span>
              </div>
              <p className="text-slate-600">
                Người thực hiện: <strong>{h.acted_by_name ?? "Hệ thống tự động"}</strong>
                {h.assigned_to_name ? ` · Người tiếp nhận: ${h.assigned_to_name}` : ""}
              </p>
              {h.note && <p className="text-slate-600">Ghi chú: {h.note}</p>}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

export function OpportunityAlertsPage({ embedded = false }: { embedded?: boolean } = {}) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [statusFilter, setStatusFilter] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [reasonMap, setReasonMap] = useState<Record<string, string>>({});
  const [expandedHistoryIds, setExpandedHistoryIds] = useState<Record<string, boolean>>({});
  const { notify: setBanner } = useToast();

  const canViewDeptThresholds =
    user?.role === "dept_manager" ||
    user?.role === "group_manager" ||
    user?.role === "director" ||
    user?.has_director_authority;
  const canSweep =
    user?.role === "dept_manager" ||
    user?.role === "group_manager" ||
    user?.role === "director" ||
    user?.has_director_authority;

  const alertsQuery = useQuery({
    queryKey: ["opportunity-alerts", statusFilter, typeFilter],
    queryFn: () =>
      fetchOpportunityAlerts({
        status: statusFilter || undefined,
        alert_type: typeFilter || undefined,
      }),
  });

  const sweepMut = useMutation({
    mutationFn: triggerOpportunityAlertSweep,
    onSuccess: (res) => {
      setBanner({
        type: "ok",
        text: `Đã quét cảnh báo: phát sinh ${res.created_alerts} cảnh báo mới, chuyển cấp ${res.escalated_alerts} cảnh báo quá hạn.`,
      });
      void queryClient.invalidateQueries({ queryKey: ["opportunity-alerts"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard", "unified"] });
    },
    onError: (e) =>
      setBanner({ type: "err", text: e instanceof ApiClientError ? e.message : "Quét cảnh báo thất bại." }),
  });

  const statusMut = useMutation({
    mutationFn: (p: { id: string; status: OpportunityAlertStatus; reason?: string }) =>
      updateOpportunityAlertStatus(p.id, p.status, p.reason),
    onSuccess: (_data, vars) => {
      setBanner({ type: "ok", text: "Đã cập nhật trạng thái cảnh báo." });
      void queryClient.invalidateQueries({ queryKey: ["opportunity-alerts"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard", "unified"] });
      void queryClient.invalidateQueries({ queryKey: ["opportunity-alert-history", vars.id] });
    },
    onError: (e) =>
      setBanner({ type: "err", text: e instanceof ApiClientError ? e.message : "Cập nhật thất bại." }),
  });

  const alerts = alertsQuery.data ?? [];

  function toggleHistory(alertId: string) {
    setExpandedHistoryIds((prev) => ({ ...prev, [alertId]: !prev[alertId] }));
  }

  return (
    <div className="space-y-4">
      {!embedded && (
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
          <div>
            <h1 className="text-lg sm:text-xl font-bold text-slate-900 flex items-center gap-2">
              <BellRing className="h-5 w-5 text-brand-600" />
              Cảnh báo Cơ hội kinh doanh & Chuyển cấp
            </h1>
            <p className="text-xs text-slate-500">
              5 nhóm cảnh báo dựa trên hoạt động thực chất · Chuyển cấp 4 tầng: Nhân viên → Trưởng phòng → Trưởng nhóm → Giám đốc
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 self-start">
            {canViewDeptThresholds && (
              <Link
                to="/admin/dept-thresholds"
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 px-3 py-1.5 text-xs font-medium"
              >
                <SlidersHorizontal className="h-3.5 w-3.5" />
                Ngưỡng cảnh báo cấp phòng
              </Link>
            )}
            {canSweep && (
              <button
                type="button"
                disabled={sweepMut.isPending}
                onClick={() => sweepMut.mutate()}
                className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 hover:bg-brand-700 disabled:opacity-60 text-white px-3.5 py-1.5 text-xs font-medium"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${sweepMut.isPending ? "animate-spin" : ""}`} />
                Quét cảnh báo ngay
              </button>
            )}
          </div>
        </div>
      )}

      {/* Filter Bar */}
      <div className="bg-white rounded-xl border border-slate-200 p-3 flex flex-wrap gap-2">
        <select
          id="opp-alerts-status-filter"
          name="status"
          aria-label="Lọc theo trạng thái cảnh báo"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs"
        >
          <option value="">Tất cả trạng thái</option>
          {(Object.keys(OPP_ALERT_STATUS_LABELS) as OpportunityAlertStatus[]).map((st) => (
            <option key={st} value={st}>
              {OPP_ALERT_STATUS_LABELS[st]}
            </option>
          ))}
        </select>
        <select
          id="opp-alerts-type-filter"
          name="alert_type"
          aria-label="Lọc theo loại cảnh báo"
          value={typeFilter}
          onChange={(e) => setTypeFilter(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs"
        >
          <option value="">Tất cả loại cảnh báo</option>
          {Object.entries(OPP_ALERT_TYPE_LABELS).map(([k, lbl]) => (
            <option key={k} value={k}>
              {lbl}
            </option>
          ))}
        </select>
      </div>

      {/* Alerts List */}
      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="crm-thead">
              <tr>
                <th className="px-3 py-2">Loại & Tiêu đề cảnh báo</th>
                <th className="px-3 py-2">Cấp xử lý</th>
                <th className="px-3 py-2">Trạng thái</th>
                <th className="px-3 py-2">Cập nhật xử lý (Bắt buộc lý do nếu Không cần xử lý)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {alerts.length === 0 ? (
                <tr>
                  <td colSpan={4} className="px-4 py-10 text-center text-sm text-slate-400">
                    Không có cảnh báo Cơ hội kinh doanh nào.
                  </td>
                </tr>
              ) : (
                alerts.map((al) => {
                  const isExpanded = Boolean(expandedHistoryIds[al.id]);
                  return (
                    <Fragment key={al.id}>
                      <tr className="hover:bg-slate-50 align-top">
                        <td className="px-3 py-2.5 max-w-md">
                          <span className="inline-block rounded bg-amber-100 text-amber-900 px-1.5 py-0.5 text-[10px] font-semibold mb-1">
                            {OPP_ALERT_TYPE_LABELS[al.alert_type] ?? al.alert_type}
                          </span>
                          <p className="font-semibold text-slate-900">{al.title}</p>
                          <p className="text-[11px] text-slate-600 mt-0.5">{al.message}</p>
                          <div className="flex flex-wrap items-center gap-3 mt-1.5">
                            {al.opportunity_id && (
                              <Link
                                to={`/opportunities/${al.opportunity_id}`}
                                className="text-[11px] text-brand-600 hover:underline font-medium"
                              >
                                Mở chi tiết Cơ hội →
                              </Link>
                            )}
                            <button
                              type="button"
                              onClick={() => toggleHistory(al.id)}
                              className="inline-flex items-center gap-1 text-[11px] text-slate-600 hover:text-brand-700 font-medium"
                            >
                              <History className="h-3 w-3" />
                              {isExpanded ? "Ẩn lịch sử" : "Xem lịch sử"}
                              {isExpanded ? (
                                <ChevronUp className="h-3 w-3" />
                              ) : (
                                <ChevronDown className="h-3 w-3" />
                              )}
                            </button>
                          </div>
                        </td>
                        <td className="px-3 py-2.5 whitespace-nowrap">
                          <p className="font-medium text-slate-800">
                            {ROLE_LABELS[al.current_level as UserRole] ?? al.current_level}
                          </p>
                          <p className="text-[11px] text-slate-500">
                            Chuyển cấp: {al.escalation_count} lần
                          </p>
                        </td>
                        <td className="px-3 py-2.5 whitespace-nowrap">
                          <span className="rounded-full bg-slate-100 text-slate-800 px-2 py-0.5 text-[10px] font-semibold">
                            {OPP_ALERT_STATUS_LABELS[al.status] ?? al.status}
                          </span>
                          {al.resolution_reason && (
                            <p
                              className="text-[11px] text-slate-500 mt-1 max-w-[180px] truncate"
                              title={al.resolution_reason}
                            >
                              Lý do: {al.resolution_reason}
                            </p>
                          )}
                        </td>
                        <td className="px-3 py-2.5">
                          {al.status === "completed" || al.status === "no_action_required" ? (
                            <span className="inline-block rounded bg-slate-100 px-2 py-1 text-[11px] text-slate-500">
                              Đã đóng (khóa chỉnh sửa)
                            </span>
                          ) : (
                          <div className="space-y-1.5">
                            <input
                              id={`opp-alert-reason-${al.id}`}
                              name={`reason_${al.id}`}
                              aria-label="Ghi chú hoặc lý do xử lý cảnh báo"
                              value={reasonMap[al.id] ?? ""}
                              onChange={(e) =>
                                setReasonMap((prev) => ({ ...prev, [al.id]: e.target.value }))
                              }
                              placeholder="Ghi chú / lý do xử lý (bắt buộc nếu chọn Không cần xử lý)..."
                              className="w-full rounded border border-slate-300 px-2 py-1 text-[11px]"
                            />
                            <div className="flex flex-wrap gap-1">
                              {(
                                [
                                  "accepted",
                                  "in_progress",
                                  "completed",
                                  ...(user?.role !== "sales_rep"
                                    ? (["no_action_required"] as const)
                                    : []),
                                ] as OpportunityAlertStatus[]
                              ).map((nextSt) => (
                                <button
                                  key={nextSt}
                                  type="button"
                                  disabled={al.status === nextSt || statusMut.isPending}
                                  onClick={() =>
                                    statusMut.mutate({
                                      id: al.id,
                                      status: nextSt,
                                      reason: reasonMap[al.id],
                                    })
                                  }
                                  className="rounded border border-slate-300 bg-white hover:bg-slate-50 disabled:opacity-40 px-2 py-0.5 text-[10px] font-medium text-slate-700"
                                >
                                  {OPP_ALERT_STATUS_LABELS[nextSt]}
                                </button>
                              ))}
                            </div>
                          </div>
                          )}
                        </td>
                      </tr>
                      {isExpanded && (
                        <tr className="bg-slate-50/70">
                          <td colSpan={4} className="px-4 py-3">
                            <AlertHistoryInlinePanel alertId={al.id} />
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
