import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { BellRing, RefreshCw, SlidersHorizontal, X } from "lucide-react";

import {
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
import { ROLE_LABELS, type UserRole } from "@/shared/types/api";

export function OpportunityAlertsPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [statusFilter, setStatusFilter] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [reasonMap, setReasonMap] = useState<Record<string, string>>({});
  const [banner, setBanner] = useState<{ type: "ok" | "err"; text: string } | null>(null);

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
    },
    onError: (e) =>
      setBanner({ type: "err", text: e instanceof ApiClientError ? e.message : "Quét cảnh báo thất bại." }),
  });

  const statusMut = useMutation({
    mutationFn: (p: { id: string; status: OpportunityAlertStatus; reason?: string }) =>
      updateOpportunityAlertStatus(p.id, p.status, p.reason),
    onSuccess: () => {
      setBanner({ type: "ok", text: "Đã cập nhật trạng thái cảnh báo." });
      void queryClient.invalidateQueries({ queryKey: ["opportunity-alerts"] });
    },
    onError: (e) =>
      setBanner({ type: "err", text: e instanceof ApiClientError ? e.message : "Cập nhật thất bại." }),
  });

  const alerts = alertsQuery.data ?? [];

  return (
    <div className="space-y-4">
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

      {/* Filter Bar */}
      <div className="bg-white rounded-xl border border-slate-200 p-3 flex flex-wrap gap-2">
        <select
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
                alerts.map((al) => (
                  <tr key={al.id} className="hover:bg-slate-50 align-top">
                    <td className="px-3 py-2.5 max-w-md">
                      <span className="inline-block rounded bg-amber-100 text-amber-900 px-1.5 py-0.5 text-[10px] font-semibold mb-1">
                        {OPP_ALERT_TYPE_LABELS[al.alert_type] ?? al.alert_type}
                      </span>
                      <p className="font-semibold text-slate-900">{al.title}</p>
                      <p className="text-[11px] text-slate-600 mt-0.5">{al.message}</p>
                      {al.opportunity_id && (
                        <Link
                          to={`/opportunities/${al.opportunity_id}`}
                          className="text-[11px] text-brand-600 hover:underline font-medium mt-1 inline-block"
                        >
                          Mở chi tiết Cơ hội →
                        </Link>
                      )}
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
                        <p className="text-[11px] text-slate-500 mt-1 max-w-[180px] truncate" title={al.resolution_reason}>
                          Lý do: {al.resolution_reason}
                        </p>
                      )}
                    </td>
                    <td className="px-3 py-2.5">
                      <div className="space-y-1.5">
                        <input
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
                              "no_action_required",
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
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
