import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import {
  CalendarClock,
  Download,
  Eye,
  Kanban,
  PauseCircle,
  Plus,
  Search,
  Table2,
  Trash2,
  X,
} from "lucide-react";

import { fetchBuyers } from "@/modules/01-buyer/api";
import {
  createOpportunity,
  exportOpportunitiesExcelBlob,
  fetchOpportunities,
  fetchProducts,
  type LineItemCreatePayload,
} from "@/modules/02-opportunity/api";
import { OpportunityQuickDrawer } from "@/modules/02-opportunity/components/OpportunityQuickDrawer";
import {
  OPPORTUNITY_STAGES_ORDER,
  OPPORTUNITY_STAGE_BADGE_CLASSES,
  OPPORTUNITY_STAGE_LABELS,
  OPPORTUNITY_STAGE_SHORT_LABELS,
  PRIORITY_BADGE_CLASSES,
  WON_TYPE_LABELS,
  type Opportunity,
  type OpportunityPriority,
  type OpportunityStage,
  type PricingMode,
} from "@/modules/02-opportunity/types";
import { ApiClientError, apiFetch } from "@/shared/api/client";
import { useAuth } from "@/shared/auth/AuthContext";
import { DataTable, type DataTableColumnMeta } from "@/shared/components/DataTable";
import { PaginationBar, useDefaultPageSize } from "@/shared/components/PaginationBar";
import { QuickCopyButton } from "@/shared/components/QuickCopyButton";
import { SavedViewsBar, type SavedViewPreset } from "@/shared/components/SavedViewsBar";
import { useToast } from "@/shared/components/ToastProvider";
import type { Department, ProductGroup } from "@/shared/types/api";
import { countryCodeToFlag } from "@/shared/utils/countryTimezone";
import { formatNumberVi } from "@/shared/utils/format";

interface DraftLine {
  product_group_id: string;
  product_id: string;
  product_name: string;
  product_specification: string;
  pricing_mode: PricingMode;
  quantity: string;
  unit: string;
  unit_selling_price: string;
  unit_purchasing_price: string;
  estimated_selling_amount: string;
  estimated_purchasing_amount: string;
}

function generateIdempotencyKey(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `opp-${Date.now()}-${Math.random().toString(36).slice(2, 12)}`;
}

const OPP_SAVED_PRESETS: SavedViewPreset[] = [
  { id: "all", label: "Tất cả", params: {} },
  { id: "priority_a", label: "Ưu tiên A", params: { priority: "A" }, badgeTone: "success" },
  {
    id: "quoted",
    label: "Đã gửi báo giá",
    params: { pipeline_stage: "quotation_sent" },
    badgeTone: "brand",
  },
  {
    id: "negotiation",
    label: "Đang đàm phán",
    params: { pipeline_stage: "negotiation" },
    badgeTone: "warning",
  },
  { id: "won", label: "Thành công (Won)", params: { pipeline_stage: "won" }, badgeTone: "success" },
  { id: "on_hold", label: "Đang tạm hoãn", params: { is_on_hold: "true" }, badgeTone: "warning" },
];

export function OpportunityListPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();
  const pageSize = useDefaultPageSize();

  // URL-synced filters & view mode so returning from OpportunityDetailPage preserves state
  const viewMode: "table" | "kanban" =
    searchParams.get("view") === "kanban" ? "kanban" : "table";
  const urlQ = searchParams.get("q") ?? "";
  const stageFilter = searchParams.get("pipeline_stage") ?? "";
  const priorityFilter = searchParams.get("priority") ?? "";
  const deptFilter = searchParams.get("department_id") ?? "";
  const pgFilter = searchParams.get("product_group_id") ?? "";
  const onHoldOnly = searchParams.get("is_on_hold") === "true";
  const parsedPage = Number.parseInt(searchParams.get("page") ?? "1", 10);
  const page = Number.isFinite(parsedPage) && parsedPage > 0 ? parsedPage : 1;

  const [searchInput, setSearchInput] = useState(urlQ);
  const [previewOpp, setPreviewOpp] = useState<Opportunity | null>(null);

  const { notify: setBanner } = useToast();
  const [exporting, setExporting] = useState(false);
  const [createOpen, setCreateOpen] = useState(() => Boolean(searchParams.get("buyer_id")));
  const createSubmittingRef = useRef(false);
  const [createSubmitting, setCreateSubmitting] = useState(false);
  const createIdempotencyKeyRef = useRef<string>(generateIdempotencyKey());

  // Quick Create state (requires ONLY Buyer + >=1 Product!)
  const [buyerId, setBuyerId] = useState(() => searchParams.get("buyer_id") ?? "");
  const [oppName, setOppName] = useState("");
  const [buyingReq, setBuyingReq] = useState("");
  const [incoterms, setIncoterms] = useState("");
  const [currencyCode, setCurrencyCode] = useState("USD");
  const [lines, setLines] = useState<DraftLine[]>([
    {
      product_group_id: "",
      product_id: "",
      product_name: "",
      product_specification: "",
      pricing_mode: "unit_based",
      quantity: "",
      unit: "MT",
      unit_selling_price: "",
      unit_purchasing_price: "",
      estimated_selling_amount: "",
      estimated_purchasing_amount: "",
    },
  ]);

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

  function updateParam(key: string, value: string | null, resetPage = true) {
    setSearchParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        if (!value) next.delete(key);
        else next.set(key, value);
        if (resetPage) next.delete("page");
        return next;
      },
      { replace: true }
    );
  }

  function handleApplySavedView(params: Record<string, string>) {
    setSearchInput(params.q ?? "");
    const next = new URLSearchParams();
    if (viewMode === "kanban") next.set("view", "kanban");
    Object.entries(params).forEach(([k, v]) => {
      if (v && k !== "page" && k !== "view") next.set(k, v);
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
    const next = new URLSearchParams();
    if (viewMode === "kanban") next.set("view", "kanban");
    setSearchParams(next, { replace: true });
  }

  function openCreateModal() {
    createSubmittingRef.current = false;
    setCreateSubmitting(false);
    createIdempotencyKeyRef.current = generateIdempotencyKey();
    setCreateOpen(true);
  }

  function closeCreateModal() {
    if (createSubmittingRef.current || createMut.isPending) return;
    setCreateOpen(false);
  }

  const oppQuery = useQuery({
    queryKey: [
      "opportunities",
      viewMode,
      page,
      pageSize,
      urlQ,
      stageFilter,
      priorityFilter,
      deptFilter,
      pgFilter,
      onHoldOnly,
    ],
    queryFn: () =>
      fetchOpportunities({
        q: urlQ.trim() || undefined,
        pipeline_stage: stageFilter || undefined,
        priority: priorityFilter || undefined,
        department_id: deptFilter || undefined,
        product_group_id: pgFilter || undefined,
        is_on_hold: onHoldOnly ? true : undefined,
        page: viewMode === "kanban" ? 1 : page,
        page_size: viewMode === "kanban" ? 100 : pageSize,
      }),
  });

  const deptsQuery = useQuery({
    queryKey: ["catalogs", "departments"],
    queryFn: () => apiFetch<Department[]>("/catalogs/departments"),
  });
  const pgQuery = useQuery({
    queryKey: ["catalogs", "product-groups"],
    queryFn: () => apiFetch<ProductGroup[]>("/catalogs/product-groups?active_only=true"),
  });
  const productsQuery = useQuery({
    queryKey: ["catalogs", "products"],
    queryFn: () => fetchProducts(),
  });
  const buyersQuery = useQuery({
    queryKey: ["buyers", "opp-quick-create"],
    queryFn: () => fetchBuyers({ page: 1, page_size: 100 }),
    enabled: createOpen,
  });

  const createMut = useMutation({
    mutationFn: (idempotencyKey: string) => {
      const defaultPgId = pgQuery.data?.[0]?.id ?? "";
      const payloadLines: LineItemCreatePayload[] = lines.map((ln) => ({
        product_group_id: ln.product_group_id || defaultPgId,
        product_id: ln.product_id || null,
        product_name: ln.product_name.trim() || null,
        product_specification: ln.product_specification.trim() || null,
        pricing_mode: ln.pricing_mode,
        currency_code: currencyCode,
        quantity: ln.quantity.trim() || null,
        unit: ln.unit.trim() || null,
        unit_selling_price:
          ln.pricing_mode === "unit_based" ? ln.unit_selling_price.trim() || null : null,
        unit_purchasing_price:
          ln.pricing_mode === "unit_based" ? ln.unit_purchasing_price.trim() || null : null,
        estimated_selling_amount:
          ln.pricing_mode === "lump_sum" ? ln.estimated_selling_amount.trim() || null : null,
        estimated_purchasing_amount:
          ln.pricing_mode === "lump_sum" ? ln.estimated_purchasing_amount.trim() || null : null,
      }));
      return createOpportunity(
        {
          buyer_id: buyerId,
          opportunity_name: oppName.trim() || null,
          buying_requirement: buyingReq.trim() || null,
          incoterms: incoterms.trim() || null,
          currency_code: currencyCode,
          line_items: payloadLines,
        },
        idempotencyKey
      );
    },
    onSuccess: (created) => {
      createSubmittingRef.current = false;
      setCreateSubmitting(false);
      createIdempotencyKeyRef.current = generateIdempotencyKey();
      setCreateOpen(false);
      setOppName("");
      setBuyingReq("");
      setBanner({
        type: "ok",
        text: `Đã tạo Cơ hội kinh doanh ${created.opportunity_code}.`,
      });
      void queryClient.invalidateQueries({ queryKey: ["opportunities"] });
      navigate(`/opportunities/${created.id}`);
    },
    onError: (err) => {
      createSubmittingRef.current = false;
      setCreateSubmitting(false);
      createIdempotencyKeyRef.current = generateIdempotencyKey();
      setBanner({
        type: "err",
        text: err instanceof ApiClientError ? err.message : "Tạo Cơ hội kinh doanh thất bại.",
      });
    },
  });

  async function handleExportExcel() {
    if (exporting) return;
    setExporting(true);
    try {
      const blob = await exportOpportunitiesExcelBlob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "vietdelta-opportunities.xlsx";
      a.click();
      URL.revokeObjectURL(url);
      setBanner({ type: "ok", text: "Đã xuất danh sách Cơ hội kinh doanh ra tệp Excel." });
    } catch (err) {
      setBanner({
        type: "err",
        text: err instanceof ApiClientError ? err.message : "Không có quyền hoặc lỗi xuất Excel.",
      });
    } finally {
      setExporting(false);
    }
  }

  function handleQuickCreateSubmit(e: FormEvent) {
    e.preventDefault();
    if (createSubmittingRef.current || createMut.isPending) {
      return;
    }
    createSubmittingRef.current = true;
    setCreateSubmitting(true);
    createMut.mutate(createIdempotencyKeyRef.current);
  }

  const todayIso = new Date().toISOString().slice(0, 10);

  const currentFilterParams = useMemo<Record<string, string>>(() => {
    const map: Record<string, string> = {};
    if (urlQ) map.q = urlQ;
    if (stageFilter) map.pipeline_stage = stageFilter;
    if (priorityFilter) map.priority = priorityFilter;
    if (deptFilter) map.department_id = deptFilter;
    if (pgFilter) map.product_group_id = pgFilter;
    if (onHoldOnly) map.is_on_hold = "true";
    return map;
  }, [urlQ, stageFilter, priorityFilter, deptFilter, pgFilter, onHoldOnly]);

  const hasActiveFilters = Object.keys(currentFilterParams).length > 0;

  const columns = useMemo<ColumnDef<Opportunity, unknown>[]>(
    () => [
      {
        id: "opportunity",
        header: "Mã & Tên Cơ hội",
        enableHiding: false,
        meta: {
          columnLabel: "Mã & Tên Cơ hội",
          cellClassName: "min-w-[230px] max-w-[300px]",
        } satisfies DataTableColumnMeta,
        cell: ({ row }) => {
          const o = row.original;
          const activeLines = o.line_items.filter((x) => x.is_active);
          return (
            <div>
              <div className="flex items-center gap-1">
                <Link
                  to={`/opportunities/${o.id}`}
                  className="font-mono font-semibold text-brand-700 hover:underline"
                >
                  {o.opportunity_code}
                </Link>
                <QuickCopyButton
                  value={o.opportunity_code}
                  label="Sao chép mã cơ hội"
                  toastMessage={`Đã sao chép ${o.opportunity_code}`}
                />
              </div>
              <Link
                to={`/opportunities/${o.id}`}
                title={o.opportunity_name}
                className="font-medium text-slate-900 hover:text-brand-700 line-clamp-1 block"
              >
                {o.opportunity_name}
              </Link>
              <span className="text-[10px] text-slate-400">
                {activeLines.length} dòng sản phẩm
                {o.incoterms ? ` · ${o.incoterms}` : ""}
              </span>
            </div>
          );
        },
      },
      {
        id: "buyer",
        header: "Khách hàng / Phòng",
        meta: {
          columnLabel: "Khách hàng / Phòng",
          cellClassName: "min-w-[175px]",
        } satisfies DataTableColumnMeta,
        cell: ({ row }) => {
          const o = row.original;
          const flag = countryCodeToFlag(o.buyer_country_code ?? o.destination_country_code);
          return (
            <div>
              <Link
                to={`/buyers/${o.buyer_id}`}
                className="font-medium text-slate-800 hover:text-brand-700 hover:underline block truncate max-w-[210px]"
              >
                {flag ? `${flag} ` : ""}
                {o.buyer_display_name ?? o.buyer_code}
              </Link>
              <span className="text-[11px] text-slate-500">
                {o.buyer_code}
                {o.master_buyer_code ? (
                  <span className="ml-1 font-mono text-indigo-700">({o.master_buyer_code})</span>
                ) : null}{" "}
                · Phòng {o.department_code}
              </span>
            </div>
          );
        },
      },
      {
        id: "stage",
        header: "Giai đoạn Pipeline",
        meta: {
          columnLabel: "Giai đoạn Pipeline",
          cellClassName: "min-w-[160px]",
        } satisfies DataTableColumnMeta,
        cell: ({ row }) => {
          const o = row.original;
          return (
            <div className="flex flex-wrap items-center gap-1">
              <span
                className={`rounded-full px-2.5 py-0.5 text-[10px] font-semibold ${
                  OPPORTUNITY_STAGE_BADGE_CLASSES[o.pipeline_stage]
                }`}
              >
                {OPPORTUNITY_STAGE_SHORT_LABELS[o.pipeline_stage]}
              </span>
              {o.won_type && (
                <span
                  className={`rounded-full px-1.5 py-0.5 text-[10px] font-medium ${
                    o.won_type === "full_deposit"
                      ? "bg-emerald-50 text-emerald-800"
                      : "bg-amber-100 text-amber-900"
                  }`}
                >
                  {WON_TYPE_LABELS[o.won_type]}
                </span>
              )}
              {o.is_on_hold && (
                <span className="inline-flex items-center gap-0.5 rounded-full bg-amber-100 text-amber-900 px-1.5 py-0.5 text-[10px] font-medium">
                  <PauseCircle className="h-3 w-3" /> Tạm hoãn
                </span>
              )}
            </div>
          );
        },
      },
      {
        id: "priority",
        header: "Ưu tiên",
        meta: {
          columnLabel: "Ưu tiên",
          headerClassName: "text-center",
          cellClassName: "text-center",
        } satisfies DataTableColumnMeta,
        cell: ({ row }) => {
          const o = row.original;
          return o.priority ? (
            <span
              className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold ${
                PRIORITY_BADGE_CLASSES[o.priority as OpportunityPriority]
              }`}
            >
              {o.priority}
            </span>
          ) : (
            <span className="text-slate-400">—</span>
          );
        },
      },
      {
        id: "estimated_profit",
        header: "LN dự kiến (USD)",
        meta: {
          columnLabel: "LN dự kiến (USD)",
          headerClassName: "text-right",
          cellClassName: "text-right tabular-nums whitespace-nowrap",
        } satisfies DataTableColumnMeta,
        cell: ({ row }) => {
          const o = row.original;
          return o.is_profit_calculable && o.estimated_profit_usd !== null ? (
            <span className="font-semibold text-indigo-700">
              {formatNumberVi(o.estimated_profit_usd)}
            </span>
          ) : (
            <span className="text-[11px] text-amber-700">Chưa đủ dữ liệu</span>
          );
        },
      },
      {
        id: "actual_profit",
        header: "LN thực phân bổ",
        meta: {
          columnLabel: "LN thực phân bổ",
          headerClassName: "text-right",
          cellClassName: "text-right tabular-nums font-semibold text-emerald-700 whitespace-nowrap",
        } satisfies DataTableColumnMeta,
        cell: ({ row }) => formatNumberVi(row.original.actual_allocated_profit_usd),
      },
      {
        id: "owner",
        header: "Phụ trách & Next Action",
        meta: {
          columnLabel: "Phụ trách & Next Action",
          cellClassName: "min-w-[175px]",
        } satisfies DataTableColumnMeta,
        cell: ({ row }) => {
          const o = row.original;
          const isOverdue = Boolean(
            o.next_action_due_date &&
              o.pipeline_stage !== "won" &&
              o.pipeline_stage !== "lost" &&
              o.next_action_due_date < todayIso
          );
          return (
            <div>
              <p className="text-slate-800 font-medium">
                {o.owner_full_name ?? (
                  <span className="text-amber-700">Chờ phân công lại</span>
                )}
              </p>
              <p
                className={`text-[11px] tabular-nums ${
                  isOverdue ? "text-red-700 font-semibold" : "text-slate-500"
                }`}
              >
                Hạn NA: {o.next_action_due_date ?? "Chưa đặt"}
                {isOverdue && " (Quá hạn)"}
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
            onClick={() => setPreviewOpp(row.original)}
            title="Xem nhanh trong ngăn kéo phải"
            aria-label={`Xem nhanh ${row.original.opportunity_name}`}
            className="inline-flex items-center justify-center h-7 w-7 rounded-lg text-slate-400 hover:bg-brand-50 hover:text-brand-700 transition-colors"
          >
            <Eye className="h-3.5 w-3.5" />
          </button>
        ),
      },
    ],
    [todayIso]
  );

  const canCreate =
    user?.role === "sales_rep" ||
    user?.role === "dept_manager" ||
    user?.role === "director" ||
    user?.has_director_authority;

  const canExport =
    user?.role === "director" ||
    Boolean(user?.can_export_opportunity_excel) ||
    user?.active_delegations.some(
      (d) =>
        d.access_level === "read_and_export" || d.access_level === "full_director_authority"
    );

  const items = oppQuery.data?.items ?? [];
  const pagination = oppQuery.data?.pagination;
  const productGroups = pgQuery.data ?? [];
  const allProducts = productsQuery.data ?? [];

  return (
    <div className="space-y-3">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
        <div>
          <h1 className="text-lg sm:text-xl font-bold text-slate-900">
            Quản lý Cơ hội kinh doanh (Pipeline 7 giai đoạn)
          </h1>
          <p className="text-xs text-slate-500">
            Tạo nhanh ngay khi có nhu cầu mua hàng · Bấm vào dòng để xem nhanh trong ngăn kéo phải
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-xl border border-slate-200 bg-white p-0.5 text-xs shadow-2xs">
            <button
              type="button"
              onClick={() => updateParam("view", null, false)}
              className={`inline-flex items-center gap-1 rounded-lg px-2.5 py-1 font-medium transition-colors ${
                viewMode === "table"
                  ? "bg-brand-600 text-white shadow-xs"
                  : "text-slate-600 hover:bg-slate-50"
              }`}
            >
              <Table2 className="h-3.5 w-3.5" /> Bảng
            </button>
            <button
              type="button"
              onClick={() => updateParam("view", "kanban", false)}
              className={`inline-flex items-center gap-1 rounded-lg px-2.5 py-1 font-medium transition-colors ${
                viewMode === "kanban"
                  ? "bg-brand-600 text-white shadow-xs"
                  : "text-slate-600 hover:bg-slate-50"
              }`}
            >
              <Kanban className="h-3.5 w-3.5" /> Kanban 7 bước
            </button>
          </div>
          {canExport && (
            <button
              type="button"
              disabled={exporting}
              onClick={() => void handleExportExcel()}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 disabled:opacity-60 text-slate-700 px-3 py-1.5 text-xs font-medium shadow-2xs"
            >
              <Download className="h-3.5 w-3.5" /> {exporting ? "Đang xuất..." : "Xuất Excel"}
            </button>
          )}
          {canCreate && (
            <button
              type="button"
              onClick={openCreateModal}
              className="inline-flex items-center gap-1.5 rounded-xl bg-brand-600 hover:bg-brand-700 text-white px-3.5 py-1.5 text-xs font-semibold shadow-sm"
            >
              <Plus className="h-3.5 w-3.5" /> Tạo Cơ hội nhanh
            </button>
          )}
        </div>
      </div>

      {/* Smart Filter Presets & Saved Views */}
      <SavedViewsBar
        scopeKey="opportunities"
        presets={OPP_SAVED_PRESETS}
        currentParams={currentFilterParams}
        onApplyView={handleApplySavedView}
      />

      {/* URL-Synced Filter Toolbar */}
      <div className="bento-card p-3 flex flex-wrap items-center gap-2">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="h-3.5 w-3.5 text-slate-400 absolute left-3 top-2.5" />
          <input
            id="opp-filter-search"
            name="q"
            aria-label="Tìm kiếm cơ hội theo mã, tên hoặc khách hàng"
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            placeholder="Tìm mã VD-OP, tên cơ hội, khách hàng..."
            className="w-full rounded-xl border border-slate-200 bg-[#F8FAFF] focus:bg-white pl-9 pr-3 py-1.5 text-xs focus:outline-none focus:ring-2 focus:ring-brand-500/30 focus:border-brand-400"
          />
        </div>
        <select
          id="opp-filter-stage"
          name="pipeline_stage"
          aria-label="Lọc theo giai đoạn Pipeline"
          value={stageFilter}
          onChange={(e) => updateParam("pipeline_stage", e.target.value)}
          className="w-full sm:w-auto min-w-[155px] rounded-xl border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
        >
          <option value="">Tất cả giai đoạn</option>
          {OPPORTUNITY_STAGES_ORDER.map((st) => (
            <option key={st} value={st}>
              {OPPORTUNITY_STAGE_LABELS[st]}
            </option>
          ))}
        </select>
        <select
          id="opp-filter-product-group"
          name="product_group_id"
          aria-label="Lọc theo nhóm sản phẩm"
          value={pgFilter}
          onChange={(e) => updateParam("product_group_id", e.target.value)}
          className="w-full sm:w-auto min-w-[155px] rounded-xl border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
        >
          <option value="">Tất cả nhóm sản phẩm</option>
          {productGroups.map((pg) => (
            <option key={pg.id} value={pg.id}>
              {pg.name}
            </option>
          ))}
        </select>
        <select
          id="opp-filter-priority"
          name="priority"
          aria-label="Lọc theo mức ưu tiên"
          value={priorityFilter}
          onChange={(e) => updateParam("priority", e.target.value)}
          className="w-full sm:w-auto min-w-[135px] rounded-xl border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
        >
          <option value="">Mức ưu tiên (A/B/C)</option>
          <option value="A">Ưu tiên A</option>
          <option value="B">Ưu tiên B</option>
          <option value="C">Ưu tiên C</option>
        </select>
        {user?.role !== "sales_rep" && user?.role !== "dept_manager" && (
          <select
            id="opp-filter-department"
            name="department_id"
            aria-label="Lọc theo phòng kinh doanh"
            value={deptFilter}
            onChange={(e) => updateParam("department_id", e.target.value)}
            className="w-full sm:w-auto min-w-[130px] rounded-xl border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
          >
            <option value="">Tất cả phòng</option>
            {(deptsQuery.data ?? []).map((d) => (
              <option key={d.id} value={d.id}>
                Phòng {d.code}
              </option>
            ))}
          </select>
        )}
        <label className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-slate-50/70 px-2.5 py-1.5 text-xs text-slate-700 whitespace-nowrap cursor-pointer">
          <input
            id="opp-filter-on-hold"
            name="is_on_hold"
            type="checkbox"
            checked={onHoldOnly}
            onChange={(e) => updateParam("is_on_hold", e.target.checked ? "true" : null)}
          />
          Tạm hoãn
        </label>
        {hasActiveFilters && (
          <button
            type="button"
            onClick={clearAllFilters}
            className="rounded-xl border border-slate-200 bg-slate-50 hover:bg-slate-100 text-slate-600 px-2.5 py-1.5 text-xs font-medium whitespace-nowrap"
          >
            Xóa lọc
          </button>
        )}
      </div>

      {/* View 1: TanStack DataTable + Mobile Cards */}
      {viewMode === "table" && (
        <DataTable
          data={items}
          columns={columns}
          getRowId={(o) => o.id}
          stickyFirstColumn
          enableColumnVisibility
          onRowClick={(o) => setPreviewOpp(o)}
          selectedRowId={previewOpp?.id ?? null}
          toolbarExtra={
            <span className="text-[11px] text-slate-500 tabular-nums">
              {pagination
                ? `Tổng ${pagination.total_items} cơ hội kinh doanh`
                : `${items.length} cơ hội`}
            </span>
          }
          emptyState={
            <p className="text-sm text-slate-400">
              Chưa có Cơ hội kinh doanh nào phù hợp bộ lọc.
            </p>
          }
          mobileEmptyState={
            <p className="p-6 text-center text-xs text-slate-400">
              Chưa có Cơ hội kinh doanh nào.
            </p>
          }
          mobileCardRender={(o) => (
            <Link
              to={`/opportunities/${o.id}`}
              className="block p-3.5 hover:bg-slate-50 space-y-1.5"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono text-xs font-bold text-brand-700">
                  {o.opportunity_code}
                </span>
                <span
                  className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                    OPPORTUNITY_STAGE_BADGE_CLASSES[o.pipeline_stage]
                  }`}
                >
                  {OPPORTUNITY_STAGE_SHORT_LABELS[o.pipeline_stage]}
                </span>
              </div>
              <p className="text-sm font-semibold text-slate-900">{o.opportunity_name}</p>
              <p className="text-xs text-slate-600">
                {o.buyer_display_name} · Phòng {o.department_code}
              </p>
              <div className="flex items-center justify-between text-xs pt-1 tabular-nums">
                <span className="text-indigo-700 font-medium">
                  LN dự kiến:{" "}
                  {o.is_profit_calculable && o.estimated_profit_usd
                    ? `${formatNumberVi(o.estimated_profit_usd)} USD`
                    : "Chưa đủ DL"}
                </span>
                <span className="text-emerald-700 font-semibold">
                  Thực tế: {formatNumberVi(o.actual_allocated_profit_usd)} USD
                </span>
              </div>
            </Link>
          )}
          footer={
            pagination ? (
              <PaginationBar
                page={pagination.page}
                totalPages={pagination.total_pages}
                totalItems={pagination.total_items}
                pageSize={pagination.page_size}
                itemLabel="cơ hội"
                onPageChange={handlePageChange}
              />
            ) : undefined
          }
        />
      )}

      {/* View 2: Enriched Kanban 7-Stage Pipeline */}
      {viewMode === "kanban" && (
        <div className="overflow-x-auto pb-2">
          <div className="grid grid-flow-col auto-cols-[276px] gap-3">
            {OPPORTUNITY_STAGES_ORDER.map((stage: OpportunityStage) => {
              const colItems = items.filter((o) => o.pipeline_stage === stage);
              return (
                <div
                  key={stage}
                  className="bg-white/75 rounded-2xl border border-slate-200/80 shadow-bento flex flex-col max-h-[calc(100vh-265px)]"
                >
                  <div className="px-3.5 py-2.5 border-b border-slate-200/80 flex items-center justify-between gap-2 bg-[#F8FAFF] rounded-t-2xl">
                    <span className="text-xs font-bold text-slate-800 truncate">
                      {OPPORTUNITY_STAGE_LABELS[stage]}
                    </span>
                    <span className="rounded-full bg-white border border-slate-200/80 px-2 py-0.5 text-[11px] font-bold text-slate-700 tabular-nums">
                      {colItems.length}
                    </span>
                  </div>
                  <div className="p-2.5 space-y-2.5 overflow-y-auto flex-1">
                    {colItems.length === 0 ? (
                      <p className="text-[11px] text-slate-400 text-center py-8">Trống</p>
                    ) : (
                      colItems.map((o) => {
                        const flag = countryCodeToFlag(
                          o.buyer_country_code ?? o.destination_country_code
                        );
                        const primaryLine = o.line_items.find((x) => x.is_active);
                        const isOverdue = Boolean(
                          o.next_action_due_date &&
                            o.pipeline_stage !== "won" &&
                            o.pipeline_stage !== "lost" &&
                            o.next_action_due_date < todayIso
                        );
                        return (
                          <div
                            key={o.id}
                            className="group bg-white rounded-xl border border-slate-200/85 hover:border-brand-300 hover:shadow-sm p-3 space-y-2 transition-all"
                          >
                            <div className="flex items-center justify-between gap-1">
                              <div className="flex items-center gap-1.5 min-w-0">
                                <Link
                                  to={`/opportunities/${o.id}`}
                                  className="font-mono text-[11px] font-bold text-brand-700 hover:underline truncate"
                                >
                                  {o.opportunity_code}
                                </Link>
                                {(o.buyer_country_code || o.destination_country_code) && (
                                  <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-600 shrink-0">
                                    {flag ? `${flag} ` : ""}
                                    {o.buyer_country_code ?? o.destination_country_code}
                                  </span>
                                )}
                              </div>
                              <div className="flex items-center gap-1 shrink-0">
                                {o.priority && (
                                  <span
                                    className={`rounded-full px-1.5 py-0.5 text-[10px] font-bold ${
                                      PRIORITY_BADGE_CLASSES[o.priority]
                                    }`}
                                  >
                                    {o.priority}
                                  </span>
                                )}
                                <button
                                  type="button"
                                  onClick={() => setPreviewOpp(o)}
                                  title="Xem nhanh"
                                  aria-label={`Xem nhanh ${o.opportunity_code}`}
                                  className="h-6 w-6 rounded-md inline-flex items-center justify-center text-slate-400 hover:bg-brand-50 hover:text-brand-700"
                                >
                                  <Eye className="h-3.5 w-3.5" />
                                </button>
                              </div>
                            </div>

                            <Link
                              to={`/opportunities/${o.id}`}
                              className="block space-y-1"
                            >
                              <p className="text-xs font-semibold text-slate-900 group-hover:text-brand-700 line-clamp-2">
                                {o.opportunity_name}
                              </p>
                              <p className="text-[11px] text-slate-500 truncate">
                                {o.buyer_display_name} · Phòng {o.department_code}
                              </p>
                            </Link>

                            {/* Product & Incoterms Chips */}
                            <div className="flex flex-wrap items-center gap-1">
                              {primaryLine && (
                                <span className="rounded-md bg-slate-100 text-slate-700 px-1.5 py-0.5 text-[10px] font-medium truncate max-w-[165px]">
                                  {primaryLine.product_name}
                                </span>
                              )}
                              {o.incoterms && (
                                <span className="rounded-md bg-brand-50 text-brand-700 px-1.5 py-0.5 text-[10px] font-semibold">
                                  {o.incoterms}
                                </span>
                              )}
                              {o.is_on_hold && (
                                <span className="rounded-md bg-amber-100 text-amber-900 px-1.5 py-0.5 text-[10px] font-medium">
                                  Tạm hoãn
                                </span>
                              )}
                            </div>

                            {/* Profit + Next Action footer */}
                            <div className="flex items-center justify-between gap-2 pt-1.5 border-t border-slate-100 text-[11px] tabular-nums">
                              <span className="text-indigo-700 font-bold">
                                {o.is_profit_calculable && o.estimated_profit_usd
                                  ? `${formatNumberVi(o.estimated_profit_usd)} USD`
                                  : "Chưa đủ giá"}
                              </span>
                              {o.next_action_due_date && (
                                <span
                                  className={`inline-flex items-center gap-0.5 text-[10px] font-medium ${
                                    isOverdue
                                      ? "text-red-700 bg-red-50 px-1.5 py-0.5 rounded-full font-semibold"
                                      : "text-slate-400"
                                  }`}
                                >
                                  <CalendarClock className="h-3 w-3" />
                                  {o.next_action_due_date}
                                </span>
                              )}
                            </div>
                          </div>
                        );
                      })
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Quick-View Side Drawer */}
      <OpportunityQuickDrawer
        opportunity={previewOpp}
        onClose={() => setPreviewOpp(null)}
      />

      {/* Quick Create Opportunity Modal */}
      {createOpen && (
        <div className="fixed inset-0 z-50 bg-slate-950/50 flex items-center justify-center p-3">
          <div className="bg-white rounded-2xl border border-slate-200 shadow-xl w-full max-w-3xl max-h-[90vh] flex flex-col overflow-hidden">
            <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between">
              <div>
                <h2 className="text-base font-bold text-slate-900">Tạo Cơ hội kinh doanh nhanh</h2>
                <p className="text-xs text-slate-500">
                  Chỉ bắt buộc chọn Khách hàng (Buyer) và tối thiểu 1 Sản phẩm — các thông tin giá/chi phí có thể bổ sung dần
                </p>
              </div>
              <button
                type="button"
                disabled={createSubmitting || createMut.isPending}
                onClick={closeCreateModal}
                className="text-slate-400 hover:text-slate-700 disabled:opacity-40"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <form onSubmit={handleQuickCreateSubmit} className="p-5 space-y-4 overflow-y-auto flex-1">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    Khách hàng (Buyer) *
                  </label>
                  <select
                    name="opportunity_list_page_buyer_id_1"
                    required
                    value={buyerId}
                    onChange={(e) => setBuyerId(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs"
                  >
                    <option value="">-- Chọn khách hàng trong phạm vi --</option>
                    {(buyersQuery.data?.items ?? []).map((b) => (
                      <option key={b.id} value={b.id}>
                        {b.buyer_code} — {b.display_name} ({b.department_code})
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    Tên cơ hội (tự sinh nếu để trống)
                  </label>
                  <input
                    name="opportunity_list_page_opp_name_2"
                    value={oppName}
                    onChange={(e) => setOppName(e.target.value)}
                    placeholder="VD: Đơn cơm dừa nạo sấy 2 cont đi Đức"
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    Đồng tiền giao dịch
                  </label>
                  <select
                    name="opportunity_list_page_currency_code_3"
                    value={currencyCode}
                    onChange={(e) => setCurrencyCode(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-mono"
                  >
                    {["USD", "EUR", "VND", "GBP", "JPY", "CNY"].map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    Điều kiện giao hàng (Incoterms)
                  </label>
                  <input
                    name="opportunity_list_page_incoterms_4"
                    value={incoterms}
                    onChange={(e) => setIncoterms(e.target.value)}
                    placeholder="FOB, CIF, CNF, EXW..."
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Mô tả nhu cầu mua hàng
                </label>
                <textarea
                  name="opportunity_list_page_buying_req_5"
                  rows={2}
                  value={buyingReq}
                  onChange={(e) => setBuyingReq(e.target.value)}
                  placeholder="Ghi chú nhu cầu cụ thể, quy cách đóng gói, thời gian dự kiến mua..."
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
                />
              </div>

              {/* Multi-Product Line Items */}
              <div className="space-y-2.5">
                <div className="flex items-center justify-between">
                  <h3 className="text-xs font-bold text-slate-900">
                    Danh sách dòng sản phẩm ({lines.length}) *
                  </h3>
                  <button
                    type="button"
                    onClick={() =>
                      setLines((prev) => [
                        ...prev,
                        {
                          product_group_id: productGroups[0]?.id ?? "",
                          product_id: "",
                          product_name: "",
                          product_specification: "",
                          pricing_mode: "unit_based",
                          quantity: "",
                          unit: "MT",
                          unit_selling_price: "",
                          unit_purchasing_price: "",
                          estimated_selling_amount: "",
                          estimated_purchasing_amount: "",
                        },
                      ])
                    }
                    className="inline-flex items-center gap-1 text-xs font-medium text-brand-600 hover:underline"
                  >
                    <Plus className="h-3.5 w-3.5" /> Thêm dòng sản phẩm
                  </button>
                </div>

                {lines.map((ln, idx) => {
                  const chosenPg = ln.product_group_id || productGroups[0]?.id || "";
                  const pgProducts = allProducts.filter((p) => p.product_group_id === chosenPg);
                  return (
                    <div key={idx} className="rounded-xl border border-slate-200 bg-slate-50/70 p-3 space-y-2">
                      <div className="flex items-center justify-between">
                        <span className="text-[11px] font-bold text-slate-700">Dòng #{idx + 1}</span>
                        {lines.length > 1 && (
                          <button
                            type="button"
                            onClick={() => setLines((prev) => prev.filter((_, i) => i !== idx))}
                            className="text-red-600 text-[11px] inline-flex items-center gap-0.5"
                          >
                            <Trash2 className="h-3 w-3" /> Gỡ dòng
                          </button>
                        )}
                      </div>
                      <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                        <select
                          name="opportunity_list_page_chosen_pg_6"
                          required
                          value={chosenPg}
                          onChange={(e) =>
                            setLines((prev) =>
                              prev.map((x, i) =>
                                i === idx ? { ...x, product_group_id: e.target.value, product_id: "" } : x
                              )
                            )
                          }
                          className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-xs"
                        >
                          {productGroups.map((pg) => (
                            <option key={pg.id} value={pg.id}>
                              {pg.name}
                            </option>
                          ))}
                        </select>
                        <select
                          value={ln.product_id}
                          onChange={(e) => {
                            const prod = pgProducts.find((p) => p.id === e.target.value);
                            setLines((prev) =>
                              prev.map((x, i) =>
                                i === idx
                                  ? {
                                      ...x,
                                      product_id: e.target.value,
                                      product_name: prod ? prod.name : x.product_name,
                                      unit: prod?.default_unit || x.unit,
                                    }
                                  : x
                              )
                            );
                          }}
                          className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-xs"
                        >
                          <option value="">-- Chọn SP danh mục (hoặc tự nhập) --</option>
                          {pgProducts.map((p) => (
                            <option key={p.id} value={p.id}>
                              {p.name}
                            </option>
                          ))}
                        </select>
                        <input
                          name="opportunity_list_page_product_name_7"
                          required={!ln.product_id}
                          value={ln.product_name}
                          onChange={(e) =>
                            setLines((prev) =>
                              prev.map((x, i) => (i === idx ? { ...x, product_name: e.target.value } : x))
                            )
                          }
                          placeholder="Tên sản phẩm cụ thể *"
                          className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                        />
                      </div>
                      <input
                        name="opportunity_list_page_product_specification_8"
                        value={ln.product_specification}
                        onChange={(e) =>
                          setLines((prev) =>
                            prev.map((x, i) =>
                              i === idx ? { ...x, product_specification: e.target.value } : x
                            )
                          )
                        }
                        placeholder="Quy cách sản phẩm (VD: IQF, 10kg/carton, độ Brix...)"
                        className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                      />
                      <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
                        <select
                          name="opportunity_list_page_pricing_mode_9"
                          value={ln.pricing_mode}
                          onChange={(e) =>
                            setLines((prev) =>
                              prev.map((x, i) =>
                                i === idx ? { ...x, pricing_mode: e.target.value as PricingMode } : x
                              )
                            )
                          }
                          className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-xs"
                        >
                          <option value="unit_based">Theo đơn giá × SL</option>
                          <option value="lump_sum">Tổng lô (Lump sum)</option>
                        </select>
                        <input
                          name="opportunity_list_page_quantity_10"
                          value={ln.quantity}
                          onChange={(e) =>
                            setLines((prev) =>
                              prev.map((x, i) => (i === idx ? { ...x, quantity: e.target.value } : x))
                            )
                          }
                          placeholder="Số lượng"
                          className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-xs"
                        />
                        <input
                          name="opportunity_list_page_unit_11"
                          value={ln.unit}
                          onChange={(e) =>
                            setLines((prev) =>
                              prev.map((x, i) => (i === idx ? { ...x, unit: e.target.value } : x))
                            )
                          }
                          placeholder="Đơn vị"
                          className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-xs"
                        />
                        {ln.pricing_mode === "unit_based" ? (
                          <>
                            <input
                              name="opportunity_list_page_unit_selling_price_12"
                              value={ln.unit_selling_price}
                              onChange={(e) =>
                                setLines((prev) =>
                                  prev.map((x, i) =>
                                    i === idx ? { ...x, unit_selling_price: e.target.value } : x
                                  )
                                )
                              }
                              placeholder={`Giá bán / ĐV (${currencyCode})`}
                              className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-xs"
                            />
                            <input
                              name="opportunity_list_page_unit_purchasing_price_13"
                              value={ln.unit_purchasing_price}
                              onChange={(e) =>
                                setLines((prev) =>
                                  prev.map((x, i) =>
                                    i === idx ? { ...x, unit_purchasing_price: e.target.value } : x
                                  )
                                )
                              }
                              placeholder={`Giá mua / ĐV (${currencyCode})`}
                              className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-xs"
                            />
                          </>
                        ) : (
                          <>
                            <input
                              name="opportunity_list_page_estimated_selling_amount_14"
                              value={ln.estimated_selling_amount}
                              onChange={(e) =>
                                setLines((prev) =>
                                  prev.map((x, i) =>
                                    i === idx ? { ...x, estimated_selling_amount: e.target.value } : x
                                  )
                                )
                              }
                              placeholder={`Tổng bán dự kiến (${currencyCode})`}
                              className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-xs"
                            />
                            <input
                              name="opportunity_list_page_estimated_purchasing_amount_15"
                              value={ln.estimated_purchasing_amount}
                              onChange={(e) =>
                                setLines((prev) =>
                                  prev.map((x, i) =>
                                    i === idx ? { ...x, estimated_purchasing_amount: e.target.value } : x
                                  )
                                )
                              }
                              placeholder={`Tổng mua dự kiến (${currencyCode})`}
                              className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-xs"
                            />
                          </>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>

              <div className="flex justify-end gap-2 pt-2 border-t border-slate-200">
                <button
                  type="button"
                  disabled={createSubmitting || createMut.isPending}
                  onClick={closeCreateModal}
                  className="rounded-lg border border-slate-300 px-4 py-2 text-xs font-medium text-slate-700 disabled:opacity-50"
                >
                  Hủy
                </button>
                <button
                  type="submit"
                  disabled={createSubmitting || createMut.isPending}
                  className="rounded-lg bg-brand-600 hover:bg-brand-700 disabled:opacity-60 text-white px-4 py-2 text-xs font-medium"
                >
                  {createSubmitting || createMut.isPending ? "Đang tạo..." : "Tạo Cơ hội kinh doanh"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
