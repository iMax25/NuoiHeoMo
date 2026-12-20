import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import {
  CheckCircle2,
  ClipboardCheck,
  Coins,
  FileDown,
  FileText,
  Scale,
  Star,
  X,
} from "lucide-react";

import {
  decideFxRateRequest,
  decideOrderProfitAdjustment,
  decidePriorityProposal,
  decideQuotation,
  decideStageRequest,
  downloadQuotationPdfBlob,
  fetchAllQuotations,
  fetchFxRateRequests,
  fetchOrderProfitAdjustments,
  fetchPriorityProposals,
  fetchStageRequests,
} from "@/modules/02-opportunity/api";
import {
  PRIORITY_BADGE_CLASSES,
  QUOTATION_STATUS_BADGE_CLASSES,
  QUOTATION_STATUS_LABELS,
  STAGE_REQUEST_KIND_LABELS,
  type OpportunityPriority,
} from "@/modules/02-opportunity/types";
import { ApiClientError } from "@/shared/api/client";
import { useAuth } from "@/shared/auth/AuthContext";
import { TabBar } from "@/shared/components/TabBar";
import { formatNumberVi } from "@/shared/utils/format";

type ApprovalTab = "stage" | "quotations" | "priority" | "fx" | "order_profit";

export function OpportunityApprovalsPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<ApprovalTab>("stage");
  const [noteMap, setNoteMap] = useState<Record<string, string>>({});
  const [adjPriorityMap, setAdjPriorityMap] = useState<Record<string, OpportunityPriority>>({});
  const [banner, setBanner] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  const stageQuery = useQuery({
    queryKey: ["opp-approvals", "stage"],
    queryFn: () => fetchStageRequests({ decision_status: "pending" }),
  });
  const quotQuery = useQuery({
    queryKey: ["opp-approvals", "quotations"],
    queryFn: () => fetchAllQuotations(),
  });
  const priorityQuery = useQuery({
    queryKey: ["opp-approvals", "priority"],
    queryFn: () => fetchPriorityProposals({ decision_status: "pending" }),
  });
  const fxQuery = useQuery({
    queryKey: ["opp-approvals", "fx"],
    queryFn: () => fetchFxRateRequests({ decision_status: "pending" }),
  });
  const orderAdjQuery = useQuery({
    queryKey: ["opp-approvals", "order-adj"],
    queryFn: () => fetchOrderProfitAdjustments("pending"),
  });

  const pendingQuotations = (quotQuery.data ?? []).filter((q) =>
    ["pending_dept_approval", "pending_group_review", "pending_director_approval"].includes(
      q.approval_status
    )
  );

  const stageDecideMut = useMutation({
    mutationFn: (p: { id: string; decision: "approved" | "rejected"; note?: string }) =>
      decideStageRequest(p.id, {
        decision: p.decision,
        decision_note: p.note || (p.decision === "approved" ? "Đồng ý phê duyệt" : "Từ chối đề xuất"),
      }),
    onSuccess: () => {
      setBanner({ type: "ok", text: "Đã xử lý đề xuất giai đoạn Pipeline." });
      void queryClient.invalidateQueries({ queryKey: ["opp-approvals"] });
      void queryClient.invalidateQueries({ queryKey: ["opportunities"] });
    },
    onError: (e) =>
      setBanner({ type: "err", text: e instanceof ApiClientError ? e.message : "Xử lý thất bại." }),
  });

  const quotDecideMut = useMutation({
    mutationFn: (p: {
      id: string;
      action:
        | "approved"
        | "forwarded_to_group"
        | "endorsed_to_director"
        | "revision_requested"
        | "rejected";
      comment: string;
    }) => decideQuotation(p.id, p.action, p.comment || "Đã xem xét báo giá"),
    onSuccess: () => {
      setBanner({ type: "ok", text: "Đã xử lý phê duyệt báo giá." });
      void queryClient.invalidateQueries({ queryKey: ["opp-approvals"] });
    },
    onError: (e) =>
      setBanner({ type: "err", text: e instanceof ApiClientError ? e.message : "Xử lý báo giá thất bại." }),
  });

  const priorityDecideMut = useMutation({
    mutationFn: (p: {
      id: string;
      decision: "approved" | "adjusted" | "rejected";
      approved_priority?: OpportunityPriority;
      reason: string;
    }) =>
      decidePriorityProposal(p.id, {
        decision: p.decision,
        approved_priority: p.approved_priority ?? null,
        decision_reason: p.reason || "Xác nhận mức ưu tiên Cơ hội",
      }),
    onSuccess: () => {
      setBanner({ type: "ok", text: "Đã xử lý đề xuất mức ưu tiên A/B/C." });
      void queryClient.invalidateQueries({ queryKey: ["opp-approvals"] });
    },
    onError: (e) =>
      setBanner({ type: "err", text: e instanceof ApiClientError ? e.message : "Xử lý thất bại." }),
  });

  const fxDecideMut = useMutation({
    mutationFn: (p: { id: string; decision: "approved" | "rejected"; note?: string }) =>
      decideFxRateRequest(p.id, p.decision, p.note || "Đã xét duyệt tỷ giá"),
    onSuccess: () => {
      setBanner({ type: "ok", text: "Đã xử lý đề xuất tỷ giá riêng." });
      void queryClient.invalidateQueries({ queryKey: ["opp-approvals"] });
    },
    onError: (e) =>
      setBanner({ type: "err", text: e instanceof ApiClientError ? e.message : "Xử lý thất bại." }),
  });

  const orderAdjMut = useMutation({
    mutationFn: (p: { id: string; decision: "approved" | "rejected"; note: string }) =>
      decideOrderProfitAdjustment(
        p.id,
        p.decision,
        p.note || (p.decision === "approved" ? "Chấp thuận điều chỉnh lợi nhuận thực" : "Từ chối điều chỉnh")
      ),
    onSuccess: () => {
      setBanner({ type: "ok", text: "Đã xử lý yêu cầu điều chỉnh Lợi nhuận thực đơn hàng." });
      void queryClient.invalidateQueries({ queryKey: ["opp-approvals"] });
      void queryClient.invalidateQueries({ queryKey: ["export-orders"] });
    },
    onError: (e) =>
      setBanner({ type: "err", text: e instanceof ApiClientError ? e.message : "Xử lý thất bại." }),
  });

  async function handleDownloadPdf(qId: string, code: string) {
    try {
      const blob = await downloadQuotationPdfBlob(qId);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${code}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setBanner({ type: "err", text: e instanceof ApiClientError ? e.message : "Tải PDF thất bại." });
    }
  }

  const isRealDirector = user?.role === "director";

  return (
    <div className="space-y-3">
      <div>
        <h1 className="text-lg sm:text-xl font-bold text-slate-900 flex items-center gap-2">
          <ClipboardCheck className="h-5 w-5 text-brand-600" />
          Hàng đợi Phê duyệt Cơ hội, Báo giá & Lợi nhuận
        </h1>
        <p className="text-xs text-slate-500">
          Lưu ý phân quyền: Ngoại lệ <strong>Director Override</strong> (Won chưa đủ Deposit) chỉ duy nhất <strong>Giám đốc</strong> phê duyệt (không ủy quyền Trợ lý).
        </p>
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
        activeId={tab}
        onChange={setTab}
        items={[
          { id: "stage", label: "Won / Lost / Tạm hoãn", icon: CheckCircle2, count: stageQuery.data?.length ?? 0 },
          { id: "quotations", label: "Báo giá chờ duyệt", icon: FileText, count: pendingQuotations.length },
          { id: "priority", label: "Ưu tiên A/B/C", icon: Star, count: priorityQuery.data?.length ?? 0 },
          { id: "fx", label: "Tỷ giá riêng", icon: Coins, count: fxQuery.data?.length ?? 0 },
          { id: "order_profit", label: "Điều chỉnh LN thực", icon: Scale, count: orderAdjQuery.data?.length ?? 0 },
        ]}
      />

      {/* TAB 1: Stage Requests */}
      {tab === "stage" && (
        <div className="space-y-2.5">
          {(stageQuery.data ?? []).length === 0 ? (
            <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-xs text-slate-400">
              Không có đề xuất chuyển giai đoạn / Won / Lost / Tạm hoãn nào đang chờ duyệt.
            </div>
          ) : (
            (stageQuery.data ?? []).map((req) => {
              const isOverride = req.request_kind === "won_director_override";
              const blockedAssistant = isOverride && !isRealDirector;
              return (
                <div
                  key={req.id}
                  className={`bg-white rounded-xl border p-4 space-y-2.5 ${
                    isOverride ? "border-amber-300 bg-amber-50/20" : "border-slate-200"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-[11px] font-bold ${
                          isOverride
                            ? "bg-amber-100 text-amber-900"
                            : "bg-brand-50 text-brand-800"
                        }`}
                      >
                        {STAGE_REQUEST_KIND_LABELS[req.request_kind] ?? req.request_kind}
                      </span>
                      <Link
                        to={`/opportunities/${req.opportunity_id}`}
                        className="font-mono text-xs font-bold text-brand-700 hover:underline"
                      >
                        {req.opportunity_code}
                      </Link>
                      <span className="text-xs font-semibold text-slate-900">{req.opportunity_name}</span>
                    </div>
                    <span className="text-[11px] text-slate-500">
                      Đề xuất bởi {req.proposed_by_name} · {new Date(req.proposed_at).toLocaleString("vi-VN")}
                    </span>
                  </div>
                  <p className="text-xs text-slate-700">
                    <strong>Lý do đề xuất:</strong> {req.proposal_reason}
                  </p>
                  {(req.deposit_amount_due || req.actual_deposit_received) && (
                    <div className="text-xs bg-slate-50 rounded-lg p-2.5 border border-slate-200 flex flex-wrap gap-4">
                      <span>
                        Deposit phải nhận: <strong>{formatNumberVi(req.deposit_amount_due)} {req.deposit_currency_code}</strong>
                      </span>
                      <span>
                        Thực tế đã nhận: <strong className="text-emerald-700">{formatNumberVi(req.actual_deposit_received)} {req.deposit_currency_code}</strong>
                      </span>
                      {req.outstanding_deposit && (
                        <span>
                          Còn thiếu: <strong className="text-amber-700">{formatNumberVi(req.outstanding_deposit)} {req.deposit_currency_code}</strong>
                        </span>
                      )}
                      {req.deposit_received_date && <span>Ngày nhận: {req.deposit_received_date}</span>}
                    </div>
                  )}
                  {req.override_reason && (
                    <p className="text-xs text-amber-900 bg-amber-50 rounded-lg p-2 border border-amber-200">
                      <strong>Lý do ngoại lệ Director Override:</strong> {req.override_reason}
                    </p>
                  )}
                  {blockedAssistant ? (
                    <p className="text-xs text-red-700 font-medium">
                      Chỉ duy nhất Giám đốc trực tiếp được phê duyệt ngoại lệ Won chưa đủ Deposit (không ủy quyền).
                    </p>
                  ) : (
                    <div className="flex flex-wrap items-center gap-2 pt-1">
                      <input
                        value={noteMap[req.id] ?? ""}
                        onChange={(e) => setNoteMap((prev) => ({ ...prev, [req.id]: e.target.value }))}
                        placeholder="Ghi chú phê duyệt / điều kiện ngoại lệ / lý do từ chối..."
                        className="flex-1 min-w-[220px] rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                      />
                      <button
                        type="button"
                        disabled={stageDecideMut.isPending}
                        onClick={() =>
                          stageDecideMut.mutate({ id: req.id, decision: "approved", note: noteMap[req.id] })
                        }
                        className="rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white px-3 py-1.5 text-xs font-medium"
                      >
                        Phê duyệt
                      </button>
                      <button
                        type="button"
                        disabled={stageDecideMut.isPending}
                        onClick={() =>
                          stageDecideMut.mutate({ id: req.id, decision: "rejected", note: noteMap[req.id] })
                        }
                        className="rounded-lg bg-red-600 hover:bg-red-700 text-white px-3 py-1.5 text-xs font-medium"
                      >
                        Từ chối
                      </button>
                    </div>
                  )}
                </div>
              );
            })
          )}
        </div>
      )}

      {/* TAB 2: Quotations */}
      {tab === "quotations" && (
        <div className="space-y-2.5">
          {pendingQuotations.length === 0 ? (
            <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-xs text-slate-400">
              Không có báo giá nào đang chờ phê duyệt.
            </div>
          ) : (
            pendingQuotations.map((q) => (
              <div key={q.id} className="bg-white rounded-xl border border-slate-200 p-4 space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs font-bold text-slate-900">
                      {q.quotation_code} (v{q.version_no})
                    </span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                        QUOTATION_STATUS_BADGE_CLASSES[q.approval_status]
                      }`}
                    >
                      {QUOTATION_STATUS_LABELS[q.approval_status]}
                    </span>
                    <Link
                      to={`/opportunities/${q.opportunity_id}`}
                      className="text-xs text-brand-600 hover:underline font-medium"
                    >
                      {q.opportunity_code} — {q.opportunity_name}
                    </Link>
                  </div>
                  <button
                    type="button"
                    onClick={() => handleDownloadPdf(q.id, q.quotation_code)}
                    className="inline-flex items-center gap-1 rounded border border-slate-300 px-2.5 py-1 text-[11px] text-slate-700 hover:bg-slate-50"
                  >
                    <FileDown className="h-3.5 w-3.5" /> Tải PDF báo giá
                  </button>
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs bg-slate-50 rounded-lg p-2.5 border border-slate-200">
                  <div>
                    <span className="text-slate-500 block">Tổng giá trị</span>
                    <strong className="tabular-nums">
                      {formatNumberVi(q.total_selling_amount)} {q.currency_code}
                    </strong>
                  </div>
                  <div>
                    <span className="text-slate-500 block">Quy đổi USD</span>
                    <strong className="tabular-nums">{formatNumberVi(q.total_selling_usd)} USD</strong>
                  </div>
                  <div>
                    <span className="text-slate-500 block">LN dự kiến (USD)</span>
                    <strong className="tabular-nums text-indigo-700">
                      {q.estimated_profit_usd ? formatNumberVi(q.estimated_profit_usd) : "—"}
                    </strong>
                  </div>
                  <div>
                    <span className="text-slate-500 block">Biên LN dự kiến</span>
                    <strong className="tabular-nums">
                      {q.estimated_margin_pct ? `${q.estimated_margin_pct}%` : "—"}
                    </strong>
                  </div>
                </div>
                {q.escalation_trigger_reason && (
                  <p className="text-xs text-amber-900 bg-amber-50 rounded-lg p-2 border border-amber-200">
                    <strong>Vượt thẩm quyền Trưởng phòng:</strong> {q.escalation_trigger_reason}
                  </p>
                )}
                <div className="flex flex-wrap items-center gap-2">
                  <input
                    value={noteMap[q.id] ?? ""}
                    onChange={(e) => setNoteMap((prev) => ({ ...prev, [q.id]: e.target.value }))}
                    placeholder="Ý kiến duyệt / yêu cầu chỉnh sửa / chuyển vượt cấp..."
                    className="flex-1 min-w-[200px] rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                  />
                  {q.approval_status === "pending_dept_approval" && (
                    <>
                      {!q.requires_executive_approval && (
                        <button
                          type="button"
                          onClick={() =>
                            quotDecideMut.mutate({ id: q.id, action: "approved", comment: noteMap[q.id] ?? "" })
                          }
                          className="rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white px-3 py-1.5 text-xs font-medium"
                        >
                          Phê duyệt
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() =>
                          quotDecideMut.mutate({
                            id: q.id,
                            action: "forwarded_to_group",
                            comment: noteMap[q.id] ?? "Trình Trưởng nhóm xem xét vượt cấp",
                          })
                        }
                        className="rounded-lg bg-amber-600 hover:bg-amber-700 text-white px-3 py-1.5 text-xs font-medium"
                      >
                        Trình Trưởng nhóm
                      </button>
                    </>
                  )}
                  {q.approval_status === "pending_group_review" && (
                    <button
                      type="button"
                      onClick={() =>
                        quotDecideMut.mutate({
                          id: q.id,
                          action: "endorsed_to_director",
                          comment: noteMap[q.id] ?? "Trưởng nhóm xác nhận trình Giám đốc duyệt",
                        })
                      }
                      className="rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white px-3 py-1.5 text-xs font-medium"
                    >
                      Trình Giám đốc
                    </button>
                  )}
                  {q.approval_status === "pending_director_approval" && (
                    <button
                      type="button"
                      onClick={() =>
                        quotDecideMut.mutate({ id: q.id, action: "approved", comment: noteMap[q.id] ?? "" })
                      }
                      className="rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white px-3 py-1.5 text-xs font-medium"
                    >
                      Giám đốc phê duyệt
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() =>
                      quotDecideMut.mutate({
                        id: q.id,
                        action: "revision_requested",
                        comment: noteMap[q.id] ?? "Đề nghị điều chỉnh báo giá",
                      })
                    }
                    className="rounded-lg border border-amber-400 text-amber-800 hover:bg-amber-50 px-3 py-1.5 text-xs font-medium"
                  >
                    Yêu cầu sửa
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      quotDecideMut.mutate({
                        id: q.id,
                        action: "rejected",
                        comment: noteMap[q.id] ?? "Từ chối báo giá",
                      })
                    }
                    className="rounded-lg bg-red-600 hover:bg-red-700 text-white px-3 py-1.5 text-xs font-medium"
                  >
                    Từ chối
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      )}

      {/* TAB 3: Priority Proposals */}
      {tab === "priority" && (
        <div className="space-y-2.5">
          {(priorityQuery.data ?? []).length === 0 ? (
            <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-xs text-slate-400">
              Không có đề xuất mức ưu tiên A/B/C nào đang chờ duyệt.
            </div>
          ) : (
            (priorityQuery.data ?? []).map((p) => (
              <div key={p.id} className="bg-white rounded-xl border border-slate-200 p-4 space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span
                      className={`rounded-full px-2.5 py-0.5 text-xs font-bold ${
                        PRIORITY_BADGE_CLASSES[p.proposed_priority]
                      }`}
                    >
                      Đề xuất mức {p.proposed_priority}
                    </span>
                    <Link
                      to={`/opportunities/${p.opportunity_id}`}
                      className="font-mono text-xs font-bold text-brand-700 hover:underline"
                    >
                      {p.opportunity_code} — {p.opportunity_name}
                    </Link>
                  </div>
                  <span className="text-[11px] text-slate-500">Bởi {p.proposed_by_name}</span>
                </div>
                <p className="text-xs text-slate-700">Lý do: {p.proposal_reason}</p>
                <div className="flex flex-wrap items-center gap-2">
                  <select
                    value={adjPriorityMap[p.id] ?? p.proposed_priority}
                    onChange={(e) =>
                      setAdjPriorityMap((prev) => ({
                        ...prev,
                        [p.id]: e.target.value as OpportunityPriority,
                      }))
                    }
                    className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                  >
                    <option value="A">Mức A</option>
                    <option value="B">Mức B</option>
                    <option value="C">Mức C</option>
                  </select>
                  <input
                    value={noteMap[p.id] ?? ""}
                    onChange={(e) => setNoteMap((prev) => ({ ...prev, [p.id]: e.target.value }))}
                    placeholder="Lý do duyệt / điều chỉnh / từ chối..."
                    className="flex-1 min-w-[200px] rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                  />
                  <button
                    type="button"
                    onClick={() =>
                      priorityDecideMut.mutate({
                        id: p.id,
                        decision: "approved",
                        reason: noteMap[p.id] ?? "",
                      })
                    }
                    className="rounded-lg bg-emerald-600 text-white px-3 py-1.5 text-xs font-medium"
                  >
                    Duyệt mức {p.proposed_priority}
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      priorityDecideMut.mutate({
                        id: p.id,
                        decision: "adjusted",
                        approved_priority: adjPriorityMap[p.id] ?? p.proposed_priority,
                        reason: noteMap[p.id] ?? "Trưởng phòng điều chỉnh mức ưu tiên",
                      })
                    }
                    className="rounded-lg bg-amber-600 text-white px-3 py-1.5 text-xs font-medium"
                  >
                    Điều chỉnh
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      priorityDecideMut.mutate({
                        id: p.id,
                        decision: "rejected",
                        reason: noteMap[p.id] ?? "Từ chối đề xuất ưu tiên",
                      })
                    }
                    className="rounded-lg bg-red-600 text-white px-3 py-1.5 text-xs font-medium"
                  >
                    Từ chối
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      )}

      {/* TAB 4: FX Rate Requests */}
      {tab === "fx" && (
        <div className="space-y-2.5">
          {(fxQuery.data ?? []).length === 0 ? (
            <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-xs text-slate-400">
              Không có đề xuất tỷ giá riêng nào đang chờ duyệt.
            </div>
          ) : (
            (fxQuery.data ?? []).map((fx) => (
              <div key={fx.id} className="bg-white rounded-xl border border-slate-200 p-4 space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 text-xs">
                    <Link
                      to={`/opportunities/${fx.opportunity_id}`}
                      className="font-mono font-bold text-brand-700 hover:underline"
                    >
                      {fx.opportunity_code}
                    </Link>
                    <span className="font-mono font-semibold">
                      1 {fx.from_currency} → {fx.proposed_rate} {fx.to_currency}
                    </span>
                    <span className="text-slate-500">
                      (Hệ thống: {fx.system_rate_snapshot} · Lệch {fx.deviation_pct}%)
                    </span>
                    <span className="rounded bg-amber-100 text-amber-900 px-2 py-0.5 text-[10px] font-semibold">
                      Cấp duyệt: {fx.required_approver_role === "director" ? "Giám đốc" : "Trưởng phòng"}
                    </span>
                  </div>
                </div>
                <p className="text-xs text-slate-700">Lý do: {fx.reason}</p>
                <div className="flex flex-wrap items-center gap-2">
                  <input
                    value={noteMap[fx.id] ?? ""}
                    onChange={(e) => setNoteMap((prev) => ({ ...prev, [fx.id]: e.target.value }))}
                    placeholder="Ghi chú duyệt tỷ giá..."
                    className="flex-1 min-w-[200px] rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                  />
                  <button
                    type="button"
                    onClick={() => fxDecideMut.mutate({ id: fx.id, decision: "approved", note: noteMap[fx.id] })}
                    className="rounded-lg bg-emerald-600 text-white px-3 py-1.5 text-xs font-medium"
                  >
                    Phê duyệt
                  </button>
                  <button
                    type="button"
                    onClick={() => fxDecideMut.mutate({ id: fx.id, decision: "rejected", note: noteMap[fx.id] })}
                    className="rounded-lg bg-red-600 text-white px-3 py-1.5 text-xs font-medium"
                  >
                    Từ chối
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      )}

      {/* TAB 5: Actual Order Profit Adjustments */}
      {tab === "order_profit" && (
        <div className="space-y-2.5">
          {(orderAdjQuery.data ?? []).length === 0 ? (
            <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-xs text-slate-400">
              Không có yêu cầu điều chỉnh Lợi nhuận thực đơn hàng nào đang chờ duyệt.
            </div>
          ) : (
            (orderAdjQuery.data ?? []).map((adj) => (
              <div key={adj.id} className="bg-white rounded-xl border border-slate-200 p-4 space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span className="font-mono font-bold text-brand-700">{adj.order_code}</span>
                  <span className="text-slate-500">
                    Đề xuất bởi {adj.proposed_by_name} · {new Date(adj.proposed_at).toLocaleString("vi-VN")}
                  </span>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
                  <div className="rounded-lg bg-slate-50 border border-slate-200 p-2.5">
                    <p className="font-semibold text-slate-700 mb-1">Trước điều chỉnh</p>
                    <p>LN thực USD: <strong>{formatNumberVi(adj.before_data.actual_order_profit_usd)} USD</strong></p>
                    <p className="text-slate-500">
                      DT: {formatNumberVi(adj.before_data.actual_export_revenue)} · Mua:{" "}
                      {formatNumberVi(adj.before_data.actual_purchasing_cost)} · CP XK:{" "}
                      {formatNumberVi(adj.before_data.actual_export_cost)}
                    </p>
                  </div>
                  <div className="rounded-lg bg-amber-50 border border-amber-200 p-2.5">
                    <p className="font-semibold text-amber-900 mb-1">Đề xuất điều chỉnh mới</p>
                    <p>LN thực USD: <strong className="text-emerald-700">{formatNumberVi(adj.proposed_data.actual_order_profit_usd)} USD</strong></p>
                    <p className="text-amber-800">
                      DT: {formatNumberVi(adj.proposed_data.actual_export_revenue)} · Mua:{" "}
                      {formatNumberVi(adj.proposed_data.actual_purchasing_cost)} · CP XK:{" "}
                      {formatNumberVi(adj.proposed_data.actual_export_cost)}
                    </p>
                  </div>
                </div>
                <p className="text-xs text-slate-700">Lý do: {adj.reason}</p>
                <div className="flex flex-wrap items-center gap-2">
                  <input
                    value={noteMap[adj.id] ?? ""}
                    onChange={(e) => setNoteMap((prev) => ({ ...prev, [adj.id]: e.target.value }))}
                    placeholder="Ghi chú xác nhận điều chỉnh..."
                    className="flex-1 min-w-[200px] rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                  />
                  <button
                    type="button"
                    onClick={() =>
                      orderAdjMut.mutate({ id: adj.id, decision: "approved", note: noteMap[adj.id] ?? "" })
                    }
                    className="rounded-lg bg-emerald-600 text-white px-3 py-1.5 text-xs font-medium"
                  >
                    Phê duyệt điều chỉnh
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      orderAdjMut.mutate({ id: adj.id, decision: "rejected", note: noteMap[adj.id] ?? "" })
                    }
                    className="rounded-lg bg-red-600 text-white px-3 py-1.5 text-xs font-medium"
                  >
                    Từ chối
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      )}
    </div>
  );
}
