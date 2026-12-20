import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, ClipboardCheck, X } from "lucide-react";

import {
  decidePotentialProposal,
  decideStatusRequest,
  fetchPotentialProposals,
  fetchStatusRequests,
} from "@/modules/01-buyer/api";
import {
  BUYER_STATUS_LABELS,
  SPECIAL_CLASSIFICATION_LABELS,
  type PotentialLevel,
} from "@/modules/01-buyer/types";
import { ApiClientError } from "@/shared/api/client";
import { useAuth } from "@/shared/auth/AuthContext";
import { ConfirmModal, type ConfirmModalConfig } from "@/shared/components/ConfirmModal";
import { PaginationBar, useDefaultPageSize } from "@/shared/components/PaginationBar";
import { TabBar } from "@/shared/components/TabBar";

export function ApprovalsQueuePage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const pageSize = useDefaultPageSize();
  const [activeTab, setActiveTab] = useState<"status" | "potential">("status");
  const [statusPage, setStatusPage] = useState(1);
  const [potentialPage, setPotentialPage] = useState(1);
  const [confirmCfg, setConfirmCfg] = useState<ConfirmModalConfig | null>(null);
  const [adjustLevelMap, setAdjustLevelMap] = useState<Record<string, PotentialLevel>>({});
  const [noteMap, setNoteMap] = useState<Record<string, string>>({});
  const [feedback, setFeedback] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  const isDeptManager = user?.role === "dept_manager";

  const statusReqsQuery = useQuery({
    queryKey: ["buyers", "approvals", "status-requests"],
    queryFn: () => fetchStatusRequests({ decision_status: "pending" }),
  });

  const potentialPropsQuery = useQuery({
    queryKey: ["buyers", "approvals", "potential-proposals"],
    queryFn: () => fetchPotentialProposals({ decision_status: "pending" }),
  });

  const decideStatusMutation = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: "approved" | "rejected" }) =>
      decideStatusRequest(id, decision, noteMap[id] || "Trưởng phòng đã xem xét"),
    onSuccess: () => {
      setFeedback({ type: "ok", text: "Đã xử lý đề xuất trạng thái khách hàng." });
      void queryClient.invalidateQueries({ queryKey: ["buyers"] });
    },
    onError: (err) =>
      setFeedback({
        type: "err",
        text: err instanceof ApiClientError ? err.message : "Xử lý thất bại.",
      }),
  });

  const decidePotentialMutation = useMutation({
    mutationFn: ({
      id,
      decision,
      approvedLevel,
    }: {
      id: string;
      decision: "approved" | "adjusted" | "rejected";
      approvedLevel?: PotentialLevel;
    }) =>
      decidePotentialProposal(id, {
        decision,
        approved_level: approvedLevel,
        decision_reason: noteMap[id] || "Trưởng phòng xác nhận xếp hạng tiềm năng",
      }),
    onSuccess: () => {
      setFeedback({ type: "ok", text: "Đã xử lý đề xuất phân loại tiềm năng A/B/C." });
      void queryClient.invalidateQueries({ queryKey: ["buyers"] });
    },
    onError: (err) =>
      setFeedback({
        type: "err",
        text: err instanceof ApiClientError ? err.message : "Xử lý thất bại.",
      }),
  });

  const statusReqs = statusReqsQuery.data ?? [];
  const statusTotalPages = Math.max(1, Math.ceil(statusReqs.length / pageSize));
  const safeStatusPage = Math.min(statusPage, statusTotalPages);
  const pagedStatusReqs = statusReqs.slice(
    (safeStatusPage - 1) * pageSize,
    safeStatusPage * pageSize
  );

  const potentialProps = potentialPropsQuery.data ?? [];
  const potentialTotalPages = Math.max(1, Math.ceil(potentialProps.length / pageSize));
  const safePotentialPage = Math.min(potentialPage, potentialTotalPages);
  const pagedPotentialProps = potentialProps.slice(
    (safePotentialPage - 1) * pageSize,
    safePotentialPage * pageSize
  );

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-baseline gap-2">
        <h1 className="text-lg sm:text-xl font-bold text-slate-900 flex items-center gap-2">
          <ClipboardCheck className="h-5 w-5 text-brand-600" />
          Hàng đợi phê duyệt phòng
        </h1>
        <span className="text-xs text-slate-500">
          Duyệt đề xuất Tạm ngưng / Ngừng khai thác, phân loại đặc biệt và tiềm năng A/B/C
        </span>
      </div>

      <TabBar
        className="shrink-0"
        activeId={activeTab}
        onChange={setActiveTab}
        items={[
          { id: "status", label: "Trạng thái & Phân loại", count: statusReqs.length },
          { id: "potential", label: "Tiềm năng A / B / C", count: potentialProps.length },
        ]}
      />

      {feedback && (
        <div
          className={`shrink-0 rounded-lg border px-3.5 py-2 text-xs flex items-center justify-between ${
            feedback.type === "ok"
              ? "bg-emerald-50 border-emerald-200 text-emerald-800"
              : "bg-red-50 border-red-200 text-red-700"
          }`}
        >
          <span>{feedback.text}</span>
          <button
            type="button"
            aria-label="Đóng thông báo"
            onClick={() => setFeedback(null)}
            className={feedback.type === "ok" ? "text-emerald-700" : "text-red-700"}
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {/* Tab 1: Status & Special Classification Table */}
      {activeTab === "status" && (
        <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="crm-thead">
                <tr>
                  <th className="px-3 py-2 whitespace-nowrap">Khách hàng</th>
                  <th className="px-3 py-2 whitespace-nowrap">Đề xuất thay đổi</th>
                  <th className="px-3 py-2 whitespace-nowrap">Người đề xuất</th>
                  <th className="px-3 py-2">Lý do</th>
                  {isDeptManager && (
                    <th className="px-3 py-2 whitespace-nowrap">Phê duyệt (Trưởng phòng)</th>
                  )}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {pagedStatusReqs.length === 0 ? (
                  <tr className="crm-empty-row">
                    <td
                      colSpan={isDeptManager ? 5 : 4}
                      className="px-4 py-10 text-center text-sm text-slate-500"
                    >
                      Không có đề xuất trạng thái nào đang chờ duyệt.
                    </td>
                  </tr>
                ) : (
                  pagedStatusReqs.map((req) => (
                    <tr key={req.id} className="hover:bg-slate-50">
                      <td className="px-3 py-2 whitespace-nowrap">
                        <Link
                          to={`/buyers/${req.buyer_id}`}
                          className="font-semibold text-brand-700 hover:underline block max-w-[200px] truncate"
                          title={req.buyer_display_name ?? req.buyer_id}
                        >
                          {req.buyer_display_name ?? req.buyer_id}
                        </Link>
                        <span className="font-mono text-[10px] text-slate-400">
                          {req.buyer_code}
                        </span>
                      </td>
                      <td className="px-3 py-2 whitespace-nowrap">
                        <span className="inline-block rounded-full bg-amber-100 text-amber-900 px-2.5 py-0.5 text-[11px] font-semibold">
                          {req.request_kind === "status_change" && req.target_status
                            ? BUYER_STATUS_LABELS[req.target_status]
                            : req.request_kind === "restore_status" && req.target_status
                              ? `Khôi phục: ${BUYER_STATUS_LABELS[req.target_status]}`
                              : req.request_kind === "special_classification" &&
                                  req.target_special_classification
                                ? SPECIAL_CLASSIFICATION_LABELS[req.target_special_classification]
                                : "Khôi phục phân loại đặc biệt"}
                        </span>
                      </td>
                      <td className="px-3 py-2 whitespace-nowrap">
                        <p className="font-medium text-slate-800">{req.proposed_by_name ?? "—"}</p>
                        <p className="text-[10px] text-slate-400">
                          {new Date(req.proposed_at).toLocaleString("vi-VN")}
                        </p>
                      </td>
                      <td className="px-3 py-2 max-w-[300px]">
                        <p className="text-slate-700 whitespace-normal break-words leading-snug">
                          {req.proposal_reason}
                        </p>
                      </td>
                      {isDeptManager && (
                        <td className="px-3 py-2 whitespace-nowrap">
                          <div className="flex items-center gap-1.5">
                            <input
                              value={noteMap[req.id] ?? ""}
                              onChange={(e) =>
                                setNoteMap((prev) => ({ ...prev, [req.id]: e.target.value }))
                              }
                              placeholder="Ghi chú duyệt..."
                              className="w-36 rounded border border-slate-300 px-2 py-1 text-[11px]"
                            />
                            <button
                              type="button"
                              onClick={() =>
                                setConfirmCfg({
                                  title: "Xác nhận phê duyệt đề xuất trạng thái",
                                  confirmLabel: "Phê duyệt",
                                  details: [
                                    {
                                      label: "Khách hàng",
                                      value: `${req.buyer_display_name ?? req.buyer_id} (${req.buyer_code})`,
                                    },
                                    { label: "Người đề xuất", value: req.proposed_by_name ?? "—" },
                                    { label: "Lý do đề xuất", value: req.proposal_reason },
                                    {
                                      label: "Ghi chú Trưởng phòng",
                                      value: noteMap[req.id] || "Đồng ý phê duyệt",
                                    },
                                  ],
                                  onConfirm: () =>
                                    decideStatusMutation.mutateAsync({
                                      id: req.id,
                                      decision: "approved",
                                    }),
                                })
                              }
                              className="inline-flex items-center gap-1 rounded bg-emerald-600 hover:bg-emerald-700 text-white px-2.5 py-1 text-[11px] font-medium"
                            >
                              <Check className="h-3 w-3" />
                              Duyệt
                            </button>
                            <button
                              type="button"
                              onClick={() =>
                                setConfirmCfg({
                                  title: "Xác nhận từ chối đề xuất trạng thái",
                                  variant: "danger",
                                  confirmLabel: "Từ chối",
                                  details: [
                                    {
                                      label: "Khách hàng",
                                      value: `${req.buyer_display_name ?? req.buyer_id} (${req.buyer_code})`,
                                    },
                                    { label: "Người đề xuất", value: req.proposed_by_name ?? "—" },
                                    {
                                      label: "Ghi chú từ chối",
                                      value: noteMap[req.id] || "Không phê duyệt",
                                    },
                                  ],
                                  onConfirm: () =>
                                    decideStatusMutation.mutateAsync({
                                      id: req.id,
                                      decision: "rejected",
                                    }),
                                })
                              }
                              className="inline-flex items-center gap-1 rounded bg-red-600 hover:bg-red-700 text-white px-2.5 py-1 text-[11px] font-medium"
                            >
                              <X className="h-3 w-3" />
                              Từ chối
                            </button>
                          </div>
                        </td>
                      )}
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
          {statusReqs.length > 0 && (
            <div className="shrink-0 px-3 pb-2 bg-white">
              <PaginationBar
                page={safeStatusPage}
                totalPages={statusTotalPages}
                totalItems={statusReqs.length}
                pageSize={pageSize}
                itemLabel="đề xuất"
                onPageChange={setStatusPage}
              />
            </div>
          )}
        </div>
      )}

      {/* Tab 2: Potential A/B/C Proposals Table */}
      {activeTab === "potential" && (
        <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="crm-thead">
                <tr>
                  <th className="px-3 py-2 whitespace-nowrap">Khách hàng</th>
                  <th className="px-3 py-2 whitespace-nowrap">Đề xuất</th>
                  <th className="px-3 py-2 whitespace-nowrap">Người đề xuất</th>
                  <th className="px-3 py-2">Lý do & Bằng chứng</th>
                  {isDeptManager && (
                    <th className="px-3 py-2 whitespace-nowrap">Chốt mức & Phê duyệt</th>
                  )}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {pagedPotentialProps.length === 0 ? (
                  <tr className="crm-empty-row">
                    <td
                      colSpan={isDeptManager ? 5 : 4}
                      className="px-4 py-10 text-center text-sm text-slate-500"
                    >
                      Không có đề xuất tiềm năng nào đang chờ duyệt.
                    </td>
                  </tr>
                ) : (
                  pagedPotentialProps.map((p) => {
                    const chosenLevel = adjustLevelMap[p.id] ?? p.proposed_level;
                    return (
                      <tr key={p.id} className="hover:bg-slate-50">
                        <td className="px-3 py-2 whitespace-nowrap">
                          <Link
                            to={`/buyers/${p.buyer_id}`}
                            className="font-semibold text-brand-700 hover:underline block max-w-[190px] truncate"
                            title={p.buyer_display_name ?? p.buyer_id}
                          >
                            {p.buyer_display_name ?? p.buyer_id}
                          </Link>
                          <span className="font-mono text-[10px] text-slate-400">
                            {p.buyer_code}
                          </span>
                        </td>
                        <td className="px-3 py-2 whitespace-nowrap">
                          <span className="inline-block rounded-full bg-blue-100 text-blue-900 px-2.5 py-0.5 text-[11px] font-semibold">
                            Nhóm {p.proposed_level}
                          </span>
                        </td>
                        <td className="px-3 py-2 whitespace-nowrap">
                          <p className="font-medium text-slate-800">{p.proposed_by_name ?? "—"}</p>
                          <p className="text-[10px] text-slate-400">
                            {new Date(p.proposed_at).toLocaleString("vi-VN")}
                          </p>
                        </td>
                        <td className="px-3 py-2 max-w-[300px]">
                          <p className="text-slate-700 whitespace-normal break-words leading-snug">
                            {p.proposal_reason}
                          </p>
                          {p.criteria_real_demand_evidence && (
                            <p className="text-[11px] text-slate-500 whitespace-normal break-words mt-0.5">
                              Bằng chứng: {p.criteria_real_demand_evidence}
                            </p>
                          )}
                        </td>
                        {isDeptManager && (
                          <td className="px-3 py-2 whitespace-nowrap">
                            <div className="flex items-center gap-1.5">
                              <select
                                value={chosenLevel}
                                onChange={(e) =>
                                  setAdjustLevelMap((prev) => ({
                                    ...prev,
                                    [p.id]: e.target.value as PotentialLevel,
                                  }))
                                }
                                className="rounded border border-slate-300 px-2 py-1 text-[11px] bg-white"
                              >
                                <option value="A">Nhóm A</option>
                                <option value="B">Nhóm B</option>
                                <option value="C">Nhóm C</option>
                              </select>
                              <input
                                value={noteMap[p.id] ?? ""}
                                onChange={(e) =>
                                  setNoteMap((prev) => ({ ...prev, [p.id]: e.target.value }))
                                }
                                placeholder="Ghi chú..."
                                className="w-28 rounded border border-slate-300 px-2 py-1 text-[11px]"
                              />
                              <button
                                type="button"
                                onClick={() =>
                                  setConfirmCfg({
                                    title:
                                      chosenLevel === p.proposed_level
                                        ? "Xác nhận phê duyệt xếp hạng tiềm năng"
                                        : `Xác nhận điều chỉnh tiềm năng sang nhóm ${chosenLevel}`,
                                    confirmLabel:
                                      chosenLevel === p.proposed_level
                                        ? "Xác nhận"
                                        : `Chốt nhóm ${chosenLevel}`,
                                    details: [
                                      {
                                        label: "Khách hàng",
                                        value: `${p.buyer_display_name ?? p.buyer_id} (${p.buyer_code})`,
                                      },
                                      {
                                        label: "Đề xuất của nhân viên",
                                        value: `Nhóm ${p.proposed_level}`,
                                      },
                                      { label: "Mức chốt", value: `Nhóm ${chosenLevel}` },
                                      {
                                        label: "Lý do / Ghi chú",
                                        value: noteMap[p.id] || p.proposal_reason,
                                      },
                                    ],
                                    onConfirm: () =>
                                      decidePotentialMutation.mutateAsync({
                                        id: p.id,
                                        decision:
                                          chosenLevel === p.proposed_level
                                            ? "approved"
                                            : "adjusted",
                                        approvedLevel: chosenLevel,
                                      }),
                                  })
                                }
                                className="rounded bg-emerald-600 hover:bg-emerald-700 text-white px-2.5 py-1 text-[11px] font-medium"
                              >
                                {chosenLevel === p.proposed_level ? "Duyệt" : `Chốt ${chosenLevel}`}
                              </button>
                              <button
                                type="button"
                                onClick={() =>
                                  setConfirmCfg({
                                    title: "Xác nhận từ chối đề xuất tiềm năng",
                                    variant: "danger",
                                    confirmLabel: "Từ chối",
                                    details: [
                                      {
                                        label: "Khách hàng",
                                        value: `${p.buyer_display_name ?? p.buyer_id} (${p.buyer_code})`,
                                      },
                                      { label: "Mức đề xuất", value: `Nhóm ${p.proposed_level}` },
                                      {
                                        label: "Ghi chú từ chối",
                                        value: noteMap[p.id] || "Không phê duyệt",
                                      },
                                    ],
                                    onConfirm: () =>
                                      decidePotentialMutation.mutateAsync({
                                        id: p.id,
                                        decision: "rejected",
                                      }),
                                  })
                                }
                                className="rounded bg-red-600 hover:bg-red-700 text-white px-2.5 py-1 text-[11px] font-medium"
                              >
                                Từ chối
                              </button>
                            </div>
                          </td>
                        )}
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
          {potentialProps.length > 0 && (
            <div className="shrink-0 px-3 pb-2 bg-white">
              <PaginationBar
                page={safePotentialPage}
                totalPages={potentialTotalPages}
                totalItems={potentialProps.length}
                pageSize={pageSize}
                itemLabel="đề xuất"
                onPageChange={setPotentialPage}
              />
            </div>
          )}
        </div>
      )}

      <ConfirmModal config={confirmCfg} onClose={() => setConfirmCfg(null)} />
    </div>
  );
}
