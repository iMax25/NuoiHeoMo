import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Coins, History, Plus, Trash2 } from "lucide-react";

import {
  addExportCost,
  addLineItem,
  compareProfitVersions,
  confirmProfitVersion,
  createFxRateRequest,
  createProfitVersion,
  fetchCostAllocations,
  fetchExportCostCategories,
  fetchExportCosts,
  fetchLineItemHistory,
  fetchProducts,
  fetchProfitVersions,
  removeExportCost,
  removeLineItem,
  updateCostAllocations,
} from "@/modules/02-opportunity/api";
import type { Opportunity, PricingMode } from "@/modules/02-opportunity/types";
import { ApiClientError, apiFetch } from "@/shared/api/client";
import type { ProductGroup } from "@/shared/types/api";
import { formatNumberVi } from "@/shared/utils/format";

interface Props {
  opp: Opportunity;
  canEdit: boolean;
  isDeptManager: boolean;
  onNotify: (b: { type: "ok" | "err"; text: string }) => void;
}

export function OpportunityProfitTab({ opp, canEdit, isDeptManager, onNotify }: Props) {
  const queryClient = useQueryClient();

  // Add Line Item form
  const [pgId, setPgId] = useState("");
  const [prodId, setProdId] = useState("");
  const [prodName, setProdName] = useState("");
  const [pricingMode, setPricingMode] = useState<PricingMode>("unit_based");
  const [qty, setQty] = useState("");
  const [unit, setUnit] = useState("MT");
  const [unitSell, setUnitSell] = useState("");
  const [unitBuy, setUnitBuy] = useState("");
  const [lumpSell, setLumpSell] = useState("");
  const [lumpBuy, setLumpBuy] = useState("");
  const [removeReasonMap, setRemoveReasonMap] = useState<Record<string, string>>({});
  const [showLineHistory, setShowLineHistory] = useState(false);

  // Add Export Cost form
  const [costCat, setCostCat] = useState("");
  const [costName, setCostName] = useState("");
  const [costCurr, setCostCurr] = useState("USD");
  const [costAmt, setCostAmt] = useState("");
  const [costProvider, setCostProvider] = useState("");

  // Allocation inputs
  const [allocInputs, setAllocInputs] = useState<Record<string, string>>({});
  const [allocReason, setAllocReason] = useState("");

  // FX Rate request form
  const [fxCurr, setFxCurr] = useState("EUR");
  const [fxProposed, setFxProposed] = useState("");
  const [fxReason, setFxReason] = useState("");

  // Save Profit Version & Compare
  const [pvReason, setPvReason] = useState("");
  const [cmpA, setCmpA] = useState("1");
  const [cmpB, setCmpB] = useState("2");
  const [cmpResult, setCmpResult] = useState<Record<string, unknown> | null>(null);

  const pgQuery = useQuery({
    queryKey: ["catalogs", "product-groups"],
    queryFn: () => apiFetch<ProductGroup[]>("/catalogs/product-groups?active_only=true"),
  });
  const productsQuery = useQuery({
    queryKey: ["catalogs", "products"],
    queryFn: () => fetchProducts(),
  });
  const costCatsQuery = useQuery({
    queryKey: ["catalogs", "export-cost-categories"],
    queryFn: () => fetchExportCostCategories(),
  });
  const costsQuery = useQuery({
    queryKey: ["opp-export-costs", opp.id],
    queryFn: () => fetchExportCosts(opp.id),
  });
  const allocQuery = useQuery({
    queryKey: ["opp-cost-alloc", opp.id],
    queryFn: () => fetchCostAllocations(opp.id),
  });
  const pvQuery = useQuery({
    queryKey: ["opp-profit-versions", opp.id],
    queryFn: () => fetchProfitVersions(opp.id),
  });
  const lineHistoryQuery = useQuery({
    queryKey: ["opp-line-history", opp.id],
    queryFn: () => fetchLineItemHistory(opp.id),
    enabled: showLineHistory,
  });

  function refreshAll() {
    void queryClient.invalidateQueries({ queryKey: ["opportunity", opp.id] });
    void queryClient.invalidateQueries({ queryKey: ["opp-export-costs", opp.id] });
    void queryClient.invalidateQueries({ queryKey: ["opp-cost-alloc", opp.id] });
    void queryClient.invalidateQueries({ queryKey: ["opp-profit-versions", opp.id] });
  }

  const addLineMut = useMutation({
    mutationFn: () =>
      addLineItem(opp.id, {
        product_group_id: pgId || pgQuery.data?.[0]?.id || "",
        product_id: prodId || null,
        product_name: prodName.trim() || null,
        pricing_mode: pricingMode,
        currency_code: opp.currency_code,
        quantity: qty.trim() || null,
        unit: unit.trim() || null,
        unit_selling_price: pricingMode === "unit_based" ? unitSell.trim() || null : null,
        unit_purchasing_price: pricingMode === "unit_based" ? unitBuy.trim() || null : null,
        estimated_selling_amount: pricingMode === "lump_sum" ? lumpSell.trim() || null : null,
        estimated_purchasing_amount: pricingMode === "lump_sum" ? lumpBuy.trim() || null : null,
      }),
    onSuccess: () => {
      setProdName("");
      setQty("");
      setUnitSell("");
      setUnitBuy("");
      setLumpSell("");
      setLumpBuy("");
      onNotify({ type: "ok", text: "Đã thêm dòng sản phẩm và cập nhật ước tính lợi nhuận." });
      refreshAll();
    },
    onError: (e) =>
      onNotify({ type: "err", text: e instanceof ApiClientError ? e.message : "Thêm dòng sản phẩm thất bại." }),
  });

  const removeLineMut = useMutation({
    mutationFn: (p: { id: string; reason: string }) =>
      removeLineItem(opp.id, p.id, p.reason || "Gỡ sản phẩm khỏi cơ hội"),
    onSuccess: () => {
      onNotify({ type: "ok", text: "Đã gỡ mềm dòng sản phẩm (lưu lịch sử đầy đủ)." });
      refreshAll();
    },
    onError: (e) =>
      onNotify({ type: "err", text: e instanceof ApiClientError ? e.message : "Gỡ dòng sản phẩm thất bại." }),
  });

  const addCostMut = useMutation({
    mutationFn: () =>
      addExportCost(opp.id, {
        cost_category_code: costCat || costCatsQuery.data?.[0]?.code || "other_export_cost",
        cost_name: costName.trim(),
        original_currency_code: costCurr,
        original_amount: costAmt.trim(),
        service_provider: costProvider.trim() || null,
      }),
    onSuccess: () => {
      setCostName("");
      setCostAmt("");
      setCostProvider("");
      onNotify({ type: "ok", text: "Đã thêm khoản chi phí xuất khẩu dự kiến." });
      refreshAll();
    },
    onError: (e) =>
      onNotify({ type: "err", text: e instanceof ApiClientError ? e.message : "Thêm chi phí thất bại." }),
  });

  const removeCostMut = useMutation({
    mutationFn: (costId: string) => removeExportCost(opp.id, costId),
    onSuccess: () => {
      onNotify({ type: "ok", text: "Đã gỡ khoản chi phí xuất khẩu." });
      refreshAll();
    },
  });

  const saveAllocMut = useMutation({
    mutationFn: () => {
      const activeLines = opp.line_items.filter((x) => x.is_active);
      return updateCostAllocations(opp.id, {
        allocations: activeLines.map((ln) => ({
          line_item_id: ln.id,
          allocated_amount_usd: allocInputs[ln.id] ?? ln.allocated_export_cost_usd ?? "0",
        })),
        reason: allocReason.trim() || "Phân bổ chi phí xuất khẩu thủ công theo dòng sản phẩm",
      });
    },
    onSuccess: () => {
      setAllocReason("");
      onNotify({ type: "ok", text: "Đã lưu phân bổ chi phí xuất khẩu dự kiến." });
      refreshAll();
    },
    onError: (e) =>
      onNotify({ type: "err", text: e instanceof ApiClientError ? e.message : "Lưu phân bổ thất bại." }),
  });

  const fxMut = useMutation({
    mutationFn: () =>
      createFxRateRequest(opp.id, {
        from_currency: fxCurr,
        proposed_rate: fxProposed.trim(),
        reason: fxReason.trim(),
      }),
    onSuccess: (res) => {
      setFxProposed("");
      setFxReason("");
      onNotify({
        type: "ok",
        text: `Đã gửi đề xuất tỷ giá riêng (lệch ${res.deviation_pct}% — chờ ${
          res.required_approver_role === "director" ? "Giám đốc" : "Trưởng phòng"
        } phê duyệt).`,
      });
    },
    onError: (e) =>
      onNotify({ type: "err", text: e instanceof ApiClientError ? e.message : "Gửi tỷ giá thất bại." }),
  });

  const savePvMut = useMutation({
    mutationFn: () => createProfitVersion(opp.id, pvReason.trim(), true),
    onSuccess: (v) => {
      setPvReason("");
      onNotify({
        type: "ok",
        text: `Đã lưu phiên bản Estimated Profit v${v.version_no} (cố định snapshot tỷ giá) và gửi Trưởng phòng xác nhận.`,
      });
      refreshAll();
    },
    onError: (e) =>
      onNotify({ type: "err", text: e instanceof ApiClientError ? e.message : "Lưu phiên bản thất bại." }),
  });

  const confirmPvMut = useMutation({
    mutationFn: (p: { id: string; decision: "confirmed" | "adjustment_requested"; note: string }) =>
      confirmProfitVersion(p.id, p.decision, p.note),
    onSuccess: () => {
      onNotify({ type: "ok", text: "Đã cập nhật trạng thái xác nhận phiên bản lợi nhuận dự kiến." });
      refreshAll();
    },
    onError: (e) =>
      onNotify({ type: "err", text: e instanceof ApiClientError ? e.message : "Xác nhận thất bại." }),
  });

  async function handleCompare() {
    try {
      const res = await compareProfitVersions(opp.id, Number(cmpA), Number(cmpB));
      setCmpResult(res);
    } catch (e) {
      onNotify({ type: "err", text: e instanceof ApiClientError ? e.message : "So sánh phiên bản thất bại." });
    }
  }

  const activeLines = opp.line_items.filter((x) => x.is_active);
  const chosenPg = pgId || pgQuery.data?.[0]?.id || "";
  const pgProducts = (productsQuery.data ?? []).filter((p) => p.product_group_id === chosenPg);

  function handleAddLine(e: FormEvent) {
    e.preventDefault();
    addLineMut.mutate();
  }

  return (
    <div className="space-y-4">
      {/* Live Profit Formula Summary */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
        <div className="bg-white rounded-xl border border-slate-200 p-3.5">
          <span className="text-slate-500 block">Giá bán dự kiến (USD)</span>
          <strong className="text-base text-slate-900 tabular-nums">
            {opp.estimated_revenue_usd ? formatNumberVi(opp.estimated_revenue_usd) : "Chưa đủ dữ liệu"}
          </strong>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-3.5">
          <span className="text-slate-500 block">Giá mua dự kiến (USD)</span>
          <strong className="text-base text-slate-900 tabular-nums">
            {opp.estimated_purchasing_cost_usd
              ? formatNumberVi(opp.estimated_purchasing_cost_usd)
              : "Chưa đủ dữ liệu"}
          </strong>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-3.5">
          <span className="text-slate-500 block">Chi phí xuất khẩu dự kiến (USD)</span>
          <strong className="text-base text-slate-900 tabular-nums">
            {formatNumberVi(opp.estimated_export_cost_usd)}
          </strong>
          {opp.unallocated_export_cost_usd !== "0.0000" && opp.unallocated_export_cost_usd !== "0" && (
            <span className="text-[11px] text-amber-700 block">
              Chưa phân bổ: {formatNumberVi(opp.unallocated_export_cost_usd)} USD
            </span>
          )}
        </div>
        <div className="bg-indigo-50/70 rounded-xl border border-indigo-200 p-3.5">
          <span className="text-indigo-800 font-medium block">Lợi nhuận dự kiến (USD)</span>
          <strong className="text-base text-indigo-700 tabular-nums">
            {opp.is_profit_calculable && opp.estimated_profit_usd !== null
              ? `${formatNumberVi(opp.estimated_profit_usd)} USD`
              : "Chưa đủ dữ liệu"}
          </strong>
          {opp.profit_status_message && (
            <span className="text-[11px] text-amber-800 block mt-0.5">{opp.profit_status_message}</span>
          )}
        </div>
      </div>

      {/* Section 1: Multi-Product Line Items */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-slate-900">
            1. Danh sách dòng sản phẩm ({activeLines.length})
          </h3>
          <button
            type="button"
            onClick={() => setShowLineHistory((v) => !v)}
            className="inline-flex items-center gap-1 text-xs text-brand-600 hover:underline"
          >
            <History className="h-3.5 w-3.5" /> {showLineHistory ? "Ẩn lịch sử" : "Xem lịch sử thay đổi dòng SP"}
          </button>
        </div>

        <div className="overflow-x-auto rounded-lg border border-slate-200">
          <table className="w-full text-xs text-left">
            <thead className="crm-thead">
              <tr>
                <th className="px-2.5 py-2">#</th>
                <th className="px-2.5 py-2">Sản phẩm & Nhóm</th>
                <th className="px-2.5 py-2">SL / Chế độ</th>
                <th className="px-2.5 py-2 text-right">Bán (USD)</th>
                <th className="px-2.5 py-2 text-right">Mua (USD)</th>
                <th className="px-2.5 py-2 text-right">CP XK phân bổ</th>
                <th className="px-2.5 py-2 text-right">LN dòng (USD)</th>
                {canEdit && <th className="px-2.5 py-2 text-right">Gỡ mềm</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {activeLines.map((ln) => (
                <tr key={ln.id} className="hover:bg-slate-50">
                  <td className="px-2.5 py-2 font-mono">{ln.line_no}</td>
                  <td className="px-2.5 py-2">
                    <p className="font-semibold text-slate-900">{ln.product_name}</p>
                    <p className="text-[11px] text-slate-500">{ln.product_group_name}</p>
                  </td>
                  <td className="px-2.5 py-2 text-slate-600">
                    {ln.quantity ? `${formatNumberVi(ln.quantity)} ${ln.unit ?? ""}` : "—"} ·{" "}
                    {ln.pricing_mode === "unit_based" ? "Đơn giá" : "Tổng lô"}
                  </td>
                  <td className="px-2.5 py-2 text-right tabular-nums">
                    {ln.estimated_selling_usd ? formatNumberVi(ln.estimated_selling_usd) : "—"}
                  </td>
                  <td className="px-2.5 py-2 text-right tabular-nums">
                    {ln.estimated_purchasing_usd ? formatNumberVi(ln.estimated_purchasing_usd) : "—"}
                  </td>
                  <td className="px-2.5 py-2 text-right tabular-nums">
                    {formatNumberVi(ln.allocated_export_cost_usd)}
                  </td>
                  <td className="px-2.5 py-2 text-right tabular-nums font-semibold text-indigo-700">
                    {ln.is_calculable && ln.estimated_profit_usd !== null
                      ? formatNumberVi(ln.estimated_profit_usd)
                      : "Chưa đủ DL"}
                  </td>
                  {canEdit && (
                    <td className="px-2.5 py-2 text-right">
                      {activeLines.length > 1 ? (
                        <div className="inline-flex items-center gap-1">
                          <input
                            value={removeReasonMap[ln.id] ?? ""}
                            onChange={(e) =>
                              setRemoveReasonMap((prev) => ({ ...prev, [ln.id]: e.target.value }))
                            }
                            placeholder="Lý do gỡ..."
                            className="w-24 rounded border border-slate-300 px-1.5 py-0.5 text-[11px]"
                          />
                          <button
                            type="button"
                            onClick={() =>
                              removeLineMut.mutate({ id: ln.id, reason: removeReasonMap[ln.id] ?? "" })
                            }
                            className="text-red-600 hover:text-red-800"
                            title="Gỡ mềm dòng sản phẩm"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      ) : (
                        <span className="text-[10px] text-slate-400">Tối thiểu 1 SP</span>
                      )}
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {canEdit && (
          <form onSubmit={handleAddLine} className="rounded-xl bg-slate-50 border border-slate-200 p-3 space-y-2 text-xs">
            <p className="font-semibold text-slate-800">+ Thêm dòng sản phẩm mới</p>
            <div className="grid grid-cols-1 sm:grid-cols-4 gap-2">
              <select
                value={chosenPg}
                onChange={(e) => {
                  setPgId(e.target.value);
                  setProdId("");
                }}
                className="rounded-lg border border-slate-300 bg-white px-2 py-1.5"
              >
                {(pgQuery.data ?? []).map((g) => (
                  <option key={g.id} value={g.id}>
                    {g.name}
                  </option>
                ))}
              </select>
              <select
                value={prodId}
                onChange={(e) => {
                  setProdId(e.target.value);
                  const found = pgProducts.find((p) => p.id === e.target.value);
                  if (found) {
                    setProdName(found.name);
                    if (found.default_unit) setUnit(found.default_unit);
                  }
                }}
                className="rounded-lg border border-slate-300 bg-white px-2 py-1.5"
              >
                <option value="">-- Chọn SP danh mục (tùy chọn) --</option>
                {pgProducts.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
              <input
                required={!prodId}
                value={prodName}
                onChange={(e) => setProdName(e.target.value)}
                placeholder="Tên sản phẩm cụ thể *"
                className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5"
              />
              <select
                value={pricingMode}
                onChange={(e) => setPricingMode(e.target.value as PricingMode)}
                className="rounded-lg border border-slate-300 bg-white px-2 py-1.5"
              >
                <option value="unit_based">Theo đơn giá × SL</option>
                <option value="lump_sum">Tổng lô (Lump sum)</option>
              </select>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
              <input
                value={qty}
                onChange={(e) => setQty(e.target.value)}
                placeholder="Số lượng"
                className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5"
              />
              <input
                value={unit}
                onChange={(e) => setUnit(e.target.value)}
                placeholder="Đơn vị"
                className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5"
              />
              {pricingMode === "unit_based" ? (
                <>
                  <input
                    value={unitSell}
                    onChange={(e) => setUnitSell(e.target.value)}
                    placeholder={`Đơn giá bán (${opp.currency_code})`}
                    className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5"
                  />
                  <input
                    value={unitBuy}
                    onChange={(e) => setUnitBuy(e.target.value)}
                    placeholder={`Đơn giá mua (${opp.currency_code})`}
                    className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5"
                  />
                </>
              ) : (
                <>
                  <input
                    value={lumpSell}
                    onChange={(e) => setLumpSell(e.target.value)}
                    placeholder={`Tổng bán (${opp.currency_code})`}
                    className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5"
                  />
                  <input
                    value={lumpBuy}
                    onChange={(e) => setLumpBuy(e.target.value)}
                    placeholder={`Tổng mua (${opp.currency_code})`}
                    className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5"
                  />
                </>
              )}
              <button
                type="submit"
                disabled={addLineMut.isPending}
                className="inline-flex items-center justify-center gap-1 rounded-lg bg-brand-600 text-white px-3 py-1.5 font-medium"
              >
                <Plus className="h-3.5 w-3.5" /> Thêm SP
              </button>
            </div>
          </form>
        )}

        {showLineHistory && (
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs space-y-1.5">
            <p className="font-semibold text-slate-800">Lịch sử thêm / sửa / gỡ dòng sản phẩm</p>
            {(lineHistoryQuery.data ?? []).map((h) => (
              <div key={h.id} className="text-[11px] text-slate-600 border-b border-slate-200/70 pb-1">
                <strong>
                  {h.action === "added"
                    ? "Thêm sản phẩm"
                    : h.action === "updated"
                      ? "Cập nhật sản phẩm"
                      : h.action === "removed"
                        ? "Gỡ mềm sản phẩm"
                        : h.action}
                </strong>{" "}
                · {h.acted_by_name} · {new Date(h.acted_at).toLocaleString("vi-VN")} — {h.reason || "—"}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Section 2: Export Costs + Manual Cost Allocation */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-6 bg-white rounded-xl border border-slate-200 p-4 space-y-3">
          <h3 className="text-sm font-semibold text-slate-900">
            2. Chi phí xuất khẩu dự kiến (nhập từng khoản)
          </h3>
          {canEdit && (
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 text-xs">
              <select
                value={costCat || costCatsQuery.data?.[0]?.code || ""}
                onChange={(e) => setCostCat(e.target.value)}
                className="rounded-lg border border-slate-300 bg-white px-2 py-1.5"
              >
                {(costCatsQuery.data ?? []).map((c) => (
                  <option key={c.code} value={c.code}>
                    {c.name}
                  </option>
                ))}
              </select>
              <input
                value={costName}
                onChange={(e) => setCostName(e.target.value)}
                placeholder="Tên chi phí *"
                className="rounded-lg border border-slate-300 px-2 py-1.5"
              />
              <div className="flex gap-1">
                <select
                  value={costCurr}
                  onChange={(e) => setCostCurr(e.target.value)}
                  className="rounded-lg border border-slate-300 bg-white px-1.5 py-1.5 font-mono"
                >
                  {["USD", "VND", "EUR"].map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
                <input
                  value={costAmt}
                  onChange={(e) => setCostAmt(e.target.value)}
                  placeholder="Số tiền *"
                  className="flex-1 min-w-0 rounded-lg border border-slate-300 px-2 py-1.5"
                />
              </div>
              <input
                value={costProvider}
                onChange={(e) => setCostProvider(e.target.value)}
                placeholder="Đơn vị vận tải / dịch vụ"
                className="col-span-2 rounded-lg border border-slate-300 px-2 py-1.5"
              />
              <button
                type="button"
                disabled={!costName.trim() || !costAmt.trim()}
                onClick={() => addCostMut.mutate()}
                className="rounded-lg bg-brand-600 disabled:opacity-50 text-white px-3 py-1.5 font-medium"
              >
                + Thêm chi phí
              </button>
            </div>
          )}
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="crm-thead">
                <tr>
                  <th className="px-2 py-1.5">Khoản chi phí</th>
                  <th className="px-2 py-1.5 text-right">Nguyên tệ</th>
                  <th className="px-2 py-1.5 text-right">Quy đổi USD</th>
                  {canEdit && <th className="px-2 py-1.5 text-right">Gỡ</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {(costsQuery.data ?? []).map((c) => (
                  <tr key={c.id}>
                    <td className="px-2 py-1.5">
                      <p className="font-medium text-slate-900">{c.cost_name}</p>
                      <p className="text-[10px] text-slate-500">{c.cost_category_name ?? c.cost_category_code}</p>
                    </td>
                    <td className="px-2 py-1.5 text-right tabular-nums">
                      {formatNumberVi(c.original_amount)} {c.original_currency_code}
                    </td>
                    <td className="px-2 py-1.5 text-right tabular-nums font-semibold">
                      {formatNumberVi(c.amount_usd)}
                    </td>
                    {canEdit && (
                      <td className="px-2 py-1.5 text-right">
                        <button
                          type="button"
                          onClick={() => removeCostMut.mutate(c.id)}
                          className="text-red-600"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Manual Cost Allocation */}
        <div className="lg:col-span-6 bg-white rounded-xl border border-slate-200 p-4 space-y-3">
          <h3 className="text-sm font-semibold text-slate-900">
            3. Phân bổ chi phí xuất khẩu thủ công theo dòng sản phẩm
          </h3>
          {allocQuery.data && !allocQuery.data.is_balanced && (
            <div className="rounded-lg bg-amber-50 border border-amber-200 p-2.5 text-xs text-amber-900 flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600" />
              <span>
                {allocQuery.data.warning_message ??
                  `Chênh lệch chưa phân bổ: ${formatNumberVi(allocQuery.data.unallocated_usd)} USD.`}
              </span>
            </div>
          )}
          <div className="space-y-1.5 text-xs">
            {activeLines.map((ln) => (
              <div key={ln.id} className="flex items-center justify-between gap-2">
                <span className="truncate text-slate-700">{ln.product_name}</span>
                <input
                  disabled={!canEdit}
                  value={allocInputs[ln.id] ?? ln.allocated_export_cost_usd}
                  onChange={(e) =>
                    setAllocInputs((prev) => ({ ...prev, [ln.id]: e.target.value }))
                  }
                  className="w-28 text-right font-mono rounded border border-slate-300 px-2 py-1"
                />
              </div>
            ))}
          </div>
          {canEdit && (
            <div className="flex gap-2 pt-1 text-xs">
              <input
                value={allocReason}
                onChange={(e) => setAllocReason(e.target.value)}
                placeholder="Ghi chú phân bổ..."
                className="flex-1 rounded-lg border border-slate-300 px-2.5 py-1.5"
              />
              <button
                type="button"
                onClick={() => saveAllocMut.mutate()}
                className="rounded-lg bg-brand-600 text-white px-3 py-1.5 font-medium"
              >
                Lưu phân bổ
              </button>
            </div>
          )}

          {/* Custom FX Rate Proposal */}
          {canEdit && (
            <div className="pt-3 border-t border-slate-200 space-y-2 text-xs">
              <p className="font-semibold text-slate-800 flex items-center gap-1.5">
                <Coins className="h-3.5 w-3.5 text-brand-600" /> Đề xuất tỷ giá riêng cho Cơ hội này
              </p>
              <div className="grid grid-cols-3 gap-2">
                <select
                  value={fxCurr}
                  onChange={(e) => setFxCurr(e.target.value)}
                  className="rounded border border-slate-300 bg-white px-2 py-1 font-mono"
                >
                  {["EUR", "VND", "GBP", "JPY", "CNY"].map((c) => (
                    <option key={c} value={c}>
                      {c} → USD
                    </option>
                  ))}
                </select>
                <input
                  value={fxProposed}
                  onChange={(e) => setFxProposed(e.target.value)}
                  placeholder="Tỷ giá đề xuất"
                  className="rounded border border-slate-300 px-2 py-1 font-mono"
                />
                <button
                  type="button"
                  disabled={!fxProposed.trim() || !fxReason.trim()}
                  onClick={() => fxMut.mutate()}
                  className="rounded bg-slate-800 disabled:opacity-50 text-white px-2.5 py-1 font-medium"
                >
                  Gửi duyệt tỷ giá
                </button>
              </div>
              <input
                value={fxReason}
                onChange={(e) => setFxReason(e.target.value)}
                placeholder="Lý do đề xuất tỷ giá riêng..."
                className="w-full rounded border border-slate-300 px-2.5 py-1"
              />
            </div>
          )}
        </div>
      </div>

      {/* Section 4: Profit Versions Snapshot & Comparison */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">
              4. Phiên bản Lợi nhuận dự kiến (Snapshot cố định tỷ giá — không tự đổi khi tỷ giá hệ thống cập nhật)
            </h3>
            <p className="text-[11px] text-slate-500">
              Lưu ý: Xác nhận Estimated Profit là bước kiểm tra hiệu quả nội bộ, không thay thế phê duyệt Báo giá.
            </p>
          </div>
          {(pvQuery.data ?? []).length >= 2 && (
            <div className="flex items-center gap-1.5 text-xs">
              <span>So sánh v</span>
              <input
                value={cmpA}
                onChange={(e) => setCmpA(e.target.value)}
                className="w-12 rounded border border-slate-300 px-1.5 py-0.5 text-center"
              />
              <span>với v</span>
              <input
                value={cmpB}
                onChange={(e) => setCmpB(e.target.value)}
                className="w-12 rounded border border-slate-300 px-1.5 py-0.5 text-center"
              />
              <button
                type="button"
                onClick={handleCompare}
                className="rounded bg-slate-800 text-white px-2.5 py-1 font-medium"
              >
                So sánh
              </button>
            </div>
          )}
        </div>

        {canEdit && (
          <div className="flex flex-wrap gap-2 text-xs">
            <input
              value={pvReason}
              onChange={(e) => setPvReason(e.target.value)}
              placeholder="Lý do lưu / cập nhật phiên bản Estimated Profit *"
              className="flex-1 min-w-[220px] rounded-lg border border-slate-300 px-3 py-1.5"
            />
            <button
              type="button"
              disabled={!pvReason.trim() || savePvMut.isPending}
              onClick={() => savePvMut.mutate()}
              className="rounded-lg bg-brand-600 disabled:opacity-50 text-white px-3.5 py-1.5 font-medium"
            >
              Lưu phiên bản lợi nhuận mới
            </button>
          </div>
        )}

        {cmpResult && (
          <div className="rounded-lg bg-indigo-50 border border-indigo-200 p-3 text-xs space-y-1">
            <p className="font-semibold text-indigo-900">
              Kết quả so sánh phiên bản v{cmpA} → v{cmpB}:
            </p>
            <div className="flex flex-wrap gap-4 tabular-nums">
              {Object.entries((cmpResult.deltas ?? {}) as Record<string, string>).map(([dk, dv]) => (
                <span key={dk}>
                  {dk}: <strong>{formatNumberVi(dv)} USD</strong>
                </span>
              ))}
            </div>
          </div>
        )}

        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="crm-thead">
              <tr>
                <th className="px-2.5 py-1.5">Phiên bản</th>
                <th className="px-2.5 py-1.5 text-right">DT dự kiến</th>
                <th className="px-2.5 py-1.5 text-right">Mua dự kiến</th>
                <th className="px-2.5 py-1.5 text-right">CP XK</th>
                <th className="px-2.5 py-1.5 text-right">LN dự kiến (USD)</th>
                <th className="px-2.5 py-1.5">Lý do & Trạng thái</th>
                {isDeptManager && <th className="px-2.5 py-1.5 text-right">Xác nhận</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(pvQuery.data ?? []).map((pv) => (
                <tr key={pv.id} className="hover:bg-slate-50">
                  <td className="px-2.5 py-2 font-mono font-bold text-brand-700">v{pv.version_no}</td>
                  <td className="px-2.5 py-2 text-right tabular-nums">{formatNumberVi(pv.estimated_revenue_usd)}</td>
                  <td className="px-2.5 py-2 text-right tabular-nums">{formatNumberVi(pv.estimated_purchasing_cost_usd)}</td>
                  <td className="px-2.5 py-2 text-right tabular-nums">{formatNumberVi(pv.estimated_export_cost_usd)}</td>
                  <td className="px-2.5 py-2 text-right tabular-nums font-bold text-indigo-700">
                    {formatNumberVi(pv.estimated_profit_usd)}
                  </td>
                  <td className="px-2.5 py-2">
                    <p className="text-slate-800">{pv.adjustment_reason}</p>
                    <span className="text-[10px] rounded bg-slate-100 px-1.5 py-0.5 font-medium text-slate-600">
                      {pv.confirmation_status === "confirmed"
                        ? "Đã xác nhận"
                        : pv.confirmation_status === "adjustment_requested"
                          ? "Yêu cầu điều chỉnh"
                          : "Chờ xác nhận"}
                    </span>
                  </td>
                  {isDeptManager && (
                    <td className="px-2.5 py-2 text-right whitespace-nowrap space-x-1.5">
                      {pv.confirmation_status !== "confirmed" && (
                        <>
                          <button
                            type="button"
                            onClick={() =>
                              confirmPvMut.mutate({
                                id: pv.id,
                                decision: "confirmed",
                                note: "Trưởng phòng xác nhận ước tính lợi nhuận",
                              })
                            }
                            className="inline-flex items-center gap-0.5 rounded bg-emerald-600 text-white px-2 py-0.5 text-[10px] font-medium"
                          >
                            <CheckCircle2 className="h-3 w-3" /> Xác nhận
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              confirmPvMut.mutate({
                                id: pv.id,
                                decision: "adjustment_requested",
                                note: "Đề nghị rà soát lại giá vốn / chi phí xuất khẩu",
                              })
                            }
                            className="rounded border border-amber-400 text-amber-800 px-2 py-0.5 text-[10px] font-medium"
                          >
                            Yêu cầu sửa
                          </button>
                        </>
                      )}
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
