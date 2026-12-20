import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Check,
  Coins,
  Edit3,
  Landmark,
  Package,
  Plus,
  Power,
  Receipt,
  X,
} from "lucide-react";

import { ApiClientError, apiFetch } from "@/shared/api/client";
import { ConfirmModal, type ConfirmModalConfig } from "@/shared/components/ConfirmModal";
import { TableScrollArea } from "@/shared/components/PaginationBar";
import { TabBar } from "@/shared/components/TabBar";
import type {
  CompanyBankAccountCatalog,
  ExchangeRateCatalog,
  ExportCostCategoryCatalog,
  ProductCatalog,
  ProductGroup,
} from "@/shared/types/api";

interface BannerSetter {
  onNotify: (banner: { type: "ok" | "err"; text: string }) => void;
}

type SubTab = "products" | "cost_categories" | "exchange_rates" | "bank_accounts";

export function OpportunityMasterCatalogsManager({ onNotify }: BannerSetter) {
  const queryClient = useQueryClient();
  const [subTab, setSubTab] = useState<SubTab>("products");
  const [confirmCfg, setConfirmCfg] = useState<ConfirmModalConfig | null>(null);

  // Products form
  const [prodGroupId, setProdGroupId] = useState("");
  const [prodCode, setProdCode] = useState("");
  const [prodName, setProdName] = useState("");
  const [prodUnit, setProdUnit] = useState("MT");
  const [editProdId, setEditProdId] = useState<string | null>(null);
  const [editProdName, setEditProdName] = useState("");
  const [editProdUnit, setEditProdUnit] = useState("");

  // Export Cost Category form
  const [costCode, setCostCode] = useState("");
  const [costName, setCostName] = useState("");
  const [costOrder, setCostOrder] = useState("10");
  const [editCostCode, setEditCostCode] = useState<string | null>(null);
  const [editCostName, setEditCostName] = useState("");

  // Exchange Rate form
  const [fxFrom, setFxFrom] = useState("EUR");
  const [fxRate, setFxRate] = useState("");
  const [fxDate, setFxDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [fxNote, setFxNote] = useState("");

  // Company Bank Account form
  const [accCode, setAccCode] = useState("");
  const [bankName, setBankName] = useState("");
  const [accNumber, setAccNumber] = useState("");
  const [accHolder, setAccHolder] = useState("VIET DELTA INDUSTRIAL CO., LTD");
  const [accCurrency, setAccCurrency] = useState("USD");

  const productGroupsQuery = useQuery({
    queryKey: ["catalogs", "product-groups"],
    queryFn: () => apiFetch<ProductGroup[]>("/catalogs/product-groups"),
  });
  const productsQuery = useQuery({
    queryKey: ["catalogs", "products"],
    queryFn: () => apiFetch<ProductCatalog[]>("/catalogs/products"),
  });
  const costCatsQuery = useQuery({
    queryKey: ["catalogs", "export-cost-categories"],
    queryFn: () => apiFetch<ExportCostCategoryCatalog[]>("/catalogs/export-cost-categories"),
  });
  const fxRatesQuery = useQuery({
    queryKey: ["catalogs", "exchange-rates"],
    queryFn: () => apiFetch<ExchangeRateCatalog[]>("/catalogs/exchange-rates?active_only=false"),
  });
  const bankAccsQuery = useQuery({
    queryKey: ["catalogs", "company-bank-accounts"],
    queryFn: () => apiFetch<CompanyBankAccountCatalog[]>("/catalogs/company-bank-accounts?active_only=false"),
  });

  const productGroups = productGroupsQuery.data ?? [];
  const pgNameMap = new Map(productGroups.map((g) => [g.id, g.name]));

  const createProdMut = useMutation({
    mutationFn: () =>
      apiFetch("/admin/products", {
        method: "POST",
        body: JSON.stringify({
          product_group_id: prodGroupId || productGroups[0]?.id,
          code: prodCode.trim().toUpperCase(),
          name: prodName.trim(),
          default_unit: prodUnit.trim() || null,
          display_order: 10,
        }),
      }),
    onSuccess: () => {
      setProdCode("");
      setProdName("");
      onNotify({ type: "ok", text: "Đã thêm sản phẩm mới vào danh mục." });
      void queryClient.invalidateQueries({ queryKey: ["catalogs", "products"] });
    },
    onError: (e) =>
      onNotify({ type: "err", text: e instanceof ApiClientError ? e.message : "Thêm sản phẩm thất bại." }),
  });

  const updateProdMut = useMutation({
    mutationFn: (p: { id: string; name?: string; default_unit?: string | null; is_active?: boolean }) =>
      apiFetch(`/admin/products/${p.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          name: p.name,
          default_unit: p.default_unit,
          is_active: p.is_active,
        }),
      }),
    onSuccess: () => {
      setEditProdId(null);
      onNotify({ type: "ok", text: "Đã cập nhật sản phẩm." });
      void queryClient.invalidateQueries({ queryKey: ["catalogs", "products"] });
    },
    onError: (e) =>
      onNotify({ type: "err", text: e instanceof ApiClientError ? e.message : "Cập nhật sản phẩm thất bại." }),
  });

  const createCostMut = useMutation({
    mutationFn: () =>
      apiFetch("/admin/export-cost-categories", {
        method: "POST",
        body: JSON.stringify({
          code: costCode.trim().toLowerCase().replace(/\s+/g, "_"),
          name: costName.trim(),
          display_order: Number(costOrder) || 10,
        }),
      }),
    onSuccess: () => {
      setCostCode("");
      setCostName("");
      onNotify({ type: "ok", text: "Đã thêm hạng mục chi phí xuất khẩu." });
      void queryClient.invalidateQueries({ queryKey: ["catalogs", "export-cost-categories"] });
    },
    onError: (e) =>
      onNotify({ type: "err", text: e instanceof ApiClientError ? e.message : "Thêm hạng mục thất bại." }),
  });

  const updateCostMut = useMutation({
    mutationFn: (p: { code: string; name?: string; is_active?: boolean }) =>
      apiFetch(`/admin/export-cost-categories/${encodeURIComponent(p.code)}`, {
        method: "PATCH",
        body: JSON.stringify({ name: p.name, is_active: p.is_active }),
      }),
    onSuccess: () => {
      setEditCostCode(null);
      onNotify({ type: "ok", text: "Đã cập nhật hạng mục chi phí xuất khẩu." });
      void queryClient.invalidateQueries({ queryKey: ["catalogs", "export-cost-categories"] });
    },
    onError: (e) =>
      onNotify({ type: "err", text: e instanceof ApiClientError ? e.message : "Cập nhật hạng mục thất bại." }),
  });

  const createFxMut = useMutation({
    mutationFn: () =>
      apiFetch("/admin/exchange-rates", {
        method: "POST",
        body: JSON.stringify({
          from_currency: fxFrom.trim().toUpperCase(),
          to_currency: "USD",
          rate: fxRate.trim(),
          effective_date: fxDate,
          source_note: fxNote.trim() || null,
        }),
      }),
    onSuccess: () => {
      setFxRate("");
      setFxNote("");
      onNotify({
        type: "ok",
        text: "Đã cập nhật tỷ giá hệ thống mới (các phiên bản lợi nhuận cũ vẫn giữ nguyên tỷ giá lịch sử).",
      });
      void queryClient.invalidateQueries({ queryKey: ["catalogs", "exchange-rates"] });
    },
    onError: (e) =>
      onNotify({ type: "err", text: e instanceof ApiClientError ? e.message : "Lưu tỷ giá thất bại." }),
  });

  const createBankMut = useMutation({
    mutationFn: () =>
      apiFetch("/admin/company-bank-accounts", {
        method: "POST",
        body: JSON.stringify({
          account_code: accCode.trim().toUpperCase(),
          bank_name: bankName.trim(),
          account_number: accNumber.trim(),
          account_holder: accHolder.trim(),
          currency_code: accCurrency.trim().toUpperCase(),
        }),
      }),
    onSuccess: () => {
      setAccCode("");
      setBankName("");
      setAccNumber("");
      onNotify({ type: "ok", text: "Đã thêm tài khoản ngân hàng công ty nhận tiền cọc (Deposit)." });
      void queryClient.invalidateQueries({ queryKey: ["catalogs", "company-bank-accounts"] });
    },
    onError: (e) =>
      onNotify({ type: "err", text: e instanceof ApiClientError ? e.message : "Thêm tài khoản thất bại." }),
  });

  const toggleBankMut = useMutation({
    mutationFn: (acc: CompanyBankAccountCatalog) =>
      apiFetch(`/admin/company-bank-accounts/${acc.id}`, {
        method: "PATCH",
        body: JSON.stringify({ is_active: !acc.is_active }),
      }),
    onSuccess: () => {
      onNotify({ type: "ok", text: "Đã cập nhật trạng thái tài khoản ngân hàng." });
      void queryClient.invalidateQueries({ queryKey: ["catalogs", "company-bank-accounts"] });
    },
    onError: (e) =>
      onNotify({ type: "err", text: e instanceof ApiClientError ? e.message : "Cập nhật thất bại." }),
  });

  function handleProdSubmit(e: FormEvent) {
    e.preventDefault();
    const targetPg = prodGroupId || productGroups[0]?.id || "";
    setConfirmCfg({
      title: "Xác nhận thêm sản phẩm mới",
      confirmLabel: "Thêm sản phẩm",
      details: [
        { label: "Nhóm sản phẩm", value: pgNameMap.get(targetPg) ?? "—" },
        { label: "Mã sản phẩm", value: prodCode.trim().toUpperCase() },
        { label: "Tên sản phẩm", value: prodName.trim() },
        { label: "Đơn vị mặc định", value: prodUnit.trim() || "—" },
      ],
      onConfirm: () => createProdMut.mutateAsync(),
    });
  }

  function handleFxSubmit(e: FormEvent) {
    e.preventDefault();
    setConfirmCfg({
      title: "Xác nhận ban hành tỷ giá hệ thống mới",
      description:
        "Tỷ giá mới áp dụng cho các tính toán mới. Các phiên bản lợi nhuận và báo giá đã lưu vẫn bảo toàn tỷ giá cố định (snapshot) cũ.",
      confirmLabel: "Lưu tỷ giá",
      details: [
        { label: "Cặp quy đổi", value: `1 ${fxFrom.toUpperCase()} = ${fxRate.trim()} USD` },
        { label: "Ngày hiệu lực", value: fxDate },
        { label: "Nguồn / Ghi chú", value: fxNote.trim() || "—" },
      ],
      onConfirm: () => createFxMut.mutateAsync(),
    });
  }

  return (
    <div className="space-y-3">
      <TabBar
        variant="segmented"
        activeId={subTab}
        onChange={setSubTab}
        items={[
          { id: "products", label: "Sản phẩm cụ thể", icon: Package, count: productsQuery.data?.length ?? 0 },
          { id: "cost_categories", label: "Chi phí xuất khẩu", icon: Receipt, count: costCatsQuery.data?.length ?? 0 },
          { id: "exchange_rates", label: "Tỷ giá hệ thống", icon: Coins, count: fxRatesQuery.data?.length ?? 0 },
          { id: "bank_accounts", label: "TK nhận Deposit", icon: Landmark, count: bankAccsQuery.data?.length ?? 0 },
        ]}
      />

      {subTab === "products" && (
        <div className="space-y-3">
          <form onSubmit={handleProdSubmit} className="bg-white rounded-xl border border-slate-200 p-4 space-y-2.5">
            <h2 className="text-sm font-semibold text-slate-900">Thêm sản phẩm vào danh mục dùng chung</h2>
            <div className="grid grid-cols-1 sm:grid-cols-5 gap-2">
              <select
                name="opportunity_master_catalogs_manager_prod_group_id_1"
                value={prodGroupId || productGroups[0]?.id || ""}
                onChange={(e) => setProdGroupId(e.target.value)}
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
              >
                {productGroups.map((pg) => (
                  <option key={pg.id} value={pg.id}>
                    {pg.name}
                  </option>
                ))}
              </select>
              <input
                name="opportunity_master_catalogs_manager_prod_code_2"
                required
                value={prodCode}
                onChange={(e) => setProdCode(e.target.value)}
                placeholder="Mã SP (VD: COC-DES-01)"
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-mono uppercase"
              />
              <input
                name="opportunity_master_catalogs_manager_prod_name_3"
                required
                value={prodName}
                onChange={(e) => setProdName(e.target.value)}
                placeholder="Tên sản phẩm cụ thể *"
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
              <input
                name="opportunity_master_catalogs_manager_prod_unit_4"
                value={prodUnit}
                onChange={(e) => setProdUnit(e.target.value)}
                placeholder="Đơn vị (MT, Kg, Cont...)"
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
              <button
                type="submit"
                className="inline-flex items-center justify-center gap-1 rounded-lg bg-brand-600 hover:bg-brand-700 text-white px-3 py-1.5 text-xs font-medium"
              >
                <Plus className="h-3.5 w-3.5" />
                Thêm sản phẩm
              </button>
            </div>
          </form>

          <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
            <TableScrollArea maxHeightClassName="max-h-[calc(100vh-320px)]">
              <table className="w-full text-xs text-left">
                <thead className="sticky top-0 z-10 crm-thead">
                  <tr>
                    <th className="px-3 py-2">Mã SP</th>
                    <th className="px-3 py-2">Tên sản phẩm</th>
                    <th className="px-3 py-2">Nhóm sản phẩm</th>
                    <th className="px-3 py-2">Đơn vị mặc định</th>
                    <th className="px-3 py-2 text-center">Trạng thái</th>
                    <th className="px-3 py-2 text-right">Thao tác</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {(productsQuery.data ?? []).map((p) => (
                    <tr key={p.id} className="hover:bg-slate-50">
                      <td className="px-3 py-2 font-mono font-semibold text-slate-700">{p.code}</td>
                      <td className="px-3 py-2">
                        {editProdId === p.id ? (
                          <input
                            name="opportunity_master_catalogs_manager_edit_prod_name_5"
                            value={editProdName}
                            onChange={(e) => setEditProdName(e.target.value)}
                            className="rounded border border-slate-300 px-2 py-0.5 text-xs w-52"
                          />
                        ) : (
                          <span className="font-medium text-slate-900">{p.name}</span>
                        )}
                      </td>
                      <td className="px-3 py-2 text-slate-600">{pgNameMap.get(p.product_group_id) ?? "—"}</td>
                      <td className="px-3 py-2">
                        {editProdId === p.id ? (
                          <input
                            name="opportunity_master_catalogs_manager_edit_prod_unit_6"
                            value={editProdUnit}
                            onChange={(e) => setEditProdUnit(e.target.value)}
                            className="rounded border border-slate-300 px-2 py-0.5 text-xs w-20"
                          />
                        ) : (
                          p.default_unit || "—"
                        )}
                      </td>
                      <td className="px-3 py-2 text-center">
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                            p.is_active ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-500"
                          }`}
                        >
                          {p.is_active ? "Đang dùng" : "Tạm ngưng"}
                        </span>
                      </td>
                      <td className="px-3 py-2 text-right space-x-2 whitespace-nowrap">
                        {editProdId === p.id ? (
                          <>
                            <button
                              type="button"
                              onClick={() =>
                                updateProdMut.mutate({
                                  id: p.id,
                                  name: editProdName.trim(),
                                  default_unit: editProdUnit.trim() || null,
                                })
                              }
                              className="text-emerald-700 font-semibold inline-flex items-center gap-0.5"
                            >
                              <Check className="h-3.5 w-3.5" /> Lưu
                            </button>
                            <button
                              type="button"
                              onClick={() => setEditProdId(null)}
                              className="text-slate-500 inline-flex items-center gap-0.5"
                            >
                              <X className="h-3.5 w-3.5" /> Hủy
                            </button>
                          </>
                        ) : (
                          <>
                            <button
                              type="button"
                              onClick={() => {
                                setEditProdId(p.id);
                                setEditProdName(p.name);
                                setEditProdUnit(p.default_unit ?? "");
                              }}
                              className="text-brand-600 hover:underline inline-flex items-center gap-0.5"
                            >
                              <Edit3 className="h-3 w-3" /> Sửa
                            </button>
                            <button
                              type="button"
                              onClick={() => updateProdMut.mutate({ id: p.id, is_active: !p.is_active })}
                              className="text-slate-600 inline-flex items-center gap-0.5"
                            >
                              <Power className="h-3 w-3" /> {p.is_active ? "Tắt" : "Bật"}
                            </button>
                          </>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </TableScrollArea>
          </div>
        </div>
      )}

      {subTab === "cost_categories" && (
        <div className="space-y-3">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              createCostMut.mutate();
            }}
            className="bg-white rounded-xl border border-slate-200 p-4 grid grid-cols-1 sm:grid-cols-4 gap-2"
          >
            <input
              name="opportunity_master_catalogs_manager_cost_code_7"
              required
              value={costCode}
              onChange={(e) => setCostCode(e.target.value)}
              placeholder="Mã chi phí (vd: fumigation)"
              className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-mono"
            />
            <input
              name="opportunity_master_catalogs_manager_cost_name_8"
              required
              value={costName}
              onChange={(e) => setCostName(e.target.value)}
              placeholder="Tên hạng mục chi phí *"
              className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
            />
            <input
              name="opportunity_master_catalogs_manager_cost_order_9"
              type="number"
              value={costOrder}
              onChange={(e) => setCostOrder(e.target.value)}
              placeholder="Thứ tự"
              className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
            />
            <button
              type="submit"
              className="inline-flex items-center justify-center gap-1 rounded-lg bg-brand-600 hover:bg-brand-700 text-white px-3 py-1.5 text-xs font-medium"
            >
              <Plus className="h-3.5 w-3.5" /> Thêm hạng mục
            </button>
          </form>

          <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
            <table className="w-full text-xs text-left">
              <thead className="crm-thead">
                <tr>
                  <th className="px-3 py-2">Mã</th>
                  <th className="px-3 py-2">Tên hạng mục chi phí xuất khẩu</th>
                  <th className="px-3 py-2 text-center">Trạng thái</th>
                  <th className="px-3 py-2 text-right">Thao tác</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {(costCatsQuery.data ?? []).map((c) => (
                  <tr key={c.code} className="hover:bg-slate-50">
                    <td className="px-3 py-2 font-mono font-semibold text-slate-700">{c.code}</td>
                    <td className="px-3 py-2">
                      {editCostCode === c.code ? (
                        <input
                          name="opportunity_master_catalogs_manager_edit_cost_name_10"
                          value={editCostName}
                          onChange={(e) => setEditCostName(e.target.value)}
                          className="rounded border border-slate-300 px-2 py-0.5 text-xs w-60"
                        />
                      ) : (
                        <span className="font-medium text-slate-900">{c.name}</span>
                      )}
                    </td>
                    <td className="px-3 py-2 text-center">
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                          c.is_active ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-500"
                        }`}
                      >
                        {c.is_active ? "Đang dùng" : "Tạm ngưng"}
                      </span>
                    </td>
                    <td className="px-3 py-2 text-right space-x-2">
                      {editCostCode === c.code ? (
                        <>
                          <button
                            type="button"
                            onClick={() => updateCostMut.mutate({ code: c.code, name: editCostName.trim() })}
                            className="text-emerald-700 font-semibold"
                          >
                            Lưu
                          </button>
                          <button type="button" onClick={() => setEditCostCode(null)} className="text-slate-500">
                            Hủy
                          </button>
                        </>
                      ) : (
                        <>
                          <button
                            type="button"
                            onClick={() => {
                              setEditCostCode(c.code);
                              setEditCostName(c.name);
                            }}
                            className="text-brand-600 hover:underline"
                          >
                            Sửa
                          </button>
                          <button
                            type="button"
                            onClick={() => updateCostMut.mutate({ code: c.code, is_active: !c.is_active })}
                            className="text-slate-600"
                          >
                            {c.is_active ? "Tắt" : "Bật"}
                          </button>
                        </>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {subTab === "exchange_rates" && (
        <div className="space-y-3">
          <form onSubmit={handleFxSubmit} className="bg-white rounded-xl border border-slate-200 p-4 space-y-2.5">
            <h2 className="text-sm font-semibold text-slate-900">
              Cập nhật tỷ giá quy đổi chuẩn sang USD (lưu lịch sử theo ngày hiệu lực)
            </h2>
            <div className="grid grid-cols-1 sm:grid-cols-5 gap-2">
              <select
                name="opportunity_master_catalogs_manager_fx_from_11"
                value={fxFrom}
                onChange={(e) => setFxFrom(e.target.value)}
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white font-mono"
              >
                {["EUR", "VND", "GBP", "JPY", "CNY", "AUD", "CAD", "SGD"].map((c) => (
                  <option key={c} value={c}>
                    {c} → USD
                  </option>
                ))}
              </select>
              <input
                name="opportunity_master_catalogs_manager_fx_rate_12"
                required
                value={fxRate}
                onChange={(e) => setFxRate(e.target.value)}
                placeholder="1 ngoại tệ = ? USD (VD: 1.085000)"
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-mono"
              />
              <input
                name="opportunity_master_catalogs_manager_fx_date_13"
                required
                type="date"
                value={fxDate}
                onChange={(e) => setFxDate(e.target.value)}
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
              <input
                name="opportunity_master_catalogs_manager_fx_note_14"
                value={fxNote}
                onChange={(e) => setFxNote(e.target.value)}
                placeholder="Nguồn tham chiếu (VD: Vietcombank)"
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
              <button
                type="submit"
                className="inline-flex items-center justify-center gap-1 rounded-lg bg-brand-600 hover:bg-brand-700 text-white px-3 py-1.5 text-xs font-medium"
              >
                <Plus className="h-3.5 w-3.5" /> Ban hành tỷ giá
              </button>
            </div>
          </form>

          <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
            <TableScrollArea maxHeightClassName="max-h-[calc(100vh-320px)]">
              <table className="w-full text-xs text-left">
                <thead className="sticky top-0 z-10 crm-thead">
                  <tr>
                    <th className="px-3 py-2">Ngoại tệ</th>
                    <th className="px-3 py-2">Đồng tiền chuẩn</th>
                    <th className="px-3 py-2 text-right">Tỷ giá (1 ngoại tệ → USD)</th>
                    <th className="px-3 py-2">Ngày hiệu lực</th>
                    <th className="px-3 py-2">Ghi chú nguồn</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {(fxRatesQuery.data ?? []).map((r) => (
                    <tr key={r.id} className="hover:bg-slate-50">
                      <td className="px-3 py-2 font-mono font-semibold text-slate-800">{r.from_currency}</td>
                      <td className="px-3 py-2 font-mono text-slate-600">{r.to_currency}</td>
                      <td className="px-3 py-2 text-right font-mono font-semibold text-brand-700 tabular-nums">
                        {r.rate}
                      </td>
                      <td className="px-3 py-2 tabular-nums text-slate-700">{r.effective_date}</td>
                      <td className="px-3 py-2 text-slate-500">{r.source_note || "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </TableScrollArea>
          </div>
        </div>
      )}

      {subTab === "bank_accounts" && (
        <div className="space-y-3">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              createBankMut.mutate();
            }}
            className="bg-white rounded-xl border border-slate-200 p-4 space-y-2.5"
          >
            <h2 className="text-sm font-semibold text-slate-900">
              Danh mục tài khoản ngân hàng công ty nhận tiền cọc (Deposit)
            </h2>
            <div className="grid grid-cols-1 sm:grid-cols-6 gap-2">
              <input
                name="opportunity_master_catalogs_manager_acc_code_15"
                required
                value={accCode}
                onChange={(e) => setAccCode(e.target.value)}
                placeholder="Mã TK (VD: VCB-USD-01)"
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-mono uppercase"
              />
              <input
                name="opportunity_master_catalogs_manager_bank_name_16"
                required
                value={bankName}
                onChange={(e) => setBankName(e.target.value)}
                placeholder="Tên ngân hàng *"
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
              <input
                name="opportunity_master_catalogs_manager_acc_number_17"
                required
                value={accNumber}
                onChange={(e) => setAccNumber(e.target.value)}
                placeholder="Số tài khoản *"
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-mono"
              />
              <input
                name="opportunity_master_catalogs_manager_acc_holder_18"
                required
                value={accHolder}
                onChange={(e) => setAccHolder(e.target.value)}
                placeholder="Chủ tài khoản *"
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
              <select
                name="opportunity_master_catalogs_manager_acc_currency_19"
                value={accCurrency}
                onChange={(e) => setAccCurrency(e.target.value)}
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white font-mono"
              >
                {["USD", "EUR", "VND", "GBP"].map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
              <button
                type="submit"
                className="inline-flex items-center justify-center gap-1 rounded-lg bg-brand-600 hover:bg-brand-700 text-white px-3 py-1.5 text-xs font-medium"
              >
                <Plus className="h-3.5 w-3.5" /> Thêm TK
              </button>
            </div>
          </form>

          <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
            <table className="w-full text-xs text-left">
              <thead className="crm-thead">
                <tr>
                  <th className="px-3 py-2">Mã TK</th>
                  <th className="px-3 py-2">Ngân hàng</th>
                  <th className="px-3 py-2">Số tài khoản</th>
                  <th className="px-3 py-2">Chủ tài khoản</th>
                  <th className="px-3 py-2 text-center">Tiền tệ</th>
                  <th className="px-3 py-2 text-center">Trạng thái</th>
                  <th className="px-3 py-2 text-right">Thao tác</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {(bankAccsQuery.data ?? []).map((a) => (
                  <tr key={a.id} className="hover:bg-slate-50">
                    <td className="px-3 py-2 font-mono font-semibold text-slate-800">{a.account_code}</td>
                    <td className="px-3 py-2 font-medium text-slate-900">{a.bank_name}</td>
                    <td className="px-3 py-2 font-mono text-slate-700">{a.account_number}</td>
                    <td className="px-3 py-2 text-slate-600">{a.account_holder}</td>
                    <td className="px-3 py-2 text-center font-mono">{a.currency_code}</td>
                    <td className="px-3 py-2 text-center">
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                          a.is_active ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-500"
                        }`}
                      >
                        {a.is_active ? "Đang dùng" : "Tạm ngưng"}
                      </span>
                    </td>
                    <td className="px-3 py-2 text-right">
                      <button
                        type="button"
                        onClick={() => toggleBankMut.mutate(a)}
                        className="text-slate-600 hover:text-slate-900"
                      >
                        {a.is_active ? "Tắt" : "Bật"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <ConfirmModal config={confirmCfg} onClose={() => setConfirmCfg(null)} />
    </div>
  );
}
