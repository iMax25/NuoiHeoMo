import { useEffect, useMemo, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { X } from "lucide-react";

import {
  createBuyer,
  fetchDepartmentAssignees,
  updateBuyer,
} from "@/modules/01-buyer/api";
import {
  BUYER_SOURCE_LABELS,
  BUYER_TYPE_LABELS,
  type Buyer,
  type BuyerSource,
  type BuyerType,
} from "@/modules/01-buyer/types";
import { ApiClientError, apiFetch } from "@/shared/api/client";
import { useAuth } from "@/shared/auth/AuthContext";
import { ConfirmModal, type ConfirmModalConfig } from "@/shared/components/ConfirmModal";
import { useToast } from "@/shared/components/ToastProvider";
import type {
  BuyerSourceCatalog,
  BuyerTypeCatalog,
  Country,
  Department,
  MarketRegion,
  ProductGroup,
} from "@/shared/types/api";

interface BuyerFormModalProps {
  existingBuyer?: Buyer;
  onClose: () => void;
  onSaved?: (buyer: Buyer) => void;
}

export function BuyerFormModal({
  existingBuyer,
  onClose,
  onSaved,
}: BuyerFormModalProps) {
  const { user } = useAuth();
  const toast = useToast();
  const queryClient = useQueryClient();
  const isEdit = Boolean(existingBuyer);

  const [legalName, setLegalName] = useState(existingBuyer?.legal_name ?? "");
  const [tradingName, setTradingName] = useState(existingBuyer?.trading_name ?? "");
  const [abbreviatedName, setAbbreviatedName] = useState(
    existingBuyer?.abbreviated_name ?? ""
  );
  const [countryCode, setCountryCode] = useState(existingBuyer?.country_code ?? "");
  const [city, setCity] = useState(existingBuyer?.city_state_province ?? "");
  const [address, setAddress] = useState(existingBuyer?.detailed_address ?? "");
  const [website, setWebsite] = useState(existingBuyer?.website ?? "");
  const [buyerSource, setBuyerSource] = useState<BuyerSource | "">(
    existingBuyer?.buyer_source ?? ""
  );
  const [buyerSourceOther, setBuyerSourceOther] = useState(
    existingBuyer?.buyer_source_other_detail ?? ""
  );
  const [buyerType, setBuyerType] = useState<BuyerType | "">(
    existingBuyer?.buyer_type ?? ""
  );
  const [buyerTypeOther, setBuyerTypeOther] = useState(
    existingBuyer?.buyer_type_other_detail ?? ""
  );
  const [selectedPgIds, setSelectedPgIds] = useState<string[]>(
    existingBuyer?.product_interests.map((p) => p.id) ?? []
  );
  const [departmentId, setDepartmentId] = useState(
    existingBuyer?.department_id ?? user?.department_id ?? ""
  );
  const [ownerUserId, setOwnerUserId] = useState("");
  const [leaveUnassigned, setLeaveUnassigned] = useState(false);

  // Optional initial primary contact on create
  const [contactName, setContactName] = useState("");
  const [contactJobTitle, setContactJobTitle] = useState("");
  const [contactEmail, setContactEmail] = useState("");
  const [contactPhone, setContactPhone] = useState("");
  const [contactWhatsapp, setContactWhatsapp] = useState("");

  const [confirmCfg, setConfirmCfg] = useState<ConfirmModalConfig | null>(null);

  const countriesQuery = useQuery({
    queryKey: ["catalogs", "countries", "active"],
    queryFn: () => apiFetch<Country[]>("/catalogs/countries?active_only=true"),
  });
  const regionsQuery = useQuery({
    queryKey: ["catalogs", "market-regions"],
    queryFn: () => apiFetch<MarketRegion[]>("/catalogs/market-regions"),
  });
  const productGroupsQuery = useQuery({
    queryKey: ["catalogs", "product-groups", "active"],
    queryFn: () => apiFetch<ProductGroup[]>("/catalogs/product-groups?active_only=true"),
  });
  const buyerSourcesQuery = useQuery({
    queryKey: ["catalogs", "buyer-sources", "active"],
    queryFn: () => apiFetch<BuyerSourceCatalog[]>("/catalogs/buyer-sources?active_only=true"),
  });
  const buyerTypesQuery = useQuery({
    queryKey: ["catalogs", "buyer-types", "active"],
    queryFn: () => apiFetch<BuyerTypeCatalog[]>("/catalogs/buyer-types?active_only=true"),
  });
  const departmentsQuery = useQuery({
    queryKey: ["catalogs", "departments"],
    queryFn: () => apiFetch<Department[]>("/catalogs/departments"),
    enabled: !isEdit && user?.role !== "sales_rep",
  });

  const sortedCountries = useMemo(
    () =>
      [...(countriesQuery.data ?? [])].sort((a, b) =>
        a.name.localeCompare(b.name, "vi")
      ),
    [countriesQuery.data]
  );

  const sourceRequiresDetail = useMemo(() => {
    if (!buyerSource) return false;
    const found = buyerSourcesQuery.data?.find((s) => s.code === buyerSource);
    return found ? found.requires_other_detail : buyerSource === "other";
  }, [buyerSourcesQuery.data, buyerSource]);

  const typeRequiresDetail = useMemo(() => {
    if (!buyerType) return false;
    const found = buyerTypesQuery.data?.find((t) => t.code === buyerType);
    return found ? found.requires_other_detail : buyerType === "other";
  }, [buyerTypesQuery.data, buyerType]);

  const canChooseDepartment =
    !isEdit &&
    (user?.role === "group_manager" ||
      user?.role === "director" ||
      user?.has_director_authority);

  const visibleDepartments = useMemo(() => {
    const all = departmentsQuery.data ?? [];
    if (!user?.allowed_department_ids) return all;
    const allowedSet = new Set(user.allowed_department_ids);
    return all.filter((d) => allowedSet.has(d.id));
  }, [departmentsQuery.data, user?.allowed_department_ids]);

  const effectiveDeptId = departmentId || visibleDepartments[0]?.id || "";

  const assigneesQuery = useQuery({
    queryKey: ["buyers", "assignees", effectiveDeptId],
    queryFn: () => fetchDepartmentAssignees(effectiveDeptId),
    enabled: !isEdit && user?.role !== "sales_rep" && Boolean(effectiveDeptId),
  });

  const isGroupManager = user?.role === "group_manager";
  const effectiveOwnerUserId = isGroupManager
    ? ownerUserId || assigneesQuery.data?.[0]?.user_id || ""
    : ownerUserId;

  const resolvedRegionName = useMemo(() => {
    if (!countryCode) return "Tự xác định theo quốc gia";
    const c = countriesQuery.data?.find((x) => x.code === countryCode);
    if (!c) return "—";
    const r = regionsQuery.data?.find((reg) => reg.id === c.market_region_id);
    return r?.name ?? "—";
  }, [countriesQuery.data, regionsQuery.data, countryCode]);

  const mutation = useMutation({
    mutationFn: async () => {
      if (isEdit && existingBuyer) {
        return updateBuyer(existingBuyer.id, {
          legal_name: legalName || null,
          trading_name: tradingName || null,
          abbreviated_name: abbreviatedName || null,
          country_code: countryCode,
          city_state_province: city || null,
          detailed_address: address || null,
          website: website || null,
          buyer_source: buyerSource,
          buyer_source_other_detail: sourceRequiresDetail ? buyerSourceOther : null,
          buyer_type: buyerType || null,
          buyer_type_other_detail: typeRequiresDetail ? buyerTypeOther : null,
          product_group_ids: selectedPgIds,
          expected_updated_at: existingBuyer.updated_at,
        });
      }
      const initialContact = contactName.trim()
        ? {
            contact_name: contactName.trim(),
            job_title: contactJobTitle.trim() || null,
            email: contactEmail.trim() || null,
            phone: contactPhone.trim() || null,
            whatsapp: contactWhatsapp.trim() || null,
            is_primary: true,
          }
        : null;
      return createBuyer({
        legal_name: legalName || null,
        trading_name: tradingName || null,
        abbreviated_name: abbreviatedName || null,
        country_code: countryCode,
        city_state_province: city || null,
        detailed_address: address || null,
        website: website || null,
        buyer_source: buyerSource,
        buyer_source_other_detail: sourceRequiresDetail ? buyerSourceOther : null,
        buyer_type: buyerType || null,
        buyer_type_other_detail: typeRequiresDetail ? buyerTypeOther : null,
        product_group_ids: selectedPgIds,
        department_id: canChooseDepartment ? effectiveDeptId : undefined,
        owner_user_id: isGroupManager
          ? effectiveOwnerUserId || undefined
          : !leaveUnassigned && ownerUserId
            ? ownerUserId
            : undefined,
        leave_unassigned: isGroupManager ? false : leaveUnassigned,
        initial_contact: initialContact,
      });
    },
    onSuccess: (saved) => {
      toast.success(
        isEdit
          ? `Đã cập nhật hồ sơ khách hàng ${saved.buyer_code}.`
          : `Đã tạo hồ sơ khách hàng ${saved.buyer_code}.`
      );
      void queryClient.invalidateQueries({ queryKey: ["buyers"] });
      void queryClient.invalidateQueries({ queryKey: ["buyer-masters"] });
      onSaved?.(saved);
      onClose();
    },
    onError: (err) => {
      toast.error(
        err instanceof ApiClientError
          ? err.message
          : "Không thể lưu hồ sơ khách hàng."
      );
    },
  });

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !mutation.isPending && !confirmCfg) {
        onClose();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [mutation.isPending, confirmCfg, onClose]);

  function toggleProductGroup(pgId: string) {
    setSelectedPgIds((prev) =>
      prev.includes(pgId) ? prev.filter((id) => id !== pgId) : [...prev, pgId]
    );
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!legalName.trim() && !tradingName.trim() && !abbreviatedName.trim()) {
      toast.error("Bắt buộc nhập ít nhất một trường tên công ty.");
      return;
    }
    if (!countryCode) {
      toast.error("Bắt buộc chọn quốc gia của khách hàng.");
      return;
    }
    if (!buyerSource) {
      toast.error("Bắt buộc chọn nguồn khách hàng.");
      return;
    }
    if (sourceRequiresDetail && !buyerSourceOther.trim()) {
      toast.error("Khi chọn nguồn khách hàng này, bắt buộc ghi rõ chi tiết nguồn.");
      return;
    }
    if (typeRequiresDetail && !buyerTypeOther.trim()) {
      toast.error("Khi chọn loại khách hàng này, bắt buộc ghi chú chi tiết.");
      return;
    }
    if (isGroupManager && !isEdit && !effectiveOwnerUserId) {
      toast.error(
        "Phòng kinh doanh được chọn chưa có Trưởng phòng đang hoạt động để tiếp nhận khách hàng."
      );
      return;
    }
    if (
      !isEdit &&
      !contactName.trim() &&
      (contactJobTitle.trim() ||
        contactEmail.trim() ||
        contactPhone.trim() ||
        contactWhatsapp.trim())
    ) {
      toast.error(
        "Vui lòng nhập họ tên người liên hệ chính khi điền thông tin liên hệ ban đầu."
      );
      return;
    }
    if (
      !isEdit &&
      contactName.trim() &&
      !contactEmail.trim() &&
      !contactPhone.trim() &&
      !contactWhatsapp.trim()
    ) {
      toast.error(
        "Người liên hệ bắt buộc có tối thiểu 1 kênh liên lạc (Email, Điện thoại hoặc WhatsApp)."
      );
      return;
    }

    const countryObj = countriesQuery.data?.find((c) => c.code === countryCode);
    const sourceLabel =
      buyerSourcesQuery.data?.find((s) => s.code === buyerSource)?.name ??
      BUYER_SOURCE_LABELS[buyerSource] ??
      buyerSource;
    const typeLabel = buyerType
      ? (buyerTypesQuery.data?.find((t) => t.code === buyerType)?.name ??
        BUYER_TYPE_LABELS[buyerType] ??
        buyerType)
      : "Chưa xác định";
    const selectedPgNames = (productGroupsQuery.data ?? [])
      .filter((pg) => selectedPgIds.includes(pg.id))
      .map((pg) => pg.name)
      .join(", ");

    setConfirmCfg({
      title: isEdit
        ? `Xác nhận lưu chỉnh sửa khách hàng (${existingBuyer?.buyer_code})`
        : "Xác nhận tạo hồ sơ khách hàng mới",
      confirmLabel: isEdit ? "Lưu thay đổi" : "Tạo khách hàng",
      details: [
        {
          label: "Tên doanh nghiệp",
          value: legalName.trim() || tradingName.trim() || abbreviatedName.trim(),
        },
        {
          label: "Quốc gia · Thị trường",
          value: `${countryObj ? `${countryObj.name} (${countryObj.code})` : countryCode} · ${resolvedRegionName}`,
        },
        {
          label: "Loại khách hàng",
          value: typeRequiresDetail
            ? `${typeLabel} (${buyerTypeOther.trim()})`
            : typeLabel,
        },
        ...(website.trim() ? [{ label: "Trang web", value: website.trim() }] : []),
        {
          label: "Nguồn khách hàng",
          value: sourceRequiresDetail
            ? `${sourceLabel} (${buyerSourceOther.trim()})`
            : sourceLabel,
        },
        {
          label: "Sản phẩm quan tâm",
          value: selectedPgNames || "Chưa chọn",
        },
        ...(!isEdit && contactName.trim()
          ? [
              {
                label: "Người liên hệ chính",
                value: [contactName.trim(), contactEmail.trim() || contactPhone.trim()]
                  .filter(Boolean)
                  .join(" · "),
              },
            ]
          : []),
      ],
      onConfirm: () => mutation.mutateAsync(),
    });
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="buyer-form-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-3 sm:p-4"
    >
      <div className="bg-white rounded-2xl shadow-xl w-full max-w-2xl max-h-[92vh] flex flex-col overflow-hidden border border-slate-200">
        <div className="shrink-0 bg-white border-b border-slate-200 px-5 py-4 flex items-center justify-between">
          <div>
            <h2
              id="buyer-form-modal-title"
              className="text-base sm:text-lg font-bold text-slate-900"
            >
              {isEdit
                ? `Cập nhật khách hàng (${existingBuyer?.buyer_code})`
                : "Tạo hồ sơ khách hàng mới"}
            </h2>
            <p className="text-xs text-slate-500">
              {"Mã khách hàng do hệ thống tự sinh và bất biến; bắt buộc nhập tối thiểu 1 trong 3 trường tên công ty."}
            </p>
          </div>
          <button
            type="button"
            aria-label="Đóng"
            onClick={onClose}
            className="p-2 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="flex-1 min-h-0 flex flex-col overflow-hidden">
          <div className="flex-1 min-h-0 overflow-y-auto p-5 space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label htmlFor="bf-legal-name" className="block text-xs font-medium text-slate-700 mb-1">
                {"Tên pháp lý"}
              </label>
              <input
                id="bf-legal-name"
                value={legalName}
                onChange={(e) => setLegalName(e.target.value)}
                placeholder="ABC Foods GmbH"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="bf-trading-name" className="block text-xs font-medium text-slate-700 mb-1">
                {"Tên thương mại"}
              </label>
              <input
                id="bf-trading-name"
                value={tradingName}
                onChange={(e) => setTradingName(e.target.value)}
                placeholder="ABC Trading"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="bf-abbreviated-name" className="block text-xs font-medium text-slate-700 mb-1">
                {"Tên viết tắt"}
              </label>
              <input
                id="bf-abbreviated-name"
                value={abbreviatedName}
                onChange={(e) => setAbbreviatedName(e.target.value)}
                placeholder="ABC"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label htmlFor="bf-country" className="block text-xs font-medium text-slate-700 mb-1">
                {"Quốc gia *"}{" "}
                <span className="text-slate-400">
                  ({"Thị trường"}: {resolvedRegionName})
                </span>
              </label>
              <select
                id="bf-country"
                required
                value={countryCode}
                onChange={(e) => setCountryCode(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white"
              >
                <option value="">{"-- Chọn quốc gia * --"}</option>
                {sortedCountries.map((c) => (
                  <option key={c.code} value={c.code}>
                    {c.name} ({c.code})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="bf-city" className="block text-xs font-medium text-slate-700 mb-1">
                {"Thành phố / Bang / Tỉnh"}
              </label>
              <input
                id="bf-city"
                value={city}
                onChange={(e) => setCity(e.target.value)}
                placeholder="Hamburg"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label htmlFor="bf-website" className="block text-xs font-medium text-slate-700 mb-1">
                {"Trang web"}
              </label>
              <input
                id="bf-website"
                value={website}
                onChange={(e) => setWebsite(e.target.value)}
                placeholder="https://abcfoods.de"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="bf-address" className="block text-xs font-medium text-slate-700 mb-1">
                {"Địa chỉ chi tiết"}
              </label>
              <input
                id="bf-address"
                value={address}
                onChange={(e) => setAddress(e.target.value)}
                placeholder={"Địa chỉ chi tiết (không bắt buộc)"}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label htmlFor="bf-buyer-source" className="block text-xs font-medium text-slate-700 mb-1">
                {"Nguồn khách hàng *"}
              </label>
              <select
                id="bf-buyer-source"
                required
                value={buyerSource}
                onChange={(e) => setBuyerSource(e.target.value as BuyerSource | "")}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white"
              >
                <option value="">{"-- Chọn nguồn khách hàng * --"}</option>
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
              {sourceRequiresDetail && (
                <input
                  id="bf-buyer-source-other"
                  aria-label="Chi tiết nguồn khách hàng"
                  required
                  value={buyerSourceOther}
                  onChange={(e) => setBuyerSourceOther(e.target.value)}
                  placeholder={"Ghi rõ nguồn khách hàng *"}
                  className="mt-2 w-full rounded-lg border border-amber-300 px-3 py-2 text-sm"
                />
              )}
            </div>

            <div>
              <label htmlFor="bf-buyer-type" className="block text-xs font-medium text-slate-700 mb-1">
                {"Loại khách hàng (không bắt buộc)"}
              </label>
              <select
                id="bf-buyer-type"
                value={buyerType}
                onChange={(e) => setBuyerType(e.target.value as BuyerType | "")}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white"
              >
                <option value="">{"-- Chưa xác định --"}</option>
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
              {typeRequiresDetail && (
                <input
                  id="bf-buyer-type-other"
                  aria-label="Ghi chú loại khách hàng"
                  required
                  value={buyerTypeOther}
                  onChange={(e) => setBuyerTypeOther(e.target.value)}
                  placeholder={"Ghi chú loại khách hàng *"}
                  className="mt-2 w-full rounded-lg border border-amber-300 px-3 py-2 text-sm"
                />
              )}
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-2">
              {"Sản phẩm quan tâm (chọn nhiều nhóm sản phẩm)"}
            </label>
            <div className="flex flex-wrap gap-2">
              {(productGroupsQuery.data ?? []).map((pg) => {
                const active = selectedPgIds.includes(pg.id);
                return (
                  <button
                    key={pg.id}
                    type="button"
                    aria-pressed={active}
                    onClick={() => toggleProductGroup(pg.id)}
                    className={`rounded-full px-3 py-1.5 text-xs font-medium border transition-colors ${
                      active
                        ? "bg-brand-600 text-white border-brand-600"
                        : "bg-slate-50 text-slate-700 border-slate-300 hover:bg-slate-100"
                    }`}
                  >
                    {pg.name}
                  </button>
                );
              })}
            </div>
          </div>

          {!isEdit && (
            <div className="rounded-xl bg-slate-50 border border-slate-200 p-4 space-y-3">
              <div>
                <p className="text-xs font-semibold text-slate-700 uppercase">
                  {"Người liên hệ chính (không bắt buộc)"}
                </p>
                <p className="text-[11px] text-slate-500 mt-0.5">
                  {"Nhập nhanh ngay khi tạo hồ sơ (yêu cầu tối thiểu 1 kênh Email, Điện thoại hoặc WhatsApp) để lưu người liên hệ chính."}
                </p>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <input
                  name="buyer_form_modal_contact_name_1"
                  value={contactName}
                  onChange={(e) => setContactName(e.target.value)}
                  placeholder="Họ và tên người liên hệ"
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                />
                <input
                  name="buyer_form_modal_contact_job_title_2"
                  value={contactJobTitle}
                  onChange={(e) => setContactJobTitle(e.target.value)}
                  placeholder="Chức danh (VD: Purchasing Manager)"
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                />
                <input
                  name="buyer_form_modal_contact_email_3"
                  type="email"
                  value={contactEmail}
                  onChange={(e) => setContactEmail(e.target.value)}
                  placeholder="Thư điện tử công việc"
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                />
                <input
                  name="buyer_form_modal_contact_phone_4"
                  value={contactPhone}
                  onChange={(e) => setContactPhone(e.target.value)}
                  placeholder="Số điện thoại"
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                />
                <input
                  name="buyer_form_modal_contact_whatsapp_5"
                  value={contactWhatsapp}
                  onChange={(e) => setContactWhatsapp(e.target.value)}
                  placeholder="Số WhatsApp / Nhắn tin"
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm sm:col-span-2"
                />
              </div>
            </div>
          )}

          {!isEdit && user?.role !== "sales_rep" && (
            <div className="rounded-xl bg-slate-50 border border-slate-200 p-4 space-y-3">
              <p className="text-xs font-semibold text-slate-700 uppercase">
                {"Phòng quản lý & phân công ban đầu"}
              </p>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {canChooseDepartment && (
                  <div>
                    <label htmlFor="bf-department" className="block text-xs text-slate-600 mb-1">
                      {"Phòng kinh doanh *"}
                    </label>
                    <select
                      id="bf-department"
                      required
                      value={effectiveDeptId}
                      onChange={(e) => {
                        setDepartmentId(e.target.value);
                        setOwnerUserId("");
                      }}
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white"
                    >
                      {visibleDepartments.map((d) => (
                        <option key={d.id} value={d.id}>
                          {d.code} — {d.name}
                        </option>
                      ))}
                    </select>
                  </div>
                )}

                <div>
                  <label htmlFor="bf-owner" className="block text-xs text-slate-600 mb-1">
                    {isGroupManager ? "Trưởng phòng tiếp nhận *" : "Người phụ trách"}
                  </label>
                  <select
                    id="bf-owner"
                    required={isGroupManager}
                    disabled={!isGroupManager && leaveUnassigned}
                    value={effectiveOwnerUserId}
                    onChange={(e) => setOwnerUserId(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white disabled:bg-slate-100"
                  >
                    {!isGroupManager && (
                      <option value="">
                        {user?.role === "director" || user?.role === "director_assistant"
                          ? "Để chưa phân công (mặc định)"
                          : "Tự phụ trách (mặc định)"}
                      </option>
                    )}
                    {isGroupManager && (assigneesQuery.data ?? []).length === 0 && (
                      <option value="">Phòng này chưa có Trưởng phòng hoạt động</option>
                    )}
                    {(assigneesQuery.data ?? []).map((a) => (
                      <option key={a.user_id} value={a.user_id}>
                        {a.full_name} ({a.email})
                      </option>
                    ))}
                  </select>
                </div>
              </div>
              {isGroupManager ? (
                <p className="text-[11px] text-slate-600">
                  {"Trưởng nhóm tạo khách hàng sẽ chuyển giao trực tiếp cho Trưởng phòng đã chọn (không trực tiếp chăm sóc)."}
                </p>
              ) : (
                <label className="inline-flex items-center gap-2 text-xs text-slate-700">
                  <input
                    name="buyer_form_modal_leave_unassigned_6"
                    type="checkbox"
                    checked={leaveUnassigned}
                    onChange={(e) => setLeaveUnassigned(e.target.checked)}
                  />
                  {"Để trạng thái Chưa phân công (Trưởng phòng phân công sau)"}
                </label>
              )}
            </div>
          )}

          </div>

          <div className="shrink-0 px-5 py-3.5 bg-white flex justify-end gap-2 border-t border-slate-200">
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              {"Hủy bỏ"}
            </button>
            <button
              type="submit"
              disabled={mutation.isPending}
              className="rounded-lg bg-brand-600 hover:bg-brand-700 disabled:opacity-60 text-white px-4 py-2 text-sm font-medium"
            >
              {mutation.isPending
                ? "Đang lưu..."
                : isEdit
                ? "Lưu thay đổi"
                : "Tạo khách hàng"}
            </button>
          </div>
        </form>
      </div>
      <ConfirmModal
        config={confirmCfg}
        isSubmitting={mutation.isPending}
        onClose={() => setConfirmCfg(null)}
      />
    </div>
  );
}
