import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronRight,
  History,
  Lock,
  PackageCheck,
  Plus,
  Send,
  X,
} from "lucide-react";

import { fetchBuyers } from "@/modules/01-buyer/api";
import {
  allocateOrderProfit,
  confirmExportOrderProfit,
  createExportOrder,
  fetchExportOrders,
  fetchOpportunities,
  fetchOrderLinksForOrder,
  linkOrderToOpportunity,
  recordPostWonEvent,
  requestOrderProfitAdjustment,
  submitExportOrderProfit,
} from "@/modules/02-opportunity/api";
import {
  EXPORT_ORDER_STATUS_LABELS,
  POST_WON_EVENT_LABELS,
  PROFIT_CONFIRM_LABELS,
  type ExportOrder,
  type PostWonEventType,
} from "@/modules/02-opportunity/types";
import { ApiClientError, apiFetch } from "@/shared/api/client";
import { useAuth } from "@/shared/auth/AuthContext";
import { PaginationBar, useDefaultPageSize } from "@/shared/components/PaginationBar";
import { useToast } from "@/shared/components/ToastProvider";
import type { ProductGroup } from "@/shared/types/api";
import { formatNumberVi, sumDecimalStrings } from "@/shared/utils/format";

export function ExportOrdersPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [searchParams] = useSearchParams();
  const pageSize = useDefaultPageSize();

  const [page, setPage] = useState(1);
  const [buyerFilter] = useState(() => searchParams.get("buyer_id") ?? "");
  const [statusFilter, setStatusFilter] = useState("");
  const [selectedOrderId, setSelectedOrderId] = useState<string | null>(
    () => searchParams.get("order_id")
  );
  const [createOpen, setCreateOpen] = useState(false);
  const { notify: setBanner } = useToast();

  // Create Order form
  const [cBuyerId, setCBuyerId] = useState(buyerFilter);
  const [cDirect, setCDirect] = useState(false);
  const [cPgId, setCPgId] = useState("");
  const [cCurrency, setCCurrency] = useState("USD");
  const [cRev, setCRev] = useState("");
  const [cBuy, setCBuy] = useState("");
  const [cCost, setCCost] = useState("0");
  const [cNotes, setCNotes] = useState("");

  function resetCreateOrderForm() {
    setCBuyerId(buyerFilter);
    setCDirect(false);
    setCPgId("");
    setCCurrency("USD");
    setCRev("");
    setCBuy("");
    setCCost("0");
    setCNotes("");
  }

  function openCreateOrderModal() {
    resetCreateOrderForm();
    setCreateOpen(true);
  }

  // Post-confirmation adjustment form
  const [adjOpen, setAdjOpen] = useState(false);
  const [adjRev, setAdjRev] = useState("");
  const [adjBuy, setAdjBuy] = useState("");
  const [adjCost, setAdjCost] = useState("");
  const [adjReason, setAdjReason] = useState("");

  // Post-Won event form
  const [pwType, setPwType] = useState<PostWonEventType>("quantity_changed");
  const [pwDesc, setPwDesc] = useState("");
  const [pwOrderStatus, setPwOrderStatus] = useState<"" | "confirmed" | "modified" | "cancelled">("");

  // Link Opp + Allocation form
  const [linkOppId, setLinkOppId] = useState("");
  const [allocMap, setAllocMap] = useState<Record<string, string>>({});
  const [allocReason, setAllocReason] = useState("");

  const ordersQuery = useQuery({
    queryKey: ["export-orders", page, pageSize, buyerFilter, statusFilter],
    queryFn: () =>
      fetchExportOrders({
        buyer_id: buyerFilter || undefined,
        profit_confirmation_status: statusFilter || undefined,
        page,
        page_size: pageSize,
      }),
  });
  const pgQuery = useQuery({
    queryKey: ["catalogs", "product-groups"],
    queryFn: () => apiFetch<ProductGroup[]>("/catalogs/product-groups?active_only=true"),
  });
  const buyersQuery = useQuery({
    queryKey: ["buyers", "order-create"],
    queryFn: () => fetchBuyers({ page: 1, page_size: 100 }),
    enabled: createOpen,
  });

  const selectedOrder: ExportOrder | null =
    (ordersQuery.data?.items ?? []).find((o) => o.id === selectedOrderId) ??
    ordersQuery.data?.items?.[0] ??
    null;

  const orderLinksQuery = useQuery({
    queryKey: ["export-order-links", selectedOrder?.id],
    queryFn: () => fetchOrderLinksForOrder(selectedOrder!.id),
    enabled: Boolean(selectedOrder?.id),
  });

  const buyerOppsQuery = useQuery({
    queryKey: ["opportunities", "for-order-buyer", selectedOrder?.buyer_id],
    queryFn: () => fetchOpportunities({ buyer_id: selectedOrder!.buyer_id, page: 1, page_size: 50 }),
    enabled: Boolean(selectedOrder?.buyer_id),
  });

  const createMut = useMutation({
    mutationFn: () =>
      createExportOrder({
        buyer_id: cBuyerId,
        is_direct_buyer_order: cDirect,
        primary_product_group_id: cPgId || pgQuery.data?.[0]?.id || "",
        currency_code: cCurrency,
        actual_export_revenue: cRev || "0",
        actual_purchasing_cost: cBuy || "0",
        actual_export_cost: cCost || "0",
        notes: cNotes.trim() || null,
      }),
    onSuccess: (created) => {
      resetCreateOrderForm();
      setCreateOpen(false);
      setSelectedOrderId(created.id);
      setBanner({ type: "ok", text: `Đã tạo đơn hàng xuất khẩu ${created.order_code}.` });
      void queryClient.invalidateQueries({ queryKey: ["export-orders"] });
    },
    onError: (e) =>
      setBanner({ type: "err", text: e instanceof ApiClientError ? e.message : "Tạo đơn hàng thất bại." }),
  });

  const submitProfitMut = useMutation({
    mutationFn: (orderId: string) => submitExportOrderProfit(orderId),
    onSuccess: () => {
      setBanner({ type: "ok", text: "Đã trình Trưởng phòng xác nhận Lợi nhuận thực đơn hàng." });
      void queryClient.invalidateQueries({ queryKey: ["export-orders"] });
    },
    onError: (e) =>
      setBanner({ type: "err", text: e instanceof ApiClientError ? e.message : "Trình xác nhận thất bại." }),
  });

  const confirmProfitMut = useMutation({
    mutationFn: (orderId: string) =>
      confirmExportOrderProfit(orderId, "Trưởng phòng xác nhận Lợi nhuận thực đơn hàng"),
    onSuccess: () => {
      setBanner({
        type: "ok",
        text: "Đã xác nhận & khóa sửa trực tiếp Lợi nhuận thực đơn hàng (đồng bộ Hồ sơ Buyer 360°).",
      });
      void queryClient.invalidateQueries({ queryKey: ["export-orders"] });
    },
    onError: (e) =>
      setBanner({ type: "err", text: e instanceof ApiClientError ? e.message : "Xác nhận thất bại." }),
  });

  const adjMut = useMutation({
    mutationFn: () =>
      requestOrderProfitAdjustment(selectedOrder!.id, {
        actual_export_revenue: adjRev,
        actual_purchasing_cost: adjBuy,
        actual_export_cost: adjCost,
        reason: adjReason,
      }),
    onSuccess: () => {
      setAdjOpen(false);
      setAdjReason("");
      setBanner({
        type: "ok",
        text: "Đã gửi yêu cầu điều chỉnh Lợi nhuận thực chờ Trưởng phòng phê duyệt.",
      });
      void queryClient.invalidateQueries({ queryKey: ["export-orders"] });
    },
    onError: (e) =>
      setBanner({ type: "err", text: e instanceof ApiClientError ? e.message : "Gửi yêu cầu thất bại." }),
  });

  const postWonMut = useMutation({
    mutationFn: () =>
      recordPostWonEvent(selectedOrder!.id, {
        event_type: pwType,
        description: pwDesc,
        update_order_status: pwOrderStatus || null,
      }),
    onSuccess: () => {
      setPwDesc("");
      setBanner({
        type: "ok",
        text: "Đã ghi nhận sự kiện hậu Won gắn với đơn hàng (không tự động đảo trạng thái Won của Cơ hội).",
      });
      void queryClient.invalidateQueries({ queryKey: ["export-orders"] });
    },
    onError: (e) =>
      setBanner({ type: "err", text: e instanceof ApiClientError ? e.message : "Ghi nhận thất bại." }),
  });

  const linkOppMut = useMutation({
    mutationFn: () => linkOrderToOpportunity(linkOppId, { order_id: selectedOrder!.id }),
    onSuccess: () => {
      setLinkOppId("");
      setBanner({ type: "ok", text: "Đã liên kết Cơ hội vào đơn hàng." });
      void queryClient.invalidateQueries({ queryKey: ["export-order-links", selectedOrder?.id] });
    },
    onError: (e) =>
      setBanner({ type: "err", text: e instanceof ApiClientError ? e.message : "Liên kết thất bại." }),
  });

  const allocMut = useMutation({
    mutationFn: () => {
      const links = orderLinksQuery.data?.links ?? [];
      return allocateOrderProfit(selectedOrder!.id, {
        allocations: links.map((lk) => ({
          opportunity_id: lk.opportunity_id,
          allocated_profit_usd: allocMap[lk.opportunity_id] ?? lk.allocated_profit_usd,
        })),
        confirm_complete: true,
        reason: allocReason || "Phân bổ thủ công Lợi nhuận thực đơn hàng khớp 100%",
      });
    },
    onSuccess: () => {
      setAllocReason("");
      setBanner({ type: "ok", text: "Đã lưu phân bổ Lợi nhuận thực khớp 100% giữa các Cơ hội liên kết." });
      void queryClient.invalidateQueries({ queryKey: ["export-order-links", selectedOrder?.id] });
    },
    onError: (e) =>
      setBanner({ type: "err", text: e instanceof ApiClientError ? e.message : "Phân bổ thất bại." }),
  });

  const isManager =
    user?.role === "dept_manager" || user?.role === "director" || user?.has_director_authority;
  const canCreateOrder =
    user?.role === "sales_rep" ||
    user?.role === "dept_manager" ||
    user?.role === "director" ||
    user?.has_director_authority;

  const links = orderLinksQuery.data?.links ?? [];
  const linkedOppIds = new Set(links.map((lk) => lk.opportunity_id));
  const availableOppsToLink = (buyerOppsQuery.data?.items ?? []).filter(
    (op) => !linkedOppIds.has(op.id)
  );
  const draftAllocTotal = sumDecimalStrings(
    links.map((lk) => allocMap[lk.opportunity_id] ?? lk.allocated_profit_usd)
  );

  function handleCreateSubmit(e: FormEvent) {
    e.preventDefault();
    createMut.mutate();
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
        <div>
          <h1 className="text-lg sm:text-xl font-bold text-slate-900 flex items-center gap-2">
            <PackageCheck className="h-5 w-5 text-brand-600" />
            Đơn hàng xuất khẩu & Lợi nhuận thực (Lõi Phân hệ 5)
          </h1>
          <p className="text-xs text-slate-500">
            Hỗ trợ liên kết N–N với Cơ hội & đơn trực tiếp từ khách hàng · Khóa sửa sau khi Trưởng phòng xác nhận lợi nhuận
          </p>
        </div>
        {canCreateOrder && (
          <button
            type="button"
            onClick={openCreateOrderModal}
            className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 hover:bg-brand-700 text-white px-3.5 py-1.5 text-xs font-medium self-start"
          >
            <Plus className="h-3.5 w-3.5" /> Tạo Đơn hàng xuất khẩu
          </button>
        )}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        {/* Left: Orders List (auto-fit height to actual order count) */}
        <div className="lg:col-span-5 bento-card overflow-hidden flex flex-col self-start lg:sticky lg:top-4">
          <div className="p-3 border-b border-slate-200/80 flex items-center justify-between gap-2">
            <span className="text-xs font-semibold text-slate-800">Danh sách Đơn hàng</span>
            <select
              name="export_orders_page_status_filter_1"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
              className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-[11px] text-slate-700"
            >
              <option value="">Tất cả trạng thái xác nhận</option>
              <option value="draft">Bản nháp</option>
              <option value="pending_confirmation">Chờ xác nhận</option>
              <option value="confirmed">Đã xác nhận</option>
              <option value="adjustment_pending">Chờ duyệt điều chỉnh</option>
            </select>
          </div>
          <div className="max-h-[600px] overflow-y-auto">
            {(ordersQuery.data?.items ?? []).length === 0 ? (
              <p className="p-8 text-center text-xs text-slate-400">Chưa có đơn hàng nào.</p>
            ) : (
              (ordersQuery.data?.items ?? []).map((od) => {
                const active = selectedOrder?.id === od.id;
                return (
                  <button
                    key={od.id}
                    type="button"
                    aria-current={active ? "true" : undefined}
                    onClick={() => {
                      setSelectedOrderId(od.id);
                      setAllocMap({});
                      setLinkOppId("");
                      setAdjOpen(false);
                    }}
                    className={`relative w-full text-left pl-4 pr-3 py-3 transition-colors space-y-1 border-b last:border-b-0 ${
                      active
                        ? "bg-[#EAF2FF] hover:bg-[#E2ECFF] border-brand-200/80 shadow-[inset_0_1px_0_rgba(37,99,235,0.12)]"
                        : "bg-white hover:bg-slate-50/90 border-slate-100"
                    }`}
                  >
                    {active && (
                      <span
                        aria-hidden="true"
                        className="absolute inset-y-0 left-0 w-1 bg-brand-600"
                      />
                    )}
                    <div className="flex items-center justify-between gap-2">
                      <span
                        className={`inline-flex items-center gap-1 font-mono text-xs font-bold ${
                          active ? "text-brand-800" : "text-brand-700"
                        }`}
                      >
                        {od.order_code}
                        {active && <ChevronRight className="h-3.5 w-3.5 text-brand-600" />}
                      </span>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                          od.profit_confirmation_status === "confirmed"
                            ? "bg-emerald-100 text-emerald-800"
                            : "bg-amber-100 text-amber-800"
                        }`}
                      >
                        {PROFIT_CONFIRM_LABELS[od.profit_confirmation_status]}
                      </span>
                    </div>
                    <p
                      className={`text-xs truncate ${
                        active ? "font-semibold text-slate-950" : "font-medium text-slate-900"
                      }`}
                    >
                      {od.buyer_display_name ?? od.buyer_code}
                      {od.master_buyer_code && (
                        <span className="ml-1.5 font-mono rounded bg-indigo-50 text-indigo-700 border border-indigo-200/70 px-1.5 py-0.5 text-[10px]">
                          {od.master_buyer_code}
                        </span>
                      )}
                      {od.is_direct_buyer_order && (
                        <span
                          className={`ml-1.5 rounded px-1.5 py-0.5 text-[10px] ${
                            active
                              ? "bg-white/90 text-brand-700 border border-brand-200/70"
                              : "bg-slate-100 text-slate-600"
                          }`}
                        >
                          Đơn trực tiếp
                        </span>
                      )}
                    </p>
                    <div
                      className={`flex items-center justify-between text-[11px] ${
                        active ? "text-slate-600" : "text-slate-500"
                      }`}
                    >
                      <span>{od.confirmation_date} · {od.department_code}</span>
                      <strong className="text-emerald-700 tabular-nums">
                        {formatNumberVi(od.actual_order_profit_usd)} USD
                      </strong>
                    </div>
                  </button>
                );
              })
            )}
          </div>
          {ordersQuery.data?.pagination && (
            <div className="p-2 border-t border-slate-100">
              <PaginationBar
                page={ordersQuery.data.pagination.page}
                totalPages={ordersQuery.data.pagination.total_pages}
                totalItems={ordersQuery.data.pagination.total_items}
                pageSize={ordersQuery.data.pagination.page_size}
                itemLabel="đơn hàng"
                onPageChange={setPage}
              />
            </div>
          )}
        </div>

        {/* Right: Order Detail, Actual Profit Confirmation, Post-Won Events & Manual N-N Allocation */}
        <div className="lg:col-span-7 space-y-3">
          {!selectedOrder ? (
            <div className="bg-white rounded-xl border border-slate-200 p-10 text-center text-xs text-slate-400">
              Chọn một đơn hàng ở cột bên trái để xem chi tiết, xác nhận lợi nhuận hoặc phân bổ vào Cơ hội.
            </div>
          ) : (
            <>
              <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
                      <span className="font-mono text-brand-700">{selectedOrder.order_code}</span>
                      <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700">
                        {EXPORT_ORDER_STATUS_LABELS[selectedOrder.order_status]}
                      </span>
                    </h2>
                    <p className="text-xs text-slate-500">
                      Khách hàng: <Link to={`/buyers/${selectedOrder.buyer_id}`} className="text-brand-600 hover:underline">{selectedOrder.buyer_display_name}</Link>
                      {selectedOrder.master_buyer_code && (
                        <span className="ml-1.5 font-mono rounded bg-indigo-50 text-indigo-700 border border-indigo-200 px-1.5 py-0.5 text-[10px] font-semibold">
                          {selectedOrder.master_buyer_code}
                        </span>
                      )}
                      {" "}· Nhóm SP: {selectedOrder.primary_product_group_name} · Ngày XN: {selectedOrder.confirmation_date}
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {selectedOrder.profit_confirmation_status === "draft" && (
                      <button
                        type="button"
                        onClick={() => submitProfitMut.mutate(selectedOrder.id)}
                        className="inline-flex items-center gap-1 rounded-lg bg-brand-600 text-white px-3 py-1.5 text-xs font-medium"
                      >
                        <Send className="h-3.5 w-3.5" /> Trình xác nhận LN thực
                      </button>
                    )}
                    {isManager &&
                      ["draft", "pending_confirmation"].includes(
                        selectedOrder.profit_confirmation_status
                      ) && (
                        <button
                          type="button"
                          onClick={() => confirmProfitMut.mutate(selectedOrder.id)}
                          className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white px-3 py-1.5 text-xs font-medium"
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" /> Xác nhận & Khóa LN thực
                        </button>
                      )}
                    {selectedOrder.profit_confirmation_status === "confirmed" && (
                      <button
                        type="button"
                        onClick={() => {
                          setAdjRev(selectedOrder.actual_export_revenue);
                          setAdjBuy(selectedOrder.actual_purchasing_cost);
                          setAdjCost(selectedOrder.actual_export_cost);
                          setAdjOpen((v) => !v);
                        }}
                        className="inline-flex items-center gap-1 rounded-lg border border-amber-400 text-amber-900 bg-amber-50 px-3 py-1.5 text-xs font-medium"
                      >
                        <Lock className="h-3.5 w-3.5" /> Đề xuất điều chỉnh sau xác nhận
                      </button>
                    )}
                  </div>
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 text-xs">
                  <div className="rounded-lg bg-slate-50 border border-slate-200 p-2.5">
                    <span className="text-slate-500 block">Doanh thu thực</span>
                    <strong className="tabular-nums">
                      {formatNumberVi(selectedOrder.actual_export_revenue)} {selectedOrder.currency_code}
                    </strong>
                  </div>
                  <div className="rounded-lg bg-slate-50 border border-slate-200 p-2.5">
                    <span className="text-slate-500 block">Giá mua thực</span>
                    <strong className="tabular-nums">
                      {formatNumberVi(selectedOrder.actual_purchasing_cost)} {selectedOrder.currency_code}
                    </strong>
                  </div>
                  <div className="rounded-lg bg-slate-50 border border-slate-200 p-2.5">
                    <span className="text-slate-500 block">Chi phí XK thực</span>
                    <strong className="tabular-nums">
                      {formatNumberVi(selectedOrder.actual_export_cost)} {selectedOrder.currency_code}
                    </strong>
                  </div>
                  <div className="rounded-lg bg-emerald-50 border border-emerald-200 p-2.5">
                    <span className="text-emerald-800 block font-medium">Lợi nhuận thực (USD)</span>
                    <strong className="text-sm text-emerald-700 tabular-nums">
                      {formatNumberVi(selectedOrder.actual_order_profit_usd)} USD
                    </strong>
                  </div>
                </div>

                {adjOpen && (
                  <div className="rounded-xl bg-amber-50/70 border border-amber-200 p-3 space-y-2 text-xs">
                    <p className="font-semibold text-amber-900">
                      Yêu cầu điều chỉnh Lợi nhuận thực (gửi Trưởng phòng phê duyệt, lưu trước/sau)
                    </p>
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                      <input
                        name="export_orders_page_adj_rev_2"
                        value={adjRev}
                        onChange={(e) => setAdjRev(e.target.value)}
                        placeholder="Doanh thu thực mới"
                        className="rounded border border-amber-300 bg-white px-2.5 py-1.5"
                      />
                      <input
                        name="export_orders_page_adj_buy_3"
                        value={adjBuy}
                        onChange={(e) => setAdjBuy(e.target.value)}
                        placeholder="Giá mua thực mới"
                        className="rounded border border-amber-300 bg-white px-2.5 py-1.5"
                      />
                      <input
                        name="export_orders_page_adj_cost_4"
                        value={adjCost}
                        onChange={(e) => setAdjCost(e.target.value)}
                        placeholder="Chi phí XK thực mới"
                        className="rounded border border-amber-300 bg-white px-2.5 py-1.5"
                      />
                    </div>
                    <input
                      name="export_orders_page_adj_reason_5"
                      value={adjReason}
                      onChange={(e) => setAdjReason(e.target.value)}
                      placeholder="Lý do điều chỉnh bắt buộc *"
                      className="w-full rounded border border-amber-300 bg-white px-2.5 py-1.5"
                    />
                    <div className="flex gap-2">
                      <button
                        type="button"
                        onClick={() => adjMut.mutate()}
                        className="rounded bg-amber-600 text-white px-3 py-1 font-medium"
                      >
                        Gửi duyệt điều chỉnh
                      </button>
                      <button type="button" onClick={() => setAdjOpen(false)} className="text-slate-600 px-2">
                        Hủy
                      </button>
                    </div>
                  </div>
                )}
              </div>

              {/* Actual Order Profit Adjustment History (Section 36 & Acceptance 46E) */}
              <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
                <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-1.5">
                  <History className="h-4 w-4 text-brand-600" />
                  Lịch sử điều chỉnh Lợi nhuận thực sau xác nhận ({selectedOrder.profit_adjustments.length})
                </h3>
                {selectedOrder.profit_adjustments.length === 0 ? (
                  <p className="text-xs text-slate-400">
                    Chưa có yêu cầu điều chỉnh Lợi nhuận thực nào sau khi xác nhận.
                  </p>
                ) : (
                  <div className="space-y-2.5 text-xs">
                    {selectedOrder.profit_adjustments.map((adj) => {
                      const beforeCur = adj.before_data.currency_code ?? selectedOrder.currency_code;
                      const afterCur = adj.proposed_data.currency_code ?? selectedOrder.currency_code;
                      const statusLabel =
                        adj.decision_status === "approved"
                          ? "Đã phê duyệt"
                          : adj.decision_status === "rejected"
                            ? "Đã từ chối"
                            : "Chờ Trưởng phòng duyệt";
                      const statusBadge =
                        adj.decision_status === "approved"
                          ? "bg-emerald-100 text-emerald-800"
                          : adj.decision_status === "rejected"
                            ? "bg-red-100 text-red-700"
                            : "bg-amber-100 text-amber-900";
                      return (
                        <div
                          key={adj.id}
                          className="rounded-lg border border-slate-200 bg-slate-50/70 p-3 space-y-2"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span
                              className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${statusBadge}`}
                            >
                              {statusLabel}
                            </span>
                            <span className="text-[11px] text-slate-500 tabular-nums">
                              Đề xuất: <strong>{adj.proposed_by_name ?? "—"}</strong> ·{" "}
                              {new Date(adj.proposed_at).toLocaleString("vi-VN")}
                            </span>
                          </div>
                          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2 tabular-nums">
                            <div className="rounded bg-white border border-slate-200/80 px-2.5 py-1.5">
                              <span className="block text-[10px] text-slate-500">Doanh thu thực</span>
                              <span className="text-slate-500 line-through">
                                {formatNumberVi(adj.before_data.actual_export_revenue)} {beforeCur}
                              </span>
                              <span className="block font-semibold text-slate-900">
                                → {formatNumberVi(adj.proposed_data.actual_export_revenue)} {afterCur}
                              </span>
                            </div>
                            <div className="rounded bg-white border border-slate-200/80 px-2.5 py-1.5">
                              <span className="block text-[10px] text-slate-500">Giá mua thực</span>
                              <span className="text-slate-500 line-through">
                                {formatNumberVi(adj.before_data.actual_purchasing_cost)} {beforeCur}
                              </span>
                              <span className="block font-semibold text-slate-900">
                                → {formatNumberVi(adj.proposed_data.actual_purchasing_cost)} {afterCur}
                              </span>
                            </div>
                            <div className="rounded bg-white border border-slate-200/80 px-2.5 py-1.5">
                              <span className="block text-[10px] text-slate-500">Chi phí XK thực</span>
                              <span className="text-slate-500 line-through">
                                {formatNumberVi(adj.before_data.actual_export_cost)} {beforeCur}
                              </span>
                              <span className="block font-semibold text-slate-900">
                                → {formatNumberVi(adj.proposed_data.actual_export_cost)} {afterCur}
                              </span>
                            </div>
                            <div className="rounded bg-emerald-50/70 border border-emerald-200 px-2.5 py-1.5">
                              <span className="block text-[10px] text-emerald-800 font-medium">
                                Lợi nhuận thực (USD)
                              </span>
                              <span className="text-slate-500 line-through">
                                {formatNumberVi(adj.before_data.actual_order_profit_usd)} USD
                              </span>
                              <strong className="block text-emerald-800">
                                → {formatNumberVi(adj.proposed_data.actual_order_profit_usd)} USD
                              </strong>
                            </div>
                          </div>
                          <p className="text-slate-700">
                            <span className="text-slate-500">Lý do điều chỉnh:</span>{" "}
                            <strong>{adj.reason}</strong>
                          </p>
                          {adj.decided_at && (
                            <p className="text-[11px] text-slate-500">
                              Người duyệt:{" "}
                              <strong className="text-slate-700">{adj.decided_by_name ?? "—"}</strong>{" "}
                              · {new Date(adj.decided_at).toLocaleString("vi-VN")}
                              {adj.decision_note ? ` — Ghi chú: ${adj.decision_note}` : ""}
                            </p>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>

              {/* N-N Opportunity Links & Manual Actual Profit Allocation (100% Exact Balance) */}
              <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="text-sm font-semibold text-slate-900">
                      Liên kết Cơ hội (N–N) & Phân bổ Lợi nhuận thực thủ công
                    </h3>
                    <p className="text-[11px] text-slate-500">
                      Tổng phân bổ cho các Cơ hội phải khớp <strong>100%</strong> Lợi nhuận thực đơn hàng (cấm tính trùng).
                    </p>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <select
                      id="export-order-link-opp"
                      name="link_opportunity_id"
                      aria-label="Chọn cơ hội để liên kết với đơn hàng"
                      value={linkOppId}
                      onChange={(e) => setLinkOppId(e.target.value)}
                      className="rounded-lg border border-slate-300 bg-white px-2 py-1 text-xs"
                    >
                      <option value="">
                        {availableOppsToLink.length === 0
                          ? "Tất cả Cơ hội của khách đã liên kết"
                          : "+ Liên kết Cơ hội của khách..."}
                      </option>
                      {availableOppsToLink.map((op) => (
                        <option key={op.id} value={op.id}>
                          {op.opportunity_code} — {op.opportunity_name}
                        </option>
                      ))}
                    </select>
                    <button
                      type="button"
                      disabled={!linkOppId}
                      onClick={() => linkOppMut.mutate()}
                      className="rounded-lg bg-brand-600 disabled:opacity-50 text-white px-2.5 py-1 text-xs font-medium"
                    >
                      Gắn
                    </button>
                  </div>
                </div>

                {links.length === 0 ? (
                  <p className="text-xs text-slate-400">
                    Đơn hàng chưa liên kết Cơ hội nào (hợp lệ đối với đơn trực tiếp từ khách hàng).
                  </p>
                ) : (
                  <div className="space-y-2">
                    <table className="w-full text-xs text-left">
                      <thead className="crm-thead">
                        <tr>
                          <th className="px-2.5 py-1.5">Cơ hội liên kết</th>
                          <th className="px-2.5 py-1.5 text-right">LN thực phân bổ (USD)</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {links.map((lk) => (
                          <tr key={lk.id}>
                            <td className="px-2.5 py-1.5">
                              <Link
                                to={`/opportunities/${lk.opportunity_id}`}
                                className="font-mono font-semibold text-brand-700 hover:underline mr-1.5"
                              >
                                {lk.opportunity_code}
                              </Link>
                              <span>{lk.opportunity_name}</span>
                            </td>
                            <td className="px-2.5 py-1.5 text-right">
                              <input
                                name="export_orders_page_alloc_map_6"
                                value={allocMap[lk.opportunity_id] ?? lk.allocated_profit_usd}
                                onChange={(e) =>
                                  setAllocMap((prev) => ({
                                    ...prev,
                                    [lk.opportunity_id]: e.target.value,
                                  }))
                                }
                                className="w-32 text-right font-mono rounded border border-slate-300 px-2 py-1 text-xs"
                              />
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                    <div className="flex flex-wrap items-center justify-between gap-2 text-xs bg-slate-50 rounded-lg p-2.5 border border-slate-200">
                      <span>
                        Tổng đang phân bổ: <strong className="font-mono">{formatNumberVi(draftAllocTotal)} USD</strong> / Mục tiêu đơn hàng:{" "}
                        <strong className="font-mono text-emerald-700">
                          {formatNumberVi(selectedOrder.actual_order_profit_usd)} USD
                        </strong>
                      </span>
                      {orderLinksQuery.data && !orderLinksQuery.data.is_balanced && (
                        <span className="text-amber-700 inline-flex items-center gap-1 font-medium">
                          <AlertTriangle className="h-3.5 w-3.5" /> Chưa khớp 100%
                        </span>
                      )}
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <input
                        name="export_orders_page_alloc_reason_7"
                        value={allocReason}
                        onChange={(e) => setAllocReason(e.target.value)}
                        placeholder="Lý do / căn cứ phân bổ lợi nhuận..."
                        className="flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                      />
                      <button
                        type="button"
                        onClick={() => allocMut.mutate()}
                        className="rounded-lg bg-brand-600 hover:bg-brand-700 text-white px-3 py-1.5 text-xs font-medium"
                      >
                        Lưu phân bổ (Khớp 100%)
                      </button>
                    </div>
                  </div>
                )}
              </div>

              {/* Post-Won Events (Section 18 — Never reverts Opportunity Won!) */}
              <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
                <h3 className="text-sm font-semibold text-slate-900">
                  Sự kiện phát sinh sau Won (gắn với Đơn hàng — không đảo ngược trạng thái Won)
                </h3>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 text-xs">
                  <select
                    name="export_orders_page_pw_type_8"
                    value={pwType}
                    onChange={(e) => setPwType(e.target.value as PostWonEventType)}
                    className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5"
                  >
                    {(Object.keys(POST_WON_EVENT_LABELS) as PostWonEventType[]).map((k) => (
                      <option key={k} value={k}>
                        {POST_WON_EVENT_LABELS[k]}
                      </option>
                    ))}
                  </select>
                  <select
                    name="export_orders_page_pw_order_status_9"
                    value={pwOrderStatus}
                    onChange={(e) =>
                      setPwOrderStatus(e.target.value as "" | "confirmed" | "modified" | "cancelled")
                    }
                    className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5"
                  >
                    <option value="">Giữ nguyên trạng thái đơn hàng</option>
                    <option value="modified">Cập nhật đơn: Đã điều chỉnh hậu Won</option>
                    <option value="cancelled">Cập nhật đơn: Hủy hậu Won</option>
                  </select>
                  <button
                    type="button"
                    disabled={!pwDesc.trim()}
                    onClick={() => postWonMut.mutate()}
                    className="rounded-lg bg-slate-800 hover:bg-slate-900 disabled:opacity-50 text-white px-3 py-1.5 font-medium"
                  >
                    Ghi nhận sự kiện hậu Won
                  </button>
                </div>
                <input
                  name="export_orders_page_pw_desc_10"
                  value={pwDesc}
                  onChange={(e) => setPwDesc(e.target.value)}
                  placeholder="Mô tả chi tiết phát sinh hậu Won (hủy đơn, thay đổi số lượng, giảm giá...)..."
                  className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                />
                {selectedOrder.post_won_events.length > 0 && (
                  <ul className="divide-y divide-slate-100 text-xs">
                    {selectedOrder.post_won_events.map((ev) => (
                      <li key={ev.id} className="py-2 flex items-start justify-between gap-2">
                        <div>
                          <span className="font-semibold text-slate-900">
                            {POST_WON_EVENT_LABELS[ev.event_type] ?? ev.event_type}
                          </span>
                          <p className="text-slate-600">{ev.description}</p>
                        </div>
                        <span className="text-[11px] text-slate-400 whitespace-nowrap">{ev.event_date}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </>
          )}
        </div>
      </div>

      {/* Create Export Order Modal */}
      {createOpen && (
        <div className="fixed inset-0 z-50 bg-slate-950/50 flex items-center justify-center p-3">
          <div className="bg-white rounded-2xl border border-slate-200 shadow-xl w-full max-w-lg overflow-hidden">
            <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between">
              <h2 className="text-sm font-bold text-slate-900">Tạo Đơn hàng xuất khẩu mới</h2>
              <button type="button" onClick={() => setCreateOpen(false)}>
                <X className="h-4 w-4 text-slate-500" />
              </button>
            </div>
            <form onSubmit={handleCreateSubmit} className="p-5 space-y-3 text-xs">
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Khách hàng (Buyer) *</label>
                <select
                  name="export_orders_page_c_buyer_id_11"
                  required
                  value={cBuyerId}
                  onChange={(e) => setCBuyerId(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2"
                >
                  <option value="">-- Chọn khách hàng --</option>
                  {(buyersQuery.data?.items ?? []).map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.buyer_code} — {b.display_name}
                    </option>
                  ))}
                </select>
              </div>
              <label className="inline-flex items-center gap-2 text-slate-700">
                <input
                  name="export_orders_page_c_direct_12"
                  type="checkbox"
                  checked={cDirect}
                  onChange={(e) => setCDirect(e.target.checked)}
                />
                Đơn tái giao dịch / trực tiếp từ khách hàng (không bắt buộc tạo Cơ hội)
              </label>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Nhóm sản phẩm chính *</label>
                  <select
                    name="export_orders_page_c_pg_id_13"
                    required
                    value={cPgId || pgQuery.data?.[0]?.id || ""}
                    onChange={(e) => setCPgId(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2"
                  >
                    {(pgQuery.data ?? []).map((pg) => (
                      <option key={pg.id} value={pg.id}>
                        {pg.name}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Tiền tệ</label>
                  <select
                    name="export_orders_page_c_currency_14"
                    value={cCurrency}
                    onChange={(e) => setCCurrency(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 font-mono"
                  >
                    {["USD", "EUR", "VND", "GBP"].map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
              <div className="grid grid-cols-3 gap-2">
                <input
                  name="export_orders_page_c_rev_15"
                  required
                  value={cRev}
                  onChange={(e) => setCRev(e.target.value)}
                  placeholder="Doanh thu thực *"
                  className="rounded-lg border border-slate-300 px-2.5 py-2"
                />
                <input
                  name="export_orders_page_c_buy_16"
                  required
                  value={cBuy}
                  onChange={(e) => setCBuy(e.target.value)}
                  placeholder="Giá mua thực *"
                  className="rounded-lg border border-slate-300 px-2.5 py-2"
                />
                <input
                  name="export_orders_page_c_cost_17"
                  required
                  value={cCost}
                  onChange={(e) => setCCost(e.target.value)}
                  placeholder="Chi phí XK thực *"
                  className="rounded-lg border border-slate-300 px-2.5 py-2"
                />
              </div>
              <textarea
                name="export_orders_page_c_notes_18"
                rows={2}
                value={cNotes}
                onChange={(e) => setCNotes(e.target.value)}
                placeholder="Ghi chú đơn hàng..."
                className="w-full rounded-lg border border-slate-300 px-3 py-2"
              />
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setCreateOpen(false)}
                  className="rounded-lg border border-slate-300 px-4 py-2 font-medium text-slate-700"
                >
                  Hủy
                </button>
                <button
                  type="submit"
                  disabled={createMut.isPending}
                  className="rounded-lg bg-brand-600 text-white px-4 py-2 font-medium"
                >
                  Tạo Đơn hàng
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
