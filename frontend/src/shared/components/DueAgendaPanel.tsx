import { useMemo, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  ArrowUpRight,
  CalendarClock,
  CalendarDays,
  CheckCircle2,
  Clock,
  Search,
  User,
} from "lucide-react";

import { completeNextAction, rescheduleNextAction } from "@/modules/01-buyer/api";
import {
  completeOpportunityNextAction,
  rescheduleOpportunityNextAction,
} from "@/modules/02-opportunity/api";
import { ApiClientError } from "@/shared/api/client";
import type { UnifiedDueAgendaItem } from "@/shared/api/dashboard";
import { PaginationBar, useDefaultPageSize } from "@/shared/components/PaginationBar";
import { useToast } from "@/shared/components/ToastProvider";
import { ModalDialog } from "@/shared/components/ui/Dialog";

interface DueAgendaPanelProps {
  items: UnifiedDueAgendaItem[];
  isLoading: boolean;
  isError: boolean;
  showAssignee: boolean;
}

function getTomorrowIso(): string {
  const d = new Date();
  d.setDate(d.getDate() + 1);
  const yyyy = d.getFullYear();
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  const dd = String(d.getDate()).padStart(2, "0");
  return `${yyyy}-${mm}-${dd}`;
}

function getOverdueDays(dueDateIso: string): number {
  const due = new Date(`${dueDateIso}T00:00:00Z`).getTime();
  const now = new Date();
  const todayUtc = Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate());
  const diff = Math.floor((todayUtc - due) / 86_400_000);
  return Math.max(1, diff);
}

function formatDateVi(isoDate: string): string {
  const parts = isoDate.split("-");
  return parts.length === 3 ? `${parts[2]}/${parts[1]}/${parts[0]}` : isoDate;
}

const PRIORITY_CLASSES: Record<string, string> = {
  A: "bg-red-50 text-red-700 border border-red-200/80",
  B: "bg-amber-50 text-amber-800 border border-amber-200/80",
  C: "bg-slate-100 text-slate-600 border border-slate-200",
};

export function DueAgendaPanel({
  items,
  isLoading,
  isError,
  showAssignee,
}: DueAgendaPanelProps) {
  const queryClient = useQueryClient();
  const pageSize = useDefaultPageSize();
  const { notify } = useToast();

  const [kindFilter, setKindFilter] = useState<"" | "buyer" | "opportunity">("");
  const [dueFilter, setDueFilter] = useState<"" | "overdue" | "today">("");
  const [searchText, setSearchText] = useState("");
  const [page, setPage] = useState(1);

  // Action Modals
  const [completeTarget, setCompleteTarget] = useState<UnifiedDueAgendaItem | null>(null);
  const [completeResult, setCompleteResult] = useState("");

  const [rescheduleTarget, setRescheduleTarget] = useState<UnifiedDueAgendaItem | null>(null);
  const [rescheduleDate, setRescheduleDate] = useState(getTomorrowIso);
  const [rescheduleReason, setRescheduleReason] = useState("");

  function invalidateAllRelated() {
    void queryClient.invalidateQueries({ queryKey: ["dashboard", "unified"] });
    void queryClient.invalidateQueries({ queryKey: ["alerts"] });
    void queryClient.invalidateQueries({ queryKey: ["opportunity-alerts"] });
    void queryClient.invalidateQueries({ queryKey: ["buyers"] });
    void queryClient.invalidateQueries({ queryKey: ["opportunities"] });
  }

  const completeMutation = useMutation({
    mutationFn: async (vars: { item: UnifiedDueAgendaItem; result: string }) => {
      if (vars.item.kind === "buyer") {
        await completeNextAction(vars.item.next_action_id, vars.result);
      } else {
        await completeOpportunityNextAction(vars.item.next_action_id, vars.result);
      }
    },
    onSuccess: () => {
      setCompleteTarget(null);
      setCompleteResult("");
      notify({
        type: "ok",
        text: "Đã hoàn thành Next Action và tự động đóng cảnh báo tương ứng.",
      });
      invalidateAllRelated();
    },
    onError: (err) => {
      notify({
        type: "err",
        text: err instanceof ApiClientError ? err.message : "Hoàn thành Next Action thất bại.",
      });
    },
  });

  const rescheduleMutation = useMutation({
    mutationFn: async (vars: {
      item: UnifiedDueAgendaItem;
      newDate: string;
      reason: string;
    }) => {
      if (vars.item.kind === "buyer") {
        await rescheduleNextAction(vars.item.next_action_id, vars.newDate, vars.reason);
      } else {
        await rescheduleOpportunityNextAction(vars.item.next_action_id, vars.newDate, vars.reason);
      }
    },
    onSuccess: () => {
      setRescheduleTarget(null);
      setRescheduleReason("");
      notify({
        type: "ok",
        text: "Đã dời lịch Next Action và tự động đồng bộ cảnh báo.",
      });
      invalidateAllRelated();
    },
    onError: (err) => {
      notify({
        type: "err",
        text: err instanceof ApiClientError ? err.message : "Dời lịch Next Action thất bại.",
      });
    },
  });

  const filtered = useMemo(() => {
    const q = searchText.trim().toLowerCase();
    return items.filter((item) => {
      if (kindFilter && item.kind !== kindFilter) return false;
      if (dueFilter === "overdue" && !item.is_overdue) return false;
      if (dueFilter === "today" && item.is_overdue) return false;
      if (q) {
        const hay = `${item.title} ${item.description} ${item.assigned_user_name ?? ""}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [items, kindFilter, dueFilter, searchText]);

  const overdueCount = items.filter((i) => i.is_overdue).length;
  const todayCount = items.length - overdueCount;

  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const safePage = Math.min(page, totalPages);
  const paged = filtered.slice((safePage - 1) * pageSize, safePage * pageSize);

  function handleCompleteSubmit(e: FormEvent) {
    e.preventDefault();
    if (!completeTarget) return;
    const trimmed = completeResult.trim();
    if (!trimmed) {
      notify({ type: "err", text: "Vui lòng nhập kết quả hoàn thành công việc." });
      return;
    }
    completeMutation.mutate({ item: completeTarget, result: trimmed });
  }

  function handleRescheduleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!rescheduleTarget) return;
    const trimmed = rescheduleReason.trim();
    if (!rescheduleDate || !trimmed) {
      notify({ type: "err", text: "Vui lòng chọn ngày hạn mới và ghi rõ lý do dời lịch." });
      return;
    }
    rescheduleMutation.mutate({
      item: rescheduleTarget,
      newDate: rescheduleDate,
      reason: trimmed,
    });
  }

  return (
    <div className="space-y-3">
      {/* Toolbar & Quick Status Chips */}
      <div className="bento-card p-3 flex flex-wrap items-center gap-2">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="h-3.5 w-3.5 text-slate-400 absolute left-3 top-2.5" />
          <input
            type="text"
            value={searchText}
            onChange={(e) => {
              setSearchText(e.target.value);
              setPage(1);
            }}
            placeholder="Tìm theo mã/tên khách hàng, cơ hội, nội dung công việc, người phụ trách..."
            className="w-full rounded-xl border border-slate-200 bg-[#F8FAFF] focus:bg-white pl-9 pr-3 py-1.5 text-xs focus:outline-none focus:ring-2 focus:ring-brand-500/30"
          />
        </div>

        <select
          aria-label="Lọc theo phân hệ công việc"
          value={kindFilter}
          onChange={(e) => {
            setKindFilter(e.target.value as "" | "buyer" | "opportunity");
            setPage(1);
          }}
          className="rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs"
        >
          <option value="">Tất cả phân hệ ({items.length})</option>
          <option value="buyer">
            Khách hàng ({items.filter((i) => i.kind === "buyer").length})
          </option>
          <option value="opportunity">
            Cơ hội ({items.filter((i) => i.kind === "opportunity").length})
          </option>
        </select>

        <select
          aria-label="Lọc theo tình trạng hạn"
          value={dueFilter}
          onChange={(e) => {
            setDueFilter(e.target.value as "" | "overdue" | "today");
            setPage(1);
          }}
          className="rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs"
        >
          <option value="">Tất cả hạn ({items.length})</option>
          <option value="overdue">Quá hạn ({overdueCount})</option>
          <option value="today">Đến hạn hôm nay ({todayCount})</option>
        </select>
      </div>

      {isError ? (
        <div className="rounded-2xl bg-red-50 border border-red-200 p-6 text-center text-sm text-red-700">
          Không thể tải danh sách việc cần xử lý hôm nay & quá hạn.
        </div>
      ) : isLoading ? (
        <div className="bento-card p-8 text-center text-sm text-slate-500">
          Đang tải danh sách việc cần xử lý...
        </div>
      ) : filtered.length === 0 ? (
        <div className="bento-card p-8 text-center space-y-1.5">
          <CheckCircle2 className="h-8 w-8 text-emerald-500 mx-auto" />
          <p className="text-sm font-semibold text-slate-800">
            Không có đầu việc nào đến hạn hôm nay hoặc quá hạn
          </p>
          <p className="text-xs text-slate-500">
            Mọi Next Action của Khách hàng và Cơ hội kinh doanh trong phạm vi đều đúng tiến độ.
          </p>
        </div>
      ) : (
        <>
          {/* Desktop Clean Dense Table */}
          <div className="hidden md:block bento-card overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="crm-thead">
                  <tr>
                    <th className="px-3.5 py-2 whitespace-nowrap">Phân hệ & Hạn</th>
                    <th className="px-3.5 py-2 whitespace-nowrap">Khách hàng / Cơ hội</th>
                    <th className="px-3.5 py-2">Nội dung công việc (Next Action)</th>
                    {showAssignee && (
                      <th className="px-3.5 py-2 whitespace-nowrap">Người phụ trách</th>
                    )}
                    <th className="px-3.5 py-2 whitespace-nowrap text-right">Xử lý nhanh</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {paged.map((item) => {
                    const targetTo =
                      item.kind === "buyer"
                        ? `/buyers/${item.entity_id}`
                        : `/opportunities/${item.entity_id}`;
                    const overdueDays = item.is_overdue ? getOverdueDays(item.due_date) : 0;
                    return (
                      <tr key={item.id} className="align-middle">
                        <td className="px-3.5 py-2.5 whitespace-nowrap space-y-1">
                          <div className="flex items-center gap-1.5">
                            <span
                              className={`inline-block rounded-full px-2 py-0.5 text-[10px] font-bold ${
                                item.kind === "buyer"
                                  ? "bg-brand-50 text-brand-700"
                                  : "bg-indigo-50 text-indigo-700"
                              }`}
                            >
                              {item.kind === "buyer" ? "Khách hàng" : "Cơ hội"}
                            </span>
                            {item.priority && (
                              <span
                                className={`inline-block rounded-full px-1.5 py-0.5 text-[10px] font-bold ${
                                  PRIORITY_CLASSES[item.priority] ?? "bg-slate-100 text-slate-600"
                                }`}
                              >
                                Ưu tiên {item.priority}
                              </span>
                            )}
                          </div>
                          <div className="flex items-center gap-1.5">
                            <span
                              className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-semibold tabular-nums ${
                                item.is_overdue
                                  ? "bg-red-50 text-red-700 border border-red-200/80"
                                  : "bg-sky-50 text-sky-700 border border-sky-200/80"
                              }`}
                            >
                              <Clock className="h-3 w-3" />
                              {item.is_overdue ? `Quá hạn ${overdueDays} ngày` : "Hôm nay"}
                            </span>
                            <span className="text-[11px] text-slate-500 tabular-nums">
                              {formatDateVi(item.due_date)}
                            </span>
                          </div>
                        </td>

                        <td className="px-3.5 py-2.5 max-w-[260px]">
                          <Link
                            to={targetTo}
                            className="inline-flex items-center gap-1 font-semibold text-brand-700 hover:underline break-words"
                          >
                            <span>{item.title}</span>
                            <ArrowUpRight className="h-3.5 w-3.5 shrink-0" />
                          </Link>
                        </td>

                        <td className="px-3.5 py-2.5 max-w-[340px]">
                          <p className="text-slate-800 break-words leading-snug">
                            {item.description}
                          </p>
                        </td>

                        {showAssignee && (
                          <td className="px-3.5 py-2.5 whitespace-nowrap text-slate-700">
                            <span className="inline-flex items-center gap-1">
                              <User className="h-3.5 w-3.5 text-slate-400" />
                              {item.assigned_user_name ?? "—"}
                            </span>
                          </td>
                        )}

                        <td className="px-3.5 py-2.5 whitespace-nowrap text-right">
                          <div className="inline-flex items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => {
                                setCompleteTarget(item);
                                setCompleteResult("");
                              }}
                              className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white px-2.5 py-1 text-[11px] font-semibold transition-colors"
                            >
                              <CheckCircle2 className="h-3.5 w-3.5" />
                              Hoàn thành
                            </button>
                            <button
                              type="button"
                              onClick={() => {
                                setRescheduleTarget(item);
                                setRescheduleDate(getTomorrowIso());
                                setRescheduleReason("");
                              }}
                              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 px-2.5 py-1 text-[11px] font-medium transition-colors"
                            >
                              <CalendarDays className="h-3.5 w-3.5 text-slate-500" />
                              Dời lịch
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <div className="px-3.5 pb-2.5 bg-white">
              <PaginationBar
                page={safePage}
                totalPages={totalPages}
                totalItems={filtered.length}
                pageSize={pageSize}
                itemLabel="công việc"
                onPageChange={setPage}
              />
            </div>
          </div>

          {/* Mobile Cards */}
          <div className="md:hidden space-y-3">
            {paged.map((item) => {
              const targetTo =
                item.kind === "buyer"
                  ? `/buyers/${item.entity_id}`
                  : `/opportunities/${item.entity_id}`;
              const overdueDays = item.is_overdue ? getOverdueDays(item.due_date) : 0;
              return (
                <div
                  key={item.id}
                  className={`bento-card p-4 space-y-2.5 text-xs ${
                    item.is_overdue ? "border-red-200/90" : ""
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-1.5">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                          item.kind === "buyer"
                            ? "bg-brand-50 text-brand-700"
                            : "bg-indigo-50 text-indigo-700"
                        }`}
                      >
                        {item.kind === "buyer" ? "Khách hàng" : "Cơ hội"}
                      </span>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-semibold tabular-nums ${
                          item.is_overdue
                            ? "bg-red-50 text-red-700 border border-red-200/80"
                            : "bg-sky-50 text-sky-700 border border-sky-200/80"
                        }`}
                      >
                        {item.is_overdue ? `Quá hạn ${overdueDays} ngày` : "Hôm nay"}
                      </span>
                    </div>
                    <span className="text-[11px] text-slate-500 tabular-nums">
                      {formatDateVi(item.due_date)}
                    </span>
                  </div>

                  <div>
                    <Link
                      to={targetTo}
                      className="inline-flex items-center gap-1 text-sm font-semibold text-brand-700 hover:underline"
                    >
                      {item.title}
                      <ArrowUpRight className="h-3.5 w-3.5 shrink-0" />
                    </Link>
                    <p className="text-slate-700 mt-1">{item.description}</p>
                    {showAssignee && item.assigned_user_name && (
                      <p className="text-[11px] text-slate-500 mt-1">
                        Phụ trách: <strong>{item.assigned_user_name}</strong>
                      </p>
                    )}
                  </div>

                  <div className="grid grid-cols-2 gap-2 pt-2 border-t border-slate-100">
                    <button
                      type="button"
                      onClick={() => {
                        setCompleteTarget(item);
                        setCompleteResult("");
                      }}
                      className="min-h-[40px] inline-flex items-center justify-center gap-1.5 rounded-xl bg-emerald-600 text-white px-3 py-2 text-xs font-semibold"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Hoàn thành
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setRescheduleTarget(item);
                        setRescheduleDate(getTomorrowIso());
                        setRescheduleReason("");
                      }}
                      className="min-h-[40px] inline-flex items-center justify-center gap-1.5 rounded-xl border border-slate-200 bg-white text-slate-700 px-3 py-2 text-xs font-semibold"
                    >
                      <CalendarDays className="h-3.5 w-3.5" />
                      Dời lịch
                    </button>
                  </div>
                </div>
              );
            })}

            <PaginationBar
              page={safePage}
              totalPages={totalPages}
              totalItems={filtered.length}
              pageSize={pageSize}
              itemLabel="công việc"
              onPageChange={setPage}
            />
          </div>
        </>
      )}

      {/* Modal: Complete Next Action */}
      <ModalDialog
        open={Boolean(completeTarget)}
        onOpenChange={(open) => {
          if (!open) setCompleteTarget(null);
        }}
        title="Hoàn thành công việc (Next Action)"
        description={
          completeTarget
            ? `${completeTarget.title} · Hạn ${formatDateVi(completeTarget.due_date)}`
            : undefined
        }
        contentClassName="w-[94vw] max-w-lg"
      >
        {completeTarget && (
          <form onSubmit={handleCompleteSubmit} className="p-5 space-y-4 text-xs">
            <div className="rounded-xl bg-[#F8FAFF] border border-slate-200/80 p-3 space-y-1">
              <p className="text-[11px] font-semibold text-slate-500 flex items-center gap-1.5">
                <CalendarClock className="h-3.5 w-3.5 text-brand-600" />
                Nội dung công việc
              </p>
              <p className="text-slate-800 font-medium">{completeTarget.description}</p>
            </div>

            <div className="space-y-1.5">
              <label
                htmlFor="todo-complete-result"
                className="block font-semibold text-slate-700"
              >
                Kết quả thực hiện <span className="text-red-500">*</span>
              </label>
              <textarea
                id="todo-complete-result"
                required
                rows={3}
                value={completeResult}
                onChange={(e) => setCompleteResult(e.target.value)}
                placeholder="Ghi nhận kết quả đã trao đổi/xử lý với khách hàng..."
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-brand-500/30"
              />
            </div>

            <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-100">
              <button
                type="button"
                onClick={() => setCompleteTarget(null)}
                className="rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 px-3.5 py-2 text-xs font-medium"
              >
                Hủy
              </button>
              <button
                type="submit"
                disabled={completeMutation.isPending}
                className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 disabled:opacity-60 text-white px-4 py-2 text-xs font-semibold"
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
                {completeMutation.isPending ? "Đang lưu..." : "Xác nhận hoàn thành"}
              </button>
            </div>
          </form>
        )}
      </ModalDialog>

      {/* Modal: Reschedule Next Action */}
      <ModalDialog
        open={Boolean(rescheduleTarget)}
        onOpenChange={(open) => {
          if (!open) setRescheduleTarget(null);
        }}
        title="Dời lịch công việc (Next Action)"
        description={
          rescheduleTarget
            ? `${rescheduleTarget.title} · Hạn cũ ${formatDateVi(rescheduleTarget.due_date)}`
            : undefined
        }
        contentClassName="w-[94vw] max-w-lg"
      >
        {rescheduleTarget && (
          <form onSubmit={handleRescheduleSubmit} className="p-5 space-y-4 text-xs">
            <div className="rounded-xl bg-[#F8FAFF] border border-slate-200/80 p-3 space-y-1">
              <p className="text-[11px] font-semibold text-slate-500">Nội dung công việc</p>
              <p className="text-slate-800 font-medium">{rescheduleTarget.description}</p>
            </div>

            <div className="space-y-1.5">
              <label
                htmlFor="todo-reschedule-date"
                className="block font-semibold text-slate-700"
              >
                Ngày hạn mới <span className="text-red-500">*</span>
              </label>
              <input
                id="todo-reschedule-date"
                type="date"
                required
                value={rescheduleDate}
                onChange={(e) => setRescheduleDate(e.target.value)}
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs tabular-nums focus:outline-none focus:ring-2 focus:ring-brand-500/30"
              />
            </div>

            <div className="space-y-1.5">
              <label
                htmlFor="todo-reschedule-reason"
                className="block font-semibold text-slate-700"
              >
                Lý do dời lịch <span className="text-red-500">*</span>
              </label>
              <textarea
                id="todo-reschedule-reason"
                required
                rows={3}
                value={rescheduleReason}
                onChange={(e) => setRescheduleReason(e.target.value)}
                placeholder="Ghi rõ lý do cần thay đổi ngày hẹn (bắt buộc theo quy định quản trị)..."
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-brand-500/30"
              />
            </div>

            <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-100">
              <button
                type="button"
                onClick={() => setRescheduleTarget(null)}
                className="rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 px-3.5 py-2 text-xs font-medium"
              >
                Hủy
              </button>
              <button
                type="submit"
                disabled={rescheduleMutation.isPending}
                className="inline-flex items-center gap-1.5 rounded-xl bg-brand-600 hover:bg-brand-700 disabled:opacity-60 text-white px-4 py-2 text-xs font-semibold"
              >
                <CalendarDays className="h-3.5 w-3.5" />
                {rescheduleMutation.isPending ? "Đang lưu..." : "Xác nhận dời lịch"}
              </button>
            </div>
          </form>
        )}
      </ModalDialog>
    </div>
  );
}
