import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CalendarClock,
  CheckCircle2,
  MessageSquarePlus,
  Sparkles,
} from "lucide-react";

import {
  adjustActivityQuality,
  completeNextAction,
  createBuyerActivity,
  createBuyerNextAction,
  fetchBuyerActivities,
  fetchBuyerContacts,
  fetchBuyerNextActions,
  rescheduleNextAction,
} from "@/modules/01-buyer/api";
import {
  INTERACTION_QUALITY_LABELS,
  INTERACTION_TYPE_LABELS,
  type Buyer,
  type InteractionQuality,
  type InteractionType,
} from "@/modules/01-buyer/types";
import { ApiClientError } from "@/shared/api/client";

interface BuyerActivityTabProps {
  buyer: Buyer;
  canEdit: boolean;
  isDeptManager: boolean;
}

export function BuyerActivityTab({
  buyer,
  canEdit,
  isDeptManager,
}: BuyerActivityTabProps) {
  const queryClient = useQueryClient();

  const [interactionType, setInteractionType] = useState<InteractionType>("whatsapp");
  const [interactionQuality, setInteractionQuality] =
    useState<InteractionQuality>("ordinary");
  const [unansweredOutreach, setUnansweredOutreach] = useState(false);
  const [contactId, setContactId] = useState("");
  const [summary, setSummary] = useState("");
  const [inlineNaDesc, setInlineNaDesc] = useState("");
  const [inlineNaDate, setInlineNaDate] = useState("");

  // Standalone Next Action creation
  const [naDesc, setNaDesc] = useState("");
  const [naDueDate, setNaDueDate] = useState("");

  // Complete / Reschedule inline states
  const [activeNaId, setActiveNaId] = useState<string | null>(null);
  const [naActionMode, setNaActionMode] = useState<"complete" | "reschedule" | null>(null);
  const [naNote, setNaNote] = useState("");
  const [naNewDate, setNaNewDate] = useState("");

  // Dept Manager inline quality adjustment state
  const [adjustingActivityId, setAdjustingActivityId] = useState<string | null>(null);
  const [adjustTargetQuality, setAdjustTargetQuality] =
    useState<InteractionQuality>("substantive");
  const [adjustReason, setAdjustReason] = useState("");

  const [feedback, setFeedback] = useState<{ type: "ok" | "err"; text: string } | null>(
    null
  );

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
    mutationFn: () =>
      createBuyerActivity(buyer.id, {
        contact_id: contactId || null,
        interaction_type: interactionType,
        interaction_quality: unansweredOutreach ? "ordinary" : interactionQuality,
        is_unanswered_outreach: unansweredOutreach,
        summary,
        next_action:
          inlineNaDesc.trim() && inlineNaDate
            ? { action_description: inlineNaDesc.trim(), due_date: inlineNaDate }
            : null,
      }),
    onSuccess: () => {
      setSummary("");
      setInlineNaDesc("");
      setInlineNaDate("");
      setFeedback({
        type: "ok",
        text: "Đã ghi nhận hoạt động chăm sóc.",
      });
      void queryClient.invalidateQueries({ queryKey: ["buyers"] });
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
      } else {
        await rescheduleNextAction(activeNaId, naNewDate, naNote);
      }
    },
    onSuccess: () => {
      setActiveNaId(null);
      setNaActionMode(null);
      setNaNote("");
      setNaNewDate("");
      setFeedback({
        type: "ok",
        text: "Đã cập nhật việc chăm sóc tiếp theo.",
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
      {feedback && (
        <div
          className={`rounded-lg border px-3.5 py-2.5 text-sm ${
            feedback.type === "ok"
              ? "bg-emerald-50 border-emerald-200 text-emerald-800"
              : "bg-red-50 border-red-200 text-red-700"
          }`}
        >
          {feedback.text}
        </div>
      )}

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
                : "Khách hàng đã được duyệt tạm ngưng / ngừng khai thác — miễn việc chăm sóc bắt buộc."}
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
                    <div className="flex gap-2">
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
                          setNaNewDate(na.due_date);
                        }}
                        className="rounded-lg border border-slate-300 bg-white text-slate-700 px-3 py-1.5 text-xs font-medium"
                      >
                        {"Dời lịch"}
                      </button>
                    </div>
                  )}
                </div>

                {activeNaId === na.id && naActionMode && (
                  <div className="pt-2 border-t border-slate-200 space-y-2">
                    {naActionMode === "reschedule" && (
                      <input
                        type="date"
                        required
                        value={naNewDate}
                        onChange={(e) => setNaNewDate(e.target.value)}
                        className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs bg-white"
                      />
                    )}
                    <input
                      required
                      value={naNote}
                      onChange={(e) => setNaNote(e.target.value)}
                      placeholder={
                        naActionMode === "complete"
                          ? "Ghi nhận kết quả thực hiện *"
                          : "Bắt buộc nhập lý do dời lịch *"
                      }
                      className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs bg-white"
                    />
                    <div className="flex gap-2">
                      <button
                        type="button"
                        disabled={handleNaUpdateMutation.isPending || naNote.trim().length < 2}
                        onClick={() => handleNaUpdateMutation.mutate()}
                        className="rounded-lg bg-slate-900 text-white px-3 py-1.5 text-xs font-medium disabled:opacity-50"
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
                        {"Hủy"}
                      </button>
                    </div>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}

        {canEdit && (
          <form onSubmit={handleCreateNa} className="grid grid-cols-1 sm:grid-cols-4 gap-2 pt-2 border-t border-slate-100">
            <input
              required
              minLength={3}
              value={naDesc}
              onChange={(e) => setNaDesc(e.target.value)}
              placeholder={"Thêm việc chăm sóc tiếp theo..."}
              className="sm:col-span-2 rounded-lg border border-slate-300 px-3 py-2 text-xs sm:text-sm"
            />
            <input
              type="date"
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
              value={interactionType}
              onChange={(e) => setInteractionType(e.target.value as InteractionType)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white"
            >
              {(Object.entries(INTERACTION_TYPE_LABELS) as [InteractionType, string][]).map(
                ([k, label]) => (
                  <option key={k} value={k}>
                    {label}
                  </option>
                )
              )}
            </select>

            <select
              value={contactId}
              onChange={(e) => setContactId(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white"
            >
              <option value="">
                {"-- Chọn người liên hệ (không bắt buộc) --"}
              </option>
              {(contactsQuery.data ?? []).map((c) => (
                <option key={c.id} value={c.id}>
                  {c.contact_name} {c.is_primary ? "(Liên hệ chính)" : ""}
                </option>
              ))}
            </select>

            <label className="flex items-start gap-2 text-xs text-slate-700">
              <input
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
              disabled={unansweredOutreach}
              value={unansweredOutreach ? "ordinary" : interactionQuality}
              onChange={(e) => setInteractionQuality(e.target.value as InteractionQuality)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white disabled:bg-slate-100"
            >
              <option value="ordinary">{INTERACTION_QUALITY_LABELS.ordinary}</option>
              <option value="substantive">{INTERACTION_QUALITY_LABELS.substantive}</option>
            </select>

            <textarea
              required
              minLength={2}
              rows={3}
              value={summary}
              onChange={(e) => setSummary(e.target.value)}
              placeholder={"Tóm tắt ngắn gọn nội dung / kết quả trao đổi (thư điện tử, nhắn tin, cuộc gọi...) *"}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />

            <div className="pt-2 border-t border-slate-100 space-y-2">
              <p className="text-[11px] font-medium text-slate-500 uppercase">
                {"Việc chăm sóc kèm theo (tùy chọn)"}
              </p>
              <input
                value={inlineNaDesc}
                onChange={(e) => setInlineNaDesc(e.target.value)}
                placeholder={"Hành động kế tiếp"}
                className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
              />
              <input
                type="date"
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
              {"Lưu hoạt động"}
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
                      {INTERACTION_TYPE_LABELS[a.interaction_type]}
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

                <p className="text-sm text-slate-700 whitespace-pre-wrap">{a.summary}</p>

                {a.quality_adjustment_reason && (
                  <p className="text-[11px] text-amber-800 bg-amber-50 border border-amber-200 rounded-md px-2.5 py-1">
                    {"Lý do điều chỉnh mức tương tác:"} {a.quality_adjustment_reason}
                  </p>
                )}

                <div className="flex flex-wrap items-center justify-between gap-2 pt-1 text-xs text-slate-500">
                  <span>
                    {"Ghi nhận bởi:"} {a.created_by_name ?? a.created_by_user_id}
                  </span>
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
    </div>
  );
}
