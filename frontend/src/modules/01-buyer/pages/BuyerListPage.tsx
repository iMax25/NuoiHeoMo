import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import {
  AlertTriangle,
  Building2,
  CalendarClock,
  Download,
  Eye,
  Globe,
  Plus,
  Search,
  ShieldAlert,
  SlidersHorizontal,
  UserCheck,
} from "lucide-react";

import {
  exportBuyersExcelBlob,
  fetchBuyers,
  fetchDepartmentAssignees,
} from "@/modules/01-buyer/api";
import { BuyerFormModal } from "@/modules/01-buyer/components/BuyerFormModal";
import { BuyerQuickDrawer } from "@/modules/01-buyer/components/BuyerQuickDrawer";
import {
  ASSIGNMENT_STATUS_LABELS,
  BUYER_SOURCE_LABELS,
  BUYER_STATUS_BADGE_CLASSES,
  BUYER_STATUS_LABELS,
  BUYER_TYPE_LABELS,
  POTENTIAL_LEVEL_BADGE_CLASSES,
  type AssignmentStatus,
  type Buyer,
  type BuyerStatus,
  type PotentialLevel,
} from "@/modules/01-buyer/types";
import { ApiClientError, apiFetch } from "@/shared/api/client";
import { useAuth } from "@/shared/auth/AuthContext";
import { DataTable, type DataTableColumnMeta } from "@/shared/components/DataTable";
import {
  PaginationBar,
  useDefaultPageSize,
} from "@/shared/components/PaginationBar";
import { QuickCopyButton } from "@/shared/components/QuickCopyButton";
import { SavedViewsBar, type SavedViewPreset } from "@/shared/components/SavedViewsBar";
import { useToast } from "@/shared/components/ToastProvider";
import type {
  BuyerSourceCatalog,
  BuyerTypeCatalog,
  Country,
  Department,
  MarketRegion,
  ProductGroup,
} from "@/shared/types/api";
import { countryCodeToFlag } from "@/shared/utils/countryTimezone";

function formatDueDateVi(isoDate: string): string {
  const parts = isoDate.split("-");
  if (parts.length === 3) {
    return `${parts[2]}/${parts[1]}/${parts[0]}`;
  }
  return isoDate;
}

export function BuyerListPage() {
  const { user } = useAuth();
  const toast = useToast();
  const pageSize = useDefaultPageSize();
  const [searchParams, setSearchParams] = useSearchParams();

  const urlQ = searchParams.get("q") ?? "";
  const departmentId = searchParams.get("department_id") ?? "";
  const marketRegionId = searchParams.get("market_region_id") ?? "";
  const countryCode = searchParams.get("country_code") ?? "";
  const buyerSource = searchParams.get("buyer_source") ?? "";
  const buyerType = searchParams.get("buyer_type") ?? "";
  const statusFilter = searchParams.get("status") ?? "";
  const potentialLevel = searchParams.get("potential_level") ?? "";
  const assignmentStatus =
    user?.role === "sales_rep" ? "" : (searchParams.get("assignment_status") ?? "");
  const ownerUserId =
    user?.role === "sales_rep" ? "" : (searchParams.get("owner_user_id") ?? "");
  const productGroupId = searchParams.get("product_group_id") ?? "";
  const overdueOnly = searchParams.get("overdue_only") === "true";
  const parsedPage = Number.parseInt(searchParams.get("page") ?? "1", 10);
  const page = Number.isFinite(parsedPage) && parsedPage > 0 ? parsedPage : 1;

  const [searchInput, setSearchInput] = useState(urlQ);
  const [mobileFiltersOpen, setMobileFiltersOpen] = useState(false);
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [previewBuyer, setPreviewBuyer] = useState<Buyer | null>(null);

  useEffect(() => {
    setSearchInput(urlQ);
  }, [urlQ]);

  useEffect(() => {
    if (searchInput === urlQ) return;
    const timer = window.setTimeout(() => {
      setSearchParams(
        (prev) => {
          const next = new URLSearchParams(prev);
          const trimmed = searchInput.trim();
          if (trimmed) next.set("q", trimmed);
          else next.delete("q");
          next.delete("page");
          return next;
        },
        { replace: true }
      );
    }, 300);
    return () => window.clearTimeout(timer);
  }, [searchInput, urlQ, setSearchParams]);

  function updateFilter(key: string, value: string | null) {
    setSearchParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        if (!value) next.delete(key);
        else next.set(key, value);
        if (key === "department_id") next.delete("owner_user_id");
        next.delete("page");
        return next;
      },
      { replace: true }
    );
  }

  function handleApplySavedView(params: Record<string, string>) {
    setSearchInput(params.q ?? "");
    const next = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v && k !== "page") next.set(k, v);
    });
    setSearchParams(next, { replace: true });
  }

  function handlePageChange(nextPage: number) {
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev);
      if (nextPage <= 1) next.delete("page");
      else next.set("page", String(nextPage));
      return next;
    });
  }

  function clearAllFilters() {
    setSearchInput("");
    setSearchParams({}, { replace: true });
  }

  async function handleExportExcel() {
    setExporting(true);
    try {
      const blob = await exportBuyersExcelBlob({
        country_code: countryCode || undefined,
        status: statusFilter || undefined,
        department_id: departmentId || undefined,
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "vietdelta-buyers.xlsx";
      a.click();
      URL.revokeObjectURL(url);
      toast.success("Đã xuất danh sách khách hàng ra tệp Excel.");
    } catch (err) {
      toast.error(
        err instanceof ApiClientError ? err.message : "Xuất Excel thất bại."
      );
    } finally {
      setExporting(false);
    }
  }

  const canAccessBusinessData =
    user !== null &&
    user.role !== "it_admin" &&
    !(user.role === "director_assistant" && user.active_delegations.length === 0);

  const canCreateBuyer =
    user !== null &&
    (user.role === "sales_rep" ||
      user.role === "dept_manager" ||
      user.role === "group_manager" ||
      user.role === "director" ||
      user.has_director_authority);

  const canFilterByDepartment =
    user !== null &&
    (user.role === "director" ||
      user.role === "group_manager" ||
      (user.role === "director_assistant" && user.active_delegations.length > 0));

  const buyersQuery = useQuery({
    queryKey: [
      "buyers",
      {
        q: urlQ,
        departmentId,
        marketRegionId,
        countryCode,
        buyerSource,
        buyerType,
        statusFilter,
        potentialLevel,
        assignmentStatus,
        ownerUserId,
        productGroupId,
        overdueOnly,
        page,
        pageSize,
      },
    ],
    queryFn: () =>
      fetchBuyers({
        q: urlQ,
        department_id: departmentId || undefined,
        market_region_id: marketRegionId || undefined,
        country_code: countryCode,
        buyer_source: buyerSource || undefined,
        buyer_type: buyerType,
        status: statusFilter,
        potential_level: potentialLevel,
        assignment_status: assignmentStatus,
        owner_user_id: ownerUserId || undefined,
        product_group_id: productGroupId,
        overdue_only: overdueOnly || undefined,
        page,
        page_size: pageSize,
      }),
    enabled: canAccessBusinessData,
  });

  const departmentsQuery = useQuery({
    queryKey: ["catalogs", "departments"],
    queryFn: () => apiFetch<Department[]>("/catalogs/departments"),
    enabled: canAccessBusinessData && canFilterByDepartment,
  });
  const marketRegionsQuery = useQuery({
    queryKey: ["catalogs", "market-regions"],
    queryFn: () => apiFetch<MarketRegion[]>("/catalogs/market-regions"),
    enabled: canAccessBusinessData,
  });
  const countriesQuery = useQuery({
    queryKey: ["catalogs", "countries"],
    queryFn: () => apiFetch<Country[]>("/catalogs/countries"),
    enabled: canAccessBusinessData,
  });
  const productGroupsQuery = useQuery({
    queryKey: ["catalogs", "product-groups"],
    queryFn: () => apiFetch<ProductGroup[]>("/catalogs/product-groups"),
    enabled: canAccessBusinessData,
  });
  const buyerSourcesQuery = useQuery({
    queryKey: ["catalogs", "buyer-sources"],
    queryFn: () => apiFetch<BuyerSourceCatalog[]>("/catalogs/buyer-sources"),
    enabled: canAccessBusinessData,
  });
  const buyerTypesQuery = useQuery({
    queryKey: ["catalogs", "buyer-types"],
    queryFn: () => apiFetch<BuyerTypeCatalog[]>("/catalogs/buyer-types"),
    enabled: canAccessBusinessData,
  });
  const assigneesQuery = useQuery({
    queryKey: ["buyers", "filter-assignees", departmentId || "all"],
    queryFn: () => fetchDepartmentAssignees(departmentId || null, true),
    enabled: canAccessBusinessData && user?.role !== "sales_rep",
  });

  const sortedCountries = useMemo(
    () =>
      [...(countriesQuery.data ?? [])].sort((a, b) =>
        a.name.localeCompare(b.name, "vi")
      ),
    [countriesQuery.data]
  );

  const visibleDepartments = useMemo(() => {
    const all = departmentsQuery.data ?? [];
    if (!user || user.allowed_department_ids === null) return all;
    const allowed = new Set(user.allowed_department_ids);
    return all.filter((d) => allowed.has(d.id));
  }, [departmentsQuery.data, user]);

  const savedViewPresets = useMemo<SavedViewPreset[]>(() => {
    const presets: SavedViewPreset[] = [
      { id: "all", label: "Tất cả", params: {} },
      {
        id: "overdue",
        label: "Quá hạn chăm sóc",
        params: { overdue_only: "true" },
        badgeTone: "danger",
      },
      {
        id: "potential_a",
        label: "Tiềm năng A",
        params: { potential_level: "A" },
        badgeTone: "success",
      },
      {
        id: "has_opp",
        label: "Có cơ hội kinh doanh",
        params: { status: "has_opportunity" },
        badgeTone: "brand",
      },
    ];
    if (user?.role !== "sales_rep") {
      presets.push({
        id: "pending_reassign",
        label: "Chờ phân công lại",
        params: { assignment_status: "pending_reassignment" },
        badgeTone: "warning",
      });
    }
    return presets;
  }, [user?.role]);

  const currentFilterParams = useMemo<Record<string, string>>(() => {
    const map: Record<string, string> = {};
    if (urlQ) map.q = urlQ;
    if (departmentId) map.department_id = departmentId;
    if (marketRegionId) map.market_region_id = marketRegionId;
    if (countryCode) map.country_code = countryCode;
    if (buyerSource) map.buyer_source = buyerSource;
    if (buyerType) map.buyer_type = buyerType;
    if (statusFilter) map.status = statusFilter;
    if (potentialLevel) map.potential_level = potentialLevel;
    if (assignmentStatus) map.assignment_status = assignmentStatus;
    if (ownerUserId) map.owner_user_id = ownerUserId;
    if (productGroupId) map.product_group_id = productGroupId;
    if (overdueOnly) map.overdue_only = "true";
    return map;
  }, [
    urlQ,
    departmentId,
    marketRegionId,
    countryCode,
    buyerSource,
    buyerType,
    statusFilter,
    potentialLevel,
    assignmentStatus,
    ownerUserId,
    productGroupId,
    overdueOnly,
  ]);

  const columns = useMemo<ColumnDef<Buyer, unknown>[]>(
    () => [
      {
        id: "buyer",
        header: "Mã & Tên Khách hàng",
        enableHiding: false,
        meta: {
          columnLabel: "Mã & Tên Khách hàng",
          cellClassName: "min-w-[230px] max-w-[300px]",
        } satisfies DataTableColumnMeta,
        cell: ({ row }) => {
          const b = row.original;
          const buyerTypeLabel = b.buyer_type
            ? (buyerTypesQuery.data?.find((t) => t.code === b.buyer_type)?.name ??
              BUYER_TYPE_LABELS[b.buyer_type] ??
              b.buyer_type)
            : null;
          const subMeta = [buyerTypeLabel, b.website].filter(Boolean).join(" · ");
          return (
            <div>
              <div className="flex flex-wrap items-center gap-1">
                <Link
                  to={`/buyers/${b.id}`}
                  className="font-mono font-semibold text-brand-700 hover:underline"
                >
                  {b.buyer_code}
                </Link>
                <QuickCopyButton
                  value={b.buyer_code}
                  label="Sao chép mã khách hàng"
                  toastMessage={`Đã sao chép ${b.buyer_code}`}
                />
                {b.master_buyer_code && (
                  <span
                    title="Mã Master Buyer toàn công ty"
                    className="font-mono text-[10px] font-medium text-indigo-700 bg-indigo-50 border border-indigo-200/70 rounded px-1 py-0.25"
                  >
                    {b.master_buyer_code}
                  </span>
                )}
              </div>
              <Link
                to={`/buyers/${b.id}`}
                title={b.display_name}
                className="font-medium text-slate-900 hover:text-brand-700 line-clamp-1 block"
              >
                {b.display_name}
              </Link>
              {subMeta && (
                <span className="text-[10px] text-slate-400 line-clamp-1 block">
                  {subMeta}
                </span>
              )}
            </div>
          );
        },
      },
      {
        id: "geography",
        header: "Quốc gia / Thị trường",
        meta: {
          columnLabel: "Quốc gia / Thị trường",
          cellClassName: "min-w-[160px]",
        } satisfies DataTableColumnMeta,
        cell: ({ row }) => {
          const b = row.original;
          const flag = countryCodeToFlag(b.country_code);
          return (
            <div>
              <span className="font-medium text-slate-800 block">
                {flag ? `${flag} ` : ""}
                {b.country_name ?? b.country_code}
              </span>
              <span className="text-[11px] text-slate-500">
                {b.market_region_name ?? "—"}
                {b.city_state_province ? ` · ${b.city_state_province}` : ""}
              </span>
            </div>
          );
        },
      },
      {
        id: "status",
        header: "Trạng thái",
        meta: {
          columnLabel: "Trạng thái",
          cellClassName: "min-w-[140px]",
        } satisfies DataTableColumnMeta,
        cell: ({ row }) => {
          const b = row.original;
          return (
            <div className="flex flex-wrap items-center gap-1">
              <span
                className={`rounded-full px-2.5 py-0.5 text-[10px] font-semibold ${
                  BUYER_STATUS_BADGE_CLASSES[b.status]
                }`}
              >
                {BUYER_STATUS_LABELS[b.status]}
              </span>
              {b.assignment_status !== "assigned" && (
                <span className="rounded-full bg-amber-100 text-amber-900 px-1.5 py-0.5 text-[10px] font-medium">
                  {ASSIGNMENT_STATUS_LABELS[b.assignment_status]}
                </span>
              )}
            </div>
          );
        },
      },
      {
        id: "potential",
        header: "Tiềm năng",
        meta: {
          columnLabel: "Tiềm năng",
          headerClassName: "text-center",
          cellClassName: "text-center",
        } satisfies DataTableColumnMeta,
        cell: ({ row }) => {
          const b = row.original;
          return b.potential_level ? (
            <span
              className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold ${
                POTENTIAL_LEVEL_BADGE_CLASSES[b.potential_level as PotentialLevel]
              }`}
            >
              {b.potential_level}
            </span>
          ) : (
            <span className="text-slate-400">—</span>
          );
        },
      },
      {
        id: "products",
        header: "Sản phẩm quan tâm",
        meta: {
          columnLabel: "Sản phẩm quan tâm",
          cellClassName: "min-w-[150px]",
        } satisfies DataTableColumnMeta,
        cell: ({ row }) => {
          const b = row.original;
          return b.product_interests.length > 0 ? (
            <div className="flex flex-wrap items-center gap-1">
              {b.product_interests.slice(0, 2).map((pg) => (
                <span
                  key={pg.id}
                  className="rounded-md bg-slate-100 text-slate-700 px-1.5 py-0.5 text-[10px] font-medium"
                >
                  {pg.name}
                </span>
              ))}
              {b.product_interests.length > 2 && (
                <span className="text-[10px] text-slate-400">
                  +{b.product_interests.length - 2}
                </span>
              )}
            </div>
          ) : (
            <span className="text-slate-400">—</span>
          );
        },
      },
      {
        id: "owner",
        header: "Phụ trách & Next Action",
        meta: {
          columnLabel: "Phụ trách & Next Action",
          cellClassName: "min-w-[200px]",
        } satisfies DataTableColumnMeta,
        cell: ({ row }) => {
          const b = row.original;
          return (
            <div>
              <p className="font-medium text-slate-800">
                {b.owner_full_name ?? (
                  <span className="text-amber-700">
                    {ASSIGNMENT_STATUS_LABELS[b.assignment_status]}
                  </span>
                )}
              </p>
              <p className="text-[11px] text-slate-500 flex flex-wrap items-center gap-1 tabular-nums">
                <span>Phòng {b.department_code ?? "—"}</span>
                <span>·</span>
                <span
                  className={
                    b.has_overdue_next_action ? "font-semibold text-red-700" : undefined
                  }
                >
                  Hạn NA:{" "}
                  {b.next_action_due_date
                    ? formatDueDateVi(b.next_action_due_date)
                    : "Chưa đặt"}
                </span>
                {b.has_overdue_next_action && (
                  <span className="rounded-full bg-red-100 text-red-700 px-1.5 py-0.5 text-[10px] font-semibold">
                    Quá hạn
                  </span>
                )}
              </p>
            </div>
          );
        },
      },
      {
        id: "actions",
        header: "",
        enableHiding: false,
        meta: {
          columnLabel: "Xem nhanh",
          headerClassName: "w-10",
          cellClassName: "text-right",
        } satisfies DataTableColumnMeta,
        cell: ({ row }) => (
          <button
            type="button"
            onClick={() => setPreviewBuyer(row.original)}
            title="Xem nhanh trong ngăn kéo phải"
            aria-label={`Xem nhanh ${row.original.display_name}`}
            className="inline-flex items-center justify-center h-7 w-7 rounded-lg text-slate-400 hover:bg-brand-50 hover:text-brand-700 transition-colors"
          >
            <Eye className="h-3.5 w-3.5" />
          </button>
        ),
      },
    ],
    [buyerTypesQuery.data]
  );

  if (!canAccessBusinessData) {
    return (
      <div className="rounded-2xl bg-amber-50 border border-amber-200 p-5 flex items-start gap-3 text-sm text-amber-900">
        <ShieldAlert className="h-5 w-5 text-amber-600 shrink-0 mt-0.5" />
        <div>
          <p className="font-semibold">
            Không có quyền xem danh sách khách hàng nghiệp vụ
          </p>
          <p className="text-xs mt-1 text-amber-800">
            {user?.role === "it_admin"
              ? "Tài khoản Quản trị kỹ thuật chỉ cấu hình hệ thống, không xem dữ liệu kinh doanh khách hàng."
              : "Tài khoản Trợ lý Giám đốc cần quyết định ủy quyền đang hiệu lực từ Giám đốc."}
          </p>
        </div>
      </div>
    );
  }

  const activeFilterCount = [
    departmentId,
    marketRegionId,
    countryCode,
    productGroupId,
    buyerSource,
    buyerType,
    statusFilter,
    potentialLevel,
    assignmentStatus,
    ownerUserId,
    overdueOnly ? "1" : "",
  ].filter(Boolean).length;

  const buyers = buyersQuery.data?.items ?? [];
  const pagination = buyersQuery.data?.pagination;
  const hasActiveFilters = Boolean(searchInput.trim() || urlQ || activeFilterCount > 0);

  return (
    <div className="space-y-3">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
        <div className="flex flex-wrap items-baseline gap-2">
          <h1 className="text-lg sm:text-xl font-bold text-slate-900">
            Danh sách khách hàng
          </h1>
          <span className="text-xs text-slate-500">
            Phân vùng độc lập theo phòng kinh doanh · Bấm vào dòng để xem nhanh
          </span>
        </div>
        <div className="flex flex-wrap gap-2">
          {user?.can_export_buyer_excel && (
            <button
              type="button"
              disabled={exporting}
              onClick={() => void handleExportExcel()}
              className="min-h-[44px] sm:min-h-0 inline-flex items-center justify-center gap-1.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 px-3 py-2 sm:py-1.5 text-xs font-medium shadow-2xs"
            >
              <Download className="h-3.5 w-3.5" />
              {exporting ? "Đang xuất..." : "Xuất Excel"}
            </button>
          )}
          {canCreateBuyer && (
            <button
              type="button"
              onClick={() => setShowCreateModal(true)}
              className="min-h-[44px] sm:min-h-0 inline-flex items-center justify-center gap-1.5 rounded-xl bg-brand-600 hover:bg-brand-700 text-white px-3.5 py-2 sm:py-1.5 text-xs font-semibold shadow-sm"
            >
              <Plus className="h-3.5 w-3.5" />
              Tạo khách hàng mới
            </button>
          )}
        </div>
      </div>

      {/* Smart Filter Presets & Saved Views */}
      <SavedViewsBar
        scopeKey="buyers"
        presets={savedViewPresets}
        currentParams={currentFilterParams}
        onApplyView={handleApplySavedView}
      />

      {/* Search & Filters — URL-synced; collapsible on mobile 390px */}
      <div className="bento-card p-3 space-y-2.5">
        <div className="flex items-center gap-2">
          <div className="relative flex-1 min-w-0">
            <Search className="h-3.5 w-3.5 text-slate-400 absolute left-3 top-3 sm:top-2.5" />
            <input
              id="buyer-search-input"
              name="q"
              aria-label="Tìm kiếm khách hàng theo tên công ty, mã khách hàng hoặc trang web"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Tìm tên công ty, mã khách hàng, trang web..."
              className="w-full min-h-[40px] sm:min-h-0 rounded-xl border border-slate-200 bg-[#F8FAFF] focus:bg-white pl-9 pr-3 py-2 sm:py-1.5 text-xs focus:outline-none focus:ring-2 focus:ring-brand-500/30 focus:border-brand-400 transition-colors"
            />
          </div>
          <button
            type="button"
            aria-expanded={mobileFiltersOpen}
            onClick={() => setMobileFiltersOpen((v) => !v)}
            className={`sm:hidden min-h-[40px] inline-flex items-center gap-1.5 rounded-xl border px-3 py-2 text-xs font-medium shrink-0 ${
              activeFilterCount > 0 || mobileFiltersOpen
                ? "border-brand-300 bg-brand-50 text-brand-700"
                : "border-slate-200 bg-white text-slate-700"
            }`}
          >
            <SlidersHorizontal className="h-3.5 w-3.5" />
            {activeFilterCount > 0 ? `Bộ lọc (${activeFilterCount})` : "Bộ lọc"}
          </button>
        </div>

        <div
          className={`${
            mobileFiltersOpen ? "flex" : "hidden"
          } sm:flex flex-wrap items-center gap-2`}
        >
          {canFilterByDepartment && visibleDepartments.length > 0 && (
            <select
              id="buyer-filter-department"
              name="department_id"
              aria-label="Lọc theo phòng kinh doanh"
              value={departmentId}
              onChange={(e) => updateFilter("department_id", e.target.value)}
              className="w-full sm:w-auto min-h-[40px] sm:min-h-0 min-w-[140px] rounded-xl border border-slate-200 px-2.5 py-2 sm:py-1.5 text-xs bg-white"
            >
              <option value="">Tất cả phòng</option>
              {visibleDepartments.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.code} — {d.name}
                </option>
              ))}
            </select>
          )}

          <select
            id="buyer-filter-market-region"
            name="market_region_id"
            aria-label="Lọc theo thị trường"
            value={marketRegionId}
            onChange={(e) => updateFilter("market_region_id", e.target.value)}
            className="w-full sm:w-auto min-h-[40px] sm:min-h-0 min-w-[140px] rounded-xl border border-slate-200 px-2.5 py-2 sm:py-1.5 text-xs bg-white"
          >
            <option value="">Tất cả thị trường</option>
            {(marketRegionsQuery.data ?? []).map((r) => (
              <option key={r.id} value={r.id}>
                {r.name}
              </option>
            ))}
          </select>

          <select
            id="buyer-filter-country"
            name="country_code"
            aria-label="Lọc theo quốc gia"
            value={countryCode}
            onChange={(e) => updateFilter("country_code", e.target.value)}
            className="w-full sm:w-auto min-h-[40px] sm:min-h-0 min-w-[140px] rounded-xl border border-slate-200 px-2.5 py-2 sm:py-1.5 text-xs bg-white"
          >
            <option value="">Tất cả quốc gia</option>
            {sortedCountries.map((c) => (
              <option key={c.code} value={c.code}>
                {c.name} ({c.code})
              </option>
            ))}
          </select>

          <select
            id="buyer-filter-product-group"
            name="product_group_id"
            aria-label="Lọc theo nhóm sản phẩm"
            value={productGroupId}
            onChange={(e) => updateFilter("product_group_id", e.target.value)}
            className="w-full sm:w-auto min-h-[40px] sm:min-h-0 min-w-[140px] rounded-xl border border-slate-200 px-2.5 py-2 sm:py-1.5 text-xs bg-white"
          >
            <option value="">Tất cả sản phẩm</option>
            {(productGroupsQuery.data ?? []).map((pg) => (
              <option key={pg.id} value={pg.id}>
                {pg.name}
              </option>
            ))}
          </select>

          <select
            id="buyer-filter-source"
            name="buyer_source"
            aria-label="Lọc theo nguồn khách hàng"
            value={buyerSource}
            onChange={(e) => updateFilter("buyer_source", e.target.value)}
            className="w-full sm:w-auto min-h-[40px] sm:min-h-0 min-w-[145px] rounded-xl border border-slate-200 px-2.5 py-2 sm:py-1.5 text-xs bg-white"
          >
            <option value="">Tất cả nguồn</option>
            {(buyerSourcesQuery.data && buyerSourcesQuery.data.length > 0
              ? buyerSourcesQuery.data.map((s) => ({
                  code: s.code,
                  label: s.name,
                }))
              : Object.entries(BUYER_SOURCE_LABELS).map(([code, label]) => ({
                  code,
                  label,
                }))
            ).map((item) => (
              <option key={item.code} value={item.code}>
                {item.label}
              </option>
            ))}
          </select>

          <select
            id="buyer-filter-type"
            name="buyer_type"
            aria-label="Lọc theo loại khách hàng"
            value={buyerType}
            onChange={(e) => updateFilter("buyer_type", e.target.value)}
            className="w-full sm:w-auto min-h-[40px] sm:min-h-0 min-w-[140px] rounded-xl border border-slate-200 px-2.5 py-2 sm:py-1.5 text-xs bg-white"
          >
            <option value="">Tất cả loại khách</option>
            {(buyerTypesQuery.data && buyerTypesQuery.data.length > 0
              ? buyerTypesQuery.data.map((t) => ({
                  code: t.code,
                  label: t.name,
                }))
              : Object.entries(BUYER_TYPE_LABELS).map(([code, label]) => ({
                  code,
                  label,
                }))
            ).map((item) => (
              <option key={item.code} value={item.code}>
                {item.label}
              </option>
            ))}
          </select>

          <select
            id="buyer-filter-status"
            name="status"
            aria-label="Lọc theo trạng thái khách hàng"
            value={statusFilter}
            onChange={(e) => updateFilter("status", e.target.value)}
            className="w-full sm:w-auto min-h-[40px] sm:min-h-0 min-w-[155px] rounded-xl border border-slate-200 px-2.5 py-2 sm:py-1.5 text-xs bg-white"
          >
            <option value="">Tất cả trạng thái</option>
            {(Object.entries(BUYER_STATUS_LABELS) as [BuyerStatus, string][]).map(
              ([k, label]) => (
                <option key={k} value={k}>
                  {label}
                </option>
              )
            )}
          </select>

          <select
            id="buyer-filter-potential"
            name="potential_level"
            aria-label="Lọc theo mức tiềm năng"
            value={potentialLevel}
            onChange={(e) => updateFilter("potential_level", e.target.value)}
            className="w-full sm:w-auto min-h-[40px] sm:min-h-0 min-w-[120px] rounded-xl border border-slate-200 px-2.5 py-2 sm:py-1.5 text-xs bg-white"
          >
            <option value="">Tất cả tiềm năng</option>
            <option value="A">Tiềm năng A</option>
            <option value="B">Tiềm năng B</option>
            <option value="C">Tiềm năng C</option>
          </select>

          {user?.role !== "sales_rep" && (
            <>
              <select
                id="buyer-filter-assignment"
                name="assignment_status"
                aria-label="Lọc theo trạng thái phân công"
                value={assignmentStatus}
                onChange={(e) => updateFilter("assignment_status", e.target.value)}
                className="w-full sm:w-auto min-h-[40px] sm:min-h-0 min-w-[140px] rounded-xl border border-slate-200 px-2.5 py-2 sm:py-1.5 text-xs bg-white"
              >
                <option value="">Tất cả phân công</option>
                {(
                  Object.entries(ASSIGNMENT_STATUS_LABELS) as [
                    AssignmentStatus,
                    string,
                  ][]
                ).map(([k, label]) => (
                  <option key={k} value={k}>
                    {label}
                  </option>
                ))}
              </select>

              <select
                id="buyer-filter-owner"
                name="owner_user_id"
                aria-label="Lọc theo nhân viên phụ trách"
                value={ownerUserId}
                onChange={(e) => updateFilter("owner_user_id", e.target.value)}
                className="w-full sm:w-auto min-h-[40px] sm:min-h-0 min-w-[155px] rounded-xl border border-slate-200 px-2.5 py-2 sm:py-1.5 text-xs bg-white"
              >
                <option value="">Tất cả phụ trách</option>
                {(assigneesQuery.data ?? []).map((u) => (
                  <option key={u.user_id} value={u.user_id}>
                    {u.full_name}
                  </option>
                ))}
              </select>
            </>
          )}

          <button
            type="button"
            aria-pressed={overdueOnly}
            onClick={() => updateFilter("overdue_only", overdueOnly ? null : "true")}
            className={`min-h-[40px] sm:min-h-0 inline-flex items-center justify-center gap-1 rounded-xl border px-2.5 py-2 sm:py-1.5 text-xs font-medium whitespace-nowrap transition-colors ${
              overdueOnly
                ? "border-red-300 bg-red-50 text-red-700"
                : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
            }`}
          >
            <AlertTriangle className="h-3.5 w-3.5" />
            Quá hạn chăm sóc
          </button>

          {hasActiveFilters && (
            <button
              type="button"
              onClick={clearAllFilters}
              className="min-h-[40px] sm:min-h-0 rounded-xl border border-slate-200 bg-slate-50 hover:bg-slate-100 text-slate-600 px-2.5 py-2 sm:py-1.5 text-xs font-medium whitespace-nowrap"
            >
              Xóa lọc
            </button>
          )}
        </div>
      </div>

      {/* Loading / Error / TanStack DataTable + Mobile Cards */}
      {buyersQuery.isLoading ? (
        <div className="bento-card p-8 text-center text-sm text-slate-500">
          Đang tải danh sách khách hàng...
        </div>
      ) : buyersQuery.isError ? (
        <div className="rounded-2xl bg-red-50 border border-red-200 p-5 text-sm text-red-700">
          Không thể tải danh sách khách hàng:{" "}
          {buyersQuery.error instanceof ApiClientError
            ? buyersQuery.error.message
            : "Lỗi kết nối máy chủ."}
        </div>
      ) : (
        <DataTable
          data={buyers}
          columns={columns}
          getRowId={(b) => b.id}
          stickyFirstColumn
          enableColumnVisibility
          onRowClick={(b) => setPreviewBuyer(b)}
          selectedRowId={previewBuyer?.id ?? null}
          toolbarExtra={
            <span className="text-[11px] text-slate-500 tabular-nums">
              {pagination
                ? `Tổng ${pagination.total_items} khách hàng trong phạm vi`
                : `${buyers.length} khách hàng`}
            </span>
          }
          emptyState={
            <div className="space-y-2.5">
              <p className="text-sm text-slate-400">
                {hasActiveFilters
                  ? "Không tìm thấy hồ sơ khách hàng nào khớp bộ lọc trong phạm vi quyền của bạn."
                  : "Chưa có hồ sơ khách hàng nào trong phạm vi quản lý của bạn."}
              </p>
              <div className="flex justify-center gap-2">
                {hasActiveFilters && (
                  <button
                    type="button"
                    onClick={clearAllFilters}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 px-3 py-1.5 text-xs font-medium"
                  >
                    Xóa tất cả bộ lọc
                  </button>
                )}
                {!hasActiveFilters && canCreateBuyer && (
                  <button
                    type="button"
                    onClick={() => setShowCreateModal(true)}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-brand-600 hover:bg-brand-700 text-white px-3.5 py-1.5 text-xs font-medium shadow-sm"
                  >
                    <Plus className="h-3.5 w-3.5" />
                    Tạo khách hàng đầu tiên
                  </button>
                )}
              </div>
            </div>
          }
          mobileEmptyState={
            <p className="p-6 text-center text-xs text-slate-400">
              {hasActiveFilters
                ? "Không tìm thấy khách hàng khớp bộ lọc."
                : "Chưa có hồ sơ khách hàng nào."}
            </p>
          }
          mobileCardRender={(b) => (
            <Link
              to={`/buyers/${b.id}`}
              className="block p-3.5 hover:bg-slate-50 space-y-1.5 active:bg-slate-50"
            >
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="font-mono text-xs font-bold text-brand-700">
                    {b.buyer_code}
                  </span>
                  {b.potential_level && (
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                        POTENTIAL_LEVEL_BADGE_CLASSES[b.potential_level as PotentialLevel]
                      }`}
                    >
                      Nhóm {b.potential_level}
                    </span>
                  )}
                </div>
                <span
                  className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                    BUYER_STATUS_BADGE_CLASSES[b.status]
                  }`}
                >
                  {BUYER_STATUS_LABELS[b.status]}
                </span>
              </div>
              <p className="text-sm font-semibold text-slate-900 truncate">
                {b.display_name}
              </p>
              <div className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-slate-600">
                <span className="inline-flex items-center gap-1">
                  <Globe className="h-3.5 w-3.5 text-slate-400" />
                  {b.country_name ?? b.country_code} · {b.market_region_name}
                </span>
                <span className="inline-flex items-center gap-1">
                  <Building2 className="h-3.5 w-3.5 text-slate-400" />
                  Phòng {b.department_code}
                </span>
                <span className="inline-flex items-center gap-1">
                  <UserCheck className="h-3.5 w-3.5 text-slate-400" />
                  {b.owner_full_name ?? ASSIGNMENT_STATUS_LABELS[b.assignment_status]}
                </span>
                {b.next_action_due_date && (
                  <span
                    className={`inline-flex items-center gap-1 ${
                      b.has_overdue_next_action ? "font-semibold text-red-700" : ""
                    }`}
                  >
                    <CalendarClock className="h-3.5 w-3.5" />
                    {formatDueDateVi(b.next_action_due_date)}
                    {b.has_overdue_next_action && " (Quá hạn)"}
                  </span>
                )}
              </div>
            </Link>
          )}
          footer={
            pagination ? (
              <PaginationBar
                page={pagination.page}
                totalPages={pagination.total_pages}
                totalItems={pagination.total_items}
                pageSize={pageSize}
                itemLabel="khách hàng"
                onPageChange={handlePageChange}
              />
            ) : undefined
          }
        />
      )}

      {showCreateModal && (
        <BuyerFormModal onClose={() => setShowCreateModal(false)} />
      )}

      <BuyerQuickDrawer
        buyer={previewBuyer}
        onClose={() => setPreviewBuyer(null)}
      />
    </div>
  );
}
