import { Link } from "react-router-dom";
import {
  AlertTriangle,
  CalendarClock,
  ExternalLink,
  Mail,
  MessageCircle,
  MessageSquarePlus,
  Phone,
  Plus,
  Star,
} from "lucide-react";

import {
  type Buyer,
  type Buyer360Profile,
  type BuyerContact,
} from "@/modules/01-buyer/types";
import { useAuth } from "@/shared/auth/AuthContext";
import { BuyerTimezoneClock } from "@/shared/components/BuyerTimezoneClock";
import { QuickCopyButton } from "@/shared/components/QuickCopyButton";

interface BuyerContextualSidebarProps {
  buyer: Buyer;
  contacts: BuyerContact[];
  profile360?: Buyer360Profile;
  canEdit: boolean;
  onJumpToActivities: () => void;
}

function toSafeWhatsApp(raw: string | null | undefined): string | null {
  if (!raw) return null;
  const digits = raw.replace(/\D/g, "");
  return digits.length >= 6 ? `https://wa.me/${digits}` : null;
}

function toTelHref(raw: string | null | undefined): string | null {
  if (!raw) return null;
  const cleaned = raw.replace(/[^\d+]/g, "");
  return cleaned.replace(/\+/g, "").length >= 5 ? `tel:${cleaned}` : null;
}

function formatDateVi(isoDate: string): string {
  const parts = isoDate.split("-");
  return parts.length === 3 ? `${parts[2]}/${parts[1]}/${parts[0]}` : isoDate;
}

export function BuyerContextualSidebar({
  buyer,
  contacts,
  profile360,
  canEdit,
  onJumpToActivities,
}: BuyerContextualSidebarProps) {
  const { user } = useAuth();
  const primaryContact =
    contacts.find((c) => c.is_primary && c.is_active) ??
    buyer.primary_contact ??
    contacts.find((c) => c.is_active) ??
    null;

  const canCreateOpp =
    user !== null &&
    (user.role === "sales_rep" ||
      user.role === "dept_manager" ||
      user.role === "director" ||
      user.has_director_authority);

  const activeContactsCount = contacts.filter((c) => c.is_active).length;

  return (
    <aside className="space-y-3.5 xl:sticky xl:top-28 self-start">
      {/* 1. Buyer Local Timezone Clock */}
      <BuyerTimezoneClock
        variant="card"
        countryCode={buyer.country_code}
        countryName={buyer.country_name}
        cityOrPort={buyer.city_state_province}
      />

      {/* 2. Care Alerts & Next Action Status */}
      <div
        className={`bento-card p-3.5 space-y-2.5 text-xs ${
          buyer.has_overdue_next_action
            ? "border-red-200/90 bg-red-50/40"
            : ""
        }`}
      >
        <div className="flex items-center justify-between gap-2">
          <h3 className="text-[11px] font-bold uppercase tracking-wide text-slate-500 flex items-center gap-1.5">
            <CalendarClock
              className={`h-3.5 w-3.5 ${
                buyer.has_overdue_next_action ? "text-red-600" : "text-brand-600"
              }`}
            />
            Nhịp chăm sóc & Cảnh báo
          </h3>
          {buyer.has_overdue_next_action && (
            <span className="inline-flex items-center gap-1 rounded-full bg-red-100 text-red-700 px-2 py-0.5 text-[10px] font-bold">
              <AlertTriangle className="h-3 w-3" />
              Quá hạn
            </span>
          )}
        </div>

        <div className="space-y-1.5 text-[12px]">
          <div className="flex items-center justify-between gap-2">
            <span className="text-slate-500">Hạn Next Action</span>
            <strong
              className={`tabular-nums ${
                buyer.has_overdue_next_action ? "text-red-700" : "text-slate-900"
              }`}
            >
              {buyer.next_action_due_date
                ? formatDateVi(buyer.next_action_due_date)
                : buyer.requires_next_action
                  ? "Chưa đặt lịch"
                  : "Miễn đặt lịch"}
            </strong>
          </div>
          <div className="flex items-center justify-between gap-2">
            <span className="text-slate-500">Tương tác thực chất</span>
            <strong className="tabular-nums text-slate-800">
              {buyer.last_substantive_interaction_at
                ? new Date(buyer.last_substantive_interaction_at).toLocaleDateString("vi-VN")
                : "Chưa có"}
            </strong>
          </div>
        </div>

        <div className="pt-1 flex flex-col gap-1.5">
          {canEdit && (
            <button
              type="button"
              onClick={onJumpToActivities}
              className="w-full inline-flex items-center justify-center gap-1.5 rounded-xl bg-brand-600 hover:bg-brand-700 text-white px-3 py-2 text-xs font-semibold shadow-sm transition-colors"
            >
              <MessageSquarePlus className="h-3.5 w-3.5" />
              Ghi nhận tương tác / Next Action
            </button>
          )}
          {canCreateOpp && (
            <Link
              to={`/opportunities?buyer_id=${buyer.id}`}
              className="w-full inline-flex items-center justify-center gap-1.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 px-3 py-1.5 text-xs font-medium transition-colors"
            >
              <Plus className="h-3.5 w-3.5 text-brand-600" />
              Tạo Cơ hội kinh doanh
            </Link>
          )}
        </div>
      </div>

      {/* 3. Primary Contact + 1-Click Quick Copy */}
      <div className="bento-card p-3.5 space-y-2.5 text-xs">
        <div className="flex items-center justify-between gap-2">
          <h3 className="text-[11px] font-bold uppercase tracking-wide text-slate-500 flex items-center gap-1.5">
            <Star className="h-3.5 w-3.5 text-amber-500 fill-amber-400" />
            Liên hệ chính
          </h3>
          <span className="text-[10px] font-semibold text-slate-400 tabular-nums">
            {activeContactsCount} liên hệ
          </span>
        </div>

        {primaryContact ? (
          <div className="space-y-2">
            <div>
              <p className="font-semibold text-slate-900 text-[13px]">
                {primaryContact.contact_name}
              </p>
              {primaryContact.job_title && (
                <p className="text-[11px] text-slate-500">{primaryContact.job_title}</p>
              )}
            </div>

            <div className="space-y-1.5">
              {primaryContact.email && (
                <div className="flex items-center justify-between gap-1.5 rounded-lg bg-[#F8FAFF] border border-slate-200/60 px-2.5 py-1.5">
                  <a
                    href={`mailto:${primaryContact.email}`}
                    className="inline-flex items-center gap-1.5 text-brand-700 hover:underline truncate"
                    title={primaryContact.email}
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
                <div className="flex items-center justify-between gap-1.5 rounded-lg bg-[#F8FAFF] border border-slate-200/60 px-2.5 py-1.5">
                  {toTelHref(primaryContact.phone) ? (
                    <a
                      href={toTelHref(primaryContact.phone)!}
                      className="inline-flex items-center gap-1.5 text-slate-700 hover:text-brand-700 tabular-nums truncate"
                    >
                      <Phone className="h-3.5 w-3.5 text-slate-400 shrink-0" />
                      <span className="truncate">{primaryContact.phone}</span>
                    </a>
                  ) : (
                    <span className="inline-flex items-center gap-1.5 text-slate-700 tabular-nums truncate">
                      <Phone className="h-3.5 w-3.5 text-slate-400 shrink-0" />
                      {primaryContact.phone}
                    </span>
                  )}
                  <QuickCopyButton
                    value={primaryContact.phone}
                    label="Sao chép SĐT"
                    toastMessage="Đã sao chép số điện thoại"
                  />
                </div>
              )}

              {primaryContact.whatsapp && (
                <div className="flex items-center justify-between gap-1.5 rounded-lg bg-emerald-50/75 border border-emerald-200/60 px-2.5 py-1.5">
                  {toSafeWhatsApp(primaryContact.whatsapp) ? (
                    <a
                      href={toSafeWhatsApp(primaryContact.whatsapp)!}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1.5 text-emerald-700 hover:underline font-medium tabular-nums truncate"
                    >
                      <MessageCircle className="h-3.5 w-3.5 shrink-0" />
                      <span className="truncate">{primaryContact.whatsapp}</span>
                      <ExternalLink className="h-3 w-3 shrink-0" />
                    </a>
                  ) : (
                    <span className="inline-flex items-center gap-1.5 text-emerald-800 truncate">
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
          <p className="text-slate-400">Chưa có người liên hệ chính.</p>
        )}
      </div>

      {/* 4. Quick Identity & Legacy Codes */}
      <div className="bento-card p-3.5 space-y-2 text-xs">
        <div className="flex items-center justify-between gap-2">
          <span className="text-slate-500">Mã định danh</span>
          <span className="inline-flex items-center gap-1 font-mono font-bold text-brand-700">
            {buyer.buyer_code}
            <QuickCopyButton
              value={buyer.buyer_code}
              label="Sao chép mã khách hàng"
              toastMessage={`Đã sao chép mã ${buyer.buyer_code}`}
            />
          </span>
        </div>
        <div className="flex items-center justify-between gap-2">
          <span className="text-slate-500">Thị trường</span>
          <strong className="text-slate-800 truncate">
            {buyer.market_region_name ?? "—"}
          </strong>
        </div>
        {profile360 && profile360.overview.legacy_buyer_codes.length > 0 && (
          <div className="pt-2 border-t border-slate-100 space-y-1">
            <span className="text-[11px] text-slate-400 block">Mã cũ đã hợp nhất</span>
            <div className="flex flex-wrap gap-1">
              {profile360.overview.legacy_buyer_codes.map((code) => (
                <span
                  key={code}
                  className="font-mono rounded bg-amber-50 border border-amber-200 text-amber-900 px-1.5 py-0.5 text-[10px]"
                >
                  {code}
                </span>
              ))}
            </div>
          </div>
        )}
      </div>
    </aside>
  );
}
