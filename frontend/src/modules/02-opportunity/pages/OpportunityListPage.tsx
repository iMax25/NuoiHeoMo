import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import {
  Download,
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
import {
  OPPORTUNITY_STAGES_ORDER,
  OPPORTUNITY_STAGE_BADGE_CLASSES,
  OPPORTUNITY_STAGE_LABELS,
  OPPORTUNITY_STAGE_SHORT_LABELS,
  PRIORITY_BADGE_CLASSES,
  WON_TYPE_LABELS,
  type OpportunityPriority,
  type OpportunityStage,
  type PricingMode,
} from "@/modules/02-opportunity/types";
import { ApiClientError, apiFetch } from "@/shared/api/client";
import { useAuth } from "@/shared/auth/AuthContext";
import { PaginationBar, useDefaultPageSize } from "@/shared/components/PaginationBar";
import type { Department, ProductGroup } from "@/shared/types/api";
import { formatNumberVi } from "@/shared/utils/format";

interface DraftLine {
  product_group_id: string;
  product_id: string;
  product_name: string;
  pricing_mode: PricingMode;
  quantity: string;
  unit: string;
  unit_selling_price: string;
  unit_purchasing_price: string;
  estimated_selling_amount: string;
  estimated_purchasing_amount: string;
}

export function OpportunityListPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [searchParams] = useSearchParams();
  const pageSize = useDefaultPageSize();

  const [viewMode, setViewMode] = useState<"table" | "kanban">("table");
  const [page, setPage] = useState(1);
  const [q, setQ] = useState("");
  const [stageFilter, setStageFilter] = useState("");
  const [priorityFilter, setPriorityFilter] = useState("");
  const [deptFilter, setDeptFilter] = useState("");
  const [pgFilter, setPgFilter] = useState("");
  const [onHoldOnly, setOnHoldOnly] = useState(false);

  const [banner, setBanner] = useState<{ type: "ok" | "err"; text: string } | null>(null);
  const [createOpen, setCreateOpen] = useState(() => Boolean(searchParams.get("buyer_id")));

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
      pricing_mode: "unit_based",
      quantity: "",
      unit: "MT",
      unit_selling_price: "",
      unit_purchasing_price: "",
      estimated_selling_amount: "",
      estimated_purchasing_amount: "",
    },
  ]);

  const oppQuery = useQuery({
    queryKey: [
      "opportunities",
      viewMode,
      page,
      pageSize,
      q,
      stageFilter,
      priorityFilter,
      deptFilter,
      pgFilter,
      onHoldOnly,
    ],
    queryFn: () =>
      fetchOpportunities({
        q: q.trim() || undefined,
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
    mutationFn: () => {
      const defaultPgId = pgQuery.data?.[0]?.id ?? "";
      const payloadLines: LineItemCreatePayload[] = lines.map((ln) => ({
        product_group_id: ln.product_group_id || defaultPgId,
        product_id: ln.product_id || null,
        product_name: ln.product_name.trim() || null,
        pricing_mode: ln.pricing_mode,
        currency_code: currencyCode,
        quantity: ln.quantity.trim() || null,
        unit: ln.unit.trim() || null,
        unit_selling_price: ln.pricing_mode === "unit_based" ? ln.unit_selling_price.trim() || null : null,
        unit_purchasing_price:
          ln.pricing_mode === "unit_based" ? ln.unit_purchasing_price.trim() || null : null,
        estimated_selling_amount:
          ln.pricing_mode === "lump_sum" ? ln.estimated_selling_amount.trim() || null : null,
        estimated_purchasing_amount:
          ln.pricing_mode === "lump_sum" ? ln.estimated_purchasing_amount.trim() || null : null,
      }));
      return createOpportunity({
        buyer_id: buyerId,
        opportunity_name: oppName.trim() || null,
        buying_requirement: buyingReq.trim() || null,
        incoterms: incoterms.trim() || null,
        currency_code: currencyCode,
        line_items: payloadLines,
      });
    },
    onSuccess: (created) => {
      setCreateOpen(false);
      setOppName("");
      setBuyingReq("");
      void queryClient.invalidateQueries({ queryKey: ["opportunities"] });
      navigate(`/opportunities/${created.id}`);
    },
    onError: (err) =>
      setBanner({
        type: "err",
        text: err instanceof ApiClientError ? err.message : "Tạo Cơ hội kinh doanh thất bại.",
      }),
  });

  async function handleExportExcel() {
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
    }
  }

  function handleQuickCreateSubmit(e: FormEvent) {
    e.preventDefault();
    createMut.mutate();
  }

  const canCreate =
    user?.role === "sales_rep" ||
    user?.role === "dept_manager" ||
    user?.role === "director" ||
    user?.has_director_authority;

  const canExport =
    user?.role === "director" ||
    Boolean(user?.can_export_opportunity_excel) ||
    user?.active_delegations.some(
      (d) => d.access_level === "read_and_export" || d.access_level === "full_director_authority"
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
            Tạo nhanh ngay khi có nhu cầu mua hàng cụ thể · Hỗ trợ nhiều sản phẩm & theo dõi lợi nhuận dự kiến
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-lg border border-slate-300 bg-white p-0.5 text-xs">
            <button
              type="button"
              onClick={() => setViewMode("table")}
              className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 font-medium ${
                viewMode === "table" ? "bg-brand-600 text-white" : "text-slate-600 hover:bg-slate-50"
              }`}
            >
              <Table2 className="h-3.5 w-3.5" /> Bảng
            </button>
            <button
              type="button"
              onClick={() => setViewMode("kanban")}
              className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 font-medium ${
                viewMode === "kanban" ? "bg-brand-600 text-white" : "text-slate-600 hover:bg-slate-50"
              }`}
            >
              <Kanban className="h-3.5 w-3.5" /> Kanban 7 bước
            </button>
          </div>
          {canExport && (
            <button
              type="button"
              onClick={handleExportExcel}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 px-3 py-1.5 text-xs font-medium"
            >
              <Download className="h-3.5 w-3.5" /> Xuất Excel
            </button>
          )}
          {canCreate && (
            <button
              type="button"
              onClick={() => setCreateOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 hover:bg-brand-700 text-white px-3.5 py-1.5 text-xs font-medium"
            >
              <Plus className="h-3.5 w-3.5" /> Tạo Cơ hội nhanh
            </button>
          )}
        </div>
      </div>

      {banner && (
        <div
          className={`rounded-lg border px-3.5 py-2 text-xs flex items-center justify-between ${
            banner.type === "ok"
              ? "bg-emerald-50 border-emerald-200 text-emerald-800"
              : "bg-red-50 border-red-200 text-red-700"
          }`}
        >
          <span>{banner.text}</span>
          <button type="button" onClick={() => setBanner(null)}>
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {/* Filter Toolbar */}
      <div className="bg-white rounded-xl border border-slate-200 p-3 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-2">
        <div className="relative lg:col-span-2">
          <Search className="h-3.5 w-3.5 text-slate-400 absolute left-2.5 top-2.5" />
          <input
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setPage(1);
            }}
            placeholder="Tìm mã VD-OP, tên cơ hội, khách hàng..."
            className="w-full rounded-lg border border-slate-300 pl-8 pr-2.5 py-1.5 text-xs"
          />
        </div>
        <select
          value={stageFilter}
          onChange={(e) => {
            setStageFilter(e.target.value);
            setPage(1);
          }}
          className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
        >
          <option value="">Tất cả giai đoạn</option>
          {OPPORTUNITY_STAGES_ORDER.map((st) => (
            <option key={st} value={st}>
              {OPPORTUNITY_STAGE_LABELS[st]}
            </option>
          ))}
        </select>
        <select
          value={pgFilter}
          onChange={(e) => {
            setPgFilter(e.target.value);
            setPage(1);
          }}
          className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
        >
          <option value="">Tất cả nhóm sản phẩm</option>
          {productGroups.map((pg) => (
            <option key={pg.id} value={pg.id}>
              {pg.name}
            </option>
          ))}
        </select>
        <select
          value={priorityFilter}
          onChange={(e) => {
            setPriorityFilter(e.target.value);
            setPage(1);
          }}
          className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
        >
          <option value="">Mức ưu tiên (A/B/C)</option>
          <option value="A">Ưu tiên A</option>
          <option value="B">Ưu tiên B</option>
          <option value="C">Ưu tiên C</option>
        </select>
        <div className="flex items-center gap-2">
          {user?.role !== "sales_rep" && user?.role !== "dept_manager" && (
            <select
              value={deptFilter}
              onChange={(e) => {
                setDeptFilter(e.target.value);
                setPage(1);
              }}
              className="flex-1 rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-xs"
            >
              <option value="">Tất cả phòng</option>
              {(deptsQuery.data ?? []).map((d) => (
                <option key={d.id} value={d.id}>
                  Phòng {d.code}
                </option>
              ))}
            </select>
          )}
          <label className="inline-flex items-center gap-1 text-xs text-slate-700 whitespace-nowrap">
            <input
              type="checkbox"
              checked={onHoldOnly}
              onChange={(e) => {
                setOnHoldOnly(e.target.checked);
                setPage(1);
              }}
            />
            Tạm hoãn
          </label>
        </div>
      </div>

      {/* View 1: Responsive Table + Mobile Cards */}
      {viewMode === "table" && (
        <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
          <div className="hidden md:block overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="crm-thead">
                <tr>
                  <th className="px-3 py-2">Mã & Tên Cơ hội</th>
                  <th className="px-3 py-2">Khách hàng / Phòng</th>
                  <th className="px-3 py-2">Giai đoạn Pipeline</th>
                  <th className="px-3 py-2 text-center">Ưu tiên</th>
                  <th className="px-3 py-2 text-right">LN dự kiến (USD)</th>
                  <th className="px-3 py-2 text-right">LN thực phân bổ</th>
                  <th className="px-3 py-2">Phụ trách & Next Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {items.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="px-4 py-10 text-center text-sm text-slate-400">
                      Chưa có Cơ hội kinh doanh nào phù hợp bộ lọc.
                    </td>
                  </tr>
                ) : (
                  items.map((o) => (
                    <tr key={o.id} className="hover:bg-slate-50">
                      <td className="px-3 py-2">
                        <Link
                          to={`/opportunities/${o.id}`}
                          className="font-mono font-semibold text-brand-700 hover:underline block"
                        >
                          {o.opportunity_code}
                        </Link>
                        <Link
                          to={`/opportunities/${o.id}`}
                          className="font-medium text-slate-900 hover:text-brand-700 line-clamp-1"
                        >
                          {o.opportunity_name}
                        </Link>
                        <span className="text-[10px] text-slate-400">
                          {o.line_items.filter((x) => x.is_active).length} dòng sản phẩm
                        </span>
                      </td>
                      <td className="px-3 py-2">
                        <Link to={`/buyers/${o.buyer_id}`} className="font-medium text-slate-800 hover:underline block">
                          {o.buyer_display_name ?? o.buyer_code}
                        </Link>
                        <span className="text-[11px] text-slate-500">
                          {o.buyer_code} · Phòng {o.department_code}
                        </span>
                      </td>
                      <td className="px-3 py-2">
                        <div className="flex flex-wrap items-center gap-1">
                          <span
                            className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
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
                      </td>
                      <td className="px-3 py-2 text-center">
                        {o.priority ? (
                          <span
                            className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                              PRIORITY_BADGE_CLASSES[o.priority as OpportunityPriority]
                            }`}
                          >
                            {o.priority}
                          </span>
                        ) : (
                          <span className="text-slate-400">—</span>
                        )}
                      </td>
                      <td className="px-3 py-2 text-right tabular-nums">
                        {o.is_profit_calculable && o.estimated_profit_usd !== null ? (
                          <span className="font-semibold text-indigo-700">
                            {formatNumberVi(o.estimated_profit_usd)}
                          </span>
                        ) : (
                          <span className="text-[11px] text-amber-700">Chưa đủ dữ liệu</span>
                        )}
                      </td>
                      <td className="px-3 py-2 text-right tabular-nums font-semibold text-emerald-700">
                        {formatNumberVi(o.actual_allocated_profit_usd)}
                      </td>
                      <td className="px-3 py-2">
                        <p className="text-slate-800">
                          {o.owner_full_name ?? (
                            <span className="text-amber-700 font-medium">Chờ phân công lại</span>
                          )}
                        </p>
                        <p className="text-[11px] text-slate-500">
                          Hạn NA: {o.next_action_due_date ?? "Chưa đặt"}
                        </p>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

          {/* Mobile Cards */}
          <div className="md:hidden divide-y divide-slate-100">
            {items.length === 0 ? (
              <p className="p-6 text-center text-xs text-slate-400">
                Chưa có Cơ hội kinh doanh nào.
              </p>
            ) : (
              items.map((o) => (
                <Link
                  key={o.id}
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
                  <div className="flex items-center justify-between text-xs pt-1">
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
              ))
            )}
          </div>

          {pagination && (
            <div className="px-3 pb-2.5">
              <PaginationBar
                page={pagination.page}
                totalPages={pagination.total_pages}
                totalItems={pagination.total_items}
                pageSize={pagination.page_size}
                itemLabel="cơ hội"
                onPageChange={setPage}
              />
            </div>
          )}
        </div>
      )}

      {/* View 2: Kanban 7-Stage Pipeline */}
      {viewMode === "kanban" && (
        <div className="overflow-x-auto pb-2">
          <div className="grid grid-flow-col auto-cols-[260px] gap-3">
            {OPPORTUNITY_STAGES_ORDER.map((stage: OpportunityStage) => {
              const colItems = items.filter((o) => o.pipeline_stage === stage);
              return (
                <div
                  key={stage}
                  className="bg-slate-100/80 rounded-xl border border-slate-200 flex flex-col max-h-[calc(100vh-250px)]"
                >
                  <div className="px-3 py-2 border-b border-slate-200 flex items-center justify-between">
                    <span className="text-xs font-bold text-slate-800 truncate">
                      {OPPORTUNITY_STAGE_LABELS[stage]}
                    </span>
                    <span className="rounded-full bg-white px-2 py-0.5 text-[11px] font-bold text-slate-700">
                      {colItems.length}
                    </span>
                  </div>
                  <div className="p-2 space-y-2 overflow-y-auto flex-1">
                    {colItems.length === 0 ? (
                      <p className="text-[11px] text-slate-400 text-center py-6">Trống</p>
                    ) : (
                      colItems.map((o) => (
                        <Link
                          key={o.id}
                          to={`/opportunities/${o.id}`}
                          className="block bg-white rounded-lg border border-slate-200 hover:border-brand-400 p-2.5 shadow-xs space-y-1"
                        >
                          <div className="flex items-center justify-between gap-1">
                            <span className="font-mono text-[11px] font-bold text-brand-700">
                              {o.opportunity_code}
                            </span>
                            {o.priority && (
                              <span
                                className={`rounded-full px-1.5 py-0.5 text-[10px] font-bold ${
                                  PRIORITY_BADGE_CLASSES[o.priority]
                                }`}
                              >
                                {o.priority}
                              </span>
                            )}
                          </div>
                          <p className="text-xs font-semibold text-slate-900 line-clamp-2">
                            {o.opportunity_name}
                          </p>
                          <p className="text-[11px] text-slate-500 truncate">
                            {o.buyer_display_name} · {o.department_code}
                          </p>
                          <div className="flex items-center justify-between pt-1 text-[11px]">
                            <span className="text-indigo-700 font-semibold tabular-nums">
                              {o.is_profit_calculable && o.estimated_profit_usd
                                ? `${formatNumberVi(o.estimated_profit_usd)} USD`
                                : "Chưa đủ giá"}
                            </span>
                            {o.is_on_hold && (
                              <span className="text-amber-700 font-medium">Tạm hoãn</span>
                            )}
                          </div>
                        </Link>
                      ))
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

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
              <button type="button" onClick={() => setCreateOpen(false)} className="text-slate-400 hover:text-slate-700">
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
                      <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
                        <select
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
                  onClick={() => setCreateOpen(false)}
                  className="rounded-lg border border-slate-300 px-4 py-2 text-xs font-medium text-slate-700"
                >
                  Hủy
                </button>
                <button
                  type="submit"
                  disabled={createMut.isPending}
                  className="rounded-lg bg-brand-600 hover:bg-brand-700 disabled:opacity-60 text-white px-4 py-2 text-xs font-medium"
                >
                  {createMut.isPending ? "Đang tạo..." : "Tạo Cơ hội kinh doanh"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
