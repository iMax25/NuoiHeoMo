import { useState, type FormEvent } from "react";
import { Link, Navigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  Building2,
  Edit3,
  ExternalLink,
  History,
  MessageSquarePlus,
  Plus,
  ShieldCheck,
  Star,
  UserCheck,
  Users,
} from "lucide-react";

import {
  assignBuyer,
  createBuyerContact,
  fetchAssignmentHistory,
  fetchBuyer,
  fetchBuyerContacts,
  fetchBuyerProfile360,
  fetchDepartmentAssignees,
  fetchPrimaryContactHistory,
  reassignBuyer,
  revokeBuyerPriority,
  setPrimaryContact,
  updateBuyerContact,
} from "@/modules/01-buyer/api";
import { BuyerActivityTab } from "@/modules/01-buyer/components/BuyerActivityTab";
import { BuyerClassificationTab } from "@/modules/01-buyer/components/BuyerClassificationTab";
import { BuyerContextualSidebar } from "@/modules/01-buyer/components/BuyerContextualSidebar";
import { BuyerFormModal } from "@/modules/01-buyer/components/BuyerFormModal";
import {
  ASSIGNMENT_EVENT_LABELS,
  ASSIGNMENT_STATUS_LABELS,
  BUYER_SOURCE_LABELS,
  BUYER_STATUS_BADGE_CLASSES,
  BUYER_STATUS_LABELS,
  BUYER_TYPE_LABELS,
  LIFECYCLE_STAGE_LABELS,
  type AssignmentStatus,
} from "@/modules/01-buyer/types";
import { ApiClientError, apiFetch } from "@/shared/api/client";
import { useAuth } from "@/shared/auth/AuthContext";
import { BuyerTimezoneClock } from "@/shared/components/BuyerTimezoneClock";
import { ConfirmModal, type ConfirmModalConfig } from "@/shared/components/ConfirmModal";
import { QuickCopyButton } from "@/shared/components/QuickCopyButton";
import { TabBar } from "@/shared/components/TabBar";
import { useToast } from "@/shared/components/ToastProvider";
import type { BuyerSourceCatalog, BuyerTypeCatalog } from "@/shared/types/api";
import { formatNumberVi } from "@/shared/utils/format";

const OPP_STAGE_LABELS_360: Record<string, string> = {
  identified_need: "Xác định nhu cầu",
  inquiry_rfq_received: "Nhận RFQ",
  sourcing_costing: "Tìm nguồn & Tính giá",
  quotation_sent: "Đã gửi báo giá",
  negotiation: "Đàm phán",
  won: "Thành công (Won)",
  lost: "Thất bại (Lost)",
};

function toSafeExternalUrl(raw: string | null | undefined): string | null {
  if (!raw) return null;
  const trimmed = raw.trim();
  if (!trimmed) return null;
  const candidate = /^https?:\/\//i.test(trimmed)
    ? trimmed
    : /^[a-z0-9.-]+\.[a-z]{2,}(\/|$)/i.test(trimmed)
      ? `https://${trimmed}`
      : null;
  if (!candidate) return null;
  try {
    const parsed = new URL(candidate);
    return parsed.protocol === "http:" || parsed.protocol === "https:"
      ? parsed.href
      : null;
  } catch {
    return null;
  }
}

function toTelHref(raw: string | null | undefined): string | null {
  if (!raw) return null;
  const cleaned = raw.replace(/[^\d+]/g, "");
  return cleaned.replace(/\+/g, "").length >= 5 ? `tel:${cleaned}` : null;
}

function toWhatsAppUrl(raw: string | null | undefined): string | null {
  if (!raw) return null;
  const digits = raw.replace(/\D/g, "");
  return digits.length >= 6 ? `https://wa.me/${digits}` : null;
}

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export function BuyerDetailPage() {
  const { buyerId } = useParams<{ buyerId: string }>();
  const isValidBuyerId = Boolean(buyerId && UUID_RE.test(buyerId));
  const { user } = useAuth();
  const queryClient = useQueryClient();

  const [activeTab, setActiveTab] = useState<
    | "info"
    | "contacts"
    | "classification"
    | "activities"
    | "opportunities"
    | "orders"
    | "assignment"
  >("info");
  const [showEditModal, setShowEditModal] = useState(false);
  const [confirmCfg, setConfirmCfg] = useState<ConfirmModalConfig | null>(null);

  // Add Contact form state
  const [contactName, setContactName] = useState("");
  const [jobTitle, setJobTitle] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [whatsapp, setWhatsapp] = useState("");
  const [isPrimary, setIsPrimary] = useState(false);

  // Edit Contact state (BUG-18.3)
  const [editingContactId, setEditingContactId] = useState<string | null>(null);
  const [editCName, setEditCName] = useState("");
  const [editCTitle, setEditCTitle] = useState("");
  const [editCEmail, setEditCEmail] = useState("");
  const [editCPhone, setEditCPhone] = useState("");
  const [editCWhatsapp, setEditCWhatsapp] = useState("");

  // Assignment form state (Dept Manager only)
  const [selectedAssigneeId, setSelectedAssigneeId] = useState("");
  const [assignmentReason, setAssignmentReason] = useState("");
  const toast = useToast();

  const buyerQuery = useQuery({
    queryKey: ["buyers", "detail", buyerId],
    queryFn: () => fetchBuyer(buyerId!),
    enabled: isValidBuyerId,
  });

  const profile360Query = useQuery({
    queryKey: ["buyers", "profile-360", buyerId],
    queryFn: () => fetchBuyerProfile360(buyerId!),
    enabled: isValidBuyerId,
  });

  const contactsQuery = useQuery({
    queryKey: ["buyers", "contacts", buyerId],
    queryFn: () => fetchBuyerContacts(buyerId!),
    enabled: isValidBuyerId,
  });

  const primaryHistoryQuery = useQuery({
    queryKey: ["buyers", "primary-contact-history", buyerId],
    queryFn: () => fetchPrimaryContactHistory(buyerId!),
    enabled: isValidBuyerId && activeTab === "contacts",
  });

  const assignmentHistoryQuery = useQuery({
    queryKey: ["buyers", "assignment-history", buyerId],
    queryFn: () => fetchAssignmentHistory(buyerId!),
    enabled: isValidBuyerId && activeTab === "assignment",
  });

  const buyer = buyerQuery.data;
  const isDeptManagerOfBuyer =
    user?.role === "dept_manager" &&
    buyer !== undefined &&
    user.department_id === buyer.department_id;

  const hasScopedDirectorAuthority =
    user !== null &&
    buyer !== undefined &&
    (user.role === "director" ||
      user.active_delegations.some(
        (d) =>
          d.access_level === "full_director_authority" &&
          (d.scope_type === "company" ||
            (user.allowed_department_ids?.includes(buyer.department_id) ?? false))
      ));

  const canEditBuyer =
    user !== null &&
    buyer !== undefined &&
    user.role !== "it_admin" &&
    user.role !== "group_manager" &&
    !(user.role === "director_assistant" && !hasScopedDirectorAuthority) &&
    (user.role !== "sales_rep" || buyer.owner_user_id === user.user_id);

  const assigneesQuery = useQuery({
    queryKey: ["buyers", "assignees", buyer?.department_id],
    queryFn: () => fetchDepartmentAssignees(buyer?.department_id),
    enabled: isDeptManagerOfBuyer && activeTab === "assignment",
  });
  const buyerSourcesQuery = useQuery({
    queryKey: ["catalogs", "buyer-sources"],
    queryFn: () => apiFetch<BuyerSourceCatalog[]>("/catalogs/buyer-sources"),
    enabled: isValidBuyerId,
  });
  const buyerTypesQuery = useQuery({
    queryKey: ["catalogs", "buyer-types"],
    queryFn: () => apiFetch<BuyerTypeCatalog[]>("/catalogs/buyer-types"),
    enabled: isValidBuyerId,
  });

  const updateContactMutation = useMutation({
    mutationFn: ({
      contactId,
      payload,
    }: {
      contactId: string;
      payload: {
        contact_name?: string;
        job_title?: string | null;
        email?: string | null;
        phone?: string | null;
        whatsapp?: string | null;
        is_active?: boolean;
      };
    }) => updateBuyerContact(buyerId!, contactId, payload),
    onSuccess: () => {
      setEditingContactId(null);
      toast.success("Đã cập nhật thông tin người liên hệ.");
      void queryClient.invalidateQueries({ queryKey: ["buyers"] });
    },
    onError: (err) => {
      toast.error(
        err instanceof ApiClientError
          ? err.message
          : "Cập nhật người liên hệ thất bại."
      );
    },
  });

  const addContactMutation = useMutation({
    mutationFn: () =>
      createBuyerContact(buyerId!, {
        contact_name: contactName,
        job_title: jobTitle || null,
        email: email || null,
        phone: phone || null,
        whatsapp: whatsapp || null,
        is_primary: isPrimary,
      }),
    onSuccess: () => {
      setContactName("");
      setJobTitle("");
      setEmail("");
      setPhone("");
      setWhatsapp("");
      setIsPrimary(false);
      toast.success("Đã thêm người liên hệ mới.");
      void queryClient.invalidateQueries({ queryKey: ["buyers"] });
    },
    onError: (err) => {
      toast.error(
        err instanceof ApiClientError
          ? err.message
          : "Lỗi thêm người liên hệ."
      );
    },
  });

  const setPrimaryMutation = useMutation({
    mutationFn: (contactId: string) =>
      setPrimaryContact(buyerId!, contactId, "Cập nhật liên hệ chính"),
    onSuccess: () => {
      toast.success("Đã cập nhật người liên hệ chính và lưu lịch sử.");
      void queryClient.invalidateQueries({ queryKey: ["buyers"] });
    },
    onError: (err) => {
      toast.error(
        err instanceof ApiClientError
          ? err.message
          : "Không thể đổi người liên hệ chính."
      );
    },
  });

  const assignMutation = useMutation({
    mutationFn: async (mode: "assign" | "reassign" | "revoke") => {
      if (mode === "assign") {
        return assignBuyer(buyerId!, selectedAssigneeId, assignmentReason);
      }
      if (mode === "reassign") {
        return reassignBuyer(buyerId!, selectedAssigneeId, assignmentReason);
      }
      return revokeBuyerPriority(
        buyerId!,
        assignmentReason,
        selectedAssigneeId || null
      );
    },
    onSuccess: () => {
      setAssignmentReason("");
      toast.success("Đã cập nhật phân công phụ trách khách hàng.");
      void queryClient.invalidateQueries({ queryKey: ["buyers"] });
    },
    onError: (err) => {
      toast.error(
        err instanceof ApiClientError
          ? err.message
          : "Thao tác phân công thất bại."
      );
    },
  });

  if (!isValidBuyerId) {
    return <Navigate to="/dashboard" replace />;
  }

  if (buyerQuery.isLoading) {
    return (
      <div className="p-8 text-center text-sm text-slate-500">
        {"Đang tải hồ sơ khách hàng..."}
      </div>
    );
  }

  if (buyerQuery.isError || !buyer) {
    return (
      <div className="space-y-4">
        <Link to="/buyers" className="inline-flex items-center gap-1.5 text-sm text-brand-700">
          <ArrowLeft className="h-4 w-4" />
          {"Quay lại danh sách"}
        </Link>
        <div className="rounded-xl bg-red-50 border border-red-200 p-5 text-sm text-red-800">
          {"Không tìm thấy hồ sơ khách hàng hoặc bạn không có quyền truy cập hồ sơ này."}
        </div>
      </div>
    );
  }

  function handleAddContact(e: FormEvent) {
    e.preventDefault();
    if (!email.trim() && !phone.trim() && !whatsapp.trim()) {
      toast.error(
        "Người liên hệ bắt buộc có tối thiểu 1 kênh liên lạc (Email, Điện thoại hoặc WhatsApp)."
      );
      return;
    }
    setConfirmCfg({
      title: "Xác nhận thêm người liên hệ mới",
      confirmLabel: "Thêm liên hệ",
      details: [
        { label: "Khách hàng", value: `${buyer!.display_name} (${buyer!.buyer_code})` },
        { label: "Tên liên hệ", value: contactName.trim() },
        { label: "Chức danh", value: jobTitle.trim() || "—" },
        { label: "Thư điện tử", value: email.trim() || "—" },
        {
          label: "Điện thoại / Nhắn tin",
          value: [phone.trim(), whatsapp.trim()].filter(Boolean).join(" · ") || "—",
        },
        {
          label: "Vai trò liên hệ",
          value: isPrimary
            ? "Đặt làm liên hệ chính"
            : "Liên hệ phụ",
        },
      ],
      onConfirm: () => addContactMutation.mutateAsync(),
    });
  }

  return (
    <div className="space-y-4">
      {/* Sticky Contextual Header */}
      <div className="sticky top-0 z-10 bento-card bg-white/95 backdrop-blur-md px-4 py-3.5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div className="space-y-1 min-w-0">
          <Link
            to="/buyers"
            className="inline-flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-brand-700"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            {"Danh sách khách hàng"}
          </Link>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-lg sm:text-xl font-bold text-slate-900 truncate">
              {buyer.display_name}
            </h1>
            <span className="inline-flex items-center gap-1 rounded-lg bg-brand-50 border border-brand-200/70 px-2 py-0.5 text-xs font-mono font-bold text-brand-700">
              {buyer.buyer_code}
              <QuickCopyButton
                value={buyer.buyer_code}
                label="Sao chép mã khách hàng"
                toastMessage={`Đã sao chép mã ${buyer.buyer_code}`}
              />
            </span>
            {buyer.master_buyer_code && (
              <span className="inline-flex items-center gap-1 rounded-lg bg-indigo-50 border border-indigo-200/80 px-2 py-0.5 text-xs font-mono font-semibold text-indigo-700">
                <Building2 className="h-3 w-3" />
                {buyer.master_buyer_code}
                <QuickCopyButton
                  value={buyer.master_buyer_code}
                  label="Sao chép mã Master Buyer"
                  toastMessage={`Đã sao chép mã Master ${buyer.master_buyer_code}`}
                />
                {buyer.master_verification_status === "verified" && (
                  <ShieldCheck
                    className="h-3.5 w-3.5 text-emerald-600"
                    aria-label="Master Buyer đã xác minh"
                  />
                )}
              </span>
            )}
            {buyer.buyer_master_id &&
              (user?.role === "director" ||
                user?.role === "group_manager" ||
                (user?.role === "director_assistant" &&
                  user.active_delegations.length > 0)) && (
                <Link
                  to={`/buyers/masters?masterId=${buyer.buyer_master_id}`}
                  className="inline-flex items-center gap-1 rounded-lg border border-indigo-200 bg-white hover:bg-indigo-50 px-2 py-0.5 text-[11px] font-medium text-indigo-700"
                >
                  Master 360°
                  <ExternalLink className="h-3 w-3" />
                </Link>
              )}
            <BuyerTimezoneClock
              countryCode={buyer.country_code}
              countryName={buyer.country_name}
              cityOrPort={buyer.city_state_province}
              className="xl:hidden"
            />
          </div>
          <p className="text-xs text-slate-500 flex flex-wrap items-center gap-1.5">
            <span>
              {"Phòng"} {buyer.department_code} · {"Phụ trách"}:{" "}
              <strong className="text-slate-700">
                {buyer.owner_full_name ??
                  ASSIGNMENT_STATUS_LABELS[buyer.assignment_status]}
              </strong>
            </span>
            <span>·</span>
            <span
              className={`inline-block rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                BUYER_STATUS_BADGE_CLASSES[buyer.status]
              }`}
            >
              {BUYER_STATUS_LABELS[buyer.status]}
            </span>
          </p>
        </div>

        {canEditBuyer && (
          <div className="flex flex-wrap gap-2 shrink-0">
            <button
              type="button"
              onClick={() => setActiveTab("activities")}
              className="inline-flex items-center justify-center gap-2 rounded-xl bg-brand-600 hover:bg-brand-700 px-3.5 py-2 text-xs sm:text-sm font-semibold text-white shadow-sm"
            >
              <MessageSquarePlus className="h-4 w-4" />
              {"Ghi nhận tương tác"}
            </button>
            <button
              type="button"
              onClick={() => setShowEditModal(true)}
              className="inline-flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 px-3.5 py-2 text-xs sm:text-sm font-medium text-slate-700"
            >
              <Edit3 className="h-4 w-4" />
              {"Chỉnh sửa"}
            </button>
          </div>
        )}
      </div>

      {/* Buyer 360° Overview Strip (Section XVII) */}
      {profile360Query.data && (
        <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
          <div className="bento-card p-3.5">
            <p className="text-[11px] text-slate-500 uppercase">
              {"Vòng đời khách hàng"}
            </p>
            <p className="text-sm font-bold text-slate-900 mt-1">
              {LIFECYCLE_STAGE_LABELS[profile360Query.data.overview.lifecycle_stage]}
            </p>
          </div>
          <div className="bento-card p-3.5">
            <p className="text-[11px] text-slate-500 uppercase">{"Tiềm năng"}</p>
            <p className="text-sm font-bold text-slate-900 mt-1">
              {profile360Query.data.overview.potential_level
                ? `Nhóm ${profile360Query.data.overview.potential_level}`
                : "Chưa xếp"}
            </p>
          </div>
          <div className="bento-card p-3.5">
            <p className="text-[11px] text-slate-500 uppercase">
              {"Cơ hội đang mở"}
            </p>
            <p className="text-sm font-bold text-slate-900 mt-1 tabular-nums">
              {profile360Query.data.overview.active_opportunity_count}
              {!profile360Query.data.opportunities.connected && (
                <span className="ml-1 text-[11px] font-normal text-slate-400">
                  {"(chờ Phân hệ 2)"}
                </span>
              )}
            </p>
          </div>
          <div className="bento-card p-3.5">
            <p className="text-[11px] text-slate-500 uppercase">
              {"Lợi nhuận lũy kế"}
            </p>
            <p className="text-sm font-bold text-emerald-700 mt-1 tabular-nums">
              {formatNumberVi(profile360Query.data.overview.cumulative_order_profit)}{" "}
              {profile360Query.data.overview.currency_code}
            </p>
          </div>
          <div className="bento-card p-3.5 col-span-2 lg:col-span-1">
            <p className="text-[11px] text-slate-500 uppercase">
              {"Tương tác thực chất gần nhất"}
            </p>
            <p className="text-xs font-semibold text-slate-800 mt-1 tabular-nums">
              {profile360Query.data.overview.latest_substantive_interaction_at
                ? new Date(
                    profile360Query.data.overview.latest_substantive_interaction_at
                  ).toLocaleDateString("vi-VN")
                : "Chưa có"}
            </p>
          </div>
        </div>
      )}

      {/* Single Workspace Split: Left Tabbed Content (9 cols) + Right Contextual Summary (3 cols) */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
        <div className="xl:col-span-9 space-y-4 min-w-0">
          {/* Tabs */}
          <TabBar
            activeId={activeTab}
            onChange={setActiveTab}
            items={[
              { id: "info", label: "Thông tin doanh nghiệp" },
              {
                id: "contacts",
                label: "Người liên hệ",
                icon: Users,
                count: contactsQuery.data?.length ?? 0,
              },
              { id: "classification", label: "Phân loại & Tiềm năng" },
              { id: "activities", label: "Hoạt động & Việc chăm sóc" },
              { id: "opportunities", label: "Cơ hội kinh doanh" },
              { id: "orders", label: "Lịch sử đơn hàng" },
              { id: "assignment", label: "Phân công & Lịch sử", icon: UserCheck },
            ]}
          />

      {activeTab === "info" && (
        <div className="bg-white rounded-xl border border-slate-200 p-5 grid grid-cols-1 sm:grid-cols-2 gap-4 text-sm">
          <div>
            <p className="text-xs text-slate-500">{"Tên pháp lý"}</p>
            <p className="font-medium text-slate-900">{buyer.legal_name ?? "—"}</p>
          </div>
          <div>
            <p className="text-xs text-slate-500">{"Tên thương mại"}</p>
            <p className="font-medium text-slate-900">{buyer.trading_name ?? "—"}</p>
          </div>
          <div>
            <p className="text-xs text-slate-500">{"Tên viết tắt"}</p>
            <p className="font-medium text-slate-900">{buyer.abbreviated_name ?? "—"}</p>
          </div>
          <div>
            <p className="text-xs text-slate-500">Quốc gia / Thị trường</p>
            <p className="font-medium text-slate-900">
              {buyer.country_name ?? buyer.country_code} —{" "}
              {buyer.market_region_name ?? "—"}
            </p>
          </div>
          <div>
            <p className="text-xs text-slate-500">Nguồn khách hàng</p>
            <p className="font-medium text-slate-900">
              {buyerSourcesQuery.data?.find((s) => s.code === buyer.buyer_source)?.name ??
                BUYER_SOURCE_LABELS[buyer.buyer_source] ??
                buyer.buyer_source}
              {buyer.buyer_source_other_detail ? ` (${buyer.buyer_source_other_detail})` : ""}
            </p>
          </div>
          <div>
            <p className="text-xs text-slate-500">Loại khách hàng</p>
            <p className="font-medium text-slate-900">
              {buyer.buyer_type
                ? (buyerTypesQuery.data?.find((t) => t.code === buyer.buyer_type)?.name ??
                  BUYER_TYPE_LABELS[buyer.buyer_type] ??
                  buyer.buyer_type)
                : "Chưa xác định"}
              {buyer.buyer_type_other_detail ? ` (${buyer.buyer_type_other_detail})` : ""}
            </p>
          </div>
          <div>
            <p className="text-xs text-slate-500">Trang web</p>
            {(() => {
              const safeUrl = toSafeExternalUrl(buyer.website);
              if (safeUrl) {
                return (
                  <a
                    href={safeUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="font-medium text-brand-700 hover:underline inline-flex items-center gap-1 break-all"
                  >
                    {buyer.website}
                    <ExternalLink className="h-3.5 w-3.5 shrink-0" />
                  </a>
                );
              }
              return (
                <p className="font-medium text-slate-900">
                  {buyer.website ?? "—"}
                </p>
              );
            })()}
          </div>
          <div>
            <p className="text-xs text-slate-500">Sản phẩm quan tâm</p>
            <div className="flex flex-wrap gap-1.5 mt-1">
              {buyer.product_interests.length > 0 ? (
                buyer.product_interests.map((pg) => (
                  <span
                    key={pg.id}
                    className="rounded-full bg-brand-50 text-brand-900 px-2.5 py-0.5 text-xs font-medium"
                  >
                    {pg.name}
                  </span>
                ))
              ) : (
                <span className="text-slate-400">—</span>
              )}
            </div>
          </div>
          {profile360Query.data &&
            (profile360Query.data.overview.legacy_buyer_codes.length > 0 ||
              profile360Query.data.overview.legacy_master_codes.length > 0) && (
              <div className="sm:col-span-2 pt-2 border-t border-slate-100 space-y-2">
                {profile360Query.data.overview.legacy_buyer_codes.length > 0 && (
                  <div>
                    <p className="text-xs text-slate-500">
                      Mã hồ sơ phòng cũ đã hợp nhất (bảo toàn lịch sử)
                    </p>
                    <div className="flex flex-wrap gap-1.5 mt-1">
                      {profile360Query.data.overview.legacy_buyer_codes.map((code) => (
                        <span
                          key={code}
                          className="font-mono rounded bg-amber-50 border border-amber-200 text-amber-900 px-2 py-0.5 text-xs"
                        >
                          {code}
                        </span>
                      ))}
                    </div>
                  </div>
                )}
                {profile360Query.data.overview.legacy_master_codes.length > 0 && (
                  <div>
                    <p className="text-xs text-slate-500">
                      Mã Master Buyer cũ đã hợp nhất
                    </p>
                    <div className="flex flex-wrap gap-1.5 mt-1">
                      {profile360Query.data.overview.legacy_master_codes.map((code) => (
                        <span
                          key={code}
                          className="font-mono rounded bg-indigo-50 border border-indigo-200 text-indigo-900 px-2 py-0.5 text-xs"
                        >
                          {code}
                        </span>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}
        </div>
      )}

      {activeTab === "contacts" && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <div className="lg:col-span-2 space-y-3">
            {(contactsQuery.data ?? []).length === 0 ? (
              <div className="bg-white rounded-xl border border-slate-200 p-6 text-sm text-slate-500 text-center">
                {"Chưa có người liên hệ nào cho khách hàng này."}
              </div>
            ) : (
              (contactsQuery.data ?? []).map((c) => (
                <div
                  key={c.id}
                  className={`bg-white rounded-xl border p-4 space-y-3 ${
                    c.is_active ? "border-slate-200" : "border-slate-200 bg-slate-50 opacity-75"
                  }`}
                >
                  {editingContactId === c.id ? (
                    <form
                      onSubmit={(e) => {
                        e.preventDefault();
                        updateContactMutation.mutate({
                          contactId: c.id,
                          payload: {
                            contact_name: editCName.trim(),
                            job_title: editCTitle.trim() || null,
                            email: editCEmail.trim() || null,
                            phone: editCPhone.trim() || null,
                            whatsapp: editCWhatsapp.trim() || null,
                          },
                        });
                      }}
                      className="space-y-2.5"
                    >
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                        <input
                          name="buyer_detail_page_edit_cname_1"
                          required
                          value={editCName}
                          onChange={(e) => setEditCName(e.target.value)}
                          placeholder="Họ và tên *"
                          className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                        />
                        <input
                          name="buyer_detail_page_edit_ctitle_2"
                          value={editCTitle}
                          onChange={(e) => setEditCTitle(e.target.value)}
                          placeholder="Chức danh"
                          className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                        />
                        <input
                          name="buyer_detail_page_edit_cemail_3"
                          type="email"
                          value={editCEmail}
                          onChange={(e) => setEditCEmail(e.target.value)}
                          placeholder="Thư điện tử"
                          className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                        />
                        <input
                          name="buyer_detail_page_edit_cphone_4"
                          value={editCPhone}
                          onChange={(e) => setEditCPhone(e.target.value)}
                          placeholder="Điện thoại"
                          className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                        />
                        <input
                          name="buyer_detail_page_edit_cwhatsapp_5"
                          value={editCWhatsapp}
                          onChange={(e) => setEditCWhatsapp(e.target.value)}
                          placeholder="WhatsApp"
                          className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs sm:col-span-2"
                        />
                      </div>
                      <div className="flex gap-2 justify-end">
                        <button
                          type="button"
                          onClick={() => setEditingContactId(null)}
                          className="rounded-lg border border-slate-300 px-3 py-1 text-xs text-slate-600"
                        >
                          Hủy
                        </button>
                        <button
                          type="submit"
                          disabled={updateContactMutation.isPending}
                          className="rounded-lg bg-brand-600 text-white px-3 py-1 text-xs font-medium"
                        >
                          Lưu liên hệ
                        </button>
                      </div>
                    </form>
                  ) : (
                    <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
                      <div className="space-y-1 text-sm">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-semibold text-slate-900">
                            {c.contact_name}
                          </span>
                          {c.is_primary && (
                            <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 text-amber-800 px-2 py-0.5 text-[11px] font-semibold">
                              <Star className="h-3 w-3" />
                              {"Liên hệ chính"}
                            </span>
                          )}
                          {!c.is_active && (
                            <span className="rounded-full bg-slate-200 text-slate-700 px-2 py-0.5 text-[11px] font-medium">
                              Ngừng hoạt động
                            </span>
                          )}
                        </div>
                        <div className="text-xs text-slate-500 flex flex-wrap items-center gap-x-2 gap-y-1">
                          <span>{c.job_title ?? "—"}</span>
                          <span>·</span>
                          <span>
                            {"Thư điện tử"}:{" "}
                            {c.email ? (
                              <a
                                href={`mailto:${c.email}`}
                                className="text-brand-700 hover:underline font-medium"
                              >
                                {c.email}
                              </a>
                            ) : (
                              "—"
                            )}
                          </span>
                          <span>·</span>
                          <span>
                            {"Điện thoại"}:{" "}
                            {(() => {
                              const telHref = toTelHref(c.phone);
                              return telHref ? (
                                <a
                                  href={telHref}
                                  className="text-brand-700 hover:underline font-medium"
                                >
                                  {c.phone}
                                </a>
                              ) : (
                                c.phone ?? "—"
                              );
                            })()}
                          </span>
                          <span>·</span>
                          <span>
                            {"WhatsApp"}:{" "}
                            {(() => {
                              const waUrl = toWhatsAppUrl(c.whatsapp);
                              return waUrl ? (
                                <a
                                  href={waUrl}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  className="text-emerald-700 hover:underline font-medium"
                                >
                                  {c.whatsapp}
                                </a>
                              ) : (
                                c.whatsapp ?? "—"
                              );
                            })()}
                          </span>
                        </div>
                      </div>

                      {canEditBuyer && (
                        <div className="flex flex-wrap items-center gap-1.5 shrink-0">
                          {!c.is_primary && c.is_active && (
                            <button
                              type="button"
                              disabled={setPrimaryMutation.isPending}
                              onClick={() => setPrimaryMutation.mutate(c.id)}
                              className="rounded-lg border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                            >
                              {"Đặt liên hệ chính"}
                            </button>
                          )}
                          <button
                            type="button"
                            onClick={() => {
                              setEditingContactId(c.id);
                              setEditCName(c.contact_name);
                              setEditCTitle(c.job_title ?? "");
                              setEditCEmail(c.email ?? "");
                              setEditCPhone(c.phone ?? "");
                              setEditCWhatsapp(c.whatsapp ?? "");
                            }}
                            className="rounded-lg border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                          >
                            Sửa
                          </button>
                          <button
                            type="button"
                            disabled={updateContactMutation.isPending}
                            onClick={() =>
                              setConfirmCfg({
                                title: c.is_active
                                  ? "Ngừng kích hoạt người liên hệ"
                                  : "Kích hoạt lại người liên hệ",
                                description: c.is_active
                                  ? "Hệ thống giữ nguyên bản ghi và lịch sử liên hệ (không xóa vĩnh viễn)."
                                  : "Người liên hệ sẽ hoạt động trở lại trên hồ sơ khách hàng.",
                                variant: c.is_active ? "warning" : "primary",
                                confirmLabel: c.is_active ? "Ngừng kích hoạt" : "Kích hoạt lại",
                                details: [
                                  { label: "Người liên hệ", value: c.contact_name },
                                  { label: "Thư điện tử", value: c.email ?? "—" },
                                ],
                                onConfirm: () =>
                                  updateContactMutation.mutateAsync({
                                    contactId: c.id,
                                    payload: { is_active: !c.is_active },
                                  }),
                              })
                            }
                            className={`rounded-lg border px-2.5 py-1 text-xs font-medium ${
                              c.is_active
                                ? "border-red-200 text-red-700 hover:bg-red-50"
                                : "border-emerald-200 text-emerald-700 hover:bg-emerald-50"
                            }`}
                          >
                            {c.is_active ? "Ngừng hoạt động" : "Khôi phục"}
                          </button>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              ))
            )}

            <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-2">
              <h3 className="text-xs font-semibold uppercase text-slate-500 flex items-center gap-1.5">
                <History className="h-3.5 w-3.5" />
                {"Lịch sử thay đổi liên hệ chính"}
              </h3>
              {(primaryHistoryQuery.data ?? []).length === 0 ? (
                <p className="text-xs text-slate-400">
                  {"Chưa có lịch sử thay đổi."}
                </p>
              ) : (
                <ul className="divide-y divide-slate-100 text-xs">
                  {(primaryHistoryQuery.data ?? []).map((h) => {
                    const contactList = contactsQuery.data ?? [];
                    const prevName =
                      h.previous_contact_name ??
                      (h.previous_contact_id
                        ? contactList.find((c) => c.id === h.previous_contact_id)?.contact_name ?? null
                        : null);
                    const nextName =
                      h.new_contact_name ??
                      (h.new_contact_id
                        ? contactList.find((c) => c.id === h.new_contact_id)?.contact_name ?? null
                        : null);
                    const localizedReason =
                      h.reason === "Khởi tạo Primary Contact khi tạo Buyer"
                        ? "Khởi tạo người liên hệ chính khi tạo khách hàng"
                        : (h.reason ?? "Thay đổi người liên hệ chính");
                    return (
                      <li key={h.id} className="py-2 space-y-0.5 text-slate-600">
                        <div className="font-medium text-slate-800">
                          {prevName && nextName ? (
                            <>
                              <span>{prevName}</span>{" "}
                              <span className="text-slate-400">→</span>{" "}
                              <span className="text-brand-700">{nextName}</span>
                            </>
                          ) : !prevName && nextName ? (
                            <>
                              Thiết lập liên hệ chính:{" "}
                              <span className="text-brand-700">{nextName}</span>
                            </>
                          ) : prevName && !nextName ? (
                            <>
                              Gỡ liên hệ chính: <span>{prevName}</span>{" "}
                              <span className="text-slate-400">→</span>{" "}
                              <span className="italic text-slate-500">Chưa có</span>
                            </>
                          ) : (
                            <span>Thay đổi người liên hệ chính</span>
                          )}
                        </div>
                        <p className="text-slate-600">{localizedReason}</p>
                        <p className="text-[11px] text-slate-400">
                          Người thực hiện:{" "}
                          <strong className="font-medium text-slate-600">
                            {h.changed_by_user_name ?? "Hệ thống"}
                          </strong>{" "}
                          · {new Date(h.changed_at).toLocaleString("vi-VN")}
                        </p>
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>
          </div>

          {canEditBuyer && (
            <form
              onSubmit={handleAddContact}
              className="bg-white rounded-xl border border-slate-200 p-4 space-y-3 h-fit"
            >
              <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-1.5">
                <Plus className="h-4 w-4 text-brand-600" />
                {"Thêm người liên hệ mới"}
              </h3>
              <input
                name="buyer_detail_page_contact_name_6"
                required
                value={contactName}
                onChange={(e) => setContactName(e.target.value)}
                placeholder={"Họ và tên người liên hệ *"}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <input
                name="buyer_detail_page_job_title_7"
                value={jobTitle}
                onChange={(e) => setJobTitle(e.target.value)}
                placeholder={"Chức danh"}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <input
                name="buyer_detail_page_email_8"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder={"Địa chỉ thư điện tử"}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <input
                name="buyer_detail_page_phone_9"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                placeholder={"Số điện thoại"}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <input
                name="buyer_detail_page_whatsapp_10"
                value={whatsapp}
                onChange={(e) => setWhatsapp(e.target.value)}
                placeholder={"Số WhatsApp / Nhắn tin"}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <label className="inline-flex items-center gap-2 text-xs text-slate-700">
                <input
                  name="buyer_detail_page_is_primary_11"
                  type="checkbox"
                  checked={isPrimary}
                  onChange={(e) => setIsPrimary(e.target.checked)}
                />
                {"Đặt làm liên hệ chính"}
              </label>
              <button
                type="submit"
                disabled={addContactMutation.isPending}
                className="w-full rounded-lg bg-brand-600 hover:bg-brand-700 text-white py-2 text-sm font-medium"
              >
                {"Lưu người liên hệ"}
              </button>
            </form>
          )}
        </div>
      )}

      {activeTab === "classification" && (
        <BuyerClassificationTab buyer={buyer} canEdit={canEditBuyer} />
      )}

      {activeTab === "activities" && (
        <BuyerActivityTab
          buyer={buyer}
          canEdit={canEditBuyer}
          isDeptManager={isDeptManagerOfBuyer}
        />
      )}

      {activeTab === "opportunities" && (
        <div className="bg-white rounded-xl border border-slate-200 p-5 text-sm text-slate-600 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-semibold text-slate-900">
              {"Cơ hội kinh doanh đang mở & lịch sử (Phần 5 — Hồ sơ 360°)"}
            </h3>
            {canEditBuyer && (
              <Link
                to={`/opportunities?buyer_id=${buyer.id}`}
                className="inline-flex items-center gap-1 rounded-lg bg-brand-600 hover:bg-brand-700 text-white px-3 py-1.5 text-xs font-medium"
              >
                <Plus className="h-3.5 w-3.5" />
                Tạo Cơ hội kinh doanh mới
              </Link>
            )}
          </div>
          {!profile360Query.data?.opportunities.connected ? (
            <p className="text-xs text-slate-500">
              {"Chờ kết nối Phân hệ 2 — Quản lý Cơ hội kinh doanh."}
            </p>
          ) : profile360Query.data.opportunities.items.length === 0 ? (
            <p className="text-xs text-slate-500">
              Chưa có Cơ hội kinh doanh nào phát sinh cho khách hàng này.
            </p>
          ) : (
            <div className="overflow-x-auto rounded-lg border border-slate-200">
              <table className="w-full text-xs text-left">
                <thead className="crm-thead">
                  <tr>
                    <th className="px-3 py-2">Mã & Tên Cơ hội</th>
                    <th className="px-3 py-2">Giai đoạn</th>
                    <th className="px-3 py-2 text-right">Giá trị dự kiến</th>
                    <th className="px-3 py-2 text-right">LN dự kiến (USD)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {profile360Query.data.opportunities.items.map((item) => (
                    <tr key={item.opportunity_id} className="hover:bg-slate-50">
                      <td className="px-3 py-2">
                        <Link
                          to={`/opportunities/${item.opportunity_id}`}
                          className="font-mono font-semibold text-brand-700 hover:underline mr-2"
                        >
                          {item.opportunity_code}
                        </Link>
                        <Link
                          to={`/opportunities/${item.opportunity_id}`}
                          className="font-medium text-slate-900 hover:text-brand-700"
                        >
                          {item.title}
                        </Link>
                      </td>
                      <td className="px-3 py-2 text-slate-700">
                        {OPP_STAGE_LABELS_360[item.stage] ?? item.stage}
                      </td>
                      <td className="px-3 py-2 text-right tabular-nums">
                        {item.expected_value
                          ? `${formatNumberVi(item.expected_value)} ${item.currency_code}`
                          : "—"}
                      </td>
                      <td className="px-3 py-2 text-right tabular-nums font-semibold text-indigo-700">
                        {item.expected_profit ? formatNumberVi(item.expected_profit) : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {activeTab === "orders" && (
        <div className="bg-white rounded-xl border border-slate-200 p-5 text-sm text-slate-600 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-semibold text-slate-900">
              {"Lịch sử đơn hàng & kết quả giao dịch (Phần 6 — Hồ sơ 360°)"}
            </h3>
            <Link
              to={`/export-orders?buyer_id=${buyer.id}`}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 px-3 py-1.5 text-xs font-medium"
            >
              Quản lý Đơn hàng xuất khẩu →
            </Link>
          </div>
          {!profile360Query.data?.order_history.connected ? (
            <p className="text-xs text-slate-500">
              {"Chờ kết nối Phân hệ 5 — Quản lý đơn hàng xuất khẩu."}
            </p>
          ) : (
            <div className="space-y-3">
              <div className="text-xs flex flex-wrap gap-4 bg-slate-50 rounded-lg p-3 border border-slate-200">
                <span>
                  Tổng số đơn hàng: <strong>{profile360Query.data.order_history.total_orders}</strong>
                </span>
                <span>
                  Tái giao dịch: <strong>{profile360Query.data.order_history.repeat_orders}</strong>
                </span>
                <span>
                  Tổng lợi nhuận thực:{" "}
                  <strong className="text-emerald-700">
                    {formatNumberVi(profile360Query.data.order_history.cumulative_profit)}{" "}
                    {profile360Query.data.order_history.currency_code}
                  </strong>
                </span>
              </div>
              {profile360Query.data.order_history.orders.length > 0 && (
                <div className="overflow-x-auto rounded-lg border border-slate-200">
                  <table className="w-full text-xs text-left">
                    <thead className="crm-thead">
                      <tr>
                        <th className="px-3 py-2">Mã đơn</th>
                        <th className="px-3 py-2">Ngày xác nhận</th>
                        <th className="px-3 py-2">Nhóm sản phẩm</th>
                        <th className="px-3 py-2 text-right">Lợi nhuận đơn hàng</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {profile360Query.data.order_history.orders.map((od) => (
                        <tr key={od.order_id} className="hover:bg-slate-50">
                          <td className="px-3 py-2 font-mono font-semibold text-brand-700">
                            {od.order_code}
                          </td>
                          <td className="px-3 py-2 tabular-nums">{od.confirmation_date}</td>
                          <td className="px-3 py-2">{od.product_group || "—"}</td>
                          <td className="px-3 py-2 text-right tabular-nums font-semibold text-emerald-700">
                            {formatNumberVi(od.order_profit)} {od.currency_code}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {activeTab === "assignment" && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-4">
            <h3 className="text-sm font-semibold text-slate-900">
              {`Quản lý phân công trong phòng (${buyer.department_code})`}
            </h3>
            {!isDeptManagerOfBuyer ? (
              <p className="text-xs text-slate-500">
                {`Chỉ Trưởng phòng của phòng ${buyer.department_code} được phân công, điều chuyển hoặc thu hồi quyền ưu tiên khai thác khách hàng trong phòng.`}
              </p>
            ) : (
              <div className="space-y-3">
                <select
                  name="buyer_detail_page_selected_assignee_id_12"
                  value={selectedAssigneeId}
                  onChange={(e) => setSelectedAssigneeId(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white"
                >
                  <option value="">
                    {"-- Chọn nhân sự cùng phòng --"}
                  </option>
                  {(assigneesQuery.data ?? []).map((a) => (
                    <option key={a.user_id} value={a.user_id}>
                      {a.full_name} ({a.email})
                    </option>
                  ))}
                </select>
                <textarea
                  name="buyer_detail_page_assignment_reason_13"
                  rows={2}
                  value={assignmentReason}
                  onChange={(e) => setAssignmentReason(e.target.value)}
                  placeholder={"Lý do phân công / điều chuyển / thu hồi quyền ưu tiên..."}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
                <div className="flex flex-wrap gap-2">
                  {buyer.assignment_status !== "assigned" ? (
                    <button
                      type="button"
                      disabled={!selectedAssigneeId || assignMutation.isPending}
                      onClick={() => {
                        const target = (assigneesQuery.data ?? []).find(
                          (a) => a.user_id === selectedAssigneeId
                        );
                        setConfirmCfg({
                          title: "Xác nhận phân công phụ trách khách hàng",
                          confirmLabel: "Phân công",
                          details: [
                            { label: "Khách hàng", value: `${buyer.display_name} (${buyer.buyer_code})` },
                            {
                              label: "Nhân sự phụ trách mới",
                              value: target ? `${target.full_name} (${target.email})` : selectedAssigneeId,
                            },
                            {
                              label: "Lý do",
                              value: assignmentReason.trim() || "Phân công quản lý khách hàng",
                            },
                          ],
                          onConfirm: () => assignMutation.mutateAsync("assign"),
                        });
                      }}
                      className="rounded-lg bg-brand-600 text-white px-3.5 py-2 text-xs font-medium disabled:opacity-50"
                    >
                      {"Phân công phụ trách"}
                    </button>
                  ) : (
                    <>
                      <button
                        type="button"
                        disabled={
                          !selectedAssigneeId ||
                          assignmentReason.trim().length < 3 ||
                          assignMutation.isPending
                        }
                        onClick={() => {
                          const target = (assigneesQuery.data ?? []).find(
                            (a) => a.user_id === selectedAssigneeId
                          );
                          setConfirmCfg({
                            title: "Xác nhận điều chuyển khách hàng trong phòng",
                            description: "Lịch sử tương tác và người liên hệ cũ sẽ được bảo toàn cho nhân sự tiếp nhận.",
                            variant: "warning",
                            confirmLabel: "Điều chuyển",
                            details: [
                              { label: "Khách hàng", value: `${buyer.display_name} (${buyer.buyer_code})` },
                              { label: "Phụ trách cũ", value: buyer.owner_full_name ?? "—" },
                              {
                                label: "Phụ trách mới",
                                value: target ? `${target.full_name} (${target.email})` : selectedAssigneeId,
                              },
                              { label: "Lý do", value: assignmentReason.trim() },
                            ],
                            onConfirm: () => assignMutation.mutateAsync("reassign"),
                          });
                        }}
                        className="rounded-lg bg-blue-600 text-white px-3.5 py-2 text-xs font-medium disabled:opacity-50"
                      >
                        {"Điều chuyển trong phòng"}
                      </button>
                      <button
                        type="button"
                        disabled={
                          assignmentReason.trim().length < 3 ||
                          assignMutation.isPending
                        }
                        onClick={() => {
                          const target = (assigneesQuery.data ?? []).find(
                            (a) => a.user_id === selectedAssigneeId
                          );
                          setConfirmCfg({
                            title: "Xác nhận thu hồi quyền ưu tiên khai thác",
                            description: "Thao tác này sẽ được ghi nhận vào lịch sử phân công và nhật ký hệ thống.",
                            variant: "danger",
                            confirmLabel: "Thu hồi quyền ưu tiên",
                            details: [
                              { label: "Khách hàng", value: `${buyer.display_name} (${buyer.buyer_code})` },
                              { label: "Phụ trách hiện tại", value: buyer.owner_full_name ?? "—" },
                              {
                                label: "Giao ngay cho",
                                value: target
                                  ? `${target.full_name} (${target.email})`
                                  : "Đưa về Chưa phân công",
                              },
                              { label: "Lý do", value: assignmentReason.trim() },
                            ],
                            onConfirm: () => assignMutation.mutateAsync("revoke"),
                          });
                        }}
                        className="rounded-lg bg-amber-600 text-white px-3.5 py-2 text-xs font-medium disabled:opacity-50"
                      >
                        {"Thu hồi quyền ưu tiên"}
                      </button>
                    </>
                  )}
                </div>
              </div>
            )}
          </div>

          <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-3">
            <h3 className="text-sm font-semibold text-slate-900">
              {"Lịch sử phân công & điều chuyển"}
            </h3>
            <ul className="divide-y divide-slate-100 text-xs">
              {(assignmentHistoryQuery.data ?? []).map((h) => (
                <li key={h.id} className="py-2.5 space-y-0.5">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-slate-800">
                      {ASSIGNMENT_EVENT_LABELS[h.event_type] ?? h.event_type}
                    </span>
                    <span className="text-slate-400">
                      {new Date(h.acted_at).toLocaleString("vi-VN")}
                    </span>
                  </div>
                  <p className="text-slate-600">
                    {h.previous_assignment_status
                      ? (ASSIGNMENT_STATUS_LABELS[h.previous_assignment_status as AssignmentStatus] ??
                        h.previous_assignment_status)
                      : "Tạo mới"}{" "}
                    →{" "}
                    {ASSIGNMENT_STATUS_LABELS[h.new_assignment_status as AssignmentStatus] ??
                      h.new_assignment_status}
                  </p>
                  {h.reason && (
                    <p className="text-slate-500">
                      {"Lý do:"} {h.reason}
                    </p>
                  )}
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}

      {showEditModal && (
        <BuyerFormModal
          existingBuyer={buyer}
          onClose={() => setShowEditModal(false)}
        />
      )}
      <ConfirmModal config={confirmCfg} onClose={() => setConfirmCfg(null)} />
        </div>

        {/* Right Contextual Summary Column */}
        <div className="xl:col-span-3">
          <BuyerContextualSidebar
            buyer={buyer}
            contacts={contactsQuery.data ?? []}
            profile360={profile360Query.data}
            canEdit={canEditBuyer}
            onJumpToActivities={() => setActiveTab("activities")}
          />
        </div>
      </div>
    </div>
  );
}
