import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Eye, GitMerge, SearchCheck } from "lucide-react";

import {
  dismissDuplicateFlag,
  fetchDuplicateFlags,
  mergeIntraDepartmentBuyers,
  triggerDuplicateScan,
} from "@/modules/01-buyer/api";
import { ApiClientError } from "@/shared/api/client";
import { useAuth } from "@/shared/auth/AuthContext";
import { ConfirmModal, type ConfirmModalConfig } from "@/shared/components/ConfirmModal";
import { PaginationBar, useDefaultPageSize } from "@/shared/components/PaginationBar";
import { TabBar } from "@/shared/components/TabBar";
import { useToast } from "@/shared/components/ToastProvider";

const FLAG_STATUS_LABELS: Record<string, string> = {
  open: "Đang mở",
  confirmed_not_duplicate: "Không phải trùng",
  merged: "Đã hợp nhất",
  monitoring: "Đang quan sát",
};

export function DuplicatesAndDisputesPage({ embedded = false }: { embedded?: boolean } = {}) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const pageSize = useDefaultPageSize();
  const [confirmCfg, setConfirmCfg] = useState<ConfirmModalConfig | null>(null);

  const isDeptManager = user?.role === "dept_manager";
  const isSupervisor =
    user?.role === "group_manager" ||
    user?.role === "director" ||
    Boolean(user?.has_director_authority) ||
    (user?.role === "director_assistant" && (user.active_delegations?.length ?? 0) > 0);

  const [activeTab, setActiveTab] = useState<"intra" | "cross">(
    isDeptManager ? "intra" : "cross"
  );
  const [page, setPage] = useState(1);
  const [mergeTargetMap, setMergeTargetMap] = useState<Record<string, string>>({});
  const [noteMap, setNoteMap] = useState<Record<string, string>>({});
  const { notify: setBanner } = useToast();

  const flagsQuery = useQuery({
    queryKey: ["buyers", "duplicates"],
    queryFn: () => fetchDuplicateFlags(),
  });

  const scanMutation = useMutation({
    mutationFn: triggerDuplicateScan,
    onSuccess: (res) => {
      setBanner({
        type: "ok",
        text: `Đã quét trùng lặp xong (phát hiện mới: ${res.new_flags_created} cặp).`,
      });
      void queryClient.invalidateQueries({ queryKey: ["buyers"] });
      void queryClient.invalidateQueries({ queryKey: ["alerts"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard", "unified"] });
    },
    onError: (err) =>
      setBanner({
        type: "err",
        text: err instanceof ApiClientError ? err.message : "Quét trùng thất bại.",
      }),
  });

  const mergeMutation = useMutation({
    mutationFn: (payload: {
      target_buyer_id: string;
      source_buyer_ids: string[];
      reason: string;
    }) => mergeIntraDepartmentBuyers(payload),
    onSuccess: (merged) => {
      setBanner({
        type: "ok",
        text: `Đã hợp nhất thành công vào hồ sơ chính ${merged.buyer_code} và bảo toàn mã khách hàng cũ cùng lịch sử.`,
      });
      void queryClient.invalidateQueries({ queryKey: ["buyers"] });
      void queryClient.invalidateQueries({ queryKey: ["alerts"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard", "unified"] });
    },
    onError: (err) =>
      setBanner({
        type: "err",
        text: err instanceof ApiClientError ? err.message : "Hợp nhất thất bại.",
      }),
  });

  const dismissMutation = useMutation({
    mutationFn: ({ id, note }: { id: string; note: string }) =>
      dismissDuplicateFlag(id, note),
    onSuccess: () => {
      setBanner({ type: "ok", text: "Đã xác nhận không phải trùng." });
      void queryClient.invalidateQueries({ queryKey: ["buyers"] });
      void queryClient.invalidateQueries({ queryKey: ["alerts"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard", "unified"] });
    },
    onError: (err) =>
      setBanner({
        type: "err",
        text: err instanceof ApiClientError ? err.message : "Thao tác thất bại.",
      }),
  });

  const allFlags = flagsQuery.data ?? [];
  const intraFlags = allFlags.filter(
    (f) => f.scope === "intra_department" && f.buyer_a !== null && f.buyer_b !== null
  );
  const crossFlags = allFlags.filter((f) => f.scope !== "intra_department");

  const activeListLength = activeTab === "intra" ? intraFlags.length : crossFlags.length;
  const totalPages = Math.max(1, Math.ceil(activeListLength / pageSize));
  const safePage = Math.min(page, totalPages);
  const startIdx = (safePage - 1) * pageSize;
  const endIdx = safePage * pageSize;

  const pagedIntra = intraFlags.slice(startIdx, endIdx);
  const pagedCross = crossFlags.slice(startIdx, endIdx);

  return (
    <div className="space-y-3">
      {/* Compact Header */}
      {!embedded ? (
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
          <div className="flex flex-wrap items-baseline gap-2">
            <h1 className="text-lg sm:text-xl font-bold text-slate-900 flex items-center gap-2">
              <GitMerge className="h-5 w-5 text-brand-600" />
              Quản lý Trùng lặp Khách hàng
            </h1>
            <span className="text-xs text-slate-500">
              Trùng rõ ràng trong phòng bị chặn khi tạo mới; nghi trùng trong phòng do Trưởng phòng xác minh & hợp nhất; trùng liên phòng chỉ phục vụ quan sát có hệ thống.
            </span>
          </div>
          <button
            type="button"
            disabled={scanMutation.isPending}
            onClick={() => scanMutation.mutate()}
            className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-white px-3.5 py-1.5 text-xs font-medium shrink-0 self-start"
          >
            <SearchCheck className="h-3.5 w-3.5" />
            {scanMutation.isPending ? "Đang quét..." : "Quét trùng lặp ngay"}
          </button>
        </div>
      ) : (
        <div className="bento-card p-3 flex flex-wrap items-center justify-between gap-2">
          <span className="text-xs text-slate-600">
            Trùng rõ ràng trong phòng được chặn khi tạo mới · Nghi trùng trong phòng do Trưởng phòng xác minh/hợp nhất · Trùng liên phòng chỉ phục vụ quan sát có hệ thống (tranh chấp xử lý nội bộ ngoài CRM).
          </span>
          <button
            type="button"
            disabled={scanMutation.isPending}
            onClick={() => scanMutation.mutate()}
            className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-800 px-3 py-1.5 text-xs font-medium shrink-0"
          >
            <SearchCheck className="h-3.5 w-3.5 text-brand-600" />
            {scanMutation.isPending ? "Đang quét..." : "Quét trùng lặp ngay"}
          </button>
        </div>
      )}

      {/* Tabs */}
      <TabBar
        className="shrink-0"
        activeId={activeTab}
        onChange={(next) => {
          setActiveTab(next);
          setPage(1);
        }}
        items={[
          { id: "intra" as const, label: "Trùng trong phòng", count: intraFlags.length },
          ...(isSupervisor
            ? [
                {
                  id: "cross" as const,
                  label: "Quan sát trùng liên phòng",
                  icon: Eye,
                  count: crossFlags.length,
                },
              ]
            : []),
        ]}
      />

      {/* Tab 1: Intra-department Table */}
      {activeTab === "intra" && (
        <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="crm-thead">
                <tr>
                  <th className="px-3 py-2 whitespace-nowrap">Mức độ</th>
                  <th className="px-3 py-2 whitespace-nowrap">Hồ sơ A</th>
                  <th className="px-3 py-2 whitespace-nowrap">Hồ sơ B</th>
                  <th className="px-3 py-2 whitespace-nowrap">Trạng thái</th>
                  {isDeptManager && (
                    <th className="px-3 py-2 whitespace-nowrap">Xử lý hợp nhất (Trưởng phòng)</th>
                  )}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {pagedIntra.length === 0 ? (
                  <tr className="crm-empty-row">
                    <td
                      colSpan={isDeptManager ? 5 : 4}
                      className="px-4 py-10 text-center text-sm text-slate-500"
                    >
                      Không có cảnh báo khách hàng trùng trong phòng.
                    </td>
                  </tr>
                ) : (
                  pagedIntra.map((flag) => {
                    const buyerA = flag.buyer_a!;
                    const buyerB = flag.buyer_b!;
                    const chosenPrimary = mergeTargetMap[flag.id] ?? buyerA.id;
                    const sourceId =
                      chosenPrimary === buyerA.id ? buyerB.id : buyerA.id;
                    return (
                      <tr key={flag.id} className="hover:bg-slate-50">
                        <td className="px-3 py-2 whitespace-nowrap">
                          <span
                            className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                              flag.match_level === "definite"
                                ? "bg-red-100 text-red-800"
                                : "bg-amber-100 text-amber-800"
                            }`}
                          >
                            {flag.match_level === "definite"
                              ? "Trùng rõ ràng"
                              : "Có khả năng trùng"}
                          </span>
                        </td>
                        <td className="px-3 py-2">
                          <p className="font-semibold text-slate-900 truncate max-w-[180px]">
                            {buyerA.display_name}
                          </p>
                          <p className="text-[10px] font-mono text-slate-500">
                            {buyerA.buyer_code} · {buyerA.department_code} ·{" "}
                            {buyerA.country_code}
                          </p>
                        </td>
                        <td className="px-3 py-2">
                          <p className="font-semibold text-slate-900 truncate max-w-[180px]">
                            {buyerB.display_name}
                          </p>
                          <p className="text-[10px] font-mono text-slate-500">
                            {buyerB.buyer_code} · {buyerB.department_code} ·{" "}
                            {buyerB.country_code}
                          </p>
                        </td>
                        <td className="px-3 py-2 whitespace-nowrap text-slate-600">
                          {FLAG_STATUS_LABELS[flag.status] ?? flag.status}
                        </td>
                        {isDeptManager && (
                          <td className="px-3 py-2 whitespace-nowrap">
                            {flag.status === "open" ? (
                              <div className="flex items-center gap-1.5">
                                <select
                                  name="duplicates_chosen_primary"
                                  value={chosenPrimary}
                                  onChange={(e) =>
                                    setMergeTargetMap((p) => ({
                                      ...p,
                                      [flag.id]: e.target.value,
                                    }))
                                  }
                                  className="rounded border border-slate-300 px-2 py-1 text-[11px] bg-white"
                                >
                                  <option value={buyerA.id}>
                                    Chính: {buyerA.buyer_code}
                                  </option>
                                  <option value={buyerB.id}>
                                    Chính: {buyerB.buyer_code}
                                  </option>
                                </select>
                                <input
                                  name="duplicates_note"
                                  value={noteMap[flag.id] ?? ""}
                                  onChange={(e) =>
                                    setNoteMap((p) => ({ ...p, [flag.id]: e.target.value }))
                                  }
                                  placeholder="Lý do..."
                                  className="w-28 rounded border border-slate-300 px-2 py-1 text-[11px]"
                                />
                                <button
                                  type="button"
                                  onClick={() => {
                                    const primaryObj =
                                      chosenPrimary === buyerA.id ? buyerA : buyerB;
                                    const sourceObj =
                                      chosenPrimary === buyerA.id ? buyerB : buyerA;
                                    setConfirmCfg({
                                      title: "Xác nhận hợp nhất khách hàng trùng trong phòng",
                                      description:
                                        "Toàn bộ người liên hệ, lịch sử tương tác và việc chăm sóc từ hồ sơ gộp sẽ chuyển sang hồ sơ chính và bảo toàn lịch sử mã khách hàng cũ.",
                                      variant: "warning",
                                      confirmLabel: "Xác nhận hợp nhất",
                                      details: [
                                        {
                                          label: "Hồ sơ giữ chính",
                                          value: `${primaryObj.display_name} (${primaryObj.buyer_code})`,
                                        },
                                        {
                                          label: "Hồ sơ gộp vào",
                                          value: `${sourceObj.display_name} (${sourceObj.buyer_code})`,
                                        },
                                        {
                                          label: "Lý do hợp nhất",
                                          value:
                                            noteMap[flag.id] ||
                                            "Trưởng phòng xác minh hợp nhất trùng trong phòng",
                                        },
                                      ],
                                      onConfirm: () =>
                                        mergeMutation.mutateAsync({
                                          target_buyer_id: chosenPrimary,
                                          source_buyer_ids: [sourceId],
                                          reason:
                                            noteMap[flag.id] ||
                                            "Trưởng phòng xác minh hợp nhất trùng trong phòng",
                                        }),
                                    });
                                  }}
                                  className="rounded bg-brand-600 hover:bg-brand-700 text-white px-2.5 py-1 text-[11px] font-medium"
                                >
                                  Hợp nhất
                                </button>
                                <button
                                  type="button"
                                  onClick={() =>
                                    setConfirmCfg({
                                      title: "Xác nhận bỏ qua cảnh báo trùng",
                                      confirmLabel: "Không phải trùng",
                                      details: [
                                        {
                                          label: "Hồ sơ A",
                                          value: `${buyerA.display_name} (${buyerA.buyer_code})`,
                                        },
                                        {
                                          label: "Hồ sơ B",
                                          value: `${buyerB.display_name} (${buyerB.buyer_code})`,
                                        },
                                        {
                                          label: "Lý do",
                                          value:
                                            noteMap[flag.id] ||
                                            "Xác minh là 2 doanh nghiệp khác nhau",
                                        },
                                      ],
                                      onConfirm: () =>
                                        dismissMutation.mutateAsync({
                                          id: flag.id,
                                          note:
                                            noteMap[flag.id] ||
                                            "Xác minh là 2 doanh nghiệp khác nhau",
                                        }),
                                    })
                                  }
                                  className="rounded border border-slate-300 text-slate-600 hover:bg-slate-50 px-2 py-1 text-[11px] font-medium"
                                >
                                  Không trùng
                                </button>
                              </div>
                            ) : (
                              <span className="text-slate-400">—</span>
                            )}
                          </td>
                        )}
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
          {intraFlags.length > 0 && (
            <div className="shrink-0 px-3 pb-2 bg-white">
              <PaginationBar
                page={safePage}
                totalPages={totalPages}
                totalItems={intraFlags.length}
                pageSize={pageSize}
                itemLabel="cặp trùng"
                onPageChange={setPage}
              />
            </div>
          )}
        </div>
      )}

      {/* Tab 2: Cross-department Systematic Observation Only (No CRM Dispute Workflow) */}
      {activeTab === "cross" && isSupervisor && (
        <div className="space-y-2.5">
          <div className="rounded-xl bg-blue-50 border border-blue-200 px-3.5 py-2.5 text-xs text-blue-900 flex items-center gap-2">
            <Eye className="h-4 w-4 text-blue-600 shrink-0" />
            <span>
              <strong>Quan sát có hệ thống:</strong> Mọi phòng kinh doanh đều được phép tạo và khai thác hồ sơ khách hàng độc lập. Hệ thống tuyệt đối không tự động chặn tạo mới, không tự động gộp và không mở quy trình tranh chấp trên CRM — nếu phát sinh tranh chấp liên phòng sẽ được xử lý nội bộ (ngoài hệ thống) theo nguyên tắc quản trị.
            </span>
          </div>

          <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="crm-thead">
                  <tr>
                    <th className="px-3 py-2 whitespace-nowrap">Phạm vi</th>
                    <th className="px-3 py-2 whitespace-nowrap">Mức độ</th>
                    <th className="px-3 py-2">Phòng & Hồ sơ A</th>
                    <th className="px-3 py-2">Phòng & Hồ sơ B</th>
                    <th className="px-3 py-2 whitespace-nowrap">Trạng thái quan sát</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {pagedCross.length === 0 ? (
                    <tr className="crm-empty-row">
                      <td colSpan={5} className="px-4 py-10 text-center text-sm text-slate-500">
                        Chưa phát hiện cặp khách hàng trùng liên phòng nào trong phạm vi quan sát.
                      </td>
                    </tr>
                  ) : (
                    pagedCross.map((flag) => {
                      const isMasterLevel = flag.scope === "master_level";
                      return (
                        <tr key={flag.id} className="hover:bg-slate-50">
                          <td className="px-3 py-2 whitespace-nowrap">
                            <span
                              className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                                isMasterLevel
                                  ? "bg-indigo-100 text-indigo-800"
                                  : "bg-purple-100 text-purple-800"
                              }`}
                            >
                              {isMasterLevel
                                ? "Nghi trùng tầng Master"
                                : flag.scope === "cross_group"
                                  ? "Liên văn phòng (A – B)"
                                  : "Cùng văn phòng khác phòng"}
                            </span>
                          </td>
                          <td className="px-3 py-2 whitespace-nowrap">
                            <span className="rounded-full bg-amber-100 text-amber-900 px-2 py-0.5 text-[10px] font-medium">
                              {flag.match_level === "definite"
                                ? "Trùng rõ ràng"
                                : "Có khả năng trùng"}
                            </span>
                          </td>
                          <td className="px-3 py-2">
                            {isMasterLevel && flag.master_a ? (
                              <>
                                <p className="font-semibold text-slate-900 truncate max-w-[220px]">
                                  {flag.master_a.display_name}
                                </p>
                                <p className="text-[11px] font-mono text-indigo-700">
                                  {flag.master_a.master_buyer_code} · {flag.master_a.country_code}
                                </p>
                              </>
                            ) : flag.buyer_a ? (
                              <>
                                <p className="font-semibold text-slate-900 truncate max-w-[220px]">
                                  {flag.buyer_a.display_name}
                                </p>
                                <p className="text-[11px] text-slate-500">
                                  Phòng <strong>{flag.buyer_a.department_code}</strong> ·{" "}
                                  {flag.buyer_a.buyer_code}
                                </p>
                              </>
                            ) : (
                              <span className="text-slate-400">—</span>
                            )}
                          </td>
                          <td className="px-3 py-2">
                            {isMasterLevel && flag.master_b ? (
                              <>
                                <p className="font-semibold text-slate-900 truncate max-w-[220px]">
                                  {flag.master_b.display_name}
                                </p>
                                <p className="text-[11px] font-mono text-indigo-700">
                                  {flag.master_b.master_buyer_code} · {flag.master_b.country_code}
                                </p>
                              </>
                            ) : flag.buyer_b ? (
                              <>
                                <p className="font-semibold text-slate-900 truncate max-w-[220px]">
                                  {flag.buyer_b.display_name}
                                </p>
                                <p className="text-[11px] text-slate-500">
                                  Phòng <strong>{flag.buyer_b.department_code}</strong> ·{" "}
                                  {flag.buyer_b.buyer_code}
                                </p>
                              </>
                            ) : (
                              <span className="text-slate-400">—</span>
                            )}
                          </td>
                          <td className="px-3 py-2 whitespace-nowrap text-slate-600">
                            <div className="flex items-center gap-2">
                              <span className="rounded-full bg-slate-100 text-slate-700 px-2 py-0.5 text-[10px] font-medium">
                                {FLAG_STATUS_LABELS[flag.status] ?? flag.status}
                              </span>
                              {isMasterLevel && flag.status === "open" && (
                                <Link
                                  to={
                                    flag.master_a && flag.master_b
                                      ? `/buyers/masters?tab=directory&target=${flag.master_a.id}&source=${flag.master_b.id}`
                                      : "/buyers/masters?tab=directory"
                                  }
                                  className="rounded border border-indigo-200 bg-indigo-50 hover:bg-indigo-100 text-indigo-700 px-2 py-0.5 text-[10px] font-medium"
                                >
                                  Hợp nhất Master
                                </Link>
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
            {crossFlags.length > 0 && (
              <div className="shrink-0 px-3 pb-2 bg-white">
                <PaginationBar
                  page={safePage}
                  totalPages={totalPages}
                  totalItems={crossFlags.length}
                  pageSize={pageSize}
                  itemLabel="cặp quan sát"
                  onPageChange={setPage}
                />
              </div>
            )}
          </div>
        </div>
      )}

      <ConfirmModal config={confirmCfg} onClose={() => setConfirmCfg(null)} />
    </div>
  );
}
