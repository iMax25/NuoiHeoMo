import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowUpRight,
  Briefcase,
  Building2,
  CalendarClock,
  ExternalLink,
  Globe,
  Mail,
  MessageCircle,
  PackageCheck,
  Phone,
  Plus,
  Star,
  UserCheck,
} from "lucide-react";

import { fetchBuyerContacts, fetchBuyerProfile360 } from "@/modules/01-buyer/api";
import {
  ASSIGNMENT_STATUS_LABELS,
  BUYER_STATUS_BADGE_CLASSES,
  BUYER_STATUS_LABELS,
  LIFECYCLE_STAGE_LABELS,
  POTENTIAL_LEVEL_BADGE_CLASSES,
  type Buyer,
  type PotentialLevel,
} from "@/modules/01-buyer/types";
import { useAuth } from "@/shared/auth/AuthContext";
import { BuyerTimezoneClock } from "@/shared/components/BuyerTimezoneClock";
import { QuickCopyButton } from "@/shared/components/QuickCopyButton";
import { Sheet } from "@/shared/components/ui/Sheet";
import { formatNumberVi } from "@/shared/utils/format";

interface BuyerQuickDrawerProps {
  buyer: Buyer | null;
  onClose: () => void;
}

function toSafeWhatsApp(raw: string | null | undefined): string | null {
  if (!raw) return null;
  const digits = raw.replace(/\D/g, "");
  return digits.length >= 6 ? `https://wa.me/${digits}` : null;
}

function formatDateVi(isoDate: string): string {
  const parts = isoDate.split("-");
  return parts.length === 3 ? `${parts[2]}/${parts[1]}/${parts[0]}` : isoDate;
}

export function BuyerQuickDrawer({ buyer, onClose }: BuyerQuickDrawerProps) {
  const { user } = useAuth();
  const buyerId = buyer?.id ?? null;

  const profile360Query = useQuery({
    queryKey: ["buyers", "profile-360", buyerId],
    queryFn: () => fetchBuyerProfile360(buyerId!),
    enabled: Boolean(buyerId),
  });

  const contactsQuery = useQuery({
    queryKey: ["buyers", "contacts", buyerId],
    queryFn: () => fetchBuyerContacts(buyerId!),
    enabled: Boolean(buyerId),
  });

  const canCreateOpp =
    user !== null &&
    (user.role === "sales_rep" ||
      user.role === "dept_manager" ||
      user.role === "director" ||
      user.has_director_authority);

  const primaryContact =
    (contactsQuery.data ?? []).find((c) => c.is_primary && c.is_active) ??
    buyer?.primary_contact ??
    (contactsQuery.data ?? []).find((c) => c.is_active) ??
    null;

  const profile = profile360Query.data;

  return (
    <Sheet
      open={Boolean(buyer)}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
      title={
        buyer ? (
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-xs font-bold text-brand-700 bg-brand-50 border border-brand-200/70 rounded-md px-2 py-0.5">
              {buyer.buyer_code}
            </span>
            <QuickCopyButton
              value={buyer.buyer_code}
              label="Sao chép mã khách hàng"
              toastMessage={`Đã sao chép mã ${buyer.buyer_code}`}
            />
            <span className="truncate">{buyer.display_name}</span>
          </div>
        ) : (
          "Xem nhanh khách hàng"
        )
      }
      description={
        buyer
          ? `${buyer.country_name ?? buyer.country_code} · ${buyer.market_region_name ?? "—"} · Phòng ${buyer.department_code ?? "—"}`
          : undefined
      }
      headerBadges={
        buyer ? (
          <>
            <span
              className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ring-1 ring-inset ring-black/5 ${
                BUYER_STATUS_BADGE_CLASSES[buyer.status]
              }`}
            >
              {BUYER_STATUS_LABELS[buyer.status]}
            </span>
            {buyer.potential_level && (
              <span
                className={`rounded-full px-2.5 py-0.5 text-[11px] font-bold ring-1 ring-inset ring-black/5 ${
                  POTENTIAL_LEVEL_BADGE_CLASSES[buyer.potential_level as PotentialLevel]
                }`}
              >
                Tiềm năng {buyer.potential_level}
              </span>
            )}
            {buyer.assignment_status !== "assigned" && (
              <span className="rounded-full bg-amber-100 text-amber-900 px-2.5 py-0.5 text-[11px] font-medium ring-1 ring-inset ring-amber-200">
                {ASSIGNMENT_STATUS_LABELS[buyer.assignment_status]}
              </span>
            )}
            {buyer.has_overdue_next_action && (
              <span className="inline-flex items-center gap-1 rounded-full bg-red-100 text-red-700 px-2.5 py-0.5 text-[11px] font-semibold ring-1 ring-inset ring-red-200">
                <AlertTriangle className="h-3 w-3" />
                Quá hạn Next Action
              </span>
            )}
          </>
        ) : undefined
      }
      footer={
        buyer ? (
          <>
            <div className="flex items-center gap-2">
              <Link
                to={`/buyers/${buyer.id}`}
                onClick={onClose}
                className="inline-flex items-center gap-1.5 rounded-xl bg-brand-600 hover:bg-brand-700 text-white px-4 py-2 text-xs font-semibold shadow-sm transition-colors"
              >
                Mở Hồ sơ 360° đầy đủ
                <ArrowUpRight className="h-3.5 w-3.5" />
              </Link>
              {canCreateOpp && (
                <Link
                  to={`/opportunities?buyer_id=${buyer.id}`}
                  onClick={onClose}
                  className="inline-flex items-center gap-1 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 px-3 py-2 text-xs font-medium transition-colors"
                >
                  <Plus className="h-3.5 w-3.5 text-brand-600" />
                  Tạo Cơ hội
                </Link>
              )}
            </div>
            <button
              type="button"
              onClick={onClose}
              className="rounded-xl px-3 py-2 text-xs font-medium text-slate-500 hover:bg-slate-100 hover:text-slate-800"
            >
              Đóng
            </button>
          </>
        ) : undefined
      }
    >
      {buyer && (
        <>
          {/* Buyer Local Timezone Clock */}
          <BuyerTimezoneClock
            variant="card"
            countryCode={buyer.country_code}
            countryName={buyer.country_name}
            cityOrPort={buyer.city_state_province}
          />

          {/* 360 Quick KPIs */}
          <div className="grid grid-cols-2 gap-2.5">
            <div className="bento-card p-3">
              <p className="text-[11px] text-slate-500">Vòng đời khách hàng</p>
              <p className="text-xs sm:text-sm font-bold text-slate-900 mt-0.5">
                {profile
                  ? LIFECYCLE_STAGE_LABELS[profile.overview.lifecycle_stage]
                  : "Đang tải..."}
              </p>
            </div>
            <div className="bento-card p-3">
              <p className="text-[11px] text-slate-500">Lợi nhuận lũy kế</p>
              <p className="text-xs sm:text-sm font-bold text-emerald-700 tabular-nums mt-0.5">
                {profile
                  ? `${formatNumberVi(profile.overview.cumulative_order_profit)} ${profile.overview.currency_code}`
                  : "—"}
              </p>
            </div>
            <div className="bento-card p-3">
              <p className="text-[11px] text-slate-500">Phụ trách & Phòng</p>
              <p className="text-xs font-semibold text-slate-800 mt-0.5 flex items-center gap-1 truncate">
                <UserCheck className="h-3.5 w-3.5 text-brand-600 shrink-0" />
                {buyer.owner_full_name ?? ASSIGNMENT_STATUS_LABELS[buyer.assignment_status]}
              </p>
              <p className="text-[11px] text-slate-500 flex items-center gap-1 mt-0.5">
                <Building2 className="h-3 w-3 shrink-0" />
                Phòng {buyer.department_code ?? "—"}
              </p>
            </div>
            <div className="bento-card p-3">
              <p className="text-[11px] text-slate-500">Hạn Next Action</p>
              <p
                className={`text-xs font-semibold tabular-nums mt-0.5 flex items-center gap-1 ${
                  buyer.has_overdue_next_action ? "text-red-700" : "text-slate-800"
                }`}
              >
                <CalendarClock className="h-3.5 w-3.5 shrink-0" />
                {buyer.next_action_due_date ? formatDateVi(buyer.next_action_due_date) : "Chưa đặt"}
              </p>
              <p className="text-[11px] text-slate-500 mt-0.5">
                Cơ hội mở: <strong>{profile?.overview.active_opportunity_count ?? 0}</strong>
              </p>
            </div>
          </div>

          {/* Primary Contact + Quick Copy */}
          <div className="bento-card p-4 space-y-2.5">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-bold text-slate-900 uppercase tracking-wide flex items-center gap-1.5">
                <Star className="h-3.5 w-3.5 text-amber-500 fill-amber-400" />
                Liên hệ chính (Primary Contact)
              </h3>
              <Link
                to={`/buyers/${buyer.id}`}
                onClick={onClose}
                className="text-[11px] font-medium text-brand-700 hover:underline"
              >
                Quản lý ({contactsQuery.data?.length ?? 0})
              </Link>
            </div>
            {primaryContact ? (
              <div className="space-y-2 text-xs">
                <div>
                  <p className="font-semibold text-slate-900">{primaryContact.contact_name}</p>
                  {primaryContact.job_title && (
                    <p className="text-[11px] text-slate-500">{primaryContact.job_title}</p>
                  )}
                </div>
                <div className="space-y-1.5 pt-1">
                  {primaryContact.email && (
                    <div className="flex items-center justify-between gap-2 rounded-lg bg-[#F8FAFF] px-2.5 py-1.5">
                      <a
                        href={`mailto:${primaryContact.email}`}
                        className="inline-flex items-center gap-1.5 text-brand-700 hover:underline truncate"
                      >
                        <Mail className="h-3.5 w-3.5 shrink-0" />
                        <span className="truncate">{primaryContact.email}</span>
                      </a>
                      <QuickCopyButton
                        value={primaryContact.email}
                        label="Sao chép email"
                        toastMessage="Đã sao chép email liên hệ"
                      />
                    </div>
                  )}
                  {primaryContact.phone && (
                    <div className="flex items-center justify-between gap-2 rounded-lg bg-[#F8FAFF] px-2.5 py-1.5">
                      <span className="inline-flex items-center gap-1.5 text-slate-700 tabular-nums truncate">
                        <Phone className="h-3.5 w-3.5 text-slate-400 shrink-0" />
                        {primaryContact.phone}
                      </span>
                      <QuickCopyButton
                        value={primaryContact.phone}
                        label="Sao chép số điện thoại"
                        toastMessage="Đã sao chép số điện thoại"
                      />
                    </div>
                  )}
                  {primaryContact.whatsapp && (
                    <div className="flex items-center justify-between gap-2 rounded-lg bg-emerald-50/70 px-2.5 py-1.5">
                      {toSafeWhatsApp(primaryContact.whatsapp) ? (
                        <a
                          href={toSafeWhatsApp(primaryContact.whatsapp)!}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1.5 text-emerald-700 hover:underline font-medium tabular-nums truncate"
                        >
                          <MessageCircle className="h-3.5 w-3.5 shrink-0" />
                          WhatsApp: {primaryContact.whatsapp}
                          <ExternalLink className="h-3 w-3 shrink-0" />
                        </a>
                      ) : (
                        <span className="inline-flex items-center gap-1.5 text-emerald-800">
                          <MessageCircle className="h-3.5 w-3.5 shrink-0" />
                          {primaryContact.whatsapp}
                        </span>
                      )}
                      <QuickCopyButton
                        value={primaryContact.whatsapp}
                        label="Sao chép WhatsApp"
                        toastMessage="Đã sao chép số WhatsApp"
                      />
                    </div>
                  )}
                </div>
              </div>
            ) : (
              <p className="text-xs text-slate-400">Chưa có thông tin người liên hệ chính.</p>
            )}
          </div>

          {/* Product Interests & Geography */}
          <div className="bento-card p-4 space-y-2.5 text-xs">
            <h3 className="text-xs font-bold text-slate-900 uppercase tracking-wide flex items-center gap-1.5">
              <Globe className="h-3.5 w-3.5 text-brand-600" />
              Nhóm sản phẩm quan tâm & Địa chỉ
            </h3>
            <div className="flex flex-wrap gap-1.5">
              {buyer.product_interests.length > 0 ? (
                buyer.product_interests.map((pg) => (
                  <span
                    key={pg.id}
                    className="rounded-full bg-brand-50 text-brand-800 border border-brand-200/60 px-2.5 py-0.5 text-[11px] font-medium"
                  >
                    {pg.name}
                  </span>
                ))
              ) : (
                <span className="text-slate-400">Chưa chọn nhóm sản phẩm</span>
              )}
            </div>
            {(buyer.city_state_province || buyer.detailed_address) && (
              <div className="flex items-start justify-between gap-2 pt-1 text-slate-600">
                <span>
                  {[buyer.detailed_address, buyer.city_state_province, buyer.country_name]
                    .filter(Boolean)
                    .join(", ")}
                </span>
                <QuickCopyButton
                  value={[buyer.detailed_address, buyer.city_state_province, buyer.country_name]
                    .filter(Boolean)
                    .join(", ")}
                  label="Sao chép địa chỉ"
                  toastMessage="Đã sao chép địa chỉ công ty"
                />
              </div>
            )}
          </div>

          {/* Connected Opportunities & Orders Summary */}
          {profile &&
            (profile.opportunities.items.length > 0 ||
              profile.order_history.orders.length > 0) && (
              <div className="bento-card p-4 space-y-3 text-xs">
                {profile.opportunities.items.length > 0 && (
                  <div className="space-y-1.5">
                    <p className="font-bold text-slate-800 flex items-center gap-1.5">
                      <Briefcase className="h-3.5 w-3.5 text-indigo-600" />
                      Cơ hội gần nhất ({profile.opportunities.items.length})
                    </p>
                    <div className="space-y-1">
                      {profile.opportunities.items.slice(0, 3).map((opp) => (
                        <Link
                          key={opp.opportunity_id}
                          to={`/opportunities/${opp.opportunity_id}`}
                          onClick={onClose}
                          className="flex items-center justify-between gap-2 rounded-lg bg-[#F8FAFF] hover:bg-brand-50/70 px-2.5 py-1.5 transition-colors"
                        >
                          <span className="truncate font-medium text-slate-800">
                            <span className="font-mono text-brand-700 mr-1.5">
                              {opp.opportunity_code}
                            </span>
                            {opp.title}
                          </span>
                          <ArrowUpRight className="h-3.5 w-3.5 text-slate-400 shrink-0" />
                        </Link>
                      ))}
                    </div>
                  </div>
                )}

                {profile.order_history.orders.length > 0 && (
                  <div className="space-y-1.5 pt-2 border-t border-slate-100">
                    <p className="font-bold text-slate-800 flex items-center gap-1.5">
                      <PackageCheck className="h-3.5 w-3.5 text-emerald-600" />
                      Lịch sử đơn hàng ({profile.order_history.orders.length})
                    </p>
                    <div className="space-y-1">
                      {profile.order_history.orders.slice(0, 3).map((od) => (
                        <Link
                          key={od.order_id}
                          to={`/export-orders?order_id=${od.order_id}`}
                          onClick={onClose}
                          className="flex items-center justify-between gap-2 rounded-lg bg-[#F8FAFF] hover:bg-emerald-50/60 px-2.5 py-1.5 transition-colors"
                        >
                          <span className="font-mono font-semibold text-slate-800">
                            {od.order_code}
                          </span>
                          <span className="font-semibold text-emerald-700 tabular-nums">
                            {formatNumberVi(od.order_profit)} {od.currency_code}
                          </span>
                        </Link>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}
        </>
      )}
    </Sheet>
  );
}
