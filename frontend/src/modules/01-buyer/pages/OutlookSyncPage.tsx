import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { EyeOff, Link2, Mail, RefreshCw, Search, X } from "lucide-react";

import {
  fetchBuyers,
  fetchOutlookStatus,
  fetchOutlookUnmatchedEmails,
  ignoreOutlookUnmatchedEmail,
  linkOutlookUnmatchedEmail,
  triggerOutlookSyncNow,
} from "@/modules/01-buyer/api";
import type { InteractionQuality } from "@/modules/01-buyer/types";
import { ApiClientError, apiFetch } from "@/shared/api/client";
import type { PaginatedResponse } from "@/shared/types/api";
import { ConfirmModal, type ConfirmModalConfig } from "@/shared/components/ConfirmModal";
import { PaginationBar, useDefaultPageSize } from "@/shared/components/PaginationBar";

export function OutlookSyncPage() {
  const queryClient = useQueryClient();
  const pageSize = useDefaultPageSize();
  const [page, setPage] = useState(1);
  const [selectedBuyerMap, setSelectedBuyerMap] = useState<Record<string, string>>({});
  const [selectedOppsMap, setSelectedOppsMap] = useState<Record<string, string[]>>({});
  const [qualityMap, setQualityMap] = useState<Record<string, InteractionQuality>>({});
  const [buyerSearchInput, setBuyerSearchInput] = useState("");
  const [debouncedBuyerSearch, setDebouncedBuyerSearch] = useState("");
  const [banner, setBanner] = useState<{ type: "ok" | "err"; text: string } | null>(null);
  const [confirmCfg, setConfirmCfg] = useState<ConfirmModalConfig | null>(null);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedBuyerSearch(buyerSearchInput.trim());
    }, 300);
    return () => window.clearTimeout(timer);
  }, [buyerSearchInput]);

  const syncModeLabel = (mode?: string) => {
    if (!mode) return "—";
    if (mode === "mock" || mode === "mock_sandbox") return "Chế độ mô phỏng (thử nghiệm)";
    if (mode === "graph" || mode === "microsoft_graph") return "Kết nối trực tiếp Microsoft 365 Graph API";
    return mode;
  };

  const syncStatusLabel = (st?: string) => {
    if (!st || st === "idle") return "Sẵn sàng";
    if (st === "syncing") return "Đang đồng bộ";
    if (st === "ok" || st === "synced") return "Hoàn tất";
    if (st === "error") return "Lỗi đồng bộ";
    return st;
  };

  const statusQuery = useQuery({
    queryKey: ["outlook", "status"],
    queryFn: fetchOutlookStatus,
  });
  const unmatchedQuery = useQuery({
    queryKey: ["outlook", "unmatched"],
    queryFn: fetchOutlookUnmatchedEmails,
  });
  const myBuyersQuery = useQuery({
    queryKey: ["buyers", "outlook-link-options", debouncedBuyerSearch],
    queryFn: () =>
      fetchBuyers({
        q: debouncedBuyerSearch || undefined,
        page: 1,
        page_size: 50,
      }),
  });
  const myOppsQuery = useQuery({
    queryKey: ["opportunities", "outlook-link-options"],
    queryFn: () =>
      apiFetch<
        PaginatedResponse<{
          id: string;
          opportunity_code: string;
          opportunity_name: string;
          buyer_id: string;
        }>
      >("/opportunities?page=1&page_size=100"),
  });

  const syncMutation = useMutation({
    mutationFn: triggerOutlookSyncNow,
    onSuccess: (res) => {
      setBanner({
        type: "ok",
        text: `Đồng bộ hoàn tất: ${res.synced_activities} thư tự liên kết, ${res.queued_unmatched} thư chờ xác nhận, ${res.skipped_duplicates} thư chống trùng, ${res.skipped_internal} thư nội bộ bỏ qua.`,
      });
      void queryClient.invalidateQueries({ queryKey: ["outlook"] });
      void queryClient.invalidateQueries({ queryKey: ["buyers"] });
    },
    onError: (err) =>
      setBanner({
        type: "err",
        text: err instanceof ApiClientError ? err.message : "Đồng bộ thư điện tử thất bại.",
      }),
  });

  const linkMutation = useMutation({
    mutationFn: ({
      emailId,
      buyerId,
      opportunityIds,
      quality,
    }: {
      emailId: string;
      buyerId: string;
      opportunityIds: string[];
      quality: InteractionQuality;
    }) =>
      linkOutlookUnmatchedEmail(emailId, {
        buyer_id: buyerId,
        opportunity_ids: opportunityIds,
        interaction_quality: quality,
      }),
    onSuccess: () => {
      setBanner({
        type: "ok",
        text: "Đã liên kết thư điện tử vào lịch sử tương tác của khách hàng & các cơ hội đã chọn.",
      });
      void queryClient.invalidateQueries({ queryKey: ["outlook"] });
      void queryClient.invalidateQueries({ queryKey: ["buyers"] });
      void queryClient.invalidateQueries({ queryKey: ["opportunities"] });
    },
    onError: (err) =>
      setBanner({
        type: "err",
        text: err instanceof ApiClientError ? err.message : "Liên kết thư điện tử thất bại.",
      }),
  });

  const ignoreMutation = useMutation({
    mutationFn: (emailId: string) => ignoreOutlookUnmatchedEmail(emailId),
    onSuccess: () => {
      setBanner({
        type: "ok",
        text: "Đã loại trừ thư cá nhân/không liên quan và xóa nội dung khỏi hàng đợi.",
      });
      void queryClient.invalidateQueries({ queryKey: ["outlook"] });
    },
    onError: (err) =>
      setBanner({
        type: "err",
        text: err instanceof ApiClientError ? err.message : "Thao tác thất bại.",
      }),
  });

  const status = statusQuery.data;
  const unmatched = unmatchedQuery.data ?? [];
  const buyers = myBuyersQuery.data?.items ?? [];
  const totalBuyersMatched = myBuyersQuery.data?.pagination.total_items ?? buyers.length;
  const totalPages = Math.max(1, Math.ceil(unmatched.length / pageSize));
  const safePage = Math.min(page, totalPages);
  const pagedUnmatched = unmatched.slice((safePage - 1) * pageSize, safePage * pageSize);

  return (
    <div className="space-y-3">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
        <div className="flex flex-wrap items-baseline gap-2">
          <h1 className="text-lg sm:text-xl font-bold text-slate-900 flex items-center gap-2">
            <Mail className="h-5 w-5 text-brand-600" />
            Đồng bộ thư điện tử công ty
          </h1>
          <span className="text-xs text-slate-500">
            Tự động ghi nhận thư công việc theo tài khoản nhân viên, chống trùng & không thu thập thư cá nhân
          </span>
        </div>
        <button
          type="button"
          disabled={syncMutation.isPending}
          onClick={() => syncMutation.mutate()}
          className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-brand-600 hover:bg-brand-700 disabled:opacity-60 text-white px-3.5 py-1.5 text-xs font-medium shrink-0 self-start"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${syncMutation.isPending ? "animate-spin" : ""}`} />
          {syncMutation.isPending ? "Đang đồng bộ..." : "Đồng bộ ngay"}
        </button>
      </div>

      {banner && (
        <div
          className={`shrink-0 rounded-lg border px-3.5 py-2 text-xs flex items-center justify-between ${
            banner.type === "ok"
              ? "bg-emerald-50 border-emerald-200 text-emerald-800"
              : "bg-red-50 border-red-200 text-red-700"
          }`}
        >
          <span>{banner.text}</span>
          <button
            type="button"
            aria-label="Đóng thông báo"
            onClick={() => setBanner(null)}
            className="opacity-70 hover:opacity-100"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {/* Compact Mailbox Status Strip */}
      <div className="shrink-0 grid grid-cols-1 sm:grid-cols-3 gap-2.5">
        <div className="bg-white rounded-xl border border-slate-200 px-3.5 py-2.5">
          <p className="text-[11px] text-slate-500">Hộp thư công ty liên kết</p>
          <p className="text-xs font-semibold text-slate-900 mt-0.5 truncate">
            {status?.mailbox_email ?? "—"}
          </p>
          <p className="text-[11px] text-slate-500 mt-0.5">
            Chế độ: <strong>{syncModeLabel(status?.provider_mode)}</strong>
          </p>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 px-3.5 py-2.5">
          <p className="text-[11px] text-slate-500">Lần đồng bộ gần nhất</p>
          <p className="text-xs font-semibold text-slate-900 mt-0.5">
            {status?.last_synced_at
              ? new Date(status.last_synced_at).toLocaleString("vi-VN")
              : "Chưa đồng bộ"}
          </p>
          <p className="text-[11px] text-slate-500 mt-0.5">
            Trạng thái: <strong>{syncStatusLabel(status?.sync_status)}</strong>
          </p>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 px-3.5 py-2.5">
          <p className="text-[11px] text-slate-500">Thư chờ xác nhận liên kết</p>
          <p className="text-lg font-bold text-slate-900 mt-0.5">
            {status?.pending_unmatched_count ?? 0}
          </p>
        </div>
      </div>

      {/* Confirmation Queue Table */}
      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        <div className="px-3.5 py-2 border-b border-slate-200 bg-slate-50/70 flex flex-wrap items-center justify-between gap-2">
          <div className="relative flex-1 min-w-[220px] max-w-md">
            <Search className="h-3.5 w-3.5 text-slate-400 absolute left-2.5 top-2" />
            <input
              aria-label="Tìm nhanh khách hàng để liên kết thư"
              value={buyerSearchInput}
              onChange={(e) => setBuyerSearchInput(e.target.value)}
              placeholder="Tìm nhanh khách hàng (tên công ty, mã khách hàng) để gán..."
              className="w-full rounded-lg border border-slate-300 bg-white pl-8 pr-2.5 py-1 text-xs focus:outline-none focus:ring-2 focus:ring-brand-500"
            />
          </div>
          <span className="text-[11px] text-slate-500">
            {myBuyersQuery.isFetching
              ? "Đang tìm khách hàng..."
              : `Hiển thị ${buyers.length} / ${totalBuyersMatched} khách hàng để chọn liên kết`}
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="crm-thead">
              <tr>
                <th className="px-3 py-2 whitespace-nowrap">Chiều / Lý do</th>
                <th className="px-3 py-2">Tiêu đề & Đối tác</th>
                <th className="px-3 text-center whitespace-nowrap">Thời điểm</th>
                <th className="px-3 py-2 whitespace-nowrap">Liên kết khách hàng & Thao tác</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {pagedUnmatched.length === 0 ? (
                <tr className="crm-empty-row">
                  <td colSpan={4} className="px-4 py-10 text-center text-sm text-slate-500">
                    Không có thư nào đang chờ xác nhận liên kết khách hàng.
                  </td>
                </tr>
              ) : (
                pagedUnmatched.map((item) => {
                  const chosenBuyerId =
                    selectedBuyerMap[item.id] ?? item.candidate_buyer_ids[0] ?? "";
                  const buyerOpps = (myOppsQuery.data?.items ?? []).filter(
                    (o) => o.buyer_id === chosenBuyerId
                  );
                  const chosenOppIds = (selectedOppsMap[item.id] ?? []).filter((id) =>
                    buyerOpps.some((o) => o.id === id)
                  );
                  const chosenQuality: InteractionQuality =
                    qualityMap[item.id] ??
                    (item.email_direction === "inbound" ? "substantive" : "ordinary");
                  return (
                    <tr key={item.id} className="hover:bg-slate-50">
                      <td className="px-3 py-2 whitespace-nowrap">
                        <div className="flex flex-col gap-1 items-start">
                          <span
                            className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                              item.email_direction === "inbound"
                                ? "bg-emerald-100 text-emerald-800"
                                : "bg-blue-100 text-blue-800"
                            }`}
                          >
                            {item.email_direction === "inbound" ? "Thư đến" : "Thư gửi đi"}
                          </span>
                          <span className="rounded bg-amber-100 text-amber-900 px-1.5 py-0.5 text-[10px]">
                            {item.match_reason === "ambiguous_multiple_buyers"
                              ? "Khớp nhiều khách hàng"
                              : "Chưa khớp liên hệ"}
                          </span>
                        </div>
                      </td>
                      <td className="px-3 py-2 max-w-[280px]">
                        <p
                          className="font-semibold text-slate-900 truncate"
                          title={item.email_subject || "(Không có tiêu đề)"}
                        >
                          {item.email_subject || "(Không có tiêu đề)"}
                        </p>
                        <p
                          className="text-[11px] text-slate-500 truncate"
                          title={item.counterparty_emails.join(", ")}
                        >
                          Đối tác: {item.counterparty_emails.join(", ")}
                        </p>
                        {item.email_body_preview && (
                          <p
                            className="text-[11px] text-slate-400 truncate"
                            title={item.email_body_preview}
                          >
                            {item.email_body_preview}
                          </p>
                        )}
                      </td>
                      <td className="px-3 py-2 text-center whitespace-nowrap text-slate-500 tabular-nums">
                        {new Date(item.occurred_at).toLocaleString("vi-VN")}
                      </td>
                      <td className="px-3 py-2">
                        <div className="space-y-1.5">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <select
                            aria-label="Chọn khách hàng để liên kết thư"
                            value={chosenBuyerId}
                            onChange={(e) => {
                              setSelectedBuyerMap((prev) => ({
                                ...prev,
                                [item.id]: e.target.value,
                              }));
                              setSelectedOppsMap((prev) => ({ ...prev, [item.id]: [] }));
                            }}
                            className="w-56 rounded border border-slate-300 px-2 py-1 text-[11px] bg-white"
                          >
                            <option value="">-- Chọn khách hàng --</option>
                            {buyers.map((b) => (
                              <option key={b.id} value={b.id}>
                                {b.buyer_code} — {b.display_name}
                              </option>
                            ))}
                          </select>
                          <select
                            aria-label="Chọn mức độ tương tác"
                            value={chosenQuality}
                            onChange={(e) =>
                              setQualityMap((prev) => ({
                                ...prev,
                                [item.id]: e.target.value as InteractionQuality,
                              }))
                            }
                            className="min-w-[115px] rounded border border-slate-300 px-2 py-1 text-[11px] bg-white"
                          >
                            <option value="ordinary">Thông thường</option>
                            <option value="substantive">Thực chất</option>
                          </select>
                          <button
                            type="button"
                            disabled={!chosenBuyerId || linkMutation.isPending}
                            onClick={() =>
                              linkMutation.mutate({
                                emailId: item.id,
                                buyerId: chosenBuyerId,
                                opportunityIds: chosenOppIds,
                                quality: chosenQuality,
                              })
                            }
                            className="inline-flex items-center gap-1 rounded bg-brand-600 hover:bg-brand-700 text-white px-2.5 py-1 text-[11px] font-medium disabled:opacity-50"
                          >
                            <Link2 className="h-3 w-3" />
                            Liên kết
                          </button>
                          <button
                            type="button"
                            disabled={ignoreMutation.isPending}
                            onClick={() =>
                              setConfirmCfg({
                                title: "Đánh dấu thư cá nhân / không liên quan",
                                description:
                                  "Nội dung xem trước và tiêu đề thư này sẽ bị xóa khỏi hàng đợi CRM để bảo vệ quyền riêng tư và không thể khôi phục.",
                                variant: "warning",
                                confirmLabel: "Đánh dấu thư cá nhân",
                                details: [
                                  {
                                    label: "Tiêu đề",
                                    value: item.email_subject || "(Không có tiêu đề)",
                                  },
                                  {
                                    label: "Đối tác",
                                    value: item.counterparty_emails.join(", ") || "—",
                                  },
                                  {
                                    label: "Thời điểm",
                                    value: new Date(item.occurred_at).toLocaleString("vi-VN"),
                                  },
                                ],
                                onConfirm: () => ignoreMutation.mutateAsync(item.id),
                              })
                            }
                            className="inline-flex items-center gap-1 rounded border border-slate-300 text-slate-600 hover:bg-slate-50 px-2 py-1 text-[11px] font-medium"
                          >
                            <EyeOff className="h-3 w-3" />
                            Cá nhân
                          </button>
                        </div>
                        {buyerOpps.length > 0 && (
                          <div className="flex flex-wrap items-center gap-1">
                            <span className="text-[10px] text-slate-500">Gắn cơ hội (chọn nhiều):</span>
                            {buyerOpps.map((op) => {
                              const picked = chosenOppIds.includes(op.id);
                              return (
                                <button
                                  key={op.id}
                                  type="button"
                                  onClick={() =>
                                    setSelectedOppsMap((prev) => {
                                      const cur = prev[item.id] ?? [];
                                      return {
                                        ...prev,
                                        [item.id]: cur.includes(op.id)
                                          ? cur.filter((x) => x !== op.id)
                                          : [...cur, op.id],
                                      };
                                    })
                                  }
                                  className={`rounded-full px-2 py-0.5 text-[10px] border ${
                                    picked
                                      ? "bg-brand-600 text-white border-brand-600"
                                      : "bg-slate-50 text-slate-700 border-slate-300 hover:bg-slate-100"
                                  }`}
                                >
                                  {op.opportunity_code}
                                </button>
                              );
                            })}
                          </div>
                        )}
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
        {unmatched.length > 0 && (
          <div className="shrink-0 px-3 pb-2 bg-white">
            <PaginationBar
              page={safePage}
              totalPages={totalPages}
              totalItems={unmatched.length}
              pageSize={pageSize}
              itemLabel="thư chờ xác nhận"
              onPageChange={setPage}
            />
          </div>
        )}
      </div>

      <ConfirmModal
        config={confirmCfg}
        isSubmitting={ignoreMutation.isPending}
        onClose={() => setConfirmCfg(null)}
      />
    </div>
  );
}
