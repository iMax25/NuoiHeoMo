import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowLeftRight,
  Building2,
  ExternalLink,
  GitMerge,
  Layers,
  Pencil,
  RefreshCw,
  Search,
  ShieldCheck,
  ShieldOff,
  X,
} from "lucide-react";

import {
  dismissDuplicateFlag,
  fetchBuyerMaster,
  fetchDuplicateFlags,
  fetchMasterOverview360,
  fetchMultiDepartmentMasters,
  mergeBuyerMasters,
  searchPublicBuyerMasters,
  triggerDuplicateScan,
  updateBuyerMaster,
  verifyBuyerMaster,
} from "@/modules/01-buyer/api";
import {
  BUYER_STATUS_BADGE_CLASSES,
  BUYER_STATUS_LABELS,
  BUYER_TYPE_LABELS,
  type BuyerDuplicateFlag,
  type BuyerMasterPublic,
  type BuyerStatus,
  type BuyerType,
  type MasterVerificationStatus,
} from "@/modules/01-buyer/types";
import { ApiClientError, apiFetch } from "@/shared/api/client";
import { useAuth } from "@/shared/auth/AuthContext";
import { ConfirmModal, type ConfirmModalConfig } from "@/shared/components/ConfirmModal";
import { PaginationBar, useDefaultPageSize } from "@/shared/components/PaginationBar";
import { TabBar } from "@/shared/components/TabBar";
import { useToast } from "@/shared/components/ToastProvider";
import type { BuyerTypeCatalog, Country } from "@/shared/types/api";
import { formatNumberVi } from "@/shared/utils/format";

interface MasterAsyncPickerProps {
  label: string;
  placeholder: string;
  selected: BuyerMasterPublic | null;
  excludeId?: string;
  onSelect: (master: BuyerMasterPublic | null) => void;
}

function MasterAsyncPicker({
  label,
  placeholder,
  selected,
  excludeId,
  onSelect,
}: MasterAsyncPickerProps) {
  const [queryText, setQueryText] = useState("");
  const [debouncedQuery, setDebouncedQuery] = useState("");
  const [open, setOpen] = useState(false);

  useEffect(() => {
    const trimmed = queryText.trim();
    if (!trimmed) {
      setDebouncedQuery("");
      return;
    }
    const timer = window.setTimeout(() => setDebouncedQuery(trimmed), 250);
    return () => window.clearTimeout(timer);
  }, [queryText]);

  const searchQuery = useQuery({
    queryKey: ["buyer-masters", "picker", debouncedQuery],
    queryFn: () =>
      searchPublicBuyerMasters({
        q: debouncedQuery || undefined,
        page: 1,
        page_size: 10,
      }),
    enabled: open,
    staleTime: 15_000,
  });

  const options = useMemo(
    () => (searchQuery.data?.items ?? []).filter((m) => m.id !== excludeId),
    [searchQuery.data?.items, excludeId]
  );

  return (
    <div className="relative">
      <label className="block font-medium text-slate-700 mb-1">{label}</label>
      {selected ? (
        <div className="flex items-center justify-between gap-2 rounded-lg border border-indigo-200 bg-indigo-50/60 px-2.5 py-2 text-xs">
          <div className="min-w-0">
            <span className="font-mono font-bold text-indigo-700 mr-1.5">
              {selected.master_buyer_code}
            </span>
            <span className="font-semibold text-slate-900 truncate">
              {selected.display_name}
            </span>
            <span className="text-slate-500 ml-1">
              ({selected.country_code} · {selected.active_department_count} phòng)
            </span>
          </div>
          <button
            type="button"
            onClick={() => {
              onSelect(null);
              setQueryText("");
            }}
            className="shrink-0 rounded p-0.5 text-slate-500 hover:bg-indigo-100 hover:text-slate-800"
            title="Xóa lựa chọn"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      ) : (
        <div className="relative">
          <Search className="h-3.5 w-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
          <input
            value={queryText}
            onFocus={() => setOpen(true)}
            onBlur={() => window.setTimeout(() => setOpen(false), 180)}
            onChange={(e) => {
              const val = e.target.value;
              setQueryText(val);
              setOpen(val.trim().length > 0);
            }}
            placeholder={placeholder}
            className="w-full rounded-lg border border-slate-300 bg-white pl-8 pr-2.5 py-2 text-xs"
          />
          {open && (
            <div className="absolute z-30 mt-1 w-full max-h-60 overflow-y-auto rounded-lg border border-slate-200 bg-white shadow-lg divide-y divide-slate-100">
              {searchQuery.isLoading || queryText.trim() !== debouncedQuery ? (
                <div className="p-3 text-center text-[11px] text-slate-500">
                  Đang tìm kiếm Master Buyer...
                </div>
              ) : options.length === 0 ? (
                <div className="p-3 text-center text-[11px] text-slate-500">
                  Không tìm thấy Master Buyer phù hợp.
                </div>
              ) : (
                options.map((m) => (
                  <button
                    key={m.id}
                    type="button"
                    onMouseDown={(e) => {
                      e.preventDefault();
                      onSelect(m);
                      setOpen(false);
                      setQueryText("");
                    }}
                    className="w-full text-left px-3 py-2 hover:bg-indigo-50/70 transition-colors"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-[11px] font-bold text-indigo-700">
                        {m.master_buyer_code}
                      </span>
                      <span className="text-[10px] text-slate-500">
                        {m.country_code} · {m.active_department_count} phòng
                      </span>
                    </div>
                    <p className="text-xs font-semibold text-slate-900 truncate">
                      {m.display_name}
                    </p>
                    {m.website && (
                      <p className="text-[10px] text-slate-500 truncate">{m.website}</p>
                    )}
                  </button>
                ))
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

interface GoldenRecordEditModalProps {
  master: BuyerMasterPublic;
  onClose: () => void;
  onSaved: (updated: BuyerMasterPublic) => void;
}

function GoldenRecordEditModal({ master, onClose, onSaved }: GoldenRecordEditModalProps) {
  const toast = useToast();
  const [legalName, setLegalName] = useState(master.legal_name ?? "");
  const [tradingName, setTradingName] = useState(master.trading_name ?? "");
  const [abbreviatedName, setAbbreviatedName] = useState(master.abbreviated_name ?? "");
  const [countryCode, setCountryCode] = useState(master.country_code);
  const [city, setCity] = useState(master.city_state_province ?? "");
  const [address, setAddress] = useState(master.detailed_address ?? "");
  const [website, setWebsite] = useState(master.website ?? "");
  const [buyerType, setBuyerType] = useState<BuyerType | "">(master.buyer_type ?? "");
  const [buyerTypeOther, setBuyerTypeOther] = useState(master.buyer_type_other_detail ?? "");
  const [reason, setReason] = useState("");

  const countriesQuery = useQuery({
    queryKey: ["catalogs", "countries", "active"],
    queryFn: () => apiFetch<Country[]>("/catalogs/countries?active_only=true"),
  });
  const buyerTypesQuery = useQuery({
    queryKey: ["catalogs", "buyer-types", "active"],
    queryFn: () => apiFetch<BuyerTypeCatalog[]>("/catalogs/buyer-types?active_only=true"),
  });

  const sortedCountries = useMemo(
    () =>
      [...(countriesQuery.data ?? [])].sort((a, b) => a.name.localeCompare(b.name, "vi")),
    [countriesQuery.data]
  );

  const typeRequiresDetail = useMemo(() => {
    if (!buyerType) return false;
    const item = buyerTypesQuery.data?.find((t) => t.code === buyerType);
    return item ? item.requires_other_detail : buyerType === "other";
  }, [buyerType, buyerTypesQuery.data]);

  const updateMut = useMutation({
    mutationFn: () =>
      updateBuyerMaster(master.id, {
        legal_name: legalName.trim() || null,
        trading_name: tradingName.trim() || null,
        abbreviated_name: abbreviatedName.trim() || null,
        country_code: countryCode,
        city_state_province: city.trim() || null,
        detailed_address: address.trim() || null,
        website: website.trim() || null,
        buyer_type: buyerType || null,
        buyer_type_other_detail: typeRequiresDetail ? buyerTypeOther.trim() || null : null,
        reason: reason.trim(),
      }),
    onSuccess: (updated) => {
      toast.success(
        `Đã chuẩn hóa Golden Record ${updated.master_buyer_code} (không ghi đè hồ sơ riêng của các phòng).`
      );
      onSaved(updated);
    },
    onError: (err) => {
      toast.error(
        err instanceof ApiClientError
          ? err.message
          : "Không thể cập nhật thông tin Golden Record."
      );
    },
  });

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!legalName.trim() && !tradingName.trim() && !abbreviatedName.trim()) {
      toast.error("Cần nhập ít nhất một tên doanh nghiệp (Tên pháp lý, Thương mại hoặc Viết tắt).");
      return;
    }
    if (!countryCode) {
      toast.error("Quốc gia là bắt buộc.");
      return;
    }
    if (typeRequiresDetail && !buyerTypeOther.trim()) {
      toast.error("Khi chọn loại khách hàng 'Khác', bắt buộc ghi rõ chi tiết.");
      return;
    }
    if (reason.trim().length < 3) {
      toast.error("Bắt buộc nhập lý do chỉnh sửa Golden Record (tối thiểu 3 ký tự).");
      return;
    }
    updateMut.mutate();
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
      <div className="w-full max-w-2xl rounded-2xl bg-white shadow-xl border border-slate-200 max-h-[90vh] flex flex-col">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
          <div>
            <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
              <Pencil className="h-4 w-4 text-brand-600" />
              Chỉnh sửa Golden Record —{" "}
              <span className="font-mono text-indigo-700">{master.master_buyer_code}</span>
            </h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Cập nhật thông tin chuẩn hóa tầng Master toàn công ty. Dữ liệu khai thác của từng phòng kinh doanh được giữ nguyên độc lập.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="overflow-y-auto p-5 space-y-3 text-xs">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="block font-medium text-slate-700 mb-1">Tên pháp lý</label>
              <input
                value={legalName}
                onChange={(e) => setLegalName(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-1.5"
              />
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Tên thương mại</label>
              <input
                value={tradingName}
                onChange={(e) => setTradingName(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-1.5"
              />
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Tên viết tắt</label>
              <input
                value={abbreviatedName}
                onChange={(e) => setAbbreviatedName(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-1.5"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block font-medium text-slate-700 mb-1">Quốc gia *</label>
              <select
                value={countryCode}
                onChange={(e) => setCountryCode(e.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5"
              >
                {sortedCountries.map((c) => (
                  <option key={c.code} value={c.code}>
                    {c.name} ({c.code})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Website</label>
              <input
                value={website}
                onChange={(e) => setWebsite(e.target.value)}
                placeholder="https://example.com"
                className="w-full rounded-lg border border-slate-300 px-3 py-1.5"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block font-medium text-slate-700 mb-1">Thành phố / Tỉnh</label>
              <input
                value={city}
                onChange={(e) => setCity(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-1.5"
              />
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Loại khách hàng</label>
              <select
                value={buyerType}
                onChange={(e) => setBuyerType(e.target.value as BuyerType | "")}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5"
              >
                <option value="">-- Chưa phân loại --</option>
                {(buyerTypesQuery.data ?? []).map((t) => (
                  <option key={t.code} value={t.code}>
                    {BUYER_TYPE_LABELS[t.code as BuyerType] ?? t.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {typeRequiresDetail && (
            <div>
              <label className="block font-medium text-slate-700 mb-1">
                Chi tiết loại khách hàng *
              </label>
              <input
                value={buyerTypeOther}
                onChange={(e) => setBuyerTypeOther(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-1.5"
              />
            </div>
          )}

          <div>
            <label className="block font-medium text-slate-700 mb-1">Địa chỉ chi tiết</label>
            <input
              value={address}
              onChange={(e) => setAddress(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-1.5"
            />
          </div>

          <div>
            <label className="block font-medium text-slate-700 mb-1">
              Lý do chuẩn hóa Golden Record *
            </label>
            <textarea
              rows={2}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="VD: Chuẩn hóa tên pháp lý theo giấy phép kinh doanh / cập nhật tên miền chính thức..."
              className="w-full rounded-lg border border-slate-300 px-3 py-1.5"
            />
          </div>

          <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-slate-300 bg-white hover:bg-slate-50 px-3.5 py-1.5 font-medium text-slate-700"
            >
              Hủy
            </button>
            <button
              type="submit"
              disabled={updateMut.isPending}
              className="rounded-lg bg-brand-600 hover:bg-brand-700 disabled:opacity-50 text-white px-4 py-1.5 font-semibold"
            >
              {updateMut.isPending ? "Đang lưu..." : "Lưu Golden Record"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

export function BuyerMasterGovernancePage() {
  const { user } = useAuth();
  const toast = useToast();
  const queryClient = useQueryClient();
  const pageSize = useDefaultPageSize();
  const [searchParams, setSearchParams] = useSearchParams();

  const canObserveMultiDept = Boolean(
    user &&
      (user.role === "group_manager" ||
        user.role === "director" ||
        (user.role === "director_assistant" && user.active_delegations.length > 0))
  );
  const canGovernMaster = Boolean(
    user && (user.role === "director" || user.has_director_authority)
  );

  const initialTab =
    searchParams.get("tab") === "directory" && canGovernMaster
      ? "directory"
      : "multi_dept";

  const [activeTab, setActiveTab] = useState<"multi_dept" | "directory">(initialTab);
  const [selectedMasterId, setSelectedMasterId] = useState<string | null>(
    searchParams.get("masterId")
  );

  // Tab 1: Multi-dept state
  const [multiSearch, setMultiSearch] = useState("");
  const [multiPage, setMultiPage] = useState(1);

  // Tab 2: Directory, Duplicate Review & Merge state
  const [dirSearch, setDirSearch] = useState("");
  const [dirVerifyFilter, setDirVerifyFilter] = useState<MasterVerificationStatus | "">("");
  const [dirPage, setDirPage] = useState(1);
  const [mergeTarget, setMergeTarget] = useState<BuyerMasterPublic | null>(null);
  const [mergeSource, setMergeSource] = useState<BuyerMasterPublic | null>(null);
  const [mergeReason, setMergeReason] = useState("");
  const [editingMaster, setEditingMaster] = useState<BuyerMasterPublic | null>(null);
  const [dismissNotes, setDismissNotes] = useState<Record<string, string>>({});

  const [confirmCfg, setConfirmCfg] = useState<ConfirmModalConfig | null>(null);

  // Handle deep links (?masterId=... or ?tab=directory&target=...&source=...)
  useEffect(() => {
    const paramTab = searchParams.get("tab");
    const paramMid = searchParams.get("masterId");
    const paramTarget = searchParams.get("target");
    const paramSource = searchParams.get("source");

    if (paramTab === "directory" && canGovernMaster) {
      setActiveTab("directory");
    } else if (paramMid) {
      setSelectedMasterId(paramMid);
      setActiveTab("multi_dept");
    }

    if (canGovernMaster && paramTarget) {
      void fetchBuyerMaster(paramTarget)
        .then((m) => setMergeTarget(m))
        .catch(() => {});
    }
    if (canGovernMaster && paramSource) {
      void fetchBuyerMaster(paramSource)
        .then((m) => setMergeSource(m))
        .catch(() => {});
    }
  }, [searchParams, canGovernMaster]);

  const multiDeptQuery = useQuery({
    queryKey: ["buyer-masters", "multi-department", multiSearch, multiPage, pageSize],
    queryFn: () =>
      fetchMultiDepartmentMasters({
        q: multiSearch || undefined,
        page: multiPage,
        page_size: pageSize,
      }),
    enabled: canObserveMultiDept && activeTab === "multi_dept",
  });

  const overviewQuery = useQuery({
    queryKey: ["buyer-masters", "overview", selectedMasterId],
    queryFn: () => fetchMasterOverview360(selectedMasterId!),
    enabled: canObserveMultiDept && Boolean(selectedMasterId),
  });

  const directoryQuery = useQuery({
    queryKey: ["buyer-masters", "directory", dirSearch, dirVerifyFilter, dirPage, pageSize],
    queryFn: () =>
      searchPublicBuyerMasters({
        q: dirSearch || undefined,
        verification_status: dirVerifyFilter,
        page: dirPage,
        page_size: pageSize,
      }),
    enabled: canGovernMaster && activeTab === "directory",
  });

  const masterDupFlagsQuery = useQuery({
    queryKey: ["buyers", "duplicates", "master_level", "open"],
    queryFn: () => fetchDuplicateFlags({ scope: "master_level", status: "open" }),
    enabled: canGovernMaster && activeTab === "directory",
  });

  const scanDupMutation = useMutation({
    mutationFn: triggerDuplicateScan,
    onSuccess: (res) => {
      toast.success(`Đã quét nghi trùng tầng Master: phát hiện ${res.new_flags_created} cặp mới.`);
      void queryClient.invalidateQueries({ queryKey: ["buyers", "duplicates"] });
      void queryClient.invalidateQueries({ queryKey: ["alerts"] });
    },
    onError: (err) => {
      toast.error(err instanceof ApiClientError ? err.message : "Quét trùng lặp thất bại.");
    },
  });

  const dismissFlagMutation = useMutation({
    mutationFn: ({ flagId, note }: { flagId: string; note: string }) =>
      dismissDuplicateFlag(flagId, note),
    onSuccess: () => {
      toast.success("Đã đánh dấu cặp Master này không phải trùng lặp.");
      void queryClient.invalidateQueries({ queryKey: ["buyers", "duplicates"] });
      void queryClient.invalidateQueries({ queryKey: ["alerts"] });
    },
    onError: (err) => {
      toast.error(
        err instanceof ApiClientError ? err.message : "Không thể xác nhận không phải trùng."
      );
    },
  });

  const verifyMutation = useMutation({
    mutationFn: ({
      master,
      nextStatus,
    }: {
      master: BuyerMasterPublic;
      nextStatus: "verified" | "unverified";
    }) =>
      verifyBuyerMaster(
        master.id,
        nextStatus,
        nextStatus === "verified"
          ? "Xác minh chuẩn hóa Golden Record"
          : "Gỡ trạng thái xác minh Golden Record"
      ),
    onSuccess: (updated) => {
      toast.success(
        updated.verification_status === "verified"
          ? `Đã xác minh chuẩn hóa Master ${updated.master_buyer_code}.`
          : `Đã gỡ trạng thái xác minh cho Master ${updated.master_buyer_code}.`
      );
      void queryClient.invalidateQueries({ queryKey: ["buyer-masters"] });
    },
    onError: (err) => {
      toast.error(
        err instanceof ApiClientError
          ? err.message
          : "Không thể cập nhật trạng thái xác minh."
      );
    },
  });

  const mergeMutation = useMutation({
    mutationFn: () => {
      if (!mergeTarget || !mergeSource) {
        throw new Error("Thiếu thông tin Master cần hợp nhất.");
      }
      return mergeBuyerMasters(mergeTarget.id, [mergeSource.id], mergeReason.trim());
    },
    onSuccess: (merged) => {
      setMergeTarget(merged);
      setMergeSource(null);
      setMergeReason("");
      toast.success(
        `Đã hợp nhất thành công vào Master chính ${merged.master_buyer_code} (bảo toàn mã cũ, lịch sử và dữ liệu độc lập của từng phòng).`
      );
      void queryClient.invalidateQueries({ queryKey: ["buyer-masters"] });
      void queryClient.invalidateQueries({ queryKey: ["buyers", "duplicates"] });
      void queryClient.invalidateQueries({ queryKey: ["alerts"] });
    },
    onError: (err) => {
      toast.error(
        err instanceof ApiClientError ? err.message : "Không thể hợp nhất Master Buyer."
      );
    },
  });

  function selectMasterForOverview(masterId: string) {
    setSelectedMasterId(masterId);
    setSearchParams({ masterId });
  }

  function handleTabChange(nextTab: "multi_dept" | "directory") {
    setActiveTab(nextTab);
    const next = new URLSearchParams(searchParams);
    if (nextTab === "directory") {
      next.set("tab", "directory");
      next.delete("masterId");
    } else {
      next.delete("tab");
      next.delete("target");
      next.delete("source");
    }
    setSearchParams(next, { replace: true });
  }

  async function loadDuplicatePairIntoMerge(flag: BuyerDuplicateFlag) {
    if (!flag.master_a || !flag.master_b) return;
    try {
      const [mA, mB] = await Promise.all([
        fetchBuyerMaster(flag.master_a.id),
        fetchBuyerMaster(flag.master_b.id),
      ]);
      setMergeTarget(mA);
      setMergeSource(mB);
      const simVal = Number(flag.match_signals?.name_similarity ?? 0);
      setMergeReason(
        simVal > 0
          ? `Hợp nhất cặp nghi trùng ${mA.master_buyer_code} & ${mB.master_buyer_code} (độ tương đồng ${Math.round(simVal * 100)}%)`
          : `Hợp nhất cặp nghi trùng ${mA.master_buyer_code} & ${mB.master_buyer_code}`
      );
      toast.info(
        `Đã nạp ${mA.master_buyer_code} (chính) và ${mB.master_buyer_code} (nguồn) vào khung Hợp nhất.`
      );
    } catch (err) {
      toast.error(
        err instanceof ApiClientError ? err.message : "Không thể nạp thông tin cặp Master."
      );
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
        <div>
          <h1 className="text-lg sm:text-xl font-bold text-slate-900 flex items-center gap-2">
            <Building2 className="h-5 w-5 text-brand-600" />
            Quản trị Dữ liệu chủ Khách hàng (Master Buyer Back-Office)
          </h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Tầng dữ liệu chủ chạy ngầm phục vụ quan sát đa phòng & chuẩn hóa cấp điều hành — các phòng kinh doanh vẫn tạo, sửa và khai thác hồ sơ khách hàng hoàn toàn độc lập.
          </p>
        </div>
      </div>

      <TabBar
        activeId={activeTab}
        onChange={handleTabChange}
        items={[
          {
            id: "multi_dept" as const,
            label: "Quan sát Đa phòng & Master 360°",
            icon: Layers,
            count: multiDeptQuery.data?.pagination.total_items,
          },
          ...(canGovernMaster
            ? [
                {
                  id: "directory" as const,
                  label: "Danh mục, Trùng lặp & Hợp nhất Master",
                  icon: GitMerge,
                  count: masterDupFlagsQuery.data?.length || undefined,
                },
              ]
            : []),
        ]}
      />

      {/* TAB 1: Multi-Department Observation + Master Buyer 360° */}
      {activeTab === "multi_dept" && canObserveMultiDept && (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start">
          <div className="xl:col-span-7 bg-white rounded-xl border border-slate-200 overflow-hidden">
            <div className="p-3 border-b border-slate-100 flex flex-wrap items-center justify-between gap-2">
              <div className="relative flex-1 min-w-[220px] max-w-sm">
                <Search className="h-3.5 w-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  value={multiSearch}
                  onChange={(e) => {
                    setMultiSearch(e.target.value);
                    setMultiPage(1);
                  }}
                  placeholder="Tìm mã VD-BM..., tên doanh nghiệp, website..."
                  className="w-full rounded-lg border border-slate-300 pl-8 pr-3 py-1.5 text-xs"
                />
              </div>
              <span className="text-[11px] text-slate-500">
                Hiển thị Master có ≥ 2 phòng cùng khai thác trong phạm vi quản lý
              </span>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="crm-thead">
                  <tr>
                    <th className="px-3 text-left">Master Buyer</th>
                    <th className="px-3 text-center">Số phòng</th>
                    <th className="px-3 text-right">Cơ hội mở</th>
                    <th className="px-3 text-right">Đơn hàng</th>
                    <th className="px-3 text-right">Lợi nhuận (USD)</th>
                    <th className="px-3 text-center">Chi tiết</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {multiDeptQuery.isLoading ? (
                    <tr>
                      <td colSpan={6} className="p-6 text-center text-slate-500">
                        Đang tải danh sách Master đa phòng...
                      </td>
                    </tr>
                  ) : (multiDeptQuery.data?.items.length ?? 0) === 0 ? (
                    <tr>
                      <td colSpan={6} className="p-6 text-center text-slate-500">
                        Chưa có Master Buyer nào được từ 2 phòng trở lên cùng khai thác trong phạm vi quyền.
                      </td>
                    </tr>
                  ) : (
                    multiDeptQuery.data!.items.map((item) => {
                      const isSel = selectedMasterId === item.master.id;
                      return (
                        <tr
                          key={item.master.id}
                          onClick={() => selectMasterForOverview(item.master.id)}
                          className={`cursor-pointer transition-colors ${
                            isSel ? "bg-indigo-50/70" : "hover:bg-slate-50"
                          }`}
                        >
                          <td className="px-3 py-2.5">
                            <div className="flex items-center gap-1.5">
                              <span className="font-mono text-[11px] font-bold text-indigo-700">
                                {item.master.master_buyer_code}
                              </span>
                              {item.master.verification_status === "verified" && (
                                <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
                              )}
                            </div>
                            <p className="font-semibold text-slate-900">
                              {item.master.display_name}
                            </p>
                            <p className="text-[11px] text-slate-500">
                              {item.master.country_name ?? item.master.country_code} ·{" "}
                              {item.department_accounts
                                .map((a) => a.department_code)
                                .filter(Boolean)
                                .join(", ")}
                            </p>
                          </td>
                          <td className="px-3 py-2.5 text-center tabular-nums">
                            <span className="inline-flex items-center rounded-full bg-indigo-100 text-indigo-800 px-2 py-0.5 font-bold">
                              {item.active_department_count} phòng
                            </span>
                          </td>
                          <td className="px-3 py-2.5 text-right tabular-nums font-medium">
                            {item.total_active_opportunities}
                          </td>
                          <td className="px-3 py-2.5 text-right tabular-nums font-medium">
                            {item.total_orders}
                          </td>
                          <td className="px-3 py-2.5 text-right tabular-nums font-bold text-emerald-700">
                            {formatNumberVi(item.total_profit_usd)}
                          </td>
                          <td className="px-3 py-2.5 text-center">
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                selectMasterForOverview(item.master.id);
                              }}
                              className="rounded-lg border border-indigo-200 bg-white hover:bg-indigo-50 px-2 py-1 text-[11px] font-medium text-indigo-700"
                            >
                              360°
                            </button>
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>

            {multiDeptQuery.data && (
              <div className="px-3 pb-2">
                <PaginationBar
                  page={multiDeptQuery.data.pagination.page}
                  totalPages={multiDeptQuery.data.pagination.total_pages}
                  totalItems={multiDeptQuery.data.pagination.total_items}
                  pageSize={multiDeptQuery.data.pagination.page_size}
                  itemLabel="Master đa phòng"
                  onPageChange={setMultiPage}
                />
              </div>
            )}
          </div>

          {/* Right Panel: Master Buyer 360° Overview */}
          <div className="xl:col-span-5 bg-white rounded-xl border border-slate-200 p-4 space-y-4">
            {!selectedMasterId ? (
              <div className="py-12 text-center text-xs text-slate-500 space-y-1">
                <Building2 className="h-8 w-8 text-slate-300 mx-auto" />
                <p>Chọn một Master Buyer bên trái để xem Tổng quan Master Buyer 360°.</p>
              </div>
            ) : overviewQuery.isLoading ? (
              <div className="py-10 text-center text-xs text-slate-500">
                Đang tổng hợp Master Buyer 360°...
              </div>
            ) : overviewQuery.isError || !overviewQuery.data ? (
              <div className="rounded-lg bg-red-50 border border-red-200 p-3 text-xs text-red-700">
                Không thể tải tổng quan Master Buyer này hoặc nằm ngoài phạm vi quản lý.
              </div>
            ) : (
              <>
                <div className="space-y-1 border-b border-slate-100 pb-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-bold text-indigo-700 bg-indigo-50 px-2 py-0.5 rounded">
                        {overviewQuery.data.master.master_buyer_code}
                      </span>
                      <span
                        className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                          overviewQuery.data.master.verification_status === "verified"
                            ? "bg-emerald-50 text-emerald-700"
                            : "bg-slate-100 text-slate-600"
                        }`}
                      >
                        {overviewQuery.data.master.verification_status === "verified"
                          ? "Đã xác minh"
                          : "Chưa xác minh"}
                      </span>
                    </div>
                    {canGovernMaster && (
                      <button
                        type="button"
                        onClick={() => setEditingMaster(overviewQuery.data!.master)}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-200 hover:bg-slate-50 px-2 py-1 text-[11px] font-medium text-slate-700"
                      >
                        <Pencil className="h-3 w-3" />
                        Sửa Golden Record
                      </button>
                    )}
                  </div>
                  <h2 className="text-base font-bold text-slate-900">
                    {overviewQuery.data.master.display_name}
                  </h2>
                  <p className="text-xs text-slate-500">
                    {overviewQuery.data.master.country_name ??
                      overviewQuery.data.master.country_code}{" "}
                    · {overviewQuery.data.master.market_region_name ?? "—"}
                    {overviewQuery.data.master.website
                      ? ` · ${overviewQuery.data.master.website}`
                      : ""}
                  </p>
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-center">
                  <div className="rounded-lg bg-slate-50 p-2.5">
                    <p className="text-[10px] uppercase text-slate-500">Phòng khai thác</p>
                    <p className="text-sm font-bold text-indigo-700 tabular-nums mt-0.5">
                      {overviewQuery.data.active_department_count}
                    </p>
                  </div>
                  <div className="rounded-lg bg-slate-50 p-2.5">
                    <p className="text-[10px] uppercase text-slate-500">Cơ hội mở</p>
                    <p className="text-sm font-bold text-slate-900 tabular-nums mt-0.5">
                      {overviewQuery.data.total_active_opportunities}
                    </p>
                  </div>
                  <div className="rounded-lg bg-slate-50 p-2.5">
                    <p className="text-[10px] uppercase text-slate-500">Tổng đơn</p>
                    <p className="text-sm font-bold text-slate-900 tabular-nums mt-0.5">
                      {overviewQuery.data.total_orders}
                    </p>
                  </div>
                  <div className="rounded-lg bg-emerald-50 p-2.5">
                    <p className="text-[10px] uppercase text-emerald-700">Lợi nhuận USD</p>
                    <p className="text-sm font-bold text-emerald-800 tabular-nums mt-0.5">
                      {formatNumberVi(overviewQuery.data.total_profit_usd)}
                    </p>
                  </div>
                </div>

                <div className="space-y-2">
                  <h3 className="text-xs font-bold text-slate-700 uppercase">
                    Hồ sơ khai thác theo từng phòng ({overviewQuery.data.department_accounts.length})
                  </h3>
                  <div className="divide-y divide-slate-100 border border-slate-200 rounded-lg">
                    {overviewQuery.data.department_accounts.map((acc) => (
                      <div
                        key={acc.buyer_id}
                        className="p-2.5 flex items-center justify-between gap-2 text-xs"
                      >
                        <div className="min-w-0 space-y-0.5">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="font-bold text-slate-900">
                              Phòng {acc.department_code}
                            </span>
                            <span className="font-mono text-[11px] text-brand-700">
                              {acc.buyer_code}
                            </span>
                            <span
                              className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                                BUYER_STATUS_BADGE_CLASSES[acc.status as BuyerStatus] ??
                                "bg-slate-100 text-slate-700"
                              }`}
                            >
                              {BUYER_STATUS_LABELS[acc.status as BuyerStatus] ?? acc.status}
                            </span>
                          </div>
                          <p className="text-[11px] text-slate-500">
                            Phụ trách: {acc.owner_full_name ?? "Chưa phân công"} ·{" "}
                            {acc.active_opportunity_count} cơ hội · {acc.total_orders} đơn ·{" "}
                            <strong className="text-emerald-700 tabular-nums">
                              {formatNumberVi(acc.cumulative_profit_usd)} USD
                            </strong>
                          </p>
                        </div>
                        <Link
                          to={`/buyers/${acc.buyer_id}`}
                          className="shrink-0 inline-flex items-center gap-1 rounded-lg border border-slate-200 hover:bg-slate-50 px-2 py-1 text-[11px] font-medium text-brand-700"
                        >
                          Xem
                          <ExternalLink className="h-3 w-3" />
                        </Link>
                      </div>
                    ))}
                  </div>
                </div>

                {overviewQuery.data.legacy_master_codes.length > 0 && (
                  <div className="text-xs">
                    <p className="text-slate-500 mb-1">Mã Master cũ đã hợp nhất:</p>
                    <div className="flex flex-wrap gap-1">
                      {overviewQuery.data.legacy_master_codes.map((code) => (
                        <span
                          key={code}
                          className="font-mono rounded bg-indigo-50 text-indigo-800 px-2 py-0.5 text-[11px]"
                        >
                          {code}
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                {overviewQuery.data.edit_history.length > 0 && (
                  <div className="space-y-1.5">
                    <h3 className="text-xs font-bold text-slate-700 uppercase">
                      Lịch sử chỉnh sửa Master ({overviewQuery.data.edit_history.length})
                    </h3>
                    <ul className="divide-y divide-slate-100 border border-slate-200 rounded-lg max-h-44 overflow-y-auto text-[11px]">
                      {overviewQuery.data.edit_history.map((h) => (
                        <li key={h.id} className="p-2 space-y-0.5">
                          <div className="flex justify-between text-slate-500">
                            <span className="font-semibold text-slate-800">
                              {h.acted_by_name ?? "Quản trị dữ liệu chủ"}
                            </span>
                            <span>{new Date(h.acted_at).toLocaleString("vi-VN")}</span>
                          </div>
                          {h.change_reason && (
                            <p className="text-slate-600">{h.change_reason}</p>
                          )}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </>
            )}
          </div>
        </div>
      )}

      {/* TAB 2: Master Directory, Duplicate Review & Async Merge (Director / Full-Authority Assistant Only) */}
      {activeTab === "directory" && canGovernMaster && (
        <div className="space-y-4">
          {/* Section A: Master-Level Duplicate Review Queue */}
          <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
            <div className="p-3.5 border-b border-slate-100 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                  <AlertTriangle className="h-4 w-4 text-amber-600" />
                  Hàng đợi nghi trùng tầng Master Buyer ({masterDupFlagsQuery.data?.length ?? 0})
                </h2>
                <p className="text-[11px] text-slate-500 mt-0.5">
                  Các bản ghi Master có tên doanh nghiệp tương đồng cao cùng quốc gia cần Giám đốc xác minh gộp hoặc đánh dấu không phải trùng.
                </p>
              </div>
              <button
                type="button"
                disabled={scanDupMutation.isPending}
                onClick={() => scanDupMutation.mutate()}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-700"
              >
                <RefreshCw
                  className={`h-3.5 w-3.5 ${scanDupMutation.isPending ? "animate-spin" : ""}`}
                />
                Quét nghi trùng Master
              </button>
            </div>

            {masterDupFlagsQuery.isLoading ? (
              <div className="p-5 text-center text-xs text-slate-500">
                Đang tải hàng đợi nghi trùng Master...
              </div>
            ) : (masterDupFlagsQuery.data?.length ?? 0) === 0 ? (
              <div className="p-5 text-center text-xs text-slate-500">
                Không có cặp Master Buyer nghi trùng nào đang mở.
              </div>
            ) : (
              <div className="divide-y divide-slate-100">
                {masterDupFlagsQuery.data!.map((flag) => {
                  const simScore = Number(flag.match_signals?.name_similarity ?? 0);
                  const signalSummary = [
                    flag.match_signals?.same_domain ? "Trùng tên miền" : null,
                    simScore > 0 ? `Tên tương đồng ${Math.round(simScore * 100)}%` : null,
                    flag.match_signals?.same_country ? "Cùng quốc gia" : null,
                  ]
                    .filter(Boolean)
                    .join(" · ");
                  return (
                  <div
                    key={flag.id}
                    className="p-3.5 flex flex-col lg:flex-row lg:items-center justify-between gap-3 text-xs"
                  >
                    <div className="space-y-1 min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="rounded-full bg-amber-100 text-amber-800 px-2 py-0.5 text-[10px] font-bold">
                          {simScore > 0
                            ? `Tương đồng ${Math.round(simScore * 100)}%`
                            : flag.match_level === "definite"
                              ? "Trùng rõ ràng"
                              : "Nghi trùng mờ"}
                        </span>
                        <span className="font-mono font-bold text-indigo-700">
                          {flag.master_a?.master_buyer_code}
                        </span>
                        <span className="font-semibold text-slate-900">
                          {flag.master_a?.display_name}
                        </span>
                        <span className="text-slate-400">↔</span>
                        <span className="font-mono font-bold text-indigo-700">
                          {flag.master_b?.master_buyer_code}
                        </span>
                        <span className="font-semibold text-slate-900">
                          {flag.master_b?.display_name}
                        </span>
                      </div>
                      <p className="text-[11px] text-slate-500">
                        {signalSummary || flag.review_note || "Nghi trùng dữ liệu chủ tầng Master"}
                      </p>
                    </div>
                    <div className="flex flex-wrap items-center gap-2 shrink-0">
                      <button
                        type="button"
                        onClick={() => void loadDuplicatePairIntoMerge(flag)}
                        className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white px-2.5 py-1.5 text-[11px] font-semibold"
                      >
                        <GitMerge className="h-3.5 w-3.5" />
                        Nạp vào khung Hợp nhất
                      </button>
                      <input
                        value={dismissNotes[flag.id] ?? ""}
                        onChange={(e) =>
                          setDismissNotes((prev) => ({ ...prev, [flag.id]: e.target.value }))
                        }
                        placeholder="Ghi chú không trùng..."
                        className="rounded-lg border border-slate-300 px-2.5 py-1 text-[11px] w-40"
                      />
                      <button
                        type="button"
                        disabled={dismissFlagMutation.isPending}
                        onClick={() => {
                          const note =
                            (dismissNotes[flag.id] ?? "").trim() ||
                            "Giám đốc xác nhận 2 pháp nhân độc lập, không phải trùng";
                          setConfirmCfg({
                            title: "Xác nhận cặp Master không phải trùng lặp",
                            variant: "primary",
                            confirmLabel: "Đánh dấu không trùng",
                            details: [
                              {
                                label: "Master A",
                                value: `${flag.master_a?.master_buyer_code ?? ""} — ${flag.master_a?.display_name ?? ""}`,
                              },
                              {
                                label: "Master B",
                                value: `${flag.master_b?.master_buyer_code ?? ""} — ${flag.master_b?.display_name ?? ""}`,
                              },
                              { label: "Ghi chú", value: note },
                            ],
                            onConfirm: () =>
                              dismissFlagMutation.mutateAsync({ flagId: flag.id, note }),
                          });
                        }}
                        className="rounded-lg border border-slate-300 bg-white hover:bg-slate-50 px-2.5 py-1.5 text-[11px] font-medium text-slate-700"
                      >
                        Không phải trùng
                      </button>
                    </div>
                  </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* Section B: Master-Level Merge Box with 2 Independent Async Search Pickers */}
          <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                <GitMerge className="h-4 w-4 text-brand-600" />
                Hợp nhất 2 bản ghi Master Buyer trùng lặp (Cấp toàn công ty)
              </h2>
              {mergeTarget && mergeSource && (
                <button
                  type="button"
                  onClick={() => {
                    const prevT = mergeTarget;
                    setMergeTarget(mergeSource);
                    setMergeSource(prevT);
                  }}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-200 hover:bg-slate-50 px-2.5 py-1 text-[11px] font-medium text-slate-700"
                >
                  <ArrowLeftRight className="h-3.5 w-3.5" />
                  Đảo chính / nguồn
                </button>
              )}
            </div>
            <p className="text-xs text-slate-500">
              Tìm và chọn độc lập 2 bản ghi trên toàn bộ danh mục Master. Hệ thống chuyển liên kết hồ sơ các phòng về Master chính, bảo toàn mã Master cũ & lịch sử mà <strong>không ghi đè thông tin riêng của các phòng</strong>. Nếu có phòng tồn tại đồng thời ở cả 2 Master, hệ thống sẽ chặn để Trưởng phòng gộp nội bộ trước.
            </p>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs items-end">
              <MasterAsyncPicker
                label="Master chính (giữ lại) *"
                placeholder="Gõ mã VD-BM, tên công ty hoặc domain..."
                selected={mergeTarget}
                excludeId={mergeSource?.id}
                onSelect={setMergeTarget}
              />
              <MasterAsyncPicker
                label="Master nguồn (gộp vào chính) *"
                placeholder="Gõ mã VD-BM, tên công ty hoặc domain..."
                selected={mergeSource}
                excludeId={mergeTarget?.id}
                onSelect={setMergeSource}
              />
              <div>
                <label className="block font-medium text-slate-700 mb-1">
                  Lý do hợp nhất *
                </label>
                <div className="flex gap-2">
                  <input
                    value={mergeReason}
                    onChange={(e) => setMergeReason(e.target.value)}
                    placeholder="VD: Cùng 1 pháp nhân, sai chính tả tên..."
                    className="flex-1 rounded-lg border border-slate-300 px-2.5 py-2"
                  />
                  <button
                    type="button"
                    disabled={
                      !mergeTarget ||
                      !mergeSource ||
                      mergeReason.trim().length < 3 ||
                      mergeMutation.isPending
                    }
                    onClick={() => {
                      if (!mergeTarget || !mergeSource) return;
                      setConfirmCfg({
                        title: "Xác nhận hợp nhất tầng Master Buyer",
                        variant: "warning",
                        confirmLabel: "Thực hiện hợp nhất",
                        details: [
                          {
                            label: "Master chính (giữ lại)",
                            value: `${mergeTarget.master_buyer_code} — ${mergeTarget.display_name}`,
                          },
                          {
                            label: "Master nguồn (bị gộp)",
                            value: `${mergeSource.master_buyer_code} — ${mergeSource.display_name}`,
                          },
                          { label: "Lý do hợp nhất", value: mergeReason.trim() },
                        ],
                        onConfirm: () => mergeMutation.mutateAsync(),
                      });
                    }}
                    className="shrink-0 rounded-lg bg-brand-600 hover:bg-brand-700 disabled:opacity-50 text-white px-3.5 py-2 font-semibold"
                  >
                    Hợp nhất
                  </button>
                </div>
              </div>
            </div>
          </div>

          {/* Section C: Master Directory Table */}
          <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
            <div className="p-3 border-b border-slate-100 flex flex-wrap items-center justify-between gap-2">
              <div className="relative flex-1 min-w-[220px] max-w-sm">
                <Search className="h-3.5 w-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  value={dirSearch}
                  onChange={(e) => {
                    setDirSearch(e.target.value);
                    setDirPage(1);
                  }}
                  placeholder="Tìm kiếm danh mục Master Buyer (mã, tên, domain)..."
                  className="w-full rounded-lg border border-slate-300 pl-8 pr-3 py-1.5 text-xs"
                />
              </div>
              <select
                value={dirVerifyFilter}
                onChange={(e) => {
                  setDirVerifyFilter(e.target.value as MasterVerificationStatus | "");
                  setDirPage(1);
                }}
                className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
              >
                <option value="">Tất cả trạng thái chuẩn hóa</option>
                <option value="verified">Đã xác minh</option>
                <option value="unverified">Chưa xác minh</option>
              </select>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="crm-thead">
                  <tr>
                    <th className="px-3 text-left">Mã Master</th>
                    <th className="px-3 text-left">Tên doanh nghiệp</th>
                    <th className="px-3 text-left">Quốc gia / Thị trường</th>
                    <th className="px-3 text-left">Website</th>
                    <th className="px-3 text-center">Số phòng</th>
                    <th className="px-3 text-center">Trạng thái</th>
                    <th className="px-3 text-center">Thao tác</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {directoryQuery.isLoading ? (
                    <tr>
                      <td colSpan={7} className="p-6 text-center text-slate-500">
                        Đang tải danh mục Master Buyer...
                      </td>
                    </tr>
                  ) : (directoryQuery.data?.items.length ?? 0) === 0 ? (
                    <tr>
                      <td colSpan={7} className="p-6 text-center text-slate-500">
                        Không có Master Buyer nào phù hợp bộ lọc.
                      </td>
                    </tr>
                  ) : (
                    directoryQuery.data!.items.map((m) => (
                      <tr key={m.id} className="hover:bg-slate-50">
                        <td className="px-3 py-2 font-mono font-bold text-indigo-700 whitespace-nowrap">
                          {m.master_buyer_code}
                        </td>
                        <td className="px-3 py-2 font-semibold text-slate-900">
                          {m.display_name}
                        </td>
                        <td className="px-3 py-2 text-slate-600">
                          {m.country_name ?? m.country_code} · {m.market_region_name ?? "—"}
                        </td>
                        <td className="px-3 py-2 text-slate-600 max-w-[180px] truncate">
                          {m.website ?? "—"}
                        </td>
                        <td className="px-3 py-2 text-center tabular-nums">
                          <span
                            className={`inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-bold ${
                              m.active_department_count >= 2
                                ? "bg-indigo-100 text-indigo-800"
                                : m.active_department_count === 0
                                  ? "bg-amber-100 text-amber-800"
                                  : "bg-slate-100 text-slate-700"
                            }`}
                          >
                            {m.active_department_count}
                          </span>
                        </td>
                        <td className="px-3 py-2 text-center whitespace-nowrap">
                          <span
                            className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                              m.verification_status === "verified"
                                ? "bg-emerald-50 text-emerald-700"
                                : "bg-slate-100 text-slate-600"
                            }`}
                          >
                            {m.verification_status === "verified"
                              ? "Đã xác minh"
                              : "Chưa xác minh"}
                          </span>
                        </td>
                        <td className="px-3 py-2 text-center whitespace-nowrap">
                          <div className="inline-flex items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => {
                                setActiveTab("multi_dept");
                                selectMasterForOverview(m.id);
                              }}
                              className="rounded border border-slate-200 bg-white hover:bg-slate-50 px-2 py-1 text-[11px] font-medium text-slate-700"
                            >
                              360°
                            </button>
                            <button
                              type="button"
                              onClick={() => setEditingMaster(m)}
                              className="inline-flex items-center gap-1 rounded border border-indigo-200 bg-indigo-50/70 hover:bg-indigo-100 px-2 py-1 text-[11px] font-medium text-indigo-700"
                            >
                              <Pencil className="h-3 w-3" />
                              Sửa
                            </button>
                            <button
                              type="button"
                              disabled={verifyMutation.isPending}
                              onClick={() =>
                                verifyMutation.mutate({
                                  master: m,
                                  nextStatus:
                                    m.verification_status === "verified"
                                      ? "unverified"
                                      : "verified",
                                })
                              }
                              className={`inline-flex items-center gap-1 rounded px-2 py-1 text-[11px] font-medium ${
                                m.verification_status === "verified"
                                  ? "border border-amber-200 bg-amber-50 text-amber-800 hover:bg-amber-100"
                                  : "border border-emerald-200 bg-emerald-50 text-emerald-800 hover:bg-emerald-100"
                              }`}
                            >
                              {m.verification_status === "verified" ? (
                                <>
                                  <ShieldOff className="h-3 w-3" /> Gỡ xác minh
                                </>
                              ) : (
                                <>
                                  <ShieldCheck className="h-3 w-3" /> Xác minh
                                </>
                              )}
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>

            {directoryQuery.data && (
              <div className="px-3 pb-2">
                <PaginationBar
                  page={directoryQuery.data.pagination.page}
                  totalPages={directoryQuery.data.pagination.total_pages}
                  totalItems={directoryQuery.data.pagination.total_items}
                  pageSize={directoryQuery.data.pagination.page_size}
                  itemLabel="Master Buyer"
                  onPageChange={setDirPage}
                />
              </div>
            )}
          </div>
        </div>
      )}

      {editingMaster && (
        <GoldenRecordEditModal
          master={editingMaster}
          onClose={() => setEditingMaster(null)}
          onSaved={() => {
            setEditingMaster(null);
            void queryClient.invalidateQueries({ queryKey: ["buyer-masters"] });
          }}
        />
      )}

      <ConfirmModal
        config={confirmCfg}
        isSubmitting={mergeMutation.isPending || dismissFlagMutation.isPending}
        onClose={() => setConfirmCfg(null)}
      />
    </div>
  );
}
