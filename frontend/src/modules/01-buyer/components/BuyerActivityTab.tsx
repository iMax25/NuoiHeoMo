import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CalendarClock,
  CheckCircle2,
  Edit3,
  History,
  MessageSquarePlus,
  Paperclip,
  Sparkles,
  Upload,
  XCircle,
} from "lucide-react";

import {
  adjustActivityQuality,
  cancelNextAction,
  completeNextAction,
  createBuyerActivity,
  createBuyerNextAction,
  downloadAttachmentBlob,
  fetchActivityAttachments,
  fetchBuyerActivities,
  fetchBuyerActivityEditHistory,
  fetchBuyerContacts,
  fetchBuyerNextActions,
  rescheduleNextAction,
  updateBuyerActivity,
  uploadActivityAttachment,
} from "@/modules/01-buyer/api";
import {
  INTERACTION_QUALITY_LABELS,
  INTERACTION_TYPE_LABELS,
  UNIFIED_INTERACTION_TYPES,
  type Buyer,
  type BuyerActivity,
  type InteractionQuality,
  type InteractionType,
} from "@/modules/01-buyer/types";
import { ApiClientError } from "@/shared/api/client";
import { useAuth } from "@/shared/auth/AuthContext";
import {
  FilePreviewModal,
  type FilePreviewTarget,
} from "@/shared/components/FilePreviewModal";
import { useToast } from "@/shared/components/ToastProvider";

interface BuyerActivityTabProps {
  buyer: Buyer;
  canEdit: boolean;
  isDeptManager: boolean;
}

function todayIsoVn(): string {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Ho_Chi_Minh",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date());
}

function toDatetimeLocalValue(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(
    d.getHours()
  )}:${pad(d.getMinutes())}`;
}

function ActivityAttachmentsBar({
  activityId,
  departmentId,
  canEdit,
  onPreview,
  onNotify,
}: {
  activityId: string;
  departmentId: string;
  canEdit: boolean;
  onPreview: (target: FilePreviewTarget) => void;
  onNotify: (msg: { type: "ok" | "err"; text: string }) => void;
}) {
  const queryClient = useQueryClient();
  const attachmentsQuery = useQuery({
    queryKey: ["attachments", "buyer_activity", activityId],
    queryFn: () => fetchActivityAttachments(activityId),
    staleTime: 30_000,
  });

  const uploadMutation = useMutation({
    mutationFn: (file: File) =>
      uploadActivityAttachment(activityId, departmentId, file),
    onSuccess: () => {
      onNotify({ type: "ok", text: "Đã đính kèm tệp vào hoạt động chăm sóc." });
      void queryClient.invalidateQueries({
        queryKey: ["attachments", "buyer_activity", activityId],
      });
    },
    onError: (err) =>
      onNotify({
        type: "err",
        text:
          err instanceof ApiClientError
            ? err.message
            : "Tải tệp đính kèm thất bại.",
      }),
  });

  const files = attachmentsQuery.data ?? [];
  if (files.length === 0 && !canEdit) return null;

  return (
    <div className="flex flex-wrap items-center gap-1.5 pt-1">
      {files.map((att) => (
        <button
          key={att.id}
          type="button"
          onClick={() =>
            onPreview({
              fileName: att.file_name,
              contentType: att.content_type,
              loadBlob: () => downloadAttachmentBlob(att.id),
            })
          }
          className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-slate-50 hover:bg-brand-50 hover:border-brand-300 px-2 py-0.5 text-[11px] text-slate-700"
          title="Xem trước hoặc tải xuống tệp đính kèm"
        >
          <Paperclip className="h-3 w-3 text-slate-500" />
          <span className="max-w-[180px] truncate">{att.file_name}</span>
        </button>
      ))}
      {canEdit && (
        <label className="inline-flex items-center gap-1 rounded-md border border-dashed border-slate-300 hover:border-brand-400 hover:bg-brand-50/40 px-2 py-0.5 text-[11px] text-slate-600 cursor-pointer">
          <Upload className="h-3 w-3" />
          <span>{uploadMutation.isPending ? "Đang tải..." : "Đính kèm tệp"}</span>
          <input
            type="file"
            className="sr-only"
            disabled={uploadMutation.isPending}
            accept=".pdf,.xlsx,.docx,.png,.jpg,.jpeg,.webp,.txt"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) {
                uploadMutation.mutate(file);
              }
              e.target.value = "";
            }}
          />
        </label>
      )}
    </div>
  );
}

function ActivityEditHistoryPanel({ activityId }: { activityId: string }) {
  const historyQuery = useQuery({
    queryKey: ["buyers", "activity-edit-history", activityId],
    queryFn: () => fetchBuyerActivityEditHistory(activityId),
  });

  if (historyQuery.isLoading) {
    return (
      <p className="text-[11px] text-slate-500 pt-2 border-t border-slate-100">
        Đang tải lịch sử chỉnh sửa...
      </p>
    );
  }
  const items = historyQuery.data ?? [];
  if (items.length === 0) {
    return (
      <p className="text-[11px] text-slate-400 pt-2 border-t border-slate-100">
        Hoạt động này chưa có lần chỉnh sửa nào.
      </p>
    );
  }
  return (
    <div className="pt-2 border-t border-slate-100 space-y-1.5">
      <p className="text-[11px] font-semibold text-slate-700">
        Lịch sử chỉnh sửa ({items.length})
      </p>
      {items.map((h) => (
        <div
          key={h.id}
          className="rounded-lg bg-slate-50 border border-slate-200 px-2.5 py-2 text-[11px] space-y-1"
        >
          <div className="flex flex-wrap justify-between gap-1 text-slate-500">
            <span className="font-medium text-slate-700">
              {h.edited_by_name ?? h.edited_by_user_id}
            </span>
            <span>{new Date(h.edited_at).toLocaleString("vi-VN")}</span>
          </div>
          <p className="text-slate-700">
            <strong>Lý do sửa:</strong> {h.edit_reason}
          </p>
          {String(h.previous_payload?.summary ?? "") !==
            String(h.new_payload?.summary ?? "") && (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5 text-[10px]">
              <div className="rounded bg-red-50/70 px-2 py-1 text-red-900">
                <span className="font-semibold block">Trước sửa:</span>
                {String(h.previous_payload?.summary ?? "—")}
              </div>
              <div className="rounded bg-emerald-50/70 px-2 py-1 text-emerald-900">
                <span className="font-semibold block">Sau sửa:</span>
                {String(h.new_payload?.summary ?? "—")}
              </div>
            </div>
          )}
        </div>
      ))}
    </div>
  );
}

export function BuyerActivityTab({
  buyer,
  canEdit,
  isDeptManager,
}: BuyerActivityTabProps) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const minDueDate = todayIsoVn();

  const [interactionType, setInteractionType] = useState<InteractionType>("whatsapp");
  const [interactionQuality, setInteractionQuality] =
    useState<InteractionQuality>("ordinary");
  const [unansweredOutreach, setUnansweredOutreach] = useState(false);
  const [contactId, setContactId] = useState("");
  const [occurredAt, setOccurredAt] = useState("");
  const [summary, setSummary] = useState("");
  const [resultText, setResultText] = useState("");
  const [pendingAttachment, setPendingAttachment] = useState<File | null>(null);
  const [inlineNaDesc, setInlineNaDesc] = useState("");
  const [inlineNaDate, setInlineNaDate] = useState("");

  // Standalone Next Action creation
  const [naDesc, setNaDesc] = useState("");
  const [naDueDate, setNaDueDate] = useState("");

  // Complete / Reschedule / Cancel inline states
  const [activeNaId, setActiveNaId] = useState<string | null>(null);
  const [naActionMode, setNaActionMode] = useState<
    "complete" | "reschedule" | "cancel" | null
  >(null);
  const [naNote, setNaNote] = useState("");
  const [naNewDate, setNaNewDate] = useState("");

  // Dept Manager inline quality adjustment state
  const [adjustingActivityId, setAdjustingActivityId] = useState<string | null>(null);
  const [adjustTargetQuality, setAdjustTargetQuality] =
    useState<InteractionQuality>("substantive");
  const [adjustReason, setAdjustReason] = useState("");

  // Edit Activity inline state
  const [editingActivityId, setEditingActivityId] = useState<string | null>(null);
  const [editType, setEditType] = useState<InteractionType>("whatsapp");
  const [editOccurredAt, setEditOccurredAt] = useState("");
  const [editSummary, setEditSummary] = useState("");
  const [editResult, setEditResult] = useState("");
  const [editReason, setEditReason] = useState("");

  // Edit history drawer toggle per activity
  const [expandedHistoryIds, setExpandedHistoryIds] = useState<Record<string, boolean>>({});
  const [previewTarget, setPreviewTarget] = useState<FilePreviewTarget | null>(null);

  const { notify: setFeedback } = useToast();

  const activitiesQuery = useQuery({
    queryKey: ["buyers", "activities", buyer.id],
    queryFn: () => fetchBuyerActivities(buyer.id),
  });
  const nextActionsQuery = useQuery({
    queryKey: ["buyers", "next-actions", buyer.id],
    queryFn: () => fetchBuyerNextActions(buyer.id),
  });
  const contactsQuery = useQuery({
    queryKey: ["buyers", "contacts", buyer.id],
    queryFn: () => fetchBuyerContacts(buyer.id),
  });

  const addActivityMutation = useMutation({
    mutationFn: async () => {
      const created = await createBuyerActivity(buyer.id, {
        contact_id: contactId || null,
        interaction_type: interactionType,
        interaction_quality: unansweredOutreach ? "ordinary" : interactionQuality,
        is_unanswered_outreach: unansweredOutreach,
        occurred_at: occurredAt ? new Date(occurredAt).toISOString() : null,
        summary,
        result: resultText.trim() || null,
        next_action:
          inlineNaDesc.trim() && inlineNaDate
            ? { action_description: inlineNaDesc.trim(), due_date: inlineNaDate }
            : null,
      });
      if (pendingAttachment) {
        await uploadActivityAttachment(
          created.id,
          buyer.department_id,
          pendingAttachment
        );
      }
      return created;
    },
    onSuccess: () => {
      setOccurredAt("");
      setSummary("");
      setResultText("");
      setPendingAttachment(null);
      setInlineNaDesc("");
      setInlineNaDate("");
      setFeedback({
        type: "ok",
        text: "Đã ghi nhận hoạt động chăm sóc.",
      });
      void queryClient.invalidateQueries({ queryKey: ["buyers"] });
      void queryClient.invalidateQueries({ queryKey: ["attachments"] });
    },
    onError: (err) =>
      setFeedback({
        type: "err",
        text:
          err instanceof ApiClientError
            ? err.message
            : "Không thể lưu hoạt động.",
      }),
  });

  const editActivityMutation = useMutation({
    mutationFn: (activityId: string) =>
      updateBuyerActivity(activityId, {
        interaction_type: editType,
        occurred_at: editOccurredAt
          ? new Date(editOccurredAt).toISOString()
          : undefined,
        summary: editSummary,
        result: editResult,
        edit_reason: editReason.trim(),
      }),
    onSuccess: (_data, activityId) => {
      setEditingActivityId(null);
      setEditReason("");
      setFeedback({
        type: "ok",
        text: "Đã cập nhật hoạt động chăm sóc và lưu lịch sử chỉnh sửa.",
      });
      void queryClient.invalidateQueries({ queryKey: ["buyers"] });
      void queryClient.invalidateQueries({
        queryKey: ["buyers", "activity-edit-history", activityId],
      });
    },
    onError: (err) =>
      setFeedback({
        type: "err",
        text:
          err instanceof ApiClientError
            ? err.message
            : "Không thể cập nhật hoạt động.",
      }),
  });

  const adjustQualityMutation = useMutation({
    mutationFn: ({
      id,
      quality,
      reason,
    }: {
      id: string;
      quality: InteractionQuality;
      reason: string;
    }) => adjustActivityQuality(id, quality, reason),
    onSuccess: () => {
      setFeedback({
        type: "ok",
        text: "Trưởng phòng đã điều chỉnh phân loại tương tác.",
      });
      void queryClient.invalidateQueries({ queryKey: ["buyers"] });
    },
    onError: (err) =>
      setFeedback({
        type: "err",
        text:
          err instanceof ApiClientError
            ? err.message
            : "Điều chỉnh thất bại.",
      }),
  });

  const createNaMutation = useMutation({
    mutationFn: () =>
      createBuyerNextAction(buyer.id, {
        action_description: naDesc,
        due_date: naDueDate,
      }),
    onSuccess: () => {
      setNaDesc("");
      setNaDueDate("");
      setFeedback({
        type: "ok",
        text: "Đã tạo việc chăm sóc tiếp theo.",
      });
      void queryClient.invalidateQueries({ queryKey: ["buyers"] });
    },
    onError: (err) =>
      setFeedback({
        type: "err",
        text:
          err instanceof ApiClientError
            ? err.message
            : "Không thể tạo việc chăm sóc tiếp theo.",
      }),
  });

  const handleNaUpdateMutation = useMutation({
    mutationFn: async () => {
      if (!activeNaId || !naActionMode) return;
      if (naActionMode === "complete") {
        await completeNextAction(activeNaId, naNote);
      } else if (naActionMode === "reschedule") {
        await rescheduleNextAction(activeNaId, naNewDate, naNote);
      } else {
        await cancelNextAction(activeNaId, naNote);
      }
    },
    onSuccess: () => {
      const mode = naActionMode;
      setActiveNaId(null);
      setNaActionMode(null);
      setNaNote("");
      setNaNewDate("");
      setFeedback({
        type: "ok",
        text:
          mode === "cancel"
            ? "Đã hủy việc chăm sóc và lưu lý do vào lịch sử."
            : "Đã cập nhật việc chăm sóc tiếp theo.",
      });
      void queryClient.invalidateQueries({ queryKey: ["buyers"] });
    },
    onError: (err) =>
      setFeedback({
        type: "err",
        text:
          err instanceof ApiClientError
            ? err.message
            : "Cập nhật việc chăm sóc thất bại.",
      }),
  });

  function startEditActivity(a: BuyerActivity) {
    setEditingActivityId(a.id);
    setEditType(a.interaction_type === "meeting" ? "online_meeting" : a.interaction_type);
    setEditOccurredAt(toDatetimeLocalValue(a.occurred_at));
    setEditSummary(a.summary);
    setEditResult(a.result ?? "");
    setEditReason("");
  }

  function canEditActivityRecord(a: BuyerActivity): boolean {
    if (!canEdit || !user) return false;
    return (
      a.created_by_user_id === user.user_id ||
      isDeptManager ||
      user.role === "director" ||
      user.has_director_authority
    );
  }

  function handleLogActivity(e: FormEvent) {
    e.preventDefault();
    setFeedback(null);
    addActivityMutation.mutate();
  }

  function handleCreateNa(e: FormEvent) {
    e.preventDefault();
    setFeedback(null);
    createNaMutation.mutate();
  }

  const pendingNextActions = (nextActionsQuery.data ?? []).filter(
    (n) => n.status === "pending"
  );

  return (
    <div className="space-y-5">
      {/* Next Action Section */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 sm:p-5 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-1.5">
              <CalendarClock className="h-4 w-4 text-brand-600" />
              {`Việc chăm sóc tiếp theo & Nhắc việc (${pendingNextActions.length} đang chờ)`}
            </h3>
            <p className="text-xs text-slate-500">
              {buyer.requires_next_action
                ? "Khách hàng đang theo đuổi bắt buộc duy trì việc chăm sóc tiếp theo và ngày dự kiến."
                : "Khách hàng đã được duyệt tạm ngưng / ngừng khai thác hoặc phân loại đặc biệt — miễn việc chăm sóc bắt buộc."}
            </p>
          </div>
        </div>

        {pendingNextActions.length === 0 ? (
          <p className="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">
            {buyer.requires_next_action
              ? "Chưa có việc chăm sóc tiếp theo đang chờ thực hiện cho khách hàng này."
              : "Không có việc chăm sóc đang mở."}
          </p>
        ) : (
          <div className="space-y-2.5">
            {pendingNextActions.map((na) => (
              <div
                key={na.id}
                className={`rounded-lg border p-3.5 space-y-2 ${
                  na.is_overdue
                    ? "bg-red-50/60 border-red-200"
                    : "bg-slate-50 border-slate-200"
                }`}
              >
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
                  <div>
                    <p className="text-sm font-semibold text-slate-900">
                      {na.action_description}
                    </p>
                    <p className="text-xs text-slate-600">
                      {"Hạn:"}{" "}
                      <strong>
                        {new Date(`${na.due_date}T00:00:00`).toLocaleDateString("vi-VN")}
                      </strong>
                      {na.is_overdue && (
                        <span className="ml-2 rounded bg-red-600 text-white px-1.5 py-0.5 text-[10px] font-semibold">
                          {"QUÁ HẠN"}
                        </span>
                      )}
                      {na.reschedule_count > 0 && (
                        <span className="ml-2 text-slate-500">
                          ({`Đã dời ${na.reschedule_count} lần`})
                        </span>
                      )}
                    </p>
                  </div>
                  {canEdit && (
                    <div className="flex flex-wrap gap-2">
                      <button
                        type="button"
                        onClick={() => {
                          setActiveNaId(na.id);
                          setNaActionMode("complete");
                          setNaNote("");
                        }}
                        className="rounded-lg bg-emerald-600 text-white px-3 py-1.5 text-xs font-medium"
                      >
                        {"Hoàn thành"}
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setActiveNaId(na.id);
                          setNaActionMode("reschedule");
                          setNaNote("");
                          setNaNewDate(
                            na.due_date >= minDueDate ? na.due_date : minDueDate
                          );
                        }}
                        className="rounded-lg border border-slate-300 bg-white text-slate-700 px-3 py-1.5 text-xs font-medium"
                      >
                        {"Dời lịch"}
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setActiveNaId(na.id);
                          setNaActionMode("cancel");
                          setNaNote("");
                        }}
                        className="inline-flex items-center gap-1 rounded-lg border border-red-200 bg-white hover:bg-red-50 text-red-700 px-3 py-1.5 text-xs font-medium"
                      >
                        <XCircle className="h-3.5 w-3.5" />
                        {"Hủy có lý do"}
                      </button>
                    </div>
                  )}
                </div>

                {activeNaId === na.id && naActionMode && (
                  <div className="pt-2 border-t border-slate-200 space-y-2">
                    {naActionMode === "reschedule" && (
                      <input
                        name="buyer_activity_tab_na_new_date_1"
                        type="date"
                        min={minDueDate}
                        required
                        value={naNewDate}
                        onChange={(e) => setNaNewDate(e.target.value)}
                        className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs bg-white"
                      />
                    )}
                    <input
                      name="buyer_activity_tab_na_note_2"
                      required
                      value={naNote}
                      onChange={(e) => setNaNote(e.target.value)}
                      placeholder={
                        naActionMode === "complete"
                          ? "Ghi nhận kết quả thực hiện *"
                          : naActionMode === "reschedule"
                            ? "Bắt buộc nhập lý do dời lịch (tối thiểu 3 ký tự) *"
                            : "Bắt buộc nhập lý do hủy việc chăm sóc (tối thiểu 3 ký tự) *"
                      }
                      className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs bg-white"
                    />
                    <div className="flex gap-2">
                      <button
                        type="button"
                        disabled={
                          handleNaUpdateMutation.isPending ||
                          naNote.trim().length < (naActionMode === "complete" ? 2 : 3)
                        }
                        onClick={() => handleNaUpdateMutation.mutate()}
                        className={`rounded-lg px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50 ${
                          naActionMode === "cancel" ? "bg-red-600" : "bg-slate-900"
                        }`}
                      >
                        {"Xác nhận"}
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setActiveNaId(null);
                          setNaActionMode(null);
                        }}
                        className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs text-slate-600"
                      >
                        {"Đóng"}
                      </button>
                    </div>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}

        {canEdit && (
          <form
            onSubmit={handleCreateNa}
            className="grid grid-cols-1 sm:grid-cols-4 gap-2 pt-2 border-t border-slate-100"
          >
            <input
              name="buyer_activity_tab_na_desc_3"
              required
              minLength={3}
              value={naDesc}
              onChange={(e) => setNaDesc(e.target.value)}
              placeholder={"Thêm việc chăm sóc tiếp theo..."}
              className="sm:col-span-2 rounded-lg border border-slate-300 px-3 py-2 text-xs sm:text-sm"
            />
            <input
              name="buyer_activity_tab_na_due_date_4"
              type="date"
              min={minDueDate}
              required
              value={naDueDate}
              onChange={(e) => setNaDueDate(e.target.value)}
              className="rounded-lg border border-slate-300 px-3 py-2 text-xs sm:text-sm"
            />
            <button
              type="submit"
              disabled={createNaMutation.isPending}
              className="rounded-lg bg-brand-600 hover:bg-brand-700 text-white px-3 py-2 text-xs font-medium"
            >
              {"Tạo việc chăm sóc"}
            </button>
          </form>
        )}
      </div>

      {/* Activity Logging + Timeline */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        {canEdit && (
          <form
            onSubmit={handleLogActivity}
            className="bg-white rounded-xl border border-slate-200 p-4 space-y-3 h-fit"
          >
            <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-1.5">
              <MessageSquarePlus className="h-4 w-4 text-brand-600" />
              {"Ghi nhận tương tác chăm sóc"}
            </h3>

            <select
              name="buyer_activity_tab_interaction_type_5"
              value={interactionType}
              onChange={(e) => setInteractionType(e.target.value as InteractionType)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white"
            >
              {UNIFIED_INTERACTION_TYPES.map((k) => (
                <option key={k} value={k}>
                  {INTERACTION_TYPE_LABELS[k]}
                </option>
              ))}
            </select>

            <select
              name="buyer_activity_tab_contact_id_6"
              value={contactId}
              onChange={(e) => setContactId(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white"
            >
              <option value="">
                {"-- Chọn người liên hệ (không bắt buộc) --"}
              </option>
              {(contactsQuery.data ?? [])
                .filter((c) => c.is_active)
                .map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.contact_name} {c.is_primary ? "(Liên hệ chính)" : ""}
                  </option>
                ))}
            </select>

            <div>
              <label className="block text-[11px] font-medium text-slate-600 mb-1">
                {"Thời điểm tương tác (để trống = hiện tại)"}
              </label>
              <input
                name="buyer_activity_tab_occurred_at"
                type="datetime-local"
                value={occurredAt}
                onChange={(e) => setOccurredAt(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs bg-white"
              />
            </div>

            <label className="flex items-start gap-2 text-xs text-slate-700">
              <input
                name="buyer_activity_tab_unanswered_outreach_7"
                type="checkbox"
                checked={unansweredOutreach}
                onChange={(e) => {
                  setUnansweredOutreach(e.target.checked);
                  if (e.target.checked) setInteractionQuality("ordinary");
                }}
              />
              <span>
                {"Chỉ gửi đi / gọi nhỡ, khách hàng chưa phản hồi (tự xếp Thông thường)"}
              </span>
            </label>

            <select
              name="buyer_activity_tab_unanswered_outreach_8"
              disabled={unansweredOutreach}
              value={unansweredOutreach ? "ordinary" : interactionQuality}
              onChange={(e) => setInteractionQuality(e.target.value as InteractionQuality)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white disabled:bg-slate-100"
            >
              <option value="ordinary">{INTERACTION_QUALITY_LABELS.ordinary}</option>
              <option value="substantive">{INTERACTION_QUALITY_LABELS.substantive}</option>
            </select>

            <textarea
              name="buyer_activity_tab_summary_9"
              required
              minLength={2}
              rows={3}
              value={summary}
              onChange={(e) => setSummary(e.target.value)}
              placeholder={"Tóm tắt nội dung trao đổi (thư điện tử, nhắn tin, cuộc gọi...) *"}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />

            <textarea
              name="buyer_activity_tab_result"
              rows={2}
              value={resultText}
              onChange={(e) => setResultText(e.target.value)}
              placeholder={"Kết quả trao đổi / phản hồi khách hàng (tùy chọn)"}
              className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
            />

            <div>
              <label className="block text-[11px] font-medium text-slate-600 mb-1">
                {"Tệp / ảnh minh chứng đính kèm (tùy chọn)"}
              </label>
              <input
                name="buyer_activity_tab_attachment"
                type="file"
                accept=".pdf,.xlsx,.docx,.png,.jpg,.jpeg,.webp,.txt"
                onChange={(e) => setPendingAttachment(e.target.files?.[0] ?? null)}
                className="w-full text-xs text-slate-600 file:mr-2 file:rounded-lg file:border-0 file:bg-slate-100 file:px-2.5 file:py-1 file:text-xs file:font-medium hover:file:bg-slate-200"
              />
            </div>

            <div className="pt-2 border-t border-slate-100 space-y-2">
              <p className="text-[11px] font-medium text-slate-500 uppercase">
                {"Việc chăm sóc kèm theo (tùy chọn)"}
              </p>
              <input
                name="buyer_activity_tab_inline_na_desc_10"
                value={inlineNaDesc}
                onChange={(e) => setInlineNaDesc(e.target.value)}
                placeholder={"Hành động kế tiếp"}
                className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
              />
              <input
                name="buyer_activity_tab_inline_na_date_11"
                type="date"
                min={minDueDate}
                value={inlineNaDate}
                onChange={(e) => setInlineNaDate(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
              />
            </div>

            <button
              type="submit"
              disabled={addActivityMutation.isPending}
              className="w-full rounded-lg bg-brand-600 hover:bg-brand-700 text-white py-2 text-sm font-medium"
            >
              {addActivityMutation.isPending ? "Đang lưu..." : "Lưu hoạt động"}
            </button>
          </form>
        )}

        <div className={`${canEdit ? "lg:col-span-2" : "lg:col-span-3"} space-y-3`}>
          <h3 className="text-sm font-semibold text-slate-900">
            {"Lịch sử tương tác"} ({activitiesQuery.data?.length ?? 0})
          </h3>
          {(activitiesQuery.data ?? []).length === 0 ? (
            <div className="bg-white rounded-xl border border-slate-200 p-6 text-center text-sm text-slate-500">
              {"Chưa có hoạt động chăm sóc nào được ghi nhận."}
            </div>
          ) : (
            (activitiesQuery.data ?? []).map((a) => (
              <div
                key={a.id}
                className="bg-white rounded-xl border border-slate-200 p-4 space-y-2"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <span className="font-semibold text-slate-900">
                      {INTERACTION_TYPE_LABELS[a.interaction_type] ?? a.interaction_type}
                    </span>
                    <span
                      className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium ${
                        a.interaction_quality === "substantive"
                          ? "bg-emerald-100 text-emerald-800"
                          : "bg-slate-100 text-slate-700"
                      }`}
                    >
                      {a.interaction_quality === "substantive" ? (
                        <Sparkles className="h-3 w-3" />
                      ) : (
                        <CheckCircle2 className="h-3 w-3" />
                      )}
                      {INTERACTION_QUALITY_LABELS[a.interaction_quality]}
                    </span>
                    {a.contact_name && (
                      <span className="text-slate-500">
                        · {"Liên hệ:"} {a.contact_name}
                      </span>
                    )}
                  </div>
                  <span className="text-xs text-slate-400">
                    {new Date(a.occurred_at).toLocaleString("vi-VN")}
                  </span>
                </div>

                {editingActivityId === a.id ? (
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      if (editReason.trim().length < 3) {
                        setFeedback({
                          type: "err",
                          text: "Bắt buộc nhập lý do chỉnh sửa hoạt động (tối thiểu 3 ký tự).",
                        });
                        return;
                      }
                      editActivityMutation.mutate(a.id);
                    }}
                    className="space-y-2 rounded-lg border border-brand-200 bg-brand-50/30 p-3"
                  >
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                      <select
                        value={editType}
                        onChange={(e) => setEditType(e.target.value as InteractionType)}
                        className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
                      >
                        {UNIFIED_INTERACTION_TYPES.map((k) => (
                          <option key={k} value={k}>
                            {INTERACTION_TYPE_LABELS[k]}
                          </option>
                        ))}
                      </select>
                      <input
                        type="datetime-local"
                        value={editOccurredAt}
                        onChange={(e) => setEditOccurredAt(e.target.value)}
                        className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
                      />
                    </div>
                    <textarea
                      required
                      minLength={2}
                      rows={3}
                      value={editSummary}
                      onChange={(e) => setEditSummary(e.target.value)}
                      placeholder="Nội dung trao đổi *"
                      className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
                    />
                    <textarea
                      rows={2}
                      value={editResult}
                      onChange={(e) => setEditResult(e.target.value)}
                      placeholder="Kết quả trao đổi (tùy chọn)"
                      className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
                    />
                    <input
                      required
                      minLength={3}
                      value={editReason}
                      onChange={(e) => setEditReason(e.target.value)}
                      placeholder="Lý do chỉnh sửa (bắt buộc, lưu lịch sử cũ/mới) *"
                      className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
                    />
                    <div className="flex gap-2">
                      <button
                        type="submit"
                        disabled={editActivityMutation.isPending}
                        className="rounded-lg bg-brand-600 text-white px-3 py-1.5 text-xs font-medium disabled:opacity-50"
                      >
                        {"Lưu chỉnh sửa"}
                      </button>
                      <button
                        type="button"
                        onClick={() => setEditingActivityId(null)}
                        className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs text-slate-600"
                      >
                        {"Hủy"}
                      </button>
                    </div>
                  </form>
                ) : (
                  <>
                    <p className="text-sm text-slate-700 whitespace-pre-wrap">
                      {a.summary}
                    </p>
                    {a.result && (
                      <p className="text-xs text-slate-700 bg-slate-50 border border-slate-200 rounded-md px-2.5 py-1.5 whitespace-pre-wrap">
                        <strong>Kết quả:</strong> {a.result}
                      </p>
                    )}
                  </>
                )}

                <ActivityAttachmentsBar
                  activityId={a.id}
                  departmentId={a.department_id}
                  canEdit={canEdit}
                  onPreview={setPreviewTarget}
                  onNotify={setFeedback}
                />

                {a.quality_adjustment_reason && (
                  <p className="text-[11px] text-amber-800 bg-amber-50 border border-amber-200 rounded-md px-2.5 py-1">
                    {"Lý do điều chỉnh mức tương tác:"} {a.quality_adjustment_reason}
                  </p>
                )}

                <div className="flex flex-wrap items-center justify-between gap-2 pt-1 text-xs text-slate-500">
                  <span>
                    {"Ghi nhận bởi:"} {a.created_by_name ?? a.created_by_user_id}
                  </span>
                  <div className="flex flex-wrap items-center gap-3">
                    {canEditActivityRecord(a) && editingActivityId !== a.id && (
                      <button
                        type="button"
                        onClick={() => startEditActivity(a)}
                        className="inline-flex items-center gap-1 text-slate-700 hover:text-brand-700 hover:underline font-medium"
                      >
                        <Edit3 className="h-3 w-3" />
                        {"Chỉnh sửa"}
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() =>
                        setExpandedHistoryIds((prev) => ({
                          ...prev,
                          [a.id]: !prev[a.id],
                        }))
                      }
                      className="inline-flex items-center gap-1 text-slate-500 hover:text-slate-800 hover:underline"
                    >
                      <History className="h-3 w-3" />
                      {"Lịch sử sửa"}
                    </button>
                    {isDeptManager && adjustingActivityId !== a.id && (
                      <button
                        type="button"
                        disabled={adjustQualityMutation.isPending}
                        onClick={() => {
                          const target: InteractionQuality =
                            a.interaction_quality === "substantive"
                              ? "ordinary"
                              : "substantive";
                          setAdjustingActivityId(a.id);
                          setAdjustTargetQuality(target);
                          setAdjustReason("");
                        }}
                        className="text-brand-700 hover:underline font-medium"
                      >
                        {"Đổi sang"}{" "}
                        {a.interaction_quality === "substantive"
                          ? "Thông thường"
                          : "Thực chất"}
                      </button>
                    )}
                  </div>
                </div>

                {expandedHistoryIds[a.id] && (
                  <ActivityEditHistoryPanel activityId={a.id} />
                )}

                {isDeptManager && adjustingActivityId === a.id && (
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      const trimmed = adjustReason.trim();
                      if (trimmed.length < 3) {
                        setFeedback({
                          type: "err",
                          text: "Vui lòng nhập lý do điều chỉnh chất lượng tương tác (tối thiểu 3 ký tự).",
                        });
                        return;
                      }
                      adjustQualityMutation.mutate(
                        {
                          id: a.id,
                          quality: adjustTargetQuality,
                          reason: trimmed,
                        },
                        {
                          onSuccess: () => {
                            setAdjustingActivityId(null);
                            setAdjustReason("");
                          },
                        }
                      );
                    }}
                    className="mt-2 pt-2 border-t border-slate-100 flex flex-col sm:flex-row gap-2"
                  >
                    <input
                      name="buyer_activity_tab_adjust_reason_12"
                      required
                      minLength={3}
                      aria-label="Lý do điều chỉnh mức tương tác"
                      value={adjustReason}
                      onChange={(e) => setAdjustReason(e.target.value)}
                      placeholder={`Nhập lý do đổi sang ${
                        adjustTargetQuality === "substantive"
                          ? "Tương tác thực chất"
                          : "Tương tác thông thường"
                      } *`}
                      className="flex-1 rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                    />
                    <div className="flex gap-1.5 shrink-0">
                      <button
                        type="submit"
                        disabled={adjustQualityMutation.isPending}
                        className="rounded-lg bg-brand-600 hover:bg-brand-700 text-white px-3 py-1.5 text-xs font-medium disabled:opacity-60"
                      >
                        {"Xác nhận"}
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setAdjustingActivityId(null);
                          setAdjustReason("");
                        }}
                        className="rounded-lg border border-slate-300 text-slate-600 hover:bg-slate-50 px-2.5 py-1.5 text-xs"
                      >
                        {"Hủy"}
                      </button>
                    </div>
                  </form>
                )}
              </div>
            ))
          )}
        </div>
      </div>

      <FilePreviewModal
        target={previewTarget}
        onClose={() => setPreviewTarget(null)}
      />
    </div>
  );
}
