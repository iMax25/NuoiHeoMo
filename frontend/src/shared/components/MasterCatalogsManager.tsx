import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Check,
  Edit3,
  Globe2,
  Package,
  Plus,
  Power,
  Search,
  Tag,
  UserMinus,
  UserPlus,
  Users,
  X,
} from "lucide-react";

import { ApiClientError, apiFetch } from "@/shared/api/client";
import { useAuth } from "@/shared/auth/AuthContext";
import { ConfirmModal, type ConfirmModalConfig } from "@/shared/components/ConfirmModal";
import {
  PaginationBar,
  TableScrollArea,
  useDefaultPageSize,
} from "@/shared/components/PaginationBar";
import { TabBar } from "@/shared/components/TabBar";
import type {
  BuyerSourceCatalog,
  BuyerTypeCatalog,
  Country,
  Department,
  MarketRegion,
  ProductGroup,
  SalesGroup,
  UserRole,
} from "@/shared/types/api";
import { ROLE_LABELS } from "@/shared/types/api";

interface BannerSetter {
  onNotify: (banner: { type: "ok" | "err"; text: string }) => void;
}

interface AdminUserRow {
  id: string;
  email: string;
  full_name: string;
  role: UserRole;
  department_id: string | null;
  group_id: string | null;
  is_active: boolean;
}

/* -------------------------------------------------------------------------- */
/* 1. Countries & Market Regions CRUD                                         */
/* -------------------------------------------------------------------------- */
export function GeoCatalogsManager({ onNotify }: BannerSetter) {
  const queryClient = useQueryClient();
  const pageSize = useDefaultPageSize();
  const [confirmCfg, setConfirmCfg] = useState<ConfirmModalConfig | null>(null);
  const [subTab, setSubTab] = useState<"countries" | "regions">("countries");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [regionPage, setRegionPage] = useState(1);

  // Market Region form
  const [regCode, setRegCode] = useState("");
  const [regName, setRegName] = useState("");
  const [regOrder, setRegOrder] = useState("10");
  const [editingRegId, setEditingRegId] = useState<string | null>(null);
  const [editRegName, setEditRegName] = useState("");
  const [editRegOrder, setEditRegOrder] = useState("0");

  // Country upsert form
  const [cCode, setCCode] = useState("");
  const [cName, setCName] = useState("");
  const [cRegionId, setCRegionId] = useState("");
  const [editingCountryCode, setEditingCountryCode] = useState<string | null>(null);

  const regionsQuery = useQuery({
    queryKey: ["catalogs", "market-regions"],
    queryFn: () => apiFetch<MarketRegion[]>("/catalogs/market-regions"),
  });
  const countriesQuery = useQuery({
    queryKey: ["catalogs", "countries"],
    queryFn: () => apiFetch<Country[]>("/catalogs/countries"),
  });

  const createRegionMut = useMutation({
    mutationFn: () =>
      apiFetch("/admin/market-regions", {
        method: "POST",
        body: JSON.stringify({
          code: regCode.trim().toUpperCase(),
          name: regName.trim(),
          display_order: Number(regOrder) || 0,
        }),
      }),
    onSuccess: () => {
      setRegCode("");
      setRegName("");
      onNotify({ type: "ok", text: "Đã thêm Khu vực thị trường mới." });
      void queryClient.invalidateQueries({ queryKey: ["catalogs"] });
    },
    onError: (e) =>
      onNotify({ type: "err", text: e instanceof ApiClientError ? e.message : "Lỗi thêm khu vực." }),
  });

  const updateRegionMut = useMutation({
    mutationFn: (payload: { id: string; name?: string; display_order?: number; is_active?: boolean }) =>
      apiFetch(`/admin/market-regions/${payload.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          name: payload.name,
          display_order: payload.display_order,
          is_active: payload.is_active,
        }),
      }),
    onSuccess: () => {
      setEditingRegId(null);
      onNotify({ type: "ok", text: "Đã cập nhật Khu vực thị trường." });
      void queryClient.invalidateQueries({ queryKey: ["catalogs"] });
    },
    onError: (e) =>
      onNotify({ type: "err", text: e instanceof ApiClientError ? e.message : "Lỗi cập nhật khu vực." }),
  });

  const upsertCountryMut = useMutation({
    mutationFn: (payload: {
      code: string;
      name: string;
      market_region_id: string;
      is_active: boolean;
    }) =>
      apiFetch("/admin/countries", {
        method: "PUT",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      setCCode("");
      setCName("");
      setEditingCountryCode(null);
      onNotify({
        type: "ok",
        text: "Đã lưu Quốc gia vào danh mục dùng chung.",
      });
      void queryClient.invalidateQueries({ queryKey: ["catalogs"] });
    },
    onError: (e) =>
      onNotify({ type: "err", text: e instanceof ApiClientError ? e.message : "Lỗi lưu quốc gia." }),
  });

  const regions = regionsQuery.data ?? [];
  const regionMap = new Map(regions.map((r) => [r.id, r]));
  const filteredCountries = (countriesQuery.data ?? []).filter((c) => {
    const q = search.trim().toLowerCase();
    if (!q) return true;
    return c.code.toLowerCase().includes(q) || c.name.toLowerCase().includes(q);
  });
  const totalPages = Math.max(1, Math.ceil(filteredCountries.length / pageSize));
  const safePage = Math.min(page, totalPages);
  const pagedCountries = filteredCountries.slice((safePage - 1) * pageSize, safePage * pageSize);

  const regionTotalPages = Math.max(1, Math.ceil(regions.length / pageSize));
  const safeRegionPage = Math.min(regionPage, regionTotalPages);
  const pagedRegions = regions.slice(
    (safeRegionPage - 1) * pageSize,
    safeRegionPage * pageSize
  );

  function handleCountrySubmit(e: FormEvent) {
    e.preventDefault();
    const targetRegionId = cRegionId || regions[0]?.id;
    if (!targetRegionId) return;
    const regionName = regionMap.get(targetRegionId)?.name ?? "—";
    setConfirmCfg({
      title: editingCountryCode
        ? `Xác nhận cập nhật Quốc gia (${editingCountryCode})`
        : "Xác nhận thêm Quốc gia mới",
      confirmLabel: editingCountryCode ? "Lưu thay đổi" : "Thêm Quốc gia",
      details: [
        { label: "Mã quốc gia (2 ký tự)", value: cCode.trim().toUpperCase() },
        { label: "Tên quốc gia", value: cName.trim() },
        { label: "Thị trường / Khu vực", value: regionName },
      ],
      onConfirm: () =>
        upsertCountryMut.mutateAsync({
          code: cCode.trim().toUpperCase(),
          name: cName.trim(),
          market_region_id: targetRegionId,
          is_active: true,
        }),
    });
  }

  return (
    <div className="space-y-2.5">
      <TabBar
        variant="segmented"
        activeId={subTab}
        onChange={setSubTab}
        items={[
          { id: "countries", label: "Quốc gia", count: countriesQuery.data?.length ?? 0 },
          { id: "regions", label: "Thị trường / Khu vực", count: regions.length },
        ]}
      />

      {subTab === "countries" && (
        <div className="space-y-4">
          <form
            onSubmit={handleCountrySubmit}
            className="bg-white rounded-xl border border-slate-200 p-3 space-y-2"
          >
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-1.5">
                <Globe2 className="h-4 w-4 text-brand-600" />
                {editingCountryCode
                  ? `Chỉnh sửa Quốc gia (${editingCountryCode})`
                  : "Thêm / Cập nhật Quốc gia (mã 2 ký tự)"}
              </h2>
              {editingCountryCode && (
                <button
                  type="button"
                  onClick={() => {
                    setEditingCountryCode(null);
                    setCCode("");
                    setCName("");
                  }}
                  className="text-xs text-slate-500 hover:text-slate-800"
                >
                  Hủy sửa
                </button>
              )}
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-4 gap-2">
              <input
                name="master_catalogs_manager_c_code_1"
                required
                maxLength={2}
                minLength={2}
                disabled={Boolean(editingCountryCode)}
                value={cCode}
                onChange={(e) => setCCode(e.target.value.toUpperCase())}
                placeholder={"Mã quốc gia (VD: SE)"}
                className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs uppercase disabled:bg-slate-100"
              />
              <input
                name="master_catalogs_manager_c_name_2"
                required
                value={cName}
                onChange={(e) => setCName(e.target.value)}
                placeholder="Tên quốc gia (VD: Thụy Điển)"
                className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
              />
              <select
                name="master_catalogs_manager_c_region_id_3"
                value={cRegionId || regions[0]?.id || ""}
                onChange={(e) => setCRegionId(e.target.value)}
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
              >
                {regions.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.name}
                  </option>
                ))}
              </select>
              <button
                type="submit"
                className="inline-flex items-center justify-center gap-1 rounded-lg bg-brand-600 hover:bg-brand-700 text-white px-3 py-1.5 text-xs font-medium"
              >
                <Plus className="h-3.5 w-3.5" />
                {editingCountryCode ? "Lưu thay đổi" : "Thêm Quốc gia"}
              </button>
            </div>
          </form>

          <div className="bg-white rounded-xl border border-slate-200 p-3 space-y-2">
            <div className="relative w-full sm:w-72">
              <Search className="h-3.5 w-3.5 text-slate-400 absolute left-3 top-2.5" />
              <input
                name="master_catalogs_manager_search_4"
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(1);
                }}
                placeholder="Tìm mã hoặc tên quốc gia..."
                className="w-full rounded-lg border border-slate-300 pl-8 pr-3 py-1.5 text-xs"
              />
            </div>

            <TableScrollArea maxHeightClassName="max-h-[calc(100vh-355px)]">
              <table className="w-full text-xs text-left">
                <thead className="sticky top-0 z-10 crm-thead">
                  <tr>
                    <th className="px-3 text-center w-16">Mã</th>
                    <th className="px-3 text-left">Tên quốc gia</th>
                    <th className="px-3 text-left">Thị trường</th>
                    <th className="px-3 text-center">Trạng thái</th>
                    <th className="px-3 text-right">Thao tác</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {pagedCountries.map((c) => (
                    <tr key={c.code} className="hover:bg-slate-50">
                      <td className="px-3 py-1.5 text-center font-mono font-semibold">{c.code}</td>
                      <td className="px-3 py-1.5 font-medium text-slate-800">{c.name}</td>
                      <td className="px-3 py-1.5 text-slate-700">
                        {regionMap.get(c.market_region_id)?.name ?? "—"}
                      </td>
                      <td className="px-3 py-1.5 text-center">
                        <span
                          className={`inline-block rounded-full px-2 py-0.5 text-[10px] font-medium ${
                            c.is_active
                              ? "bg-emerald-50 text-emerald-700"
                              : "bg-slate-100 text-slate-500"
                          }`}
                        >
                          {c.is_active ? "Đang dùng" : "Tạm ngưng"}
                        </span>
                      </td>
                      <td className="px-3 py-1.5 text-right space-x-2">
                        <button
                          type="button"
                          onClick={() => {
                            setEditingCountryCode(c.code);
                            setCCode(c.code);
                            setCName(c.name);
                            setCRegionId(c.market_region_id);
                          }}
                          className="text-brand-600 hover:underline font-medium"
                        >
                          Sửa
                        </button>
                        <button
                          type="button"
                          onClick={() =>
                            setConfirmCfg({
                              title: c.is_active
                                ? `Xác nhận tạm ngưng Quốc gia (${c.code})`
                                : `Xác nhận bật lại Quốc gia (${c.code})`,
                              variant: c.is_active ? "warning" : "primary",
                              confirmLabel: c.is_active ? "Tạm ngưng" : "Kích hoạt",
                              details: [
                                { label: "Quốc gia", value: `${c.code} — ${c.name}` },
                                { label: "Thị trường", value: regionMap.get(c.market_region_id)?.name ?? "—" },
                                { label: "Trạng thái mới", value: c.is_active ? "Tạm ngưng" : "Đang dùng" },
                              ],
                              onConfirm: () =>
                                upsertCountryMut.mutateAsync({
                                  code: c.code,
                                  name: c.name,
                                  market_region_id: c.market_region_id,
                                  is_active: !c.is_active,
                                }),
                            })
                          }
                          className="text-slate-600 hover:text-slate-900"
                        >
                          {c.is_active ? "Tắt" : "Bật"}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </TableScrollArea>

            <PaginationBar
              page={safePage}
              totalPages={totalPages}
              totalItems={filteredCountries.length}
              pageSize={pageSize}
              itemLabel="quốc gia"
              onPageChange={setPage}
            />
          </div>
        </div>
      )}

      {subTab === "regions" && (
        <div className="space-y-4">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              setConfirmCfg({
                title: "Xác nhận thêm Khu vực thị trường mới",
                confirmLabel: "Thêm Khu vực",
                details: [
                  { label: "Mã khu vực", value: regCode.trim().toUpperCase() },
                  { label: "Tên khu vực", value: regName.trim() },
                  { label: "Thứ tự hiển thị", value: String(Number(regOrder) || 0) },
                ],
                onConfirm: () => createRegionMut.mutateAsync(),
              });
            }}
            className="bg-white rounded-xl border border-slate-200 p-4 grid grid-cols-1 sm:grid-cols-4 gap-2"
          >
            <input
              name="master_catalogs_manager_reg_code_5"
              required
              value={regCode}
              onChange={(e) => setRegCode(e.target.value.toUpperCase())}
              placeholder="Mã khu vực (SOUTH_ASIA)"
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs uppercase"
            />
            <input
              name="master_catalogs_manager_reg_name_6"
              required
              value={regName}
              onChange={(e) => setRegName(e.target.value)}
              placeholder="Tên khu vực (South Asia)"
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
            />
            <input
              name="master_catalogs_manager_reg_order_7"
              type="number"
              value={regOrder}
              onChange={(e) => setRegOrder(e.target.value)}
              placeholder="Thứ tự"
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
            />
            <button
              type="submit"
              className="inline-flex items-center justify-center gap-1 rounded-lg bg-brand-600 hover:bg-brand-700 text-white px-3 py-1.5 text-xs font-medium"
            >
              <Plus className="h-3.5 w-3.5" />
              Thêm Khu vực
            </button>
          </form>

          <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
            <TableScrollArea maxHeightClassName="max-h-[calc(100vh-310px)]">
              <table className="w-full text-xs text-left">
                <thead className="sticky top-0 z-10 crm-thead">
                <tr>
                  <th className="px-3 text-left">Mã</th>
                  <th className="px-3 text-left">Tên khu vực</th>
                  <th className="px-3 text-right">Thứ tự</th>
                  <th className="px-3 text-center">Trạng thái</th>
                  <th className="px-3 text-right">Thao tác</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {pagedRegions.map((r) => (
                  <tr key={r.id}>
                    <td className="px-3 py-2 font-mono font-semibold">{r.code}</td>
                    <td className="px-3 py-2">
                      {editingRegId === r.id ? (
                        <input
                          name="master_catalogs_manager_edit_reg_name_8"
                          value={editRegName}
                          onChange={(e) => setEditRegName(e.target.value)}
                          className="rounded border border-slate-300 px-2 py-1 text-xs w-48"
                        />
                      ) : (
                        <span className="font-medium text-slate-800">{r.name}</span>
                      )}
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums">
                      {editingRegId === r.id ? (
                        <input
                          name="master_catalogs_manager_edit_reg_order_9"
                          type="number"
                          value={editRegOrder}
                          onChange={(e) => setEditRegOrder(e.target.value)}
                          className="rounded border border-slate-300 px-2 py-1 text-xs w-16 text-right"
                        />
                      ) : (
                        r.display_order
                      )}
                    </td>
                    <td className="px-3 py-2 text-center">
                      <span
                        className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                          r.is_active ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-500"
                        }`}
                      >
                        {r.is_active ? "Đang dùng" : "Tạm ngưng"}
                      </span>
                    </td>
                    <td className="px-3 py-2 text-right space-x-2">
                      {editingRegId === r.id ? (
                        <>
                          <button
                            type="button"
                            onClick={() =>
                              setConfirmCfg({
                                title: "Xác nhận cập nhật Khu vực thị trường",
                                confirmLabel: "Lưu thay đổi",
                                details: [
                                  { label: "Mã khu vực", value: r.code },
                                  { label: "Tên mới", value: editRegName.trim() },
                                  { label: "Thứ tự mới", value: String(Number(editRegOrder) || 0) },
                                ],
                                onConfirm: () =>
                                  updateRegionMut.mutateAsync({
                                    id: r.id,
                                    name: editRegName,
                                    display_order: Number(editRegOrder) || 0,
                                  }),
                              })
                            }
                            className="text-emerald-700 font-semibold"
                          >
                            Lưu
                          </button>
                          <button
                            type="button"
                            onClick={() => setEditingRegId(null)}
                            className="text-slate-500"
                          >
                            Hủy
                          </button>
                        </>
                      ) : (
                        <>
                          <button
                            type="button"
                            onClick={() => {
                              setEditingRegId(r.id);
                              setEditRegName(r.name);
                              setEditRegOrder(String(r.display_order));
                            }}
                            className="text-brand-600 hover:underline font-medium"
                          >
                            Sửa
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              setConfirmCfg({
                                title: r.is_active ? "Xác nhận tạm ngưng Khu vực" : "Xác nhận bật lại Khu vực",
                                variant: r.is_active ? "warning" : "primary",
                                confirmLabel: r.is_active ? "Tạm ngưng" : "Kích hoạt",
                                details: [
                                  { label: "Khu vực", value: `${r.code} — ${r.name}` },
                                  { label: "Trạng thái mới", value: r.is_active ? "Tạm ngưng" : "Đang dùng" },
                                ],
                                onConfirm: () =>
                                  updateRegionMut.mutateAsync({ id: r.id, is_active: !r.is_active }),
                              })
                            }
                            className="text-slate-600"
                          >
                            {r.is_active ? "Tắt" : "Bật"}
                          </button>
                        </>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
              </table>
            </TableScrollArea>
            <div className="px-4 pb-3">
              <PaginationBar
                page={safeRegionPage}
                totalPages={regionTotalPages}
                totalItems={regions.length}
                pageSize={pageSize}
                itemLabel="khu vực"
                onPageChange={setRegionPage}
              />
            </div>
          </div>
        </div>
      )}
      <ConfirmModal config={confirmCfg} onClose={() => setConfirmCfg(null)} />
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* 2. Buyer Master Catalogs CRUD (Sources, Types, Product Interests)          */
/* -------------------------------------------------------------------------- */
export function BuyerMasterCatalogsManager({ onNotify }: BannerSetter) {
  const queryClient = useQueryClient();
  const pageSize = useDefaultPageSize();
  const [confirmCfg, setConfirmCfg] = useState<ConfirmModalConfig | null>(null);
  const [subTab, setSubTab] = useState<"sources" | "types" | "products">("sources");
  const [masterPage, setMasterPage] = useState(1);

  // Shared create inputs
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [order, setOrder] = useState("10");
  const [reqOther, setReqOther] = useState(false);

  // Inline edit state
  const [editKey, setEditKey] = useState<string | null>(null);
  const [editName, setEditName] = useState("");
  const [editOrder, setEditOrder] = useState("0");
  const [editReqOther, setEditReqOther] = useState(false);

  const sourcesQuery = useQuery({
    queryKey: ["catalogs", "buyer-sources"],
    queryFn: () => apiFetch<BuyerSourceCatalog[]>("/catalogs/buyer-sources"),
  });
  const typesQuery = useQuery({
    queryKey: ["catalogs", "buyer-types"],
    queryFn: () => apiFetch<BuyerTypeCatalog[]>("/catalogs/buyer-types"),
  });
  const productsQuery = useQuery({
    queryKey: ["catalogs", "product-groups"],
    queryFn: () => apiFetch<ProductGroup[]>("/catalogs/product-groups"),
  });

  const createMut = useMutation({
    mutationFn: () => {
      if (subTab === "sources") {
        return apiFetch("/admin/buyer-sources", {
          method: "POST",
          body: JSON.stringify({
            code,
            name,
            requires_other_detail: reqOther,
            display_order: Number(order) || 0,
          }),
        });
      }
      if (subTab === "types") {
        return apiFetch("/admin/buyer-types", {
          method: "POST",
          body: JSON.stringify({
            code,
            name,
            requires_other_detail: reqOther,
            display_order: Number(order) || 0,
          }),
        });
      }
      return apiFetch("/admin/product-groups", {
        method: "POST",
        body: JSON.stringify({
          code,
          name,
          display_order: Number(order) || 0,
        }),
      });
    },
    onSuccess: () => {
      setCode("");
      setName("");
      setReqOther(false);
      onNotify({
        type: "ok",
        text: "Đã thêm mục danh mục dùng chung mới.",
      });
      void queryClient.invalidateQueries({ queryKey: ["catalogs"] });
    },
    onError: (e) =>
      onNotify({ type: "err", text: e instanceof ApiClientError ? e.message : "Thêm danh mục thất bại." }),
  });

  const updateMut = useMutation({
    mutationFn: (payload: {
      key: string;
      name?: string;
      display_order?: number;
      requires_other_detail?: boolean;
      is_active?: boolean;
    }) => {
      const path =
        subTab === "sources"
          ? `/admin/buyer-sources/${payload.key}`
          : subTab === "types"
            ? `/admin/buyer-types/${payload.key}`
            : `/admin/product-groups/${payload.key}`;
      return apiFetch(path, {
        method: "PATCH",
        body: JSON.stringify({
          name: payload.name,
          display_order: payload.display_order,
          requires_other_detail: subTab === "products" ? undefined : payload.requires_other_detail,
          is_active: payload.is_active,
        }),
      });
    },
    onSuccess: () => {
      setEditKey(null);
      onNotify({
        type: "ok",
        text: "Đã cập nhật danh mục dùng chung.",
      });
      void queryClient.invalidateQueries({ queryKey: ["catalogs"] });
    },
    onError: (e) =>
      onNotify({ type: "err", text: e instanceof ApiClientError ? e.message : "Cập nhật thất bại." }),
  });

  const rows =
    subTab === "sources"
      ? (sourcesQuery.data ?? []).map((s) => ({
          key: s.code,
          code: s.code,
          name: s.name,
          order: s.display_order,
          reqOther: s.requires_other_detail,
          isActive: s.is_active,
        }))
      : subTab === "types"
        ? (typesQuery.data ?? []).map((t) => ({
            key: t.code,
            code: t.code,
            name: t.name,
            order: t.display_order,
            reqOther: t.requires_other_detail,
            isActive: t.is_active,
          }))
        : (productsQuery.data ?? []).map((p) => ({
            key: p.id,
            code: p.code,
            name: p.name,
            order: p.display_order,
            reqOther: false,
            isActive: p.is_active,
          }));

  const titleLabel =
    subTab === "sources"
      ? "Nguồn khách hàng"
      : subTab === "types"
        ? "Loại khách hàng"
        : "Nhóm sản phẩm quan tâm";

  return (
    <div className="space-y-2.5">
      <TabBar
        variant="segmented"
        activeId={subTab}
        onChange={(next) => {
          setSubTab(next);
          setEditKey(null);
          setMasterPage(1);
        }}
        items={[
          {
            id: "sources",
            label: "Nguồn khách hàng",
            icon: Tag,
            count: sourcesQuery.data?.length ?? 0,
          },
          {
            id: "types",
            label: "Loại khách hàng",
            icon: Tag,
            count: typesQuery.data?.length ?? 0,
          },
          {
            id: "products",
            label: "Sản phẩm quan tâm",
            icon: Package,
            count: productsQuery.data?.length ?? 0,
          },
        ]}
      />

      <form
        onSubmit={(e) => {
          e.preventDefault();
          const details = [
            { label: "Danh mục", value: titleLabel },
            { label: "Mã", value: code.trim() },
            { label: "Tên hiển thị", value: name.trim() },
            { label: "Thứ tự", value: String(Number(order) || 0) },
          ];
          if (subTab !== "products") {
            details.push({ label: "Bắt buộc ghi rõ", value: reqOther ? "Có" : "Không" });
          }
          setConfirmCfg({
            title: `Xác nhận thêm mới — ${titleLabel}`,
            confirmLabel: "Thêm mới",
            details,
            onConfirm: () => createMut.mutateAsync(),
          });
        }}
        className="bg-white rounded-xl border border-slate-200 p-4 space-y-2.5"
      >
        <h2 className="text-sm font-semibold text-slate-900">Thêm mới — {titleLabel}</h2>
        <div className="grid grid-cols-1 sm:grid-cols-5 gap-2 items-center">
          <input
            name="master_catalogs_manager_code_10"
            required
            value={code}
            onChange={(e) => setCode(e.target.value.toLowerCase().replace(/\s+/g, "_"))}
            placeholder="Mã (vd: linkedin_b2b)"
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-mono"
          />
          <input
            name="master_catalogs_manager_name_11"
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Tên hiển thị *"
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
          />
          <input
            name="master_catalogs_manager_order_12"
            type="number"
            value={order}
            onChange={(e) => setOrder(e.target.value)}
            placeholder="Thứ tự"
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
          />
          {subTab !== "products" ? (
            <label className="inline-flex items-center gap-1.5 text-xs text-slate-700 px-1">
              <input
                name="master_catalogs_manager_req_other_13"
                type="checkbox"
                checked={reqOther}
                onChange={(e) => setReqOther(e.target.checked)}
              />
              Bắt buộc ghi rõ chi tiết
            </label>
          ) : (
            <span className="text-[11px] text-slate-400">
              {"Hiển thị trong biểu mẫu & bộ lọc"}
            </span>
          )}
          <button
            type="submit"
            className="inline-flex items-center justify-center gap-1 rounded-lg bg-brand-600 hover:bg-brand-700 text-white px-3 py-1.5 text-xs font-medium"
          >
            <Plus className="h-3.5 w-3.5" />
            Thêm mới
          </button>
        </div>
      </form>

      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        <TableScrollArea maxHeightClassName="max-h-[calc(100vh-320px)]">
          <table className="w-full text-xs text-left">
            <thead className="sticky top-0 z-10 crm-thead">
              <tr>
                <th className="px-3 text-left">Mã</th>
                <th className="px-3 text-left">Tên hiển thị</th>
                <th className="px-3 text-right">Thứ tự</th>
                {subTab !== "products" && <th className="px-3 text-center">Yêu cầu ghi rõ</th>}
                <th className="px-3 text-center">Trạng thái</th>
                <th className="px-3 text-right">Thao tác</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {rows
                .slice(
                  (Math.min(masterPage, Math.max(1, Math.ceil(rows.length / pageSize))) - 1) *
                    pageSize,
                  Math.min(masterPage, Math.max(1, Math.ceil(rows.length / pageSize))) * pageSize
                )
                .map((r) => (
              <tr key={r.key} className="hover:bg-slate-50">
                <td className="px-3 py-2 font-mono font-semibold text-slate-700">{r.code}</td>
                <td className="px-3 py-2">
                  {editKey === r.key ? (
                    <input
                      name="master_catalogs_manager_edit_name_14"
                      value={editName}
                      onChange={(e) => setEditName(e.target.value)}
                      className="rounded border border-slate-300 px-2 py-1 text-xs w-52"
                    />
                  ) : (
                    <span className="font-medium text-slate-900">{r.name}</span>
                  )}
                </td>
                <td className="px-3 py-2 text-right tabular-nums">
                  {editKey === r.key ? (
                    <input
                      name="master_catalogs_manager_edit_order_15"
                      type="number"
                      value={editOrder}
                      onChange={(e) => setEditOrder(e.target.value)}
                      className="rounded border border-slate-300 px-2 py-1 text-xs w-16 text-right"
                    />
                  ) : (
                    r.order
                  )}
                </td>
                {subTab !== "products" && (
                  <td className="px-3 py-2 text-center">
                    {editKey === r.key ? (
                      <input
                        name="master_catalogs_manager_edit_req_other_16"
                        type="checkbox"
                        checked={editReqOther}
                        onChange={(e) => setEditReqOther(e.target.checked)}
                      />
                    ) : r.reqOther ? (
                      <span className="text-amber-700 font-medium">Có (bắt buộc)</span>
                    ) : (
                      <span className="text-slate-400">Không</span>
                    )}
                  </td>
                )}
                <td className="px-3 py-2 text-center">
                  <span
                    className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                      r.isActive ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-500"
                    }`}
                  >
                    {r.isActive ? "Đang dùng" : "Tạm ngưng"}
                  </span>
                </td>
                <td className="px-3 py-2 text-right space-x-2">
                  {editKey === r.key ? (
                    <>
                      <button
                        type="button"
                        onClick={() =>
                          setConfirmCfg({
                            title: `Xác nhận sửa — ${titleLabel}`,
                            confirmLabel: "Lưu thay đổi",
                            details: [
                              { label: "Mã", value: r.code },
                              { label: "Tên cũ", value: r.name },
                              { label: "Tên mới", value: editName.trim() },
                              { label: "Thứ tự mới", value: String(Number(editOrder) || 0) },
                              ...(subTab !== "products"
                                ? [{ label: "Bắt buộc ghi rõ", value: editReqOther ? "Có" : "Không" }]
                                : []),
                            ],
                            onConfirm: () =>
                              updateMut.mutateAsync({
                                key: r.key,
                                name: editName,
                                display_order: Number(editOrder) || 0,
                                requires_other_detail: editReqOther,
                              }),
                          })
                        }
                        className="inline-flex items-center gap-0.5 text-emerald-700 font-semibold"
                      >
                        <Check className="h-3.5 w-3.5" />
                        Lưu
                      </button>
                      <button
                        type="button"
                        onClick={() => setEditKey(null)}
                        className="inline-flex items-center gap-0.5 text-slate-500"
                      >
                        <X className="h-3.5 w-3.5" />
                        Hủy
                      </button>
                    </>
                  ) : (
                    <>
                      <button
                        type="button"
                        onClick={() => {
                          setEditKey(r.key);
                          setEditName(r.name);
                          setEditOrder(String(r.order));
                          setEditReqOther(r.reqOther);
                        }}
                        className="inline-flex items-center gap-0.5 text-brand-600 hover:underline font-medium"
                      >
                        <Edit3 className="h-3 w-3" />
                        Sửa
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          setConfirmCfg({
                            title: r.isActive ? `Xác nhận tạm ngưng (${r.code})` : `Xác nhận bật lại (${r.code})`,
                            description: r.isActive
                              ? "Mục đã tạm ngưng sẽ ẩn khỏi biểu mẫu tạo mới nhưng vẫn bảo toàn lịch sử trên các khách hàng cũ."
                              : undefined,
                            variant: r.isActive ? "warning" : "primary",
                            confirmLabel: r.isActive ? "Tạm ngưng" : "Kích hoạt",
                            details: [
                              { label: "Danh mục", value: titleLabel },
                              { label: "Mục", value: `${r.code} — ${r.name}` },
                              { label: "Trạng thái mới", value: r.isActive ? "Tạm ngưng" : "Đang dùng" },
                            ],
                            onConfirm: () => updateMut.mutateAsync({ key: r.key, is_active: !r.isActive }),
                          })
                        }
                        className="inline-flex items-center gap-0.5 text-slate-600 hover:text-slate-900"
                      >
                        <Power className="h-3 w-3" />
                        {r.isActive ? "Tắt" : "Bật"}
                      </button>
                    </>
                  )}
                </td>
              </tr>
            ))}
            </tbody>
          </table>
        </TableScrollArea>
        <div className="px-4 pb-3">
          <PaginationBar
            page={masterPage}
            totalPages={Math.max(1, Math.ceil(rows.length / pageSize))}
            totalItems={rows.length}
            pageSize={pageSize}
            itemLabel="danh mục"
            onPageChange={setMasterPage}
          />
        </div>
      </div>
      <ConfirmModal config={confirmCfg} onClose={() => setConfirmCfg(null)} />
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* 3. Users & HR Lifecycle Manager (Create / Lock / Offboard / Transfer Dept) */
/* -------------------------------------------------------------------------- */
export function UsersHrManager({
  groups,
  departments,
  onNotify,
}: BannerSetter & { groups: SalesGroup[]; departments: Department[] }) {
  const { user: currentUser } = useAuth();
  const queryClient = useQueryClient();
  const pageSize = useDefaultPageSize();
  const [confirmCfg, setConfirmCfg] = useState<ConfirmModalConfig | null>(null);
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);

  // Create user inputs
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [role, setRole] = useState<UserRole>("sales_rep");
  const [groupId, setGroupId] = useState("");
  const [deptId, setDeptId] = useState("");
  const [password, setPassword] = useState("");

  const canManageAllRoles = Boolean(
    currentUser &&
      (currentUser.role === "director" ||
        currentUser.role === "it_admin" ||
        currentUser.has_director_authority)
  );
  const creatableRoles: [UserRole, string][] = (
    Object.entries(ROLE_LABELS) as [UserRole, string][]
  ).filter(([k]) =>
    canManageAllRoles ? true : k !== "director" && k !== "director_assistant" && k !== "it_admin"
  );

  // Transfer & Manager Handover inline panels
  const [transferUserId, setTransferUserId] = useState<string | null>(null);
  const [targetDeptId, setTargetDeptId] = useState("");
  const [hrReason, setHrReason] = useState("");
  const [transferSuccessorId, setTransferSuccessorId] = useState("");
  const [transferEmergency, setTransferEmergency] = useState(false);

  const [offboardManagerUser, setOffboardManagerUser] = useState<AdminUserRow | null>(null);
  const [offboardSuccessorId, setOffboardSuccessorId] = useState("");
  const [offboardEmergency, setOffboardEmergency] = useState(false);
  const [offboardReason, setOffboardReason] = useState("");

  const usersQuery = useQuery({
    queryKey: ["admin", "users"],
    queryFn: () => apiFetch<AdminUserRow[]>("/users"),
  });

  const createUserMut = useMutation({
    mutationFn: () =>
      apiFetch("/users", {
        method: "POST",
        body: JSON.stringify({
          email: email.trim(),
          full_name: fullName.trim(),
          role,
          group_id:
            role === "group_manager" || role === "dept_manager" || role === "sales_rep"
              ? groupId || groups[0]?.id || null
              : null,
          department_id:
            role === "dept_manager" || role === "sales_rep"
              ? deptId || departments[0]?.id || null
              : null,
          password: password || null,
        }),
      }),
    onSuccess: () => {
      setEmail("");
      setFullName("");
      onNotify({ type: "ok", text: "Đã tạo tài khoản người dùng mới." });
      void queryClient.invalidateQueries({ queryKey: ["admin", "users"] });
    },
    onError: (e) =>
      onNotify({ type: "err", text: e instanceof ApiClientError ? e.message : "Lỗi tạo tài khoản." }),
  });

  const offboardMut = useMutation({
    mutationFn: ({
      user,
      reason,
      successor_user_id,
      force_emergency_without_handover,
    }: {
      user: AdminUserRow;
      reason: string;
      successor_user_id?: string | null;
      force_emergency_without_handover?: boolean;
    }) =>
      apiFetch(`/users/${user.id}/offboard`, {
        method: "POST",
        body: JSON.stringify({
          reason,
          successor_user_id: successor_user_id || null,
          force_emergency_without_handover: Boolean(force_emergency_without_handover),
        }),
      }),
    onSuccess: () => {
      setOffboardManagerUser(null);
      setOffboardSuccessorId("");
      setOffboardEmergency(false);
      setOffboardReason("");
      onNotify({
        type: "ok",
        text: "Đã khóa tài khoản nhân sự nghỉ việc và bàn giao / chuyển trạng thái hồ sơ đúng quy định.",
      });
      void queryClient.invalidateQueries({ queryKey: ["admin", "users"] });
    },
    onError: (e) =>
      onNotify({ type: "err", text: e instanceof ApiClientError ? e.message : "Lỗi xử lý nghỉ việc." }),
  });

  const transferMut = useMutation({
    mutationFn: () =>
      apiFetch(`/users/${transferUserId}/transfer-department`, {
        method: "POST",
        body: JSON.stringify({
          new_department_id: targetDeptId,
          reason: hrReason || "Điều chuyển nhân sự giữa các phòng theo quyết định công ty",
          successor_user_id: transferSuccessorId || null,
          force_emergency_without_handover: transferEmergency,
        }),
      }),
    onSuccess: () => {
      setTransferUserId(null);
      setHrReason("");
      setTransferSuccessorId("");
      setTransferEmergency(false);
      onNotify({
        type: "ok",
        text: "Đã chuyển phòng nhân sự; toàn bộ hồ sơ khách hàng & cơ hội tại phòng cũ đã được bảo toàn.",
      });
      void queryClient.invalidateQueries({ queryKey: ["admin", "users"] });
    },
    onError: (e) =>
      onNotify({ type: "err", text: e instanceof ApiClientError ? e.message : "Lỗi chuyển phòng." }),
  });

  const deptMap = new Map(departments.map((d) => [d.id, d.code]));
  const groupMap = new Map(groups.map((g) => [g.id, g.name]));
  const filtered = (usersQuery.data ?? []).filter((u) => {
    const q = search.trim().toLowerCase();
    if (!q) return true;
    return u.email.toLowerCase().includes(q) || u.full_name.toLowerCase().includes(q);
  });
  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const safePage = Math.min(page, totalPages);
  const paged = filtered.slice((safePage - 1) * pageSize, safePage * pageSize);

  return (
    <div className="space-y-2.5">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          const chosenDept = departments.find((d) => d.id === (deptId || departments[0]?.id));
          setConfirmCfg({
            title: "Xác nhận tạo tài khoản nhân sự mới",
            confirmLabel: "Tạo tài khoản",
            details: [
              { label: "Họ và tên", value: fullName.trim() },
              { label: "Thư điện tử công ty", value: email.trim() },
              { label: "Vai trò", value: ROLE_LABELS[role] ?? role },
              {
                label: "Phòng kinh doanh",
                value:
                  role === "sales_rep" || role === "dept_manager"
                    ? (chosenDept ? `${chosenDept.code} — ${chosenDept.name}` : "—")
                    : "Không gắn phòng",
              },
            ],
            onConfirm: () => createUserMut.mutateAsync(),
          });
        }}
        className="bg-white rounded-xl border border-slate-200 p-4 space-y-2.5"
      >
        <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-1.5">
          <UserPlus className="h-4 w-4 text-brand-600" />
          {"Tạo tài khoản nhân sự mới (hỗ trợ cấp lại thư điện tử vị trí sau khi nghỉ việc)"}
        </h2>
        <div className="grid grid-cols-1 sm:grid-cols-6 gap-2">
          <input
            id="admin-create-user-email"
            name="email"
            autoComplete="email"
            required
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder={"Thư điện tử công ty *"}
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
          />
          <input
            id="admin-create-user-fullname"
            name="full_name"
            autoComplete="name"
            required
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            placeholder={"Họ và tên *"}
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
          />
          <select
            id="admin-create-user-role"
            name="role"
            aria-label="Vai trò người dùng"
            value={role}
            onChange={(e) => setRole(e.target.value as UserRole)}
            className="rounded-lg border border-slate-300 px-2 py-1.5 text-xs bg-white"
          >
            {creatableRoles.map(([k, label]) => (
              <option key={k} value={k}>
                {label}
              </option>
            ))}
          </select>
          {role === "group_manager" ? (
            <select
              id="admin-create-user-group"
              name="group_id"
              aria-label="Nhóm kinh doanh"
              value={groupId || groups[0]?.id || ""}
              onChange={(e) => setGroupId(e.target.value)}
              className="rounded-lg border border-slate-300 px-2 py-1.5 text-xs bg-white"
            >
              {groups.map((g) => (
                <option key={g.id} value={g.id}>
                  {g.name}
                </option>
              ))}
            </select>
          ) : (
            <select
              id="admin-create-user-dept"
              name="department_id"
              aria-label="Phòng kinh doanh"
              value={deptId || departments[0]?.id || ""}
              disabled={role !== "sales_rep" && role !== "dept_manager"}
              onChange={(e) => {
                const d = departments.find((x) => x.id === e.target.value);
                setDeptId(e.target.value);
                if (d) setGroupId(d.group_id);
              }}
              className="rounded-lg border border-slate-300 px-2 py-1.5 text-xs bg-white disabled:bg-slate-100"
            >
              {departments.map((d) => (
                <option key={d.id} value={d.id}>
                  {"Phòng"} {d.code}
                </option>
              ))}
            </select>
          )}
          <input
            id="admin-create-user-password"
            name="password"
            type="password"
            autoComplete="new-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder={"Mật khẩu (tùy chọn)"}
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
          />
          <button
            type="submit"
            className="inline-flex items-center justify-center gap-1 rounded-lg bg-brand-600 hover:bg-brand-700 text-white px-3 py-1.5 text-xs font-medium"
          >
            <Plus className="h-3.5 w-3.5" />
            {"Tạo tài khoản"}
          </button>
        </div>
      </form>

      {transferUserId && (() => {
        const targetUser = (usersQuery.data ?? []).find((u) => u.id === transferUserId);
        const isMgr = targetUser?.role === "dept_manager" || targetUser?.role === "group_manager";
        const successorCandidates = (usersQuery.data ?? []).filter(
          (cand) => cand.is_active && cand.id !== transferUserId
        );
        return (
          <div className="bg-amber-50 border border-amber-200 rounded-xl p-3 space-y-2 text-xs">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-semibold text-amber-900">
                Chuyển phòng nhân sự ({targetUser?.full_name}):
              </span>
              <select
                name="master_catalogs_manager_target_dept_id_17"
                value={targetDeptId || departments[0]?.id || ""}
                onChange={(e) => setTargetDeptId(e.target.value)}
                className="rounded border border-amber-300 bg-white px-2 py-1"
              >
                {departments.map((d) => (
                  <option key={d.id} value={d.id}>
                    Sang phòng {d.code}
                  </option>
                ))}
              </select>
              <input
                name="master_catalogs_manager_hr_reason_18"
                value={hrReason}
                onChange={(e) => setHrReason(e.target.value)}
                placeholder="Lý do điều chuyển..."
                className="rounded border border-amber-300 bg-white px-2.5 py-1 flex-1 min-w-[180px]"
              />
            </div>
            {isMgr && (
              <div className="flex flex-wrap items-center gap-3 pt-1 border-t border-amber-200/70">
                <span className="font-medium text-amber-900">
                  Bàn giao quyền quản lý (bắt buộc cho Trưởng phòng / Trưởng nhóm):
                </span>
                <select
                  value={transferSuccessorId}
                  disabled={transferEmergency}
                  onChange={(e) => setTransferSuccessorId(e.target.value)}
                  className="rounded border border-amber-300 bg-white px-2 py-1 disabled:bg-slate-100"
                >
                  <option value="">-- Chọn người kế nhiệm bàn giao --</option>
                  {successorCandidates.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.full_name} ({ROLE_LABELS[c.role] ?? c.role})
                    </option>
                  ))}
                </select>
                <label className="inline-flex items-center gap-1.5 text-amber-900">
                  <input
                    type="checkbox"
                    checked={transferEmergency}
                    onChange={(e) => setTransferEmergency(e.target.checked)}
                  />
                  Trường hợp đột xuất (chưa có người kế nhiệm — chuyển Chờ phân công lại)
                </label>
              </div>
            )}
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => {
                  const destDept = departments.find((d) => d.id === (targetDeptId || departments[0]?.id));
                  setConfirmCfg({
                    title: "Xác nhận điều chuyển nhân sự sang phòng khác",
                    description:
                      "Toàn bộ khách hàng của nhân sự này vẫn giữ nguyên tại phòng cũ (bàn giao cho người kế nhiệm hoặc ở trạng thái Chờ phân công lại).",
                    variant: "warning",
                    confirmLabel: "Xác nhận chuyển phòng",
                    details: [
                      { label: "Nhân sự", value: targetUser ? `${targetUser.full_name} (${targetUser.email})` : "—" },
                      { label: "Phòng hiện tại", value: targetUser?.department_id ? (deptMap.get(targetUser.department_id) ?? "—") : "—" },
                      { label: "Phòng chuyển đến", value: destDept ? `${destDept.code} — ${destDept.name}` : "—" },
                      { label: "Lý do", value: hrReason.trim() || "Điều chuyển nhân sự giữa các phòng" },
                    ],
                    onConfirm: () => transferMut.mutateAsync(),
                  });
                }}
                className="rounded bg-amber-600 text-white px-3 py-1 font-medium"
              >
                Xác nhận chuyển
              </button>
              <button
                type="button"
                onClick={() => {
                  setTransferUserId(null);
                  setTransferSuccessorId("");
                  setTransferEmergency(false);
                }}
                className="text-slate-600 px-2 py-1"
              >
                Hủy
              </button>
            </div>
          </div>
        );
      })()}

      {offboardManagerUser && (
        <div className="bg-red-50 border border-red-200 rounded-xl p-3 space-y-2 text-xs">
          <p className="font-semibold text-red-900">
            Bàn giao quản lý & Khóa tài khoản: {offboardManagerUser.full_name} (
            {ROLE_LABELS[offboardManagerUser.role] ?? offboardManagerUser.role})
          </p>
          <p className="text-red-800">
            Trưởng phòng / Trưởng nhóm bắt buộc bàn giao Buyer và đầu mối quản lý cho người kế nhiệm trước khi khóa tài khoản (trừ trường hợp đột xuất).
          </p>
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={offboardSuccessorId}
              disabled={offboardEmergency}
              onChange={(e) => setOffboardSuccessorId(e.target.value)}
              className="rounded border border-red-300 bg-white px-2 py-1 disabled:bg-slate-100"
            >
              <option value="">-- Chọn người kế nhiệm bàn giao --</option>
              {(usersQuery.data ?? [])
                .filter((c) => c.is_active && c.id !== offboardManagerUser.id)
                .map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.full_name} ({ROLE_LABELS[c.role] ?? c.role})
                  </option>
                ))}
            </select>
            <input
              value={offboardReason}
              onChange={(e) => setOffboardReason(e.target.value)}
              placeholder="Lý do khóa tài khoản / nghỉ việc (bắt buộc) *"
              className="rounded border border-red-300 bg-white px-2.5 py-1 flex-1 min-w-[200px]"
            />
          </div>
          <label className="inline-flex items-center gap-1.5 text-red-900">
            <input
              type="checkbox"
              checked={offboardEmergency}
              onChange={(e) => setOffboardEmergency(e.target.checked)}
            />
            Trường hợp đột xuất (khóa ngay không cần người kế nhiệm, chuyển Chờ phân công lại & cảnh báo cấp trên)
          </label>
          <div className="flex items-center gap-2 pt-1">
            <button
              type="button"
              disabled={
                offboardMut.isPending ||
                offboardReason.trim().length < 3 ||
                (!offboardSuccessorId && !offboardEmergency)
              }
              onClick={() =>
                offboardMut.mutate({
                  user: offboardManagerUser,
                  reason: offboardReason.trim(),
                  successor_user_id: offboardEmergency ? null : offboardSuccessorId || null,
                  force_emergency_without_handover: offboardEmergency,
                })
              }
              className="rounded bg-red-600 hover:bg-red-700 disabled:opacity-50 text-white px-3 py-1 font-medium"
            >
              Xác nhận bàn giao & Khóa
            </button>
            <button
              type="button"
              onClick={() => {
                setOffboardManagerUser(null);
                setOffboardSuccessorId("");
                setOffboardEmergency(false);
                setOffboardReason("");
              }}
              className="text-slate-600 px-2 py-1"
            >
              Hủy
            </button>
          </div>
        </div>
      )}

      <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="relative w-full sm:w-72">
            <Search className="h-3.5 w-3.5 text-slate-400 absolute left-3 top-2.5" />
            <input
              name="master_catalogs_manager_search_19"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              placeholder={"Tìm thư điện tử hoặc họ tên..."}
              className="w-full rounded-lg border border-slate-300 pl-8 pr-3 py-1.5 text-xs"
            />
          </div>
          <div className="flex items-center gap-1.5 text-xs text-slate-500">
            <Users className="h-3.5 w-3.5" />
            <span>
              {filtered.length} {"tài khoản"}
            </span>
          </div>
        </div>

        {usersQuery.isError && (
          <div className="rounded-lg bg-red-50 border border-red-200 px-3 py-2 text-xs text-red-700">
            {usersQuery.error instanceof ApiClientError
              ? usersQuery.error.message
              : "Không thể tải danh sách tài khoản. Vui lòng thử lại hoặc đăng nhập lại."}
          </div>
        )}

        <TableScrollArea maxHeightClassName="max-h-[calc(100vh-345px)]">
          <table className="w-full text-xs text-left">
            <thead className="sticky top-0 z-10 crm-thead">
              <tr>
                <th className="px-3 py-2">{"Họ tên"}</th>
                <th className="px-3 py-2">{"Thư điện tử"}</th>
                <th className="px-3 py-2">{"Vai trò"}</th>
                <th className="px-3 py-2">{"Nhóm"}</th>
                <th className="px-3 py-2">{"Phòng"}</th>
                <th className="px-3 py-2">{"Trạng thái"}</th>
                <th className="px-3 py-2 text-right">{"Thao tác quản trị"}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {usersQuery.isLoading ? (
                <tr>
                  <td colSpan={7} className="px-3 py-6 text-center text-slate-500">
                    Đang tải danh sách tài khoản...
                  </td>
                </tr>
              ) : paged.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-3 py-6 text-center text-slate-400">
                    {usersQuery.isError
                      ? "Không tải được danh sách tài khoản."
                      : "Không tìm thấy tài khoản nào phù hợp."}
                  </td>
                </tr>
              ) : (
                paged.map((u) => (
                <tr key={u.id} className="hover:bg-slate-50">
                  <td className="px-3 py-1.5 font-medium text-slate-900">{u.full_name}</td>
                  <td className="px-3 py-1.5 font-mono text-slate-600">{u.email}</td>
                  <td className="px-3 py-1.5">{ROLE_LABELS[u.role] ?? u.role}</td>
                  <td className="px-3 py-1.5">{u.group_id ? groupMap.get(u.group_id) ?? "—" : "—"}</td>
                  <td className="px-3 py-1.5">{u.department_id ? deptMap.get(u.department_id) ?? "—" : "—"}</td>
                  <td className="px-3 py-1.5">
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                        u.is_active ? "bg-emerald-50 text-emerald-700" : "bg-red-50 text-red-700"
                      }`}
                    >
                      {u.is_active ? "Hoạt động" : "Đã khóa"}
                    </span>
                  </td>
                  <td className="px-3 py-1.5 text-right space-x-2">
                    {u.is_active && (u.role === "sales_rep" || u.role === "dept_manager") && (
                      <button
                        type="button"
                        onClick={() => {
                          setTransferUserId(u.id);
                          setTargetDeptId(departments[0]?.id ?? "");
                        }}
                        className="text-brand-600 hover:underline font-medium"
                      >
                        {"Chuyển phòng"}
                      </button>
                    )}
                    {u.is_active &&
                      u.id !== currentUser?.user_id &&
                      (canManageAllRoles ||
                        (u.role !== "director" &&
                          u.role !== "director_assistant" &&
                          u.role !== "it_admin")) && (
                      <button
                        type="button"
                        onClick={() => {
                          if (u.role === "dept_manager" || u.role === "group_manager") {
                            setOffboardManagerUser(u);
                            setOffboardSuccessorId("");
                            setOffboardEmergency(false);
                            setOffboardReason("");
                            return;
                          }
                          setConfirmCfg({
                            title: "Xác nhận khóa tài khoản / Nhân sự nghỉ việc",
                            description: "Tài khoản sẽ bị thu hồi phiên đăng nhập ngay lập tức. Toàn bộ khách hàng và lịch sử được bảo toàn tại phòng cũ và chuyển sang trạng thái Chờ phân công lại.",
                            variant: "danger",
                            confirmLabel: "Khóa & Nghỉ việc",
                            details: [
                              { label: "Nhân sự", value: u.full_name },
                              { label: "Thư điện tử", value: u.email },
                              { label: "Vai trò", value: ROLE_LABELS[u.role] ?? u.role },
                              {
                                label: "Phòng",
                                value: u.department_id ? (deptMap.get(u.department_id) ?? "—") : "—",
                              },
                            ],
                            reasonInput: {
                              label: "Lý do khóa tài khoản / nghỉ việc",
                              placeholder: "Nhập số quyết định hoặc lý do nghỉ việc (tối thiểu 3 ký tự)...",
                              required: true,
                              minLength: 3,
                            },
                            onConfirm: (reason) =>
                              offboardMut.mutateAsync({
                                user: u,
                                reason: reason || `Nghỉ việc theo thông báo chính thức (${u.email})`,
                              }),
                          });
                        }}
                        className="inline-flex items-center gap-0.5 text-red-600 hover:underline font-medium"
                      >
                        <UserMinus className="h-3 w-3" />
                        {"Nghỉ việc / Khóa"}
                      </button>
                    )}
                  </td>
                </tr>
              ))
              )}
            </tbody>
          </table>
        </TableScrollArea>

        <PaginationBar
          page={safePage}
          totalPages={totalPages}
          totalItems={filtered.length}
          pageSize={pageSize}
          itemLabel={"tài khoản"}
          onPageChange={setPage}
        />
      </div>
      <ConfirmModal config={confirmCfg} onClose={() => setConfirmCfg(null)} />
    </div>
  );
}
