import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CalendarClock,
  CheckCircle2,
  Edit3,
  Eye,
  FileDown,
  History,
  Link2,
  MessageSquarePlus,
  Paperclip,
} from "lucide-react";

import { fetchBuyerActivities } from "@/modules/01-buyer/api";
import {
  INTERACTION_QUALITY_LABELS,
  INTERACTION_TYPE_LABELS,
  type InteractionQuality,
  type InteractionType,
} from "@/modules/01-buyer/types";
import {
  completeOpportunityNextAction,
  createNegotiationNote,
  createOpportunityActivity,
  createOpportunityNextAction,
  downloadAttachmentBlob,
  editBuyerActivity,
  fetchActivityEditHistory,
  fetchNegotiationNotes,
  fetchOpportunityNextActions,
  fetchTimeline,
  linkExistingActivity,
  requestActivityAdjustment,
  rescheduleOpportunityNextAction,
  uploadAttachment,
} from "@/modules/02-opportunity/api";
import {
  NEGOTIATION_TOPIC_LABELS,
  OPP_NEXT_ACTION_STATUS_LABELS,
  type ActivityEditHistoryItem,
  type NegotiationTopic,
  type Opportunity,
  type OpportunityPriority,
} from "@/modules/02-opportunity/types";
import { ApiClientError } from "@/shared/api/client";
import {
  FilePreviewModal,
  type FilePreviewTarget,
} from "@/shared/components/FilePreviewModal";

interface Props {
  opp: Opportunity;
  canEdit: boolean;
  isDeptManager: boolean;
  onNotify: (b: { type: "ok" | "err"; text: string }) => void;
}

const OPP_INTERACTION_TYPES: InteractionType[] = [
  "email",
  "whatsapp",
  "phone_call",
  "online_meeting",
  "physical_meeting",
  "quotation_follow_up",
  "negotiation",
  "other",
];

export function OpportunityTimelineTab({ opp, canEdit, isDeptManager, onNotify }: Props) {
  const queryClient = useQueryClient();
  const [kindFilter, setKindFilter] = useState("");
  const [previewTarget, setPreviewTarget] = useState<FilePreviewTarget | null>(null);

  // Log Activity form
  const [intType, setIntType] = useState<InteractionType>("whatsapp");
  const [intQuality, setIntQuality] = useState<InteractionQuality>("ordinary");
  const [unanswered, setUnanswered] = useState(false);
  const [actSummary, setActSummary] = useState("");
  const [actResult, setActResult] = useState("");
  const [inlineNaDesc, setInlineNaDesc] = useState("");
  const [inlineNaDue, setInlineNaDue] = useState("");
  const [attachFile, setAttachFile] = useState<File | null>(null);

  // Link existing Buyer Activity (e.g. Outlook email)
  const [linkActId, setLinkActId] = useState("");

  // Edit Activity, Request Adjustment & History modal state
  const [editActId, setEditActId] = useState<string | null>(null);
  const [editActSummary, setEditActSummary] = useState("");
  const [editActResult, setEditActResult] = useState("");
  const [editActReason, setEditActReason] = useState("");
  const [adjActId, setAdjActId] = useState<string | null>(null);
  const [adjNote, setAdjNote] = useState("");
  const [historyItems, setHistoryItems] = useState<ActivityEditHistoryItem[] | null>(null);

  // Negotiation note form
  const [negTopic, setNegTopic] = useState<NegotiationTopic>("selling_price");
  const [negSummary, setNegSummary] = useState("");
  const [negPrev, setNegPrev] = useState("");
  const [negNext, setNegNext] = useState("");

  // Next Action create & action forms
  const [naDesc, setNaDesc] = useState("");
  const [naDue, setNaDue] = useState("");
  const [naPriority, setNaPriority] = useState<OpportunityPriority>("B");
  const [naCompleteMap, setNaCompleteMap] = useState<Record<string, string>>({});
  const [naReschedDate, setNaReschedDate] = useState<Record<string, string>>({});
  const [naReschedReason, setNaReschedReason] = useState<Record<string, string>>({});

  const timelineQuery = useQuery({
    queryKey: ["opp-timeline", opp.id, kindFilter],
    queryFn: () => fetchTimeline(opp.id, kindFilter || undefined),
  });
  const negQuery = useQuery({
    queryKey: ["opp-negotiations", opp.id],
    queryFn: () => fetchNegotiationNotes(opp.id),
  });
  const naQuery = useQuery({
    queryKey: ["opp-next-actions", opp.id],
    queryFn: () => fetchOpportunityNextActions(opp.id),
  });
  const buyerActsQuery = useQuery({
    queryKey: ["buyer-activities-linkable", opp.buyer_id],
    queryFn: () => fetchBuyerActivities(opp.buyer_id),
    enabled: canEdit,
  });

  function refresh() {
    void queryClient.invalidateQueries({ queryKey: ["opp-timeline", opp.id] });
    void queryClient.invalidateQueries({ queryKey: ["opp-negotiations", opp.id] });
    void queryClient.invalidateQueries({ queryKey: ["opp-next-actions", opp.id] });
    void queryClient.invalidateQueries({ queryKey: ["opportunity", opp.id] });
  }

  const logActMut = useMutation({
    mutationFn: async () => {
      const res = await createOpportunityActivity(opp.id, {
        interaction_type: intType,
        interaction_quality: intQuality,
        is_unanswered_outreach: unanswered,
        summary: actSummary.trim(),
        result: actResult.trim() || null,
        next_action_description: inlineNaDesc.trim() || null,
        next_action_due_date: inlineNaDue || null,
      });
      if (attachFile && res.activity_id) {
        await uploadAttachment({
          module_name: "01-buyer",
          entity_type: "buyer_activity",
          entity_id: res.activity_id,
          department_id: opp.department_id,
          file: attachFile,
        });
      }
      return res;
    },
    onSuccess: () => {
      setActSummary("");
      setActResult("");
      setInlineNaDesc("");
      setInlineNaDue("");
      setAttachFile(null);
      onNotify({ type: "ok", text: "Đã ghi nhận tương tác vào Timeline thống nhất (ghi nhận 1 lần)." });
      refresh();
    },
    onError: (e) =>
      onNotify({ type: "err", text: e instanceof ApiClientError ? e.message : "Ghi nhận tương tác thất bại." }),
  });

  const linkActMut = useMutation({
    mutationFn: () => linkExistingActivity(opp.id, linkActId),
    onSuccess: () => {
      setLinkActId("");
      onNotify({ type: "ok", text: "Đã liên kết thư / tương tác sẵn có vào Cơ hội (không nhân bản)." });
      refresh();
    },
    onError: (e) =>
      onNotify({ type: "err", text: e instanceof ApiClientError ? e.message : "Liên kết thất bại." }),
  });

  const editActMut = useMutation({
    mutationFn: () =>
      editBuyerActivity(editActId!, {
        summary: editActSummary.trim() || undefined,
        result: editActResult.trim() || undefined,
        edit_reason: editActReason.trim(),
      }),
    onSuccess: () => {
      setEditActId(null);
      setEditActReason("");
      onNotify({ type: "ok", text: "Đã chỉnh sửa nội dung tương tác và lưu lịch sử cũ/mới." });
      refresh();
    },
    onError: (e) =>
      onNotify({ type: "err", text: e instanceof ApiClientError ? e.message : "Chỉnh sửa thất bại." }),
  });

  const reqAdjMut = useMutation({
    mutationFn: (p: { actId: string; note: string }) =>
      requestActivityAdjustment(p.actId, p.note.trim()),
    onSuccess: () => {
      setAdjActId(null);
      setAdjNote("");
      onNotify({ type: "ok", text: "Đã gửi yêu cầu bổ sung nội dung tương tác cho nhân viên." });
      refresh();
    },
    onError: (e) =>
      onNotify({
        type: "err",
        text: e instanceof ApiClientError ? e.message : "Gửi yêu cầu bổ sung thất bại.",
      }),
  });

  const negMut = useMutation({
    mutationFn: () =>
      createNegotiationNote(opp.id, {
        topic: negTopic,
        summary: negSummary.trim(),
        previous_terms: negPrev.trim() || null,
        agreed_or_proposed_terms: negNext.trim() || null,
      }),
    onSuccess: () => {
      setNegSummary("");
      setNegPrev("");
      setNegNext("");
      onNotify({ type: "ok", text: "Đã ghi nhận nội dung đàm phán." });
      refresh();
    },
    onError: (e) =>
      onNotify({ type: "err", text: e instanceof ApiClientError ? e.message : "Lưu đàm phán thất bại." }),
  });

  const createNaMut = useMutation({
    mutationFn: () =>
      createOpportunityNextAction(opp.id, {
        action_description: naDesc.trim(),
        due_date: naDue,
        priority: naPriority,
      }),
    onSuccess: () => {
      setNaDesc("");
      setNaDue("");
      onNotify({ type: "ok", text: "Đã tạo Next Action mới." });
      refresh();
    },
    onError: (e) =>
      onNotify({ type: "err", text: e instanceof ApiClientError ? e.message : "Tạo Next Action thất bại." }),
  });

  const completeNaMut = useMutation({
    mutationFn: (p: { id: string; result: string }) =>
      completeOpportunityNextAction(p.id, p.result.trim()),
    onSuccess: (_data, vars) => {
      setNaCompleteMap((prev) => {
        const next = { ...prev };
        delete next[vars.id];
        return next;
      });
      onNotify({ type: "ok", text: "Đã hoàn thành Next Action." });
      refresh();
    },
    onError: (e) =>
      onNotify({ type: "err", text: e instanceof ApiClientError ? e.message : "Hoàn thành thất bại." }),
  });

  const reschedNaMut = useMutation({
    mutationFn: (p: { id: string; date: string; reason: string }) =>
      rescheduleOpportunityNextAction(p.id, p.date, p.reason),
    onSuccess: () => {
      onNotify({ type: "ok", text: "Đã dời lịch Next Action và lưu lý do." });
      refresh();
    },
    onError: (e) =>
      onNotify({ type: "err", text: e instanceof ApiClientError ? e.message : "Dời lịch thất bại." }),
  });

  async function handleDownloadAtt(id: string, fileName: string) {
    try {
      const blob = await downloadAttachmentBlob(id);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = fileName;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      onNotify({ type: "err", text: e instanceof ApiClientError ? e.message : "Tải tệp đính kèm thất bại." });
    }
  }

  async function handleViewHistory(actId: string) {
    try {
      const items = await fetchActivityEditHistory(actId);
      setHistoryItems(items);
    } catch (e) {
      onNotify({ type: "err", text: e instanceof ApiClientError ? e.message : "Tải lịch sử chỉnh sửa thất bại." });
    }
  }

  function handleLogSubmit(e: FormEvent) {
    e.preventDefault();
    logActMut.mutate();
  }

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
      {/* Left 7 cols: Log Activity + Unified Timeline */}
      <div className="lg:col-span-7 space-y-4">
        {canEdit && (
          <form onSubmit={handleLogSubmit} className="bg-white rounded-xl border border-slate-200 p-4 space-y-2.5 text-xs">
            <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-1.5">
              <MessageSquarePlus className="h-4 w-4 text-brand-600" />
              Ghi nhận tương tác mới (8 loại · hỗ trợ WhatsApp & tệp đính kèm)
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              <select
                name="opportunity_timeline_tab_int_type_1"
                value={intType}
                onChange={(e) => setIntType(e.target.value as InteractionType)}
                className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5"
              >
                {OPP_INTERACTION_TYPES.map((t) => (
                  <option key={t} value={t}>
                    {INTERACTION_TYPE_LABELS[t]}
                  </option>
                ))}
              </select>
              <select
                name="opportunity_timeline_tab_int_quality_2"
                value={intQuality}
                onChange={(e) => setIntQuality(e.target.value as InteractionQuality)}
                className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5"
              >
                <option value="ordinary">{INTERACTION_QUALITY_LABELS.ordinary}</option>
                <option value="substantive">{INTERACTION_QUALITY_LABELS.substantive}</option>
              </select>
            </div>
            <label className="inline-flex items-center gap-1.5 text-slate-700">
              <input
                name="opportunity_timeline_tab_unanswered_3"
                type="checkbox"
                checked={unanswered}
                onChange={(e) => setUnanswered(e.target.checked)}
              />
              Liên hệ một chiều chưa có phản hồi (không được tính là tương tác thực chất)
            </label>
            <textarea
              name="opportunity_timeline_tab_act_summary_4"
              required
              rows={2}
              value={actSummary}
              onChange={(e) => setActSummary(e.target.value)}
              placeholder="Nội dung trao đổi với khách hàng *"
              className="w-full rounded-lg border border-slate-300 px-3 py-1.5"
            />
            <input
              name="opportunity_timeline_tab_act_result_5"
              value={actResult}
              onChange={(e) => setActResult(e.target.value)}
              placeholder="Kết quả / Phản hồi của khách hàng"
              className="w-full rounded-lg border border-slate-300 px-3 py-1.5"
            />
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              <input
                name="opportunity_timeline_tab_inline_na_desc_6"
                value={inlineNaDesc}
                onChange={(e) => setInlineNaDesc(e.target.value)}
                placeholder="Next Action kèm theo (tùy chọn)"
                className="rounded-lg border border-slate-300 px-2.5 py-1.5"
              />
              <input
                name="opportunity_timeline_tab_inline_na_due_7"
                type="date"
                value={inlineNaDue}
                onChange={(e) => setInlineNaDue(e.target.value)}
                className="rounded-lg border border-slate-300 px-2.5 py-1.5"
              />
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
              <label className="inline-flex items-center gap-1.5 text-slate-600 cursor-pointer">
                <Paperclip className="h-3.5 w-3.5" />
                <span>{attachFile ? attachFile.name : "Đính kèm tệp (PDF/Excel/Word/Ảnh ≤ 15MB)"}</span>
                <input
                  name="opportunity_timeline_tab_input_8"
                  type="file"
                  className="hidden"
                  onChange={(e) => setAttachFile(e.target.files?.[0] ?? null)}
                />
              </label>
              <button
                type="submit"
                disabled={logActMut.isPending}
                className="rounded-lg bg-brand-600 hover:bg-brand-700 text-white px-3.5 py-1.5 font-medium"
              >
                Ghi nhận tương tác
              </button>
            </div>
          </form>
        )}

        {/* Link existing Outlook / Buyer Activity */}
        {canEdit && (buyerActsQuery.data ?? []).length > 0 && (
          <div className="bg-white rounded-xl border border-slate-200 p-3 flex flex-wrap items-center gap-2 text-xs">
            <Link2 className="h-4 w-4 text-brand-600 shrink-0" />
            <select
              name="opportunity_timeline_tab_link_act_id_9"
              value={linkActId}
              onChange={(e) => setLinkActId(e.target.value)}
              className="flex-1 min-w-[200px] rounded-lg border border-slate-300 bg-white px-2.5 py-1.5"
            >
              <option value="">-- Gắn tương tác sẵn có của khách hàng vào Cơ hội --</option>
              {(buyerActsQuery.data ?? []).map((a) => (
                <option key={a.id} value={a.id}>
                  [{INTERACTION_TYPE_LABELS[a.interaction_type]}] {a.email_subject || a.summary.slice(0, 60)}
                </option>
              ))}
            </select>
            <button
              type="button"
              disabled={!linkActId || linkActMut.isPending}
              onClick={() => linkActMut.mutate()}
              className="rounded-lg bg-slate-800 disabled:opacity-50 text-white px-3 py-1.5 font-medium"
            >
              Gắn vào Cơ hội
            </button>
          </div>
        )}

        {/* Unified Timeline Feed */}
        <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-slate-900">
              Dòng thời gian thống nhất (Timeline)
            </h3>
            <select
              name="opportunity_timeline_tab_kind_filter_10"
              value={kindFilter}
              onChange={(e) => setKindFilter(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs"
            >
              <option value="">Tất cả sự kiện</option>
              <option value="activity">Tương tác (Email / WhatsApp / Họp)</option>
              <option value="quotation">Báo giá</option>
              <option value="negotiation">Đàm phán</option>
              <option value="stage_change">Chuyển giai đoạn Pipeline</option>
              <option value="profit_version">Phiên bản lợi nhuận</option>
              <option value="next_action">Next Action</option>
            </select>
          </div>

          {editActId && (
            <div className="rounded-lg bg-amber-50 border border-amber-200 p-3 space-y-2 text-xs">
              <p className="font-semibold text-amber-900">Chỉnh sửa tương tác (bảo toàn lịch sử cũ/mới, cấm xóa cứng)</p>
              <textarea
                name="opportunity_timeline_tab_edit_act_summary_11"
                rows={2}
                value={editActSummary}
                onChange={(e) => setEditActSummary(e.target.value)}
                className="w-full rounded border border-amber-300 bg-white px-2.5 py-1"
              />
              <input
                name="opportunity_timeline_tab_edit_act_result_12"
                value={editActResult}
                onChange={(e) => setEditActResult(e.target.value)}
                placeholder="Kết quả mới"
                className="w-full rounded border border-amber-300 bg-white px-2.5 py-1"
              />
              <input
                name="opportunity_timeline_tab_edit_act_reason_13"
                value={editActReason}
                onChange={(e) => setEditActReason(e.target.value)}
                placeholder="Lý do chỉnh sửa bắt buộc *"
                className="w-full rounded border border-amber-300 bg-white px-2.5 py-1"
              />
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={!editActReason.trim()}
                  onClick={() => editActMut.mutate()}
                  className="rounded bg-amber-600 text-white px-3 py-1 font-medium"
                >
                  Lưu chỉnh sửa
                </button>
                <button type="button" onClick={() => setEditActId(null)} className="text-slate-600 px-2">
                  Hủy
                </button>
              </div>
            </div>
          )}

          {historyItems && (
            <div className="rounded-lg bg-slate-50 border border-slate-200 p-3 text-xs space-y-1">
              <div className="flex justify-between">
                <strong className="text-slate-800">Lịch sử chỉnh sửa tương tác ({historyItems.length})</strong>
                <button type="button" onClick={() => setHistoryItems(null)} className="text-slate-500">
                  Đóng
                </button>
              </div>
              {historyItems.length === 0 ? (
                <p className="text-slate-400">Chưa có lần chỉnh sửa nào.</p>
              ) : (
                historyItems.map((h) => (
                  <div key={h.id} className="border-t border-slate-200 pt-1 text-[11px]">
                    <p>
                      <strong>{h.edited_by_name}</strong> ({new Date(h.edited_at).toLocaleString("vi-VN")}) — Lý do:{" "}
                      {h.edit_reason}
                    </p>
                    <p className="text-slate-500">Trước: {String(h.previous_payload.summary ?? "—")}</p>
                    <p className="text-slate-800">Sau: {String(h.new_payload.summary ?? "—")}</p>
                  </div>
                ))
              )}
            </div>
          )}

          <div className="space-y-2.5">
            {(timelineQuery.data ?? []).length === 0 ? (
              <p className="text-xs text-slate-400 py-6 text-center">Chưa có sự kiện nào trên dòng thời gian.</p>
            ) : (
              (timelineQuery.data ?? []).map((ev) => {
                const atts = (ev.details.attachments ?? []) as Array<{
                  id: string;
                  file_name: string;
                }>;
                return (
                  <div key={`${ev.kind}-${ev.id}`} className="rounded-lg border border-slate-200 p-3 text-xs space-y-1">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-slate-900">
                        {ev.kind === "negotiation" && ev.sub_type in NEGOTIATION_TOPIC_LABELS
                          ? `Đàm phán (${NEGOTIATION_TOPIC_LABELS[ev.sub_type as NegotiationTopic]})`
                          : ev.title}
                      </span>
                      <span className="text-[11px] text-slate-400 tabular-nums">
                        {new Date(ev.occurred_at).toLocaleString("vi-VN")}
                      </span>
                    </div>
                    <p className="text-slate-700">{ev.summary}</p>
                    {Boolean(ev.details.result) && (
                      <p className="text-emerald-800 text-[11px]">Kết quả: {String(ev.details.result)}</p>
                    )}
                    {Boolean(ev.details.adjustment_requested) && (
                      <p className="text-amber-800 bg-amber-50 px-2 py-0.5 rounded text-[11px]">
                        Trưởng phòng yêu cầu bổ sung: {String(ev.details.adjustment_request_note ?? "")}
                      </p>
                    )}
                    {atts.length > 0 && (
                      <div className="flex flex-wrap gap-1.5 pt-1">
                        {atts.map((a) => (
                          <div
                            key={a.id}
                            className="inline-flex items-center rounded-lg border border-slate-200 bg-slate-50 overflow-hidden text-[11px]"
                          >
                            <button
                              type="button"
                              onClick={() =>
                                setPreviewTarget({
                                  fileName: a.file_name,
                                  loadBlob: () => downloadAttachmentBlob(a.id),
                                })
                              }
                              title="Xem trước tệp đính kèm"
                              className="inline-flex items-center gap-1 px-2 py-0.5 text-brand-700 hover:bg-brand-50 font-medium"
                            >
                              <Eye className="h-3 w-3" /> {a.file_name}
                            </button>
                            <button
                              type="button"
                              onClick={() => handleDownloadAtt(a.id, a.file_name)}
                              title="Tải tệp về máy"
                              aria-label={`Tải ${a.file_name}`}
                              className="px-1.5 py-0.5 text-slate-500 hover:bg-slate-200 hover:text-slate-800 border-l border-slate-200"
                            >
                              <FileDown className="h-3 w-3" />
                            </button>
                          </div>
                        ))}
                      </div>
                    )}
                    {ev.kind === "activity" && (
                      <div className="flex flex-wrap items-center gap-3 pt-1 text-[11px]">
                        {canEdit && (
                          <button
                            type="button"
                            onClick={() => {
                              setEditActId(ev.id);
                              setEditActSummary(ev.summary);
                              setEditActResult(String(ev.details.result ?? ""));
                            }}
                            className="text-brand-600 hover:underline inline-flex items-center gap-0.5"
                          >
                            <Edit3 className="h-3 w-3" /> Sửa
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => handleViewHistory(ev.id)}
                          className="text-slate-600 hover:underline inline-flex items-center gap-0.5"
                        >
                          <History className="h-3 w-3" /> Lịch sử sửa
                        </button>
                        {isDeptManager && (
                          <button
                            type="button"
                            onClick={() => {
                              setAdjActId(ev.id);
                              setAdjNote(String(ev.details.adjustment_request_note ?? ""));
                            }}
                            className="text-amber-700 hover:underline"
                          >
                            Yêu cầu bổ sung
                          </button>
                        )}
                      </div>
                    )}
                    {ev.kind === "activity" && isDeptManager && adjActId === ev.id && (
                      <div className="mt-2 rounded-lg bg-amber-50 border border-amber-200 p-2.5 space-y-2 text-xs">
                        <p className="font-semibold text-amber-900">
                          Nhập nội dung yêu cầu nhân viên điều chỉnh / bổ sung *
                        </p>
                        <textarea
                          name="opportunity_timeline_tab_adj_note_14"
                          rows={2}
                          value={adjNote}
                          onChange={(e) => setAdjNote(e.target.value)}
                          placeholder="Ghi rõ điểm sai lệch hoặc thông tin cần nhân viên bổ sung (tối thiểu 3 ký tự)..."
                          className="w-full rounded border border-amber-300 bg-white px-2.5 py-1.5 text-xs"
                        />
                        <div className="flex gap-2">
                          <button
                            type="button"
                            disabled={reqAdjMut.isPending || adjNote.trim().length < 3}
                            onClick={() => {
                              const trimmed = adjNote.trim();
                              if (trimmed.length < 3) {
                                onNotify({
                                  type: "err",
                                  text: "Vui lòng nhập nội dung yêu cầu điều chỉnh (tối thiểu 3 ký tự).",
                                });
                                return;
                              }
                              reqAdjMut.mutate({ actId: ev.id, note: trimmed });
                            }}
                            className="rounded bg-amber-600 hover:bg-amber-700 disabled:opacity-50 text-white px-3 py-1 font-medium"
                          >
                            {reqAdjMut.isPending ? "Đang gửi..." : "Gửi yêu cầu"}
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setAdjActId(null);
                              setAdjNote("");
                            }}
                            className="text-slate-600 px-2"
                          >
                            Hủy
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </div>
        </div>
      </div>

      {/* Right 5 cols: Next Actions + Negotiation Notes */}
      <div className="lg:col-span-5 space-y-4">
        <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-3 text-xs">
          <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-1.5">
            <CalendarClock className="h-4 w-4 text-brand-600" />
            Next Action (Việc cần làm tiếp theo)
          </h3>
          {canEdit && (
            <div className="space-y-2 rounded-lg bg-slate-50 border border-slate-200 p-3">
              <input
                name="opportunity_timeline_tab_na_desc_15"
                value={naDesc}
                onChange={(e) => setNaDesc(e.target.value)}
                placeholder="Nội dung hành động tiếp theo *"
                className="w-full rounded border border-slate-300 bg-white px-2.5 py-1.5"
              />
              <div className="flex gap-2">
                <input
                  name="opportunity_timeline_tab_na_due_16"
                  type="date"
                  value={naDue}
                  onChange={(e) => setNaDue(e.target.value)}
                  className="flex-1 rounded border border-slate-300 bg-white px-2 py-1.5"
                />
                <select
                  name="opportunity_timeline_tab_na_priority_17"
                  value={naPriority}
                  onChange={(e) => setNaPriority(e.target.value as OpportunityPriority)}
                  className="rounded border border-slate-300 bg-white px-2 py-1.5"
                >
                  <option value="A">Ưu tiên A</option>
                  <option value="B">Ưu tiên B</option>
                  <option value="C">Ưu tiên C</option>
                </select>
                <button
                  type="button"
                  disabled={!naDesc.trim() || !naDue}
                  onClick={() => createNaMut.mutate()}
                  className="rounded bg-brand-600 disabled:opacity-50 text-white px-3 py-1.5 font-medium"
                >
                  Thêm
                </button>
              </div>
            </div>
          )}

          <div className="space-y-2">
            {(naQuery.data ?? []).map((na) => (
              <div
                key={na.id}
                className={`rounded-lg border p-2.5 space-y-1.5 ${
                  na.is_overdue ? "border-red-200 bg-red-50/40" : "border-slate-200"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-slate-900">{na.action_description}</span>
                  <span className="text-[10px] font-bold rounded px-1.5 py-0.5 bg-slate-100">
                    {na.due_date}
                  </span>
                </div>
                <p className="text-[11px] text-slate-500">
                  Trạng thái:{" "}
                  <strong>
                    {OPP_NEXT_ACTION_STATUS_LABELS[na.display_status] ?? na.display_status}
                  </strong>{" "}
                  · Dời lịch: {na.reschedule_count} lần
                </p>
                {na.result && <p className="text-[11px] text-emerald-700">Kết quả: {na.result}</p>}
                {canEdit && (na.status === "not_started" || na.status === "in_progress") && (
                  <div className="space-y-1.5 pt-1">
                    <div className="flex gap-1.5">
                      <input
                        name="opportunity_timeline_tab_na_complete_map_18"
                        value={naCompleteMap[na.id] ?? ""}
                        onChange={(e) =>
                          setNaCompleteMap((prev) => ({ ...prev, [na.id]: e.target.value }))
                        }
                        placeholder="Kết quả hoàn thành (bắt buộc) *"
                        className="flex-1 rounded border border-slate-300 px-2 py-1 text-[11px]"
                      />
                      <button
                        type="button"
                        disabled={
                          completeNaMut.isPending ||
                          (naCompleteMap[na.id] ?? "").trim().length < 2
                        }
                        onClick={() => {
                          const trimmed = (naCompleteMap[na.id] ?? "").trim();
                          if (trimmed.length < 2) {
                            onNotify({
                              type: "err",
                              text: "Bắt buộc nhập kết quả thực hiện Next Action (tối thiểu 2 ký tự).",
                            });
                            return;
                          }
                          completeNaMut.mutate({ id: na.id, result: trimmed });
                        }}
                        className="inline-flex items-center gap-0.5 rounded bg-emerald-600 hover:bg-emerald-700 disabled:opacity-40 disabled:cursor-not-allowed text-white px-2 py-1 text-[11px]"
                      >
                        <CheckCircle2 className="h-3 w-3" /> Xong
                      </button>
                    </div>
                    <div className="flex gap-1.5">
                      <input
                        name="opportunity_timeline_tab_na_resched_date_19"
                        type="date"
                        value={naReschedDate[na.id] ?? ""}
                        onChange={(e) =>
                          setNaReschedDate((prev) => ({ ...prev, [na.id]: e.target.value }))
                        }
                        className="rounded border border-slate-300 px-1.5 py-1 text-[11px]"
                      />
                      <input
                        name="opportunity_timeline_tab_na_resched_reason_20"
                        value={naReschedReason[na.id] ?? ""}
                        onChange={(e) =>
                          setNaReschedReason((prev) => ({ ...prev, [na.id]: e.target.value }))
                        }
                        placeholder="Lý do dời lịch..."
                        className="flex-1 rounded border border-slate-300 px-2 py-1 text-[11px]"
                      />
                      <button
                        type="button"
                        disabled={!naReschedDate[na.id] || !(naReschedReason[na.id] ?? "").trim()}
                        onClick={() =>
                          reschedNaMut.mutate({
                            id: na.id,
                            date: naReschedDate[na.id],
                            reason: naReschedReason[na.id],
                          })
                        }
                        className="rounded border border-slate-300 px-2 py-1 text-[11px]"
                      >
                        Dời lịch
                      </button>
                    </div>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>

        {/* Negotiation Notes */}
        <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-3 text-xs">
          <h3 className="text-sm font-semibold text-slate-900">Ghi nhận Đàm phán thương mại</h3>
          {canEdit && (
            <div className="space-y-2 rounded-lg bg-slate-50 border border-slate-200 p-3">
              <select
                name="opportunity_timeline_tab_neg_topic_21"
                value={negTopic}
                onChange={(e) => setNegTopic(e.target.value as NegotiationTopic)}
                className="w-full rounded border border-slate-300 bg-white px-2.5 py-1.5"
              >
                {(Object.keys(NEGOTIATION_TOPIC_LABELS) as NegotiationTopic[]).map((k) => (
                  <option key={k} value={k}>
                    {NEGOTIATION_TOPIC_LABELS[k]}
                  </option>
                ))}
              </select>
              <textarea
                name="opportunity_timeline_tab_neg_summary_22"
                rows={2}
                value={negSummary}
                onChange={(e) => setNegSummary(e.target.value)}
                placeholder="Nội dung đàm phán chính *"
                className="w-full rounded border border-slate-300 bg-white px-2.5 py-1.5"
              />
              <div className="grid grid-cols-2 gap-1.5">
                <input
                  name="opportunity_timeline_tab_neg_prev_23"
                  value={negPrev}
                  onChange={(e) => setNegPrev(e.target.value)}
                  placeholder="Điều khoản trước"
                  className="rounded border border-slate-300 bg-white px-2 py-1"
                />
                <input
                  name="opportunity_timeline_tab_neg_next_24"
                  value={negNext}
                  onChange={(e) => setNegNext(e.target.value)}
                  placeholder="Đề xuất / Thống nhất"
                  className="rounded border border-slate-300 bg-white px-2 py-1"
                />
              </div>
              <button
                type="button"
                disabled={!negSummary.trim()}
                onClick={() => negMut.mutate()}
                className="rounded bg-brand-600 disabled:opacity-50 text-white px-3 py-1.5 font-medium"
              >
                Lưu ghi nhận đàm phán
              </button>
            </div>
          )}
          <div className="space-y-2">
            {(negQuery.data ?? []).map((n) => (
              <div key={n.id} className="rounded-lg border border-slate-200 p-2.5 space-y-1">
                <span className="rounded bg-indigo-50 text-indigo-700 px-1.5 py-0.5 text-[10px] font-semibold">
                  {NEGOTIATION_TOPIC_LABELS[n.topic] ?? n.topic}
                </span>
                <p className="text-slate-800">{n.summary}</p>
                {(n.previous_terms || n.agreed_or_proposed_terms) && (
                  <p className="text-[11px] text-slate-500">
                    {n.previous_terms || "—"} → <strong>{n.agreed_or_proposed_terms || "—"}</strong>
                  </p>
                )}
              </div>
            ))}
          </div>
        </div>
      </div>

      <FilePreviewModal
        target={previewTarget}
        onClose={() => setPreviewTarget(null)}
      />
    </div>
  );
}
