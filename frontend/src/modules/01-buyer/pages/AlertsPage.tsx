import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BellRing, RefreshCw } from "lucide-react";

import {
  fetchAlerts,
  triggerAlertSweep,
  updateAlertStatus,
} from "@/modules/01-buyer/api";
import { ALERT_STATUS_LABELS, type AlertStatus } from "@/modules/01-buyer/types";
import { ApiClientError } from "@/shared/api/client";
import { useAuth } from "@/shared/auth/AuthContext";
import { ConfirmModal, type ConfirmModalConfig } from "@/shared/components/ConfirmModal";
import {
  PaginationBar,
  useDefaultPageSize,
} from "@/shared/components/PaginationBar";
import { useToast } from "@/shared/components/ToastProvider";
import { ROLE_LABELS, type UserRole } from "@/shared/types/api";

const DUPLICATE_DISPUTE_ALERT_TYPES = new Set<string>([
  "duplicate_intra_dept",
  "duplicate_cross_dept",
  "duplicate_master_level",
]);
const CLOSED_ALERT_STATUSES = new Set<AlertStatus>(["completed", "no_action_required"]);

export function AlertsPage({ embedded = false }: { embedded?: boolean } = {}) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const pageSize = useDefaultPageSize();
  const [confirmCfg, setConfirmCfg] = useState<ConfirmModalConfig | null>(null);
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [page, setPage] = useState(1);
  const [statusChoiceMap, setStatusChoiceMap] = useState<Record<string, AlertStatus>>({});
  const [reasonMap, setReasonMap] = useState<Record<string, string>>({});
  const { notify: setBanner } = useToast();

  const alertsQuery = useQuery({
    queryKey: ["alerts", user?.user_id, statusFilter],
    queryFn: () => fetchAlerts({ status: statusFilter || undefined }),
  });

  const sweepMutation = useMutation({
    mutationFn: triggerAlertSweep,
    onSuccess: (res) => {
      setBanner({
        type: "ok",
        text: `Đã quét cảnh báo: ${res.created_alerts} cảnh báo mới, ${res.escalated_alerts} cảnh báo chuyển cấp, ${res.expired_delegation_grants} ủy quyền hết hạn.`,
      });
      void queryClient.invalidateQueries({ queryKey: ["alerts"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard", "unified"] });
    },
    onError: (err) =>
      setBanner({
        type: "err",
        text:
          err instanceof ApiClientError
            ? err.message
            : "Quét cảnh báo thất bại.",
      }),
  });

  const updateMutation = useMutation({
    mutationFn: ({
      id,
      status,
      reason,
    }: {
      id: string;
      status: AlertStatus;
      reason?: string;
    }) => updateAlertStatus(id, status, reason),
    onSuccess: () => {
      setBanner({
        type: "ok",
        text: "Đã cập nhật trạng thái xử lý cảnh báo.",
      });
      void queryClient.invalidateQueries({ queryKey: ["alerts"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard", "unified"] });
    },
    onError: (err) =>
      setBanner({
        type: "err",
        text:
          err instanceof ApiClientError
            ? err.message
            : "Cập nhật cảnh báo thất bại.",
      }),
  });

  const canSweep =
    user !== null &&
    (user.role === "dept_manager" ||
      user.role === "group_manager" ||
      user.role === "director" ||
      user.has_director_authority);

  const allowedStatusEntries = (
    Object.entries(ALERT_STATUS_LABELS) as [AlertStatus, string][]
  ).filter(([k]) => user?.role !== "sales_rep" || k !== "no_action_required");

  const rawAlerts = alertsQuery.data ?? [];
  const alerts = embedded
    ? rawAlerts.filter((a) => !DUPLICATE_DISPUTE_ALERT_TYPES.has(a.alert_type))
    : rawAlerts;

  const pagedAlerts = alerts.slice(
    (Math.min(page, Math.max(1, Math.ceil(alerts.length / pageSize))) - 1) * pageSize,
    Math.min(page, Math.max(1, Math.ceil(alerts.length / pageSize))) * pageSize
  );

  return (
    <div className="space-y-3">
      {!embedded ? (
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
          <div className="flex flex-wrap items-baseline gap-2">
            <h1 className="text-lg sm:text-xl font-bold text-slate-900 flex items-center gap-2">
              <BellRing className="h-5 w-5 text-brand-600" />
              Cảnh báo & Chuyển cấp 4 cấp
            </h1>
            <span className="text-xs text-slate-500">
              Nhân viên → Trưởng phòng → Trưởng nhóm → Giám đốc (không tự đổi người phụ trách)
            </span>
          </div>
          <div className="flex flex-wrap items-center gap-2 shrink-0">
            <select
              name="alerts_page_status_filter_1"
              aria-label="Lọc theo trạng thái cảnh báo"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
            >
              <option value="">Tất cả trạng thái</option>
              {(Object.entries(ALERT_STATUS_LABELS) as [AlertStatus, string][]).map(([k, label]) => (
                <option key={k} value={k}>
                  {label}
                </option>
              ))}
            </select>
            {canSweep && (
              <button
                type="button"
                disabled={sweepMutation.isPending}
                onClick={() => sweepMutation.mutate()}
                className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 text-white px-3.5 py-1.5 text-xs font-medium shrink-0"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${sweepMutation.isPending ? "animate-spin" : ""}`} />
                Quét cảnh báo ngay
              </button>
            )}
          </div>
        </div>
      ) : (
        <div className="bento-card p-3 flex flex-wrap items-center justify-between gap-2">
          <select
            name="alerts_page_status_filter_1"
            aria-label="Lọc theo trạng thái cảnh báo"
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
            className="rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs"
          >
            <option value="">Tất cả trạng thái</option>
            {(Object.entries(ALERT_STATUS_LABELS) as [AlertStatus, string][]).map(([k, label]) => (
              <option key={k} value={k}>
                {label}
              </option>
            ))}
          </select>
          {canSweep && (
            <button
              type="button"
              disabled={sweepMutation.isPending}
              onClick={() => sweepMutation.mutate()}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 px-3 py-1.5 text-xs font-medium"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${sweepMutation.isPending ? "animate-spin" : ""}`} />
              Quét cảnh báo Khách hàng
            </button>
          )}
        </div>
      )}

      {alertsQuery.isError ? (
        <div className="bg-red-50 rounded-xl border border-red-200 p-6 text-center text-sm text-red-700">
          {alertsQuery.error instanceof ApiClientError
            ? alertsQuery.error.message
            : "Không thể tải danh sách cảnh báo trong phạm vi hiện tại."}
        </div>
      ) : alertsQuery.isLoading ? (
        <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-sm text-slate-500">
          Đang tải danh sách cảnh báo...
        </div>
      ) : alerts.length === 0 ? (
        <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-sm text-slate-500">
          {"Không có cảnh báo nào khớp bộ lọc trong phạm vi của bạn."}
        </div>
      ) : (
        <>
          {/* Compact Desktop Table fitted to content (matching /opportunities) */}
          <div className="hidden md:block bg-white rounded-xl border border-slate-200 overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="crm-thead">
                  <tr>
                    <th className="px-3 py-2 whitespace-nowrap">{"Cấp / Chuyển cấp"}</th>
                    <th className="px-3 py-2">{"Nội dung cảnh báo"}</th>
                    <th className="px-3 py-2 whitespace-nowrap">{"Người nhận"}</th>
                    <th className="px-3 py-2 whitespace-nowrap">{"Cập nhật xử lý"}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {pagedAlerts.map((a) => {
                    const chosenStatus = statusChoiceMap[a.id] ?? a.status;
                    return (
                      <tr key={a.id} className="hover:bg-slate-50">
                        <td className="px-3 py-1.5 whitespace-nowrap">
                          <span className="inline-block rounded-full bg-amber-100 text-amber-900 px-2 py-0.5 text-[10px] font-semibold">
                            {ROLE_LABELS[a.current_level as UserRole] ?? a.current_level}
                          </span>
                          {a.escalation_count > 0 && (
                            <span
                              title={`Cảnh báo đã tự động chuyển cấp ${a.escalation_count} lần do quá hạn ở cấp trước`}
                              className="ml-1 inline-block rounded-full bg-red-100 text-red-700 px-2 py-0.5 text-[10px] font-semibold"
                            >
                              {`Chuyển cấp lần ${a.escalation_count}`}
                            </span>
                          )}
                        </td>
                        <td className="px-3 py-1.5 max-w-[340px]">
                          <p className="font-semibold text-slate-900 break-words">{a.title}</p>
                          <p className="text-[11px] text-slate-500 break-words">{a.message}</p>
                          {a.buyer_id && (
                            <Link
                              to={`/buyers/${a.buyer_id}`}
                              className="inline-block mt-0.5 text-[11px] font-medium text-brand-700 hover:underline"
                            >
                              Hồ sơ: {a.buyer_code ? `${a.buyer_code} · ` : ""}
                              {a.buyer_display_name ?? a.buyer_id}
                            </Link>
                          )}
                        </td>
                        <td className="px-3 py-1.5 whitespace-nowrap text-slate-700">
                          {a.assigned_to_name ?? a.assigned_to_user_id}
                        </td>
                        <td className="px-3 py-1.5 whitespace-nowrap">
                          {CLOSED_ALERT_STATUSES.has(a.status) ? (
                            <span className="inline-block rounded bg-slate-100 px-2 py-1 text-[11px] text-slate-500">
                              Đã đóng ({ALERT_STATUS_LABELS[a.status]})
                            </span>
                          ) : (
                          <div className="flex items-center gap-1.5">
                            <select
                              name="alerts_page_chosen_status_2"
                              value={chosenStatus}
                              onChange={(e) =>
                                setStatusChoiceMap((p) => ({
                                  ...p,
                                  [a.id]: e.target.value as AlertStatus,
                                }))
                              }
                              className="min-w-[135px] rounded border border-slate-300 px-2 py-1 text-[11px] bg-white"
                            >
                              {allowedStatusEntries.map(([k, label]) => (
                                <option key={k} value={k}>
                                  {label}
                                </option>
                              ))}
                            </select>
                            <input
                              name="alerts_page_reason_map_3"
                              value={reasonMap[a.id] ?? ""}
                              onChange={(e) =>
                                setReasonMap((p) => ({ ...p, [a.id]: e.target.value }))
                              }
                              placeholder={
                                chosenStatus === "no_action_required"
                                  ? "Lý do *"
                                  : "Ghi chú..."
                              }
                              className="w-36 rounded border border-slate-300 px-2 py-1 text-[11px]"
                            />
                            <button
                              type="button"
                              disabled={updateMutation.isPending}
                              onClick={() =>
                                setConfirmCfg({
                                  title: "Xác nhận cập nhật trạng thái cảnh báo",
                                  variant: chosenStatus === "no_action_required" ? "warning" : "primary",
                                  confirmLabel: "Cập nhật",
                                  details: [
                                    { label: "Cảnh báo", value: a.title },
                                    {
                                      label: "Trạng thái mới",
                                      value: ALERT_STATUS_LABELS[chosenStatus],
                                    },
                                    { label: "Ghi chú / Lý do", value: reasonMap[a.id] || "—" },
                                  ],
                                  onConfirm: () =>
                                    updateMutation.mutateAsync({
                                      id: a.id,
                                      status: chosenStatus,
                                      reason: reasonMap[a.id],
                                    }),
                                })
                              }
                              className="rounded bg-brand-600 hover:bg-brand-700 text-white px-2.5 py-1 text-[11px] font-medium"
                            >
                              {"Lưu"}
                            </button>
                          </div>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <div className="px-3 pb-2.5 bg-white">
              <PaginationBar
                page={page}
                totalPages={Math.max(1, Math.ceil(alerts.length / pageSize))}
                totalItems={alerts.length}
                pageSize={pageSize}
                itemLabel={"cảnh báo"}
                onPageChange={setPage}
              />
            </div>
          </div>

          {/* Mobile Card List */}
          <div className="md:hidden space-y-3">
            {pagedAlerts.map((a) => {
              const chosenStatus = statusChoiceMap[a.id] ?? a.status;
              return (
                <div
                  key={a.id}
                  className="bg-white rounded-xl border border-slate-200 p-4 space-y-3"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <div className="flex flex-wrap gap-2">
                      <span className="rounded-full bg-amber-100 text-amber-900 px-2.5 py-0.5 font-semibold">
                        Cấp hiện tại: {ROLE_LABELS[a.current_level as UserRole] ?? a.current_level}
                      </span>
                      <span className="rounded-full bg-slate-100 text-slate-700 px-2.5 py-0.5">
                        {ALERT_STATUS_LABELS[a.status]}
                      </span>
                      {a.escalation_count > 0 && (
                        <span className="rounded-full bg-red-100 text-red-800 px-2.5 py-0.5 font-semibold">
                          {`Đã chuyển cấp ${a.escalation_count} lần`}
                        </span>
                      )}
                    </div>
                    <span className="text-slate-400">
                      {new Date(a.created_at).toLocaleString("vi-VN")}
                    </span>
                  </div>

                  <div>
                    <p className="font-semibold text-sm text-slate-900">{a.title}</p>
                    <p className="text-xs text-slate-600 mt-0.5">{a.message}</p>
                    {a.buyer_id && (
                      <Link
                        to={`/buyers/${a.buyer_id}`}
                        className="inline-block mt-1 text-xs font-medium text-brand-700 hover:underline"
                      >
                        Mở hồ sơ: {a.buyer_code ? `${a.buyer_code} · ` : ""}
                        {a.buyer_display_name ?? a.buyer_id}
                      </Link>
                    )}
                    <p className="text-xs text-slate-500 mt-1">
                      {"Người nhận:"}{" "}
                      <strong>{a.assigned_to_name ?? a.assigned_to_user_id}</strong>
                    </p>
                  </div>

                  {CLOSED_ALERT_STATUSES.has(a.status) ? (
                    <div className="pt-2 border-t border-slate-100 text-xs text-slate-500">
                      Cảnh báo đã đóng ({ALERT_STATUS_LABELS[a.status]}).
                    </div>
                  ) : (
                  <div className="flex flex-col sm:flex-row gap-2 pt-2 border-t border-slate-100">
                    <select
                      name="alerts_page_chosen_status_4"
                      value={chosenStatus}
                      onChange={(e) =>
                        setStatusChoiceMap((p) => ({
                          ...p,
                          [a.id]: e.target.value as AlertStatus,
                        }))
                      }
                      className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
                    >
                      {allowedStatusEntries.map(([k, label]) => (
                        <option key={k} value={k}>
                          {label}
                        </option>
                      ))}
                    </select>
                    <input
                      name="alerts_page_reason_map_5"
                      value={reasonMap[a.id] ?? ""}
                      onChange={(e) =>
                        setReasonMap((p) => ({ ...p, [a.id]: e.target.value }))
                      }
                      placeholder={
                        chosenStatus === "no_action_required"
                          ? "Bắt buộc ghi lý do khi chọn Không cần xử lý *"
                          : "Ghi chú kết quả xử lý..."
                      }
                      className="flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                    />
                    <button
                      type="button"
                      disabled={updateMutation.isPending}
                      onClick={() =>
                        setConfirmCfg({
                          title: "Xác nhận cập nhật trạng thái cảnh báo",
                          variant: chosenStatus === "no_action_required" ? "warning" : "primary",
                          confirmLabel: "Cập nhật",
                          details: [
                            { label: "Cảnh báo", value: a.title },
                            {
                              label: "Trạng thái mới",
                              value: ALERT_STATUS_LABELS[chosenStatus],
                            },
                            { label: "Ghi chú / Lý do", value: reasonMap[a.id] || "—" },
                          ],
                          onConfirm: () =>
                            updateMutation.mutateAsync({
                              id: a.id,
                              status: chosenStatus,
                              reason: reasonMap[a.id],
                            }),
                        })
                      }
                      className="rounded-lg bg-brand-600 text-white px-3.5 py-1.5 text-xs font-medium"
                    >
                      {"Cập nhật"}
                    </button>
                  </div>
                  )}
                </div>
              );
            })}

            <PaginationBar
              page={page}
              totalPages={Math.max(1, Math.ceil(alerts.length / pageSize))}
              totalItems={alerts.length}
              pageSize={pageSize}
              itemLabel={"cảnh báo"}
              onPageChange={setPage}
            />
          </div>
        </>
      )}
      <ConfirmModal config={confirmCfg} onClose={() => setConfirmCfg(null)} />
    </div>
  );
}
