import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Eye, GitMerge, Scale, SearchCheck, X } from "lucide-react";

import {
  createDispute,
  dismissDuplicateFlag,
  fetchDisputes,
  fetchDuplicateFlags,
  mergeIntraDepartmentBuyers,
  resolveDispute,
  submitDisputeEvidence,
  triggerDuplicateScan,
} from "@/modules/01-buyer/api";
import {
  BUYER_STATUS_LABELS,
  DISPUTE_EVIDENCE_LABELS,
  type BuyerStatus,
  type DisputeEvidenceType,
} from "@/modules/01-buyer/types";
import { ApiClientError } from "@/shared/api/client";
import { useAuth } from "@/shared/auth/AuthContext";
import { ConfirmModal, type ConfirmModalConfig } from "@/shared/components/ConfirmModal";
import { PaginationBar, useDefaultPageSize } from "@/shared/components/PaginationBar";
import { TabBar } from "@/shared/components/TabBar";

const FLAG_STATUS_LABELS: Record<string, string> = {
  open: "Đang mở",
  confirmed_not_duplicate: "Không phải trùng",
  merged: "Đã hợp nhất",
  monitoring: "Đang giám sát",
  disputed: "Đang tranh chấp",
};

const DISPUTE_STATUS_LABELS: Record<string, string> = {
  open: "Đang mở",
  under_review: "Đang xem xét",
  resolved: "Đã giải quyết",
  closed: "Đã đóng",
};

export function DuplicatesAndDisputesPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const pageSize = useDefaultPageSize();
  const [confirmCfg, setConfirmCfg] = useState<ConfirmModalConfig | null>(null);

  const isDeptManager = user?.role === "dept_manager";
  const isSupervisor =
    user?.role === "group_manager" ||
    user?.role === "director" ||
    Boolean(user?.has_director_authority);

  const [activeTab, setActiveTab] = useState<"intra" | "cross" | "disputes">(
    isDeptManager ? "intra" : "cross"
  );
  const [page, setPage] = useState(1);
  const [selectedDisputeId, setSelectedDisputeId] = useState<string | null>(null);
  const [mergeTargetMap, setMergeTargetMap] = useState<Record<string, string>>({});
  const [noteMap, setNoteMap] = useState<Record<string, string>>({});
  const [evidenceBuyerMap, setEvidenceBuyerMap] = useState<Record<string, string>>({});
  const [evidenceTypeMap, setEvidenceTypeMap] = useState<Record<string, DisputeEvidenceType>>({});
  const [evidenceDescMap, setEvidenceDescMap] = useState<Record<string, string>>({});
  const [winnerMap, setWinnerMap] = useState<Record<string, string>>({});
  const [resolveReasonMap, setResolveReasonMap] = useState<Record<string, string>>({});
  const [banner, setBanner] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  const flagsQuery = useQuery({
    queryKey: ["buyers", "duplicates"],
    queryFn: () => fetchDuplicateFlags(),
  });
  const disputesQuery = useQuery({
    queryKey: ["buyers", "disputes"],
    queryFn: fetchDisputes,
  });

  const scanMutation = useMutation({
    mutationFn: triggerDuplicateScan,
    onSuccess: (res) => {
      setBanner({
        type: "ok",
        text: `Đã quét trùng lặp xong (phát hiện mới: ${res.new_flags_created} cặp).`,
      });
      void queryClient.invalidateQueries({ queryKey: ["buyers"] });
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
    },
    onError: (err) =>
      setBanner({
        type: "err",
        text: err instanceof ApiClientError ? err.message : "Thao tác thất bại.",
      }),
  });

  const openDisputeMutation = useMutation({
    mutationFn: ({ buyerIds, note }: { buyerIds: string[]; note?: string }) =>
      createDispute(buyerIds, note),
    onSuccess: (d) => {
      setActiveTab("disputes");
      setSelectedDisputeId(d.id);
      setBanner({
        type: "ok",
        text: `Đã mở hồ sơ tranh chấp ${d.dispute_code}. Các phòng liên quan có thể nộp bằng chứng thực tế.`,
      });
      void queryClient.invalidateQueries({ queryKey: ["buyers"] });
    },
    onError: (err) =>
      setBanner({
        type: "err",
        text: err instanceof ApiClientError ? err.message : "Mở tranh chấp thất bại.",
      }),
  });

  const evidenceMutation = useMutation({
    mutationFn: ({
      disputeId,
      buyerId,
      evidenceType,
      description,
    }: {
      disputeId: string;
      buyerId: string;
      evidenceType: DisputeEvidenceType;
      description: string;
    }) =>
      submitDisputeEvidence(disputeId, {
        buyer_id: buyerId,
        evidence_type: evidenceType,
        description,
      }),
    onSuccess: (_data, vars) => {
      setEvidenceDescMap((p) => ({ ...p, [vars.disputeId]: "" }));
      setBanner({
        type: "ok",
        text: "Đã ghi nhận bằng chứng phát triển khách hàng vào hồ sơ tranh chấp.",
      });
      void queryClient.invalidateQueries({ queryKey: ["buyers"] });
    },
    onError: (err) =>
      setBanner({
        type: "err",
        text: err instanceof ApiClientError ? err.message : "Nộp bằng chứng thất bại.",
      }),
  });

  const resolveMutation = useMutation({
    mutationFn: ({
      disputeId,
      winningBuyerId,
      reason,
    }: {
      disputeId: string;
      winningBuyerId: string;
      reason: string;
    }) => resolveDispute(disputeId, winningBuyerId, reason),
    onSuccess: (d) => {
      setBanner({
        type: "ok",
        text: `Đã chốt tranh chấp ${d.dispute_code}. Hồ sơ phòng còn lại đã tự động chuyển sang Ngừng khai thác và giữ nguyên lịch sử độc lập.`,
      });
      void queryClient.invalidateQueries({ queryKey: ["buyers"] });
    },
    onError: (err) =>
      setBanner({
        type: "err",
        text: err instanceof ApiClientError ? err.message : "Chốt tranh chấp thất bại.",
      }),
  });

  const allFlags = flagsQuery.data ?? [];
  const intraFlags = allFlags.filter((f) => f.scope === "intra_department");
  const crossFlags = allFlags.filter((f) => f.scope !== "intra_department");
  const disputes = disputesQuery.data ?? [];

  const activeListLength =
    activeTab === "intra"
      ? intraFlags.length
      : activeTab === "cross"
        ? crossFlags.length
        : disputes.length;
  const totalPages = Math.max(1, Math.ceil(activeListLength / pageSize));
  const safePage = Math.min(page, totalPages);
  const startIdx = (safePage - 1) * pageSize;
  const endIdx = safePage * pageSize;

  const pagedIntra = intraFlags.slice(startIdx, endIdx);
  const pagedCross = crossFlags.slice(startIdx, endIdx);
  const pagedDisputes = disputes.slice(startIdx, endIdx);
  const activeDispute = disputes.find((d) => d.id === selectedDisputeId) ?? null;

  return (
    <div className="space-y-3">
      {/* Compact Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
        <div className="flex flex-wrap items-baseline gap-2">
          <h1 className="text-lg sm:text-xl font-bold text-slate-900 flex items-center gap-2">
            <GitMerge className="h-5 w-5 text-brand-600" />
            Khách hàng trùng lặp & Giải quyết tranh chấp
          </h1>
          <span className="text-xs text-slate-500">
            Trùng trong phòng do Trưởng phòng xử lý; trùng liên phòng phục vụ giám sát & tranh chấp
          </span>
        </div>
        <button
          type="button"
          disabled={scanMutation.isPending}
          onClick={() => scanMutation.mutate()}
          className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-white px-3.5 py-1.5 text-xs font-medium shrink-0 self-start"
        >
          <SearchCheck className="h-3.5 w-3.5" />
          {scanMutation.isPending ? "Đang quét..." : "Quét trùng lặp ngay"}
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
          <button type="button" onClick={() => setBanner(null)} className="opacity-70 hover:opacity-100">
            <X className="h-3.5 w-3.5" />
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
                  label: "Giám sát trùng liên phòng",
                  count: crossFlags.length,
                },
              ]
            : []),
          {
            id: "disputes" as const,
            label: "Tranh chấp liên phòng",
            icon: Scale,
            count: disputes.length,
          },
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
                    const chosenPrimary = mergeTargetMap[flag.id] ?? flag.buyer_a.id;
                    const sourceId =
                      chosenPrimary === flag.buyer_a.id ? flag.buyer_b.id : flag.buyer_a.id;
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
                            {flag.buyer_a.display_name}
                          </p>
                          <p className="text-[10px] font-mono text-slate-500">
                            {flag.buyer_a.buyer_code} · {flag.buyer_a.department_code} ·{" "}
                            {flag.buyer_a.country_code}
                          </p>
                        </td>
                        <td className="px-3 py-2">
                          <p className="font-semibold text-slate-900 truncate max-w-[180px]">
                            {flag.buyer_b.display_name}
                          </p>
                          <p className="text-[10px] font-mono text-slate-500">
                            {flag.buyer_b.buyer_code} · {flag.buyer_b.department_code} ·{" "}
                            {flag.buyer_b.country_code}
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
                                  value={chosenPrimary}
                                  onChange={(e) =>
                                    setMergeTargetMap((p) => ({
                                      ...p,
                                      [flag.id]: e.target.value,
                                    }))
                                  }
                                  className="rounded border border-slate-300 px-2 py-1 text-[11px] bg-white"
                                >
                                  <option value={flag.buyer_a.id}>
                                    Chính: {flag.buyer_a.buyer_code}
                                  </option>
                                  <option value={flag.buyer_b.id}>
                                    Chính: {flag.buyer_b.buyer_code}
                                  </option>
                                </select>
                                <input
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
                                      chosenPrimary === flag.buyer_a.id
                                        ? flag.buyer_a
                                        : flag.buyer_b;
                                    const sourceObj =
                                      chosenPrimary === flag.buyer_a.id
                                        ? flag.buyer_b
                                        : flag.buyer_a;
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
                                          value: `${flag.buyer_a.display_name} (${flag.buyer_a.buyer_code})`,
                                        },
                                        {
                                          label: "Hồ sơ B",
                                          value: `${flag.buyer_b.display_name} (${flag.buyer_b.buyer_code})`,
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

      {/* Tab 2: Cross-department Monitoring Table */}
      {activeTab === "cross" && isSupervisor && (
        <div className="space-y-2.5">
          <div className="rounded-xl bg-blue-50 border border-blue-200 px-3.5 py-2 text-xs text-blue-900 flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 text-blue-600 shrink-0" />
            <span>
              Phát hiện trùng liên phòng chỉ phục vụ giám sát quản trị. Các phòng khai thác độc lập khi chưa phát sinh tranh chấp; hệ thống không tự động gộp hoặc chuyển phòng.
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
                    <th className="px-3 py-2 whitespace-nowrap">Trạng thái</th>
                    <th className="px-3 py-2 whitespace-nowrap text-right">Thao tác</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {pagedCross.length === 0 ? (
                    <tr className="crm-empty-row">
                      <td colSpan={6} className="px-4 py-10 text-center text-sm text-slate-500">
                        Chưa phát hiện cặp khách hàng trùng liên phòng nào trong phạm vi giám sát.
                      </td>
                    </tr>
                  ) : (
                    pagedCross.map((flag) => (
                      <tr key={flag.id} className="hover:bg-slate-50">
                        <td className="px-3 py-2 whitespace-nowrap">
                          <span className="rounded-full bg-purple-100 text-purple-800 px-2 py-0.5 text-[10px] font-semibold">
                            {flag.scope === "cross_group"
                              ? "Liên nhóm (A – B)"
                              : "Cùng nhóm khác phòng"}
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
                          <p className="font-semibold text-slate-900 truncate max-w-[200px]">
                            {flag.buyer_a.display_name}
                          </p>
                          <p className="text-[11px] text-slate-500">
                            Phòng <strong>{flag.buyer_a.department_code}</strong> ·{" "}
                            {flag.buyer_a.buyer_code}
                          </p>
                        </td>
                        <td className="px-3 py-2">
                          <p className="font-semibold text-slate-900 truncate max-w-[200px]">
                            {flag.buyer_b.display_name}
                          </p>
                          <p className="text-[11px] text-slate-500">
                            Phòng <strong>{flag.buyer_b.department_code}</strong> ·{" "}
                            {flag.buyer_b.buyer_code}
                          </p>
                        </td>
                        <td className="px-3 py-2 whitespace-nowrap text-slate-600">
                          {FLAG_STATUS_LABELS[flag.status] ?? flag.status}
                        </td>
                        <td className="px-3 py-2 whitespace-nowrap text-right">
                          {flag.status === "monitoring" ? (
                            <button
                              type="button"
                              onClick={() =>
                                openDisputeMutation.mutate({
                                  buyerIds: [flag.buyer_a.id, flag.buyer_b.id],
                                  note: `Mở hồ sơ tranh chấp giữa ${flag.buyer_a.department_code} và ${flag.buyer_b.department_code}`,
                                })
                              }
                              className="rounded bg-amber-600 hover:bg-amber-700 text-white px-2.5 py-1 text-[11px] font-medium"
                            >
                              Mở tranh chấp
                            </button>
                          ) : (
                            <span className="text-slate-400">—</span>
                          )}
                        </td>
                      </tr>
                    ))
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
                  itemLabel="cặp giám sát"
                  onPageChange={setPage}
                />
              </div>
            )}
          </div>
        </div>
      )}

      {/* Tab 3: Disputes Table */}
      {activeTab === "disputes" && (
        <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="crm-thead">
                <tr>
                  <th className="px-3 py-2 whitespace-nowrap">Mã tranh chấp</th>
                  <th className="px-3 py-2 whitespace-nowrap">Phạm vi giám sát</th>
                  <th className="px-3 py-2">Các phòng liên quan</th>
                  <th className="px-3 py-2 whitespace-nowrap">Bằng chứng</th>
                  <th className="px-3 py-2 whitespace-nowrap">Trạng thái</th>
                  <th className="px-3 py-2 whitespace-nowrap text-right">Thao tác</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {pagedDisputes.length === 0 ? (
                  <tr className="crm-empty-row">
                    <td colSpan={6} className="px-4 py-10 text-center text-sm text-slate-500">
                      Chưa có hồ sơ tranh chấp nào.
                    </td>
                  </tr>
                ) : (
                  pagedDisputes.map((d) => (
                    <tr key={d.id} className="hover:bg-slate-50">
                      <td className="px-3 py-2 font-mono font-semibold text-slate-900 whitespace-nowrap">
                        {d.dispute_code}
                      </td>
                      <td className="px-3 py-2 whitespace-nowrap text-slate-600">
                        {d.scope === "cross_group"
                          ? "Liên nhóm (Giám đốc)"
                          : "Cùng nhóm (Trưởng nhóm)"}
                      </td>
                      <td className="px-3 py-2">
                        <div className="flex flex-wrap gap-1.5">
                          {d.parties.map((p, idx) => (
                            <span
                              key={p.buyer_id ?? idx}
                              className="rounded bg-slate-100 text-slate-800 px-2 py-0.5 text-[11px]"
                            >
                              <strong>{p.department_code}</strong> · {p.buyer_code} ({p.display_name})
                            </span>
                          ))}
                        </div>
                      </td>
                      <td className="px-3 py-2 whitespace-nowrap font-medium text-slate-700">
                        {d.evidences.length} bằng chứng
                      </td>
                      <td className="px-3 py-2 whitespace-nowrap">
                        <span
                          className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                            d.status === "resolved"
                              ? "bg-emerald-100 text-emerald-800"
                              : "bg-amber-100 text-amber-900"
                          }`}
                        >
                          {DISPUTE_STATUS_LABELS[d.status] ?? d.status}
                        </span>
                      </td>
                      <td className="px-3 py-2 whitespace-nowrap text-right">
                        <button
                          type="button"
                          onClick={() => setSelectedDisputeId(d.id)}
                          className="inline-flex items-center gap-1 rounded border border-brand-200 bg-brand-50 text-brand-700 hover:bg-brand-100 px-2.5 py-1 text-[11px] font-medium"
                        >
                          <Eye className="h-3 w-3" />
                          Chi tiết / Xử lý
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
          {disputes.length > 0 && (
            <div className="shrink-0 px-3 pb-2 bg-white">
              <PaginationBar
                page={safePage}
                totalPages={totalPages}
                totalItems={disputes.length}
                pageSize={pageSize}
                itemLabel="hồ sơ tranh chấp"
                onPageChange={setPage}
              />
            </div>
          )}
        </div>
      )}

      {/* Dispute Detail & Evidence/Resolution Modal */}
      {activeDispute && (() => {
        const d = activeDispute;
        const validParties = d.parties.filter((p) => p.buyer_id !== null);
        const evBuyerId = evidenceBuyerMap[d.id] ?? validParties[0]?.buyer_id ?? "";
        const evType = evidenceTypeMap[d.id] ?? "email_reply";
        const chosenWinner = winnerMap[d.id] ?? validParties[0]?.buyer_id ?? "";

        return (
          <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4">
            <div className="bg-white rounded-2xl shadow-xl border border-slate-200 w-full max-w-3xl max-h-[88vh] flex flex-col overflow-hidden">
              <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between shrink-0">
                <div>
                  <h2 className="text-base font-bold text-slate-900">
                    Hồ sơ tranh chấp {d.dispute_code}
                  </h2>
                  <p className="text-xs text-slate-500">
                    {d.scope === "cross_group"
                      ? "Liên nhóm (Giám đốc giám sát)"
                      : "Cùng nhóm (Trưởng nhóm giám sát)"}{" "}
                    · Trạng thái:{" "}
                    <strong>{DISPUTE_STATUS_LABELS[d.status] ?? d.status}</strong>
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setSelectedDisputeId(null)}
                  className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100"
                >
                  <X className="h-5 w-5" />
                </button>
              </div>

              <div className="flex-1 min-h-0 overflow-y-auto p-5 space-y-4 text-xs">
                {/* Parties Table */}
                <div className="rounded-xl border border-slate-200 overflow-hidden">
                  <table className="w-full text-xs text-left">
                    <thead className="crm-thead">
                      <tr>
                        <th className="px-3 py-2">Phòng</th>
                        <th className="px-3 py-2">Mã khách hàng</th>
                        <th className="px-3 py-2">Doanh nghiệp</th>
                        <th className="px-3 py-2">Trạng thái</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {d.parties.map((p, idx) => (
                        <tr key={p.buyer_id ?? idx}>
                          <td className="px-3 py-2 font-semibold">{p.department_code}</td>
                          <td className="px-3 py-2 font-mono">{p.buyer_code}</td>
                          <td className="px-3 py-2 font-medium text-slate-900">{p.display_name}</td>
                          <td className="px-3 py-2 text-slate-600">
                            {p.status
                              ? (BUYER_STATUS_LABELS[p.status as BuyerStatus] ?? p.status)
                              : "—"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {/* Submitted Evidence Table */}
                <div className="space-y-1.5">
                  <p className="font-semibold uppercase text-slate-500">
                    Bằng chứng thực tế đã nộp ({d.evidences.length})
                  </p>
                  <div className="rounded-xl border border-slate-200 overflow-hidden">
                    <table className="w-full text-xs text-left">
                      <thead className="crm-thead">
                        <tr>
                          <th className="px-3 py-1.5">Loại bằng chứng</th>
                          <th className="px-3 py-1.5">Mô tả chi tiết</th>
                          <th className="px-3 py-1.5">Người nộp</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {d.evidences.length === 0 ? (
                          <tr className="crm-empty-row">
                            <td colSpan={3} className="px-3 py-6 text-center text-slate-400">
                              Chưa có bằng chứng nào được nộp.
                            </td>
                          </tr>
                        ) : (
                          d.evidences.map((ev) => (
                            <tr key={ev.id}>
                              <td className="px-3 py-1.5 font-semibold text-slate-800 whitespace-nowrap">
                                {DISPUTE_EVIDENCE_LABELS[ev.evidence_type]}
                              </td>
                              <td className="px-3 py-1.5 text-slate-700">{ev.description}</td>
                              <td className="px-3 py-1.5 text-slate-500 whitespace-nowrap">
                                {ev.submitted_by_name ?? "—"}
                              </td>
                            </tr>
                          ))
                        )}
                      </tbody>
                    </table>
                  </div>
                </div>

                {d.status !== "resolved" && validParties.length > 0 && (
                  <div className="space-y-3 pt-2 border-t border-slate-200">
                    <p className="font-semibold text-slate-800">Nộp bổ sung bằng chứng</p>
                    <div className="grid grid-cols-1 sm:grid-cols-4 gap-2">
                      <select
                        value={evBuyerId}
                        onChange={(e) =>
                          setEvidenceBuyerMap((p) => ({ ...p, [d.id]: e.target.value }))
                        }
                        className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
                      >
                        {validParties.map((p) => (
                          <option key={p.buyer_id!} value={p.buyer_id!}>
                            {p.department_code} ({p.buyer_code})
                          </option>
                        ))}
                      </select>
                      <select
                        value={evType}
                        onChange={(e) =>
                          setEvidenceTypeMap((p) => ({
                            ...p,
                            [d.id]: e.target.value as DisputeEvidenceType,
                          }))
                        }
                        className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
                      >
                        {(
                          Object.entries(DISPUTE_EVIDENCE_LABELS) as [
                            DisputeEvidenceType,
                            string,
                          ][]
                        ).map(([k, label]) => (
                          <option key={k} value={k}>
                            {label}
                          </option>
                        ))}
                      </select>
                      <input
                        value={evidenceDescMap[d.id] ?? ""}
                        onChange={(e) =>
                          setEvidenceDescMap((p) => ({ ...p, [d.id]: e.target.value }))
                        }
                        placeholder="Mô tả bằng chứng (thư phản hồi, báo giá...) *"
                        className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                      />
                      <button
                        type="button"
                        onClick={() =>
                          evidenceMutation.mutate({
                            disputeId: d.id,
                            buyerId: evBuyerId,
                            evidenceType: evType,
                            description: evidenceDescMap[d.id] || "",
                          })
                        }
                        className="rounded-lg bg-slate-900 hover:bg-slate-800 text-white px-3 py-1.5 text-xs font-medium"
                      >
                        Nộp bằng chứng
                      </button>
                    </div>

                    {isSupervisor && (
                      <div className="space-y-2 pt-3 border-t border-slate-200">
                        <p className="font-semibold text-emerald-800">
                          Kết luận giải quyết tranh chấp
                        </p>
                        <div className="grid grid-cols-1 sm:grid-cols-4 gap-2">
                          <select
                            value={chosenWinner}
                            onChange={(e) =>
                              setWinnerMap((p) => ({ ...p, [d.id]: e.target.value }))
                            }
                            className="rounded-lg border border-emerald-300 px-2.5 py-1.5 text-xs bg-white"
                          >
                            {validParties.map((p) => (
                              <option key={p.buyer_id!} value={p.buyer_id!}>
                                Phòng thắng: {p.department_code} ({p.buyer_code})
                              </option>
                            ))}
                          </select>
                          <input
                            value={resolveReasonMap[d.id] ?? ""}
                            onChange={(e) =>
                              setResolveReasonMap((p) => ({ ...p, [d.id]: e.target.value }))
                            }
                            placeholder="Kết luận căn cứ bằng chứng thực tế (tối thiểu 10 ký tự) *"
                            className="sm:col-span-2 rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                          />
                          <button
                            type="button"
                            onClick={() => {
                              const winnerParty = validParties.find(
                                (p) => p.buyer_id === chosenWinner
                              );
                              setConfirmCfg({
                                title: `Xác nhận chốt giải quyết tranh chấp (${d.dispute_code})`,
                                description:
                                  "Hồ sơ của phòng không được giao quyền khai thác sẽ tự động chuyển sang Ngừng khai thác và giữ nguyên lịch sử độc lập.",
                                variant: "danger",
                                confirmLabel: "Chốt tranh chấp",
                                details: [
                                  { label: "Mã tranh chấp", value: d.dispute_code },
                                  {
                                    label: "Phòng được tiếp tục quản lý",
                                    value: winnerParty
                                      ? `${winnerParty.department_code} (${winnerParty.buyer_code})`
                                      : chosenWinner,
                                  },
                                  {
                                    label: "Kết luận căn cứ bằng chứng",
                                    value: resolveReasonMap[d.id] || "—",
                                  },
                                ],
                                onConfirm: () =>
                                  resolveMutation.mutateAsync({
                                    disputeId: d.id,
                                    winningBuyerId: chosenWinner,
                                    reason: resolveReasonMap[d.id] || "",
                                  }),
                              });
                            }}
                            className="rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white px-3 py-1.5 text-xs font-medium"
                          >
                            Chốt tranh chấp
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                )}

                {d.status === "resolved" && d.resolution_reason && (
                  <div className="rounded-lg bg-emerald-50 border border-emerald-200 p-3 text-xs text-emerald-900">
                    <strong>Kết luận:</strong> {d.resolution_reason}
                  </div>
                )}
              </div>
            </div>
          </div>
        );
      })()}

      <ConfirmModal config={confirmCfg} onClose={() => setConfirmCfg(null)} />
    </div>
  );
}
