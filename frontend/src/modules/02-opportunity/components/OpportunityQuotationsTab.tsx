import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Eye, FileDown, Plus, Send, ShieldCheck } from "lucide-react";

import {
  createQuotation,
  downloadQuotationPdfBlob,
  fetchOpportunityQuotations,
  markQuotationSent,
  submitQuotation,
} from "@/modules/02-opportunity/api";
import {
  QUOTATION_APPROVAL_ACTION_LABELS,
  QUOTATION_STATUS_BADGE_CLASSES,
  QUOTATION_STATUS_LABELS,
  type Opportunity,
} from "@/modules/02-opportunity/types";
import { ApiClientError } from "@/shared/api/client";
import {
  FilePreviewModal,
  type FilePreviewTarget,
} from "@/shared/components/FilePreviewModal";
import { ROLE_LABELS, type UserRole } from "@/shared/types/api";
import { formatNumberVi } from "@/shared/utils/format";

interface Props {
  opp: Opportunity;
  canEdit: boolean;
  onNotify: (b: { type: "ok" | "err"; text: string }) => void;
}

export function OpportunityQuotationsTab({ opp, canEdit, onNotify }: Props) {
  const queryClient = useQueryClient();
  const [incoterms, setIncoterms] = useState(opp.incoterms ?? "FOB");
  const [paymentTerms, setPaymentTerms] = useState(opp.payment_terms ?? "30% T/T Deposit, 70% against B/L");
  const [deliveryTime, setDeliveryTime] = useState(opp.expected_delivery_time ?? "Within 21 days");
  const [validityDate, setValidityDate] = useState("");
  const [note, setNote] = useState("");
  const [previewTarget, setPreviewTarget] = useState<FilePreviewTarget | null>(null);

  const quotsQuery = useQuery({
    queryKey: ["opp-quotations", opp.id],
    queryFn: () => fetchOpportunityQuotations(opp.id),
  });

  const createMut = useMutation({
    mutationFn: () =>
      createQuotation(opp.id, {
        incoterms: incoterms.trim() || null,
        payment_terms: paymentTerms.trim() || null,
        delivery_time: deliveryTime.trim() || null,
        validity_date: validityDate || null,
        commercial_terms_note: note.trim() || null,
      }),
    onSuccess: (q) => {
      setNote("");
      onNotify({ type: "ok", text: `Đã lập phiên bản Báo giá nháp ${q.quotation_code} (v${q.version_no}).` });
      void queryClient.invalidateQueries({ queryKey: ["opp-quotations", opp.id] });
    },
    onError: (e) =>
      onNotify({ type: "err", text: e instanceof ApiClientError ? e.message : "Tạo báo giá thất bại." }),
  });

  const submitMut = useMutation({
    mutationFn: (qId: string) => submitQuotation(qId, "Trình phê duyệt báo giá trước khi gửi khách hàng"),
    onSuccess: (q) => {
      onNotify({
        type: "ok",
        text: `Đã trình phê duyệt ${q.quotation_code} — trạng thái: ${QUOTATION_STATUS_LABELS[q.approval_status]}.`,
      });
      void queryClient.invalidateQueries({ queryKey: ["opp-quotations", opp.id] });
    },
    onError: (e) =>
      onNotify({ type: "err", text: e instanceof ApiClientError ? e.message : "Trình duyệt thất bại." }),
  });

  const markSentMut = useMutation({
    mutationFn: (p: { qId: string; channel: "outlook_email" | "whatsapp" | "other" }) =>
      markQuotationSent(p.qId, p.channel, "Đã gửi báo giá đã duyệt cho khách hàng"),
    onSuccess: (q) => {
      onNotify({ type: "ok", text: `Đã ghi nhận gửi báo giá ${q.quotation_code} cho khách hàng.` });
      void queryClient.invalidateQueries({ queryKey: ["opp-quotations", opp.id] });
      void queryClient.invalidateQueries({ queryKey: ["opportunity", opp.id] });
    },
    onError: (e) =>
      onNotify({ type: "err", text: e instanceof ApiClientError ? e.message : "Ghi nhận gửi thất bại." }),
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
      onNotify({ type: "err", text: e instanceof ApiClientError ? e.message : "Tải PDF báo giá thất bại." });
    }
  }

  return (
    <div className="space-y-4">
      {canEdit && (
        <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-3 text-xs">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">
              Lập phiên bản Báo giá mới (tự động kế thừa danh sách sản phẩm hiện tại)
            </h3>
            <p className="text-[11px] text-slate-500">
              Mọi báo giá đều lưu theo phiên bản bất biến và <strong>bắt buộc được phê duyệt</strong> trước khi gửi cho khách hàng. Thay đổi thương mại phải lập phiên bản mới và duyệt lại.
            </p>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-4 gap-2">
            <input
              id="quot-incoterms"
              name="incoterms"
              aria-label="Incoterms"
              value={incoterms}
              onChange={(e) => setIncoterms(e.target.value)}
              placeholder="Incoterms (FOB, CIF...)"
              className="rounded-lg border border-slate-300 px-2.5 py-1.5"
            />
            <input
              id="quot-payment-terms"
              name="payment_terms"
              aria-label="Điều khoản thanh toán"
              value={paymentTerms}
              onChange={(e) => setPaymentTerms(e.target.value)}
              placeholder="Điều khoản thanh toán"
              className="rounded-lg border border-slate-300 px-2.5 py-1.5"
            />
            <input
              id="quot-delivery-time"
              name="delivery_time"
              aria-label="Thời gian giao hàng"
              value={deliveryTime}
              onChange={(e) => setDeliveryTime(e.target.value)}
              placeholder="Thời gian giao hàng"
              className="rounded-lg border border-slate-300 px-2.5 py-1.5"
            />
            <input
              id="quot-validity-date"
              name="validity_date"
              aria-label="Hiệu lực báo giá đến ngày"
              type="date"
              value={validityDate}
              onChange={(e) => setValidityDate(e.target.value)}
              className="rounded-lg border border-slate-300 px-2.5 py-1.5"
            />
          </div>
          <div className="flex flex-wrap gap-2">
            <input
              id="quot-commercial-note"
              name="commercial_terms_note"
              aria-label="Ghi chú điều khoản thương mại"
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="Ghi chú điều khoản thương mại..."
              className="flex-1 min-w-[200px] rounded-lg border border-slate-300 px-2.5 py-1.5"
            />
            <button
              type="button"
              disabled={createMut.isPending}
              onClick={() => createMut.mutate()}
              className="inline-flex items-center gap-1 rounded-lg bg-brand-600 hover:bg-brand-700 text-white px-3.5 py-1.5 font-medium"
            >
              <Plus className="h-3.5 w-3.5" /> Tạo phiên bản Báo giá nháp
            </button>
          </div>
        </div>
      )}

      <div className="space-y-3">
        {(quotsQuery.data ?? []).length === 0 ? (
          <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-xs text-slate-400">
            Chưa có phiên bản báo giá nào cho Cơ hội này.
          </div>
        ) : (
          (quotsQuery.data ?? []).map((q) => (
            <div key={q.id} className="bg-white rounded-xl border border-slate-200 p-4 space-y-2.5 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono font-bold text-slate-900">
                    {q.quotation_code} (v{q.version_no})
                  </span>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                      QUOTATION_STATUS_BADGE_CLASSES[q.approval_status]
                    }`}
                  >
                    {QUOTATION_STATUS_LABELS[q.approval_status]}
                  </span>
                  <span className="text-slate-500">Ngày lập: {q.quotation_date}</span>
                </div>
                <div className="flex flex-wrap items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() =>
                      setPreviewTarget({
                        fileName: `${q.quotation_code}.pdf`,
                        contentType: "application/pdf",
                        loadBlob: () => downloadQuotationPdfBlob(q.id),
                      })
                    }
                    className="inline-flex items-center gap-1 rounded-lg border border-brand-200 bg-brand-50/70 text-brand-700 hover:bg-brand-100/70 px-2.5 py-1 text-[11px] font-medium"
                  >
                    <Eye className="h-3.5 w-3.5" /> Xem trước PDF
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDownloadPdf(q.id, q.quotation_code)}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-2.5 py-1 text-[11px] hover:bg-slate-50"
                  >
                    <FileDown className="h-3.5 w-3.5" /> Tải PDF
                  </button>
                  {canEdit && q.approval_status === "draft" && (
                    <button
                      type="button"
                      disabled={submitMut.isPending}
                      onClick={() => submitMut.mutate(q.id)}
                      className="inline-flex items-center gap-1 rounded bg-brand-600 text-white px-2.5 py-1 text-[11px] font-medium"
                    >
                      <ShieldCheck className="h-3.5 w-3.5" /> Trình phê duyệt
                    </button>
                  )}
                  {canEdit && q.approval_status === "approved" && (
                    <button
                      type="button"
                      disabled={markSentMut.isPending}
                      onClick={() => markSentMut.mutate({ qId: q.id, channel: "outlook_email" })}
                      className="inline-flex items-center gap-1 rounded bg-emerald-600 text-white px-2.5 py-1 text-[11px] font-medium"
                    >
                      <Send className="h-3.5 w-3.5" /> Ghi nhận đã gửi khách
                    </button>
                  )}
                </div>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 bg-slate-50 rounded-lg p-2.5 border border-slate-200">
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
                  <span className="text-slate-500 block">LN dự kiến / Biên LN</span>
                  <strong className="tabular-nums text-indigo-700">
                    {q.estimated_profit_usd ? `${formatNumberVi(q.estimated_profit_usd)} USD` : "—"}
                    {q.estimated_margin_pct ? ` (${q.estimated_margin_pct}%)` : ""}
                  </strong>
                </div>
                <div>
                  <span className="text-slate-500 block">Incoterms / Thanh toán</span>
                  <span>
                    {q.incoterms || "—"} · {q.payment_terms || "—"}
                  </span>
                </div>
              </div>

              {q.escalation_trigger_reason && (
                <p className="text-amber-900 bg-amber-50 border border-amber-200 rounded-lg p-2">
                  <strong>Cảnh báo vượt thẩm quyền:</strong> {q.escalation_trigger_reason}
                </p>
              )}

              {q.approvals.length > 0 && (
                <div className="border-t border-slate-100 pt-2 space-y-1">
                  <p className="text-[11px] font-semibold text-slate-600">Lịch sử phê duyệt:</p>
                  {q.approvals.map((ap) => (
                    <p key={ap.id} className="text-[11px] text-slate-600">
                      • <strong>{QUOTATION_APPROVAL_ACTION_LABELS[ap.action] ?? ap.action}</strong> (
                      {ROLE_LABELS[ap.step_role as UserRole] ?? ap.step_role}) — {ap.actor_name} ·{" "}
                      {new Date(ap.acted_at).toLocaleString("vi-VN")} — {ap.comment || "—"}
                    </p>
                  ))}
                </div>
              )}
            </div>
          ))
        )}
      </div>

      <FilePreviewModal
        target={previewTarget}
        onClose={() => setPreviewTarget(null)}
      />
    </div>
  );
}
