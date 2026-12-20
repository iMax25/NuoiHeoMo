import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  CalendarClock,
  ExternalLink,
  Globe,
  Mail,
  MessageCircle,
  PauseCircle,
  Star,
} from "lucide-react";

import { fetchBuyerContacts } from "@/modules/01-buyer/api";
import type { Opportunity } from "@/modules/02-opportunity/types";
import { BuyerTimezoneClock } from "@/shared/components/BuyerTimezoneClock";
import { QuickCopyButton } from "@/shared/components/QuickCopyButton";
import { formatNumberVi } from "@/shared/utils/format";

interface OpportunityContextualSidebarProps {
  opp: Opportunity;
  onJumpToTab: (tab: "profit" | "quotations" | "timeline") => void;
}

function toSafeWhatsApp(raw: string | null | undefined): string | null {
  if (!raw) return null;
  const digits = raw.replace(/\D/g, "");
  return digits.length >= 6 ? `https://wa.me/${digits}` : null;
}

export function OpportunityContextualSidebar({
  opp,
  onJumpToTab,
}: OpportunityContextualSidebarProps) {
  const contactsQuery = useQuery({
    queryKey: ["buyers", "contacts", opp.buyer_id],
    queryFn: () => fetchBuyerContacts(opp.buyer_id),
    staleTime: 60_000,
  });

  const contacts = contactsQuery.data ?? [];
  const primaryContact =
    contacts.find((c) => c.id === opp.primary_contact_id && c.is_active) ??
    contacts.find((c) => c.is_primary && c.is_active) ??
    contacts.find((c) => c.is_active) ??
    null;

  const todayIso = new Date().toISOString().slice(0, 10);
  const isOverdueNa = Boolean(
    opp.next_action_due_date &&
      opp.pipeline_stage !== "won" &&
      opp.pipeline_stage !== "lost" &&
      opp.next_action_due_date < todayIso
  );
  const hasUnallocatedCost = Number(opp.unallocated_export_cost_usd) > 0;
  const activeLinesCount = opp.line_items.filter((x) => x.is_active).length;

  const warnings: Array<{ key: string; tone: "red" | "amber"; text: string; action?: () => void; actionLabel?: string }> = [];
  if (opp.is_post_dispute_locked) {
    warnings.push({
      key: "buyer_stopped",
      tone: "red",
      text: "Hồ sơ Buyer đã Ngừng khai thác — cần Trưởng phòng xác nhận đóng Lost hoặc khôi phục Buyer.",
    });
  }
  if (isOverdueNa) {
    warnings.push({
      key: "overdue_na",
      tone: "red",
      text: `Next Action quá hạn từ ${opp.next_action_due_date}.`,
      action: () => onJumpToTab("timeline"),
      actionLabel: "Xử lý",
    });
  }
  if (opp.is_on_hold) {
    warnings.push({
      key: "on_hold",
      tone: "amber",
      text: `Đang Tạm hoãn${opp.on_hold_review_date ? ` · Xem lại ngày ${opp.on_hold_review_date}` : ""}.`,
    });
  }
  if (hasUnallocatedCost) {
    warnings.push({
      key: "unalloc",
      tone: "amber",
      text: `Còn ${formatNumberVi(opp.unallocated_export_cost_usd)} USD chi phí xuất khẩu chưa phân bổ.`,
      action: () => onJumpToTab("profit"),
      actionLabel: "Phân bổ",
    });
  }
  if (!opp.is_profit_calculable) {
    warnings.push({
      key: "profit_incomplete",
      tone: "amber",
      text: opp.profit_status_message || "Chưa đủ dữ liệu giá bán/mua để tính LN dự kiến.",
      action: () => onJumpToTab("profit"),
      actionLabel: "Bổ sung",
    });
  }

  return (
    <aside className="space-y-3.5 xl:sticky xl:top-28 self-start">
      {/* 1. Buyer Local Timezone Clock */}
      <BuyerTimezoneClock
        variant="card"
        countryCode={opp.buyer_country_code ?? opp.destination_country_code}
        cityOrPort={opp.destination_port}
      />

      {/* 2. Contextual Alerts & Risk Signals */}
      <div className="bento-card p-3.5 space-y-2.5 text-xs">
        <h3 className="text-[11px] font-bold uppercase tracking-wide text-slate-500 flex items-center gap-1.5">
          <AlertTriangle
            className={`h-3.5 w-3.5 ${
              warnings.some((w) => w.tone === "red")
                ? "text-red-600"
                : warnings.length > 0
                  ? "text-amber-500"
                  : "text-emerald-600"
            }`}
          />
          Cảnh báo & Tín hiệu rủi ro
        </h3>
        {warnings.length === 0 ? (
          <p className="text-emerald-700 bg-emerald-50/70 border border-emerald-200/70 rounded-xl px-3 py-2 text-[11px] font-medium">
            Hồ sơ cơ hội đang vận hành bình thường, không có cảnh báo rủi ro mở.
          </p>
        ) : (
          <div className="space-y-2">
            {warnings.map((w) => (
              <div
                key={w.key}
                className={`rounded-xl border px-3 py-2 text-[11px] space-y-1 ${
                  w.tone === "red"
                    ? "bg-red-50/80 border-red-200 text-red-800"
                    : "bg-amber-50/80 border-amber-200 text-amber-900"
                }`}
              >
                <p className="leading-snug">{w.text}</p>
                {w.action && w.actionLabel && (
                  <button
                    type="button"
                    onClick={w.action}
                    className="font-semibold underline hover:opacity-80"
                  >
                    {w.actionLabel} ngay →
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* 3. Buyer & Primary Contact Quick Access */}
      <div className="bento-card p-3.5 space-y-2.5 text-xs">
        <div className="flex items-center justify-between gap-2">
          <h3 className="text-[11px] font-bold uppercase tracking-wide text-slate-500 flex items-center gap-1.5">
            <Star className="h-3.5 w-3.5 text-amber-500 fill-amber-400" />
            Khách hàng & Liên hệ
          </h3>
          <Link
            to={`/buyers/${opp.buyer_id}`}
            className="text-[11px] font-semibold text-brand-700 hover:underline"
          >
            Hồ sơ 360°
          </Link>
        </div>

        <div className="space-y-1">
          <p className="font-semibold text-slate-900 truncate">
            {opp.buyer_display_name ?? opp.buyer_code}
          </p>
          <p className="text-[11px] text-slate-500 font-mono">{opp.buyer_code}</p>
        </div>

        {primaryContact ? (
          <div className="pt-2 border-t border-slate-100 space-y-1.5">
            <p className="font-medium text-slate-800">
              {primaryContact.contact_name}
              {primaryContact.job_title ? (
                <span className="text-slate-400 font-normal"> · {primaryContact.job_title}</span>
              ) : null}
            </p>
            {primaryContact.email && (
              <div className="flex items-center justify-between gap-1.5 rounded-lg bg-[#F8FAFF] border border-slate-200/60 px-2.5 py-1.5">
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
                  toastMessage="Đã sao chép WhatsApp"
                />
              </div>
            )}
          </div>
        ) : (
          <p className="text-[11px] text-slate-400 pt-1">Chưa có người liên hệ chính.</p>
        )}
      </div>

      {/* 4. Commercial Snapshot */}
      <div className="bento-card p-3.5 space-y-2 text-xs">
        <h3 className="text-[11px] font-bold uppercase tracking-wide text-slate-500 flex items-center gap-1.5">
          <Globe className="h-3.5 w-3.5 text-brand-600" />
          Tóm tắt thương mại
        </h3>
        <div className="space-y-1.5 text-[12px]">
          <div className="flex items-center justify-between gap-2">
            <span className="text-slate-500">Incoterms</span>
            <strong className="text-slate-900">{opp.incoterms || "—"}</strong>
          </div>
          <div className="flex items-center justify-between gap-2">
            <span className="text-slate-500">Cảng đến</span>
            <strong className="text-slate-900 truncate max-w-[140px]">
              {opp.destination_port || "—"}
            </strong>
          </div>
          <div className="flex items-center justify-between gap-2">
            <span className="text-slate-500">Thanh toán</span>
            <strong className="text-slate-900 truncate max-w-[140px]">
              {opp.payment_terms || "—"}
            </strong>
          </div>
          <div className="flex items-center justify-between gap-2">
            <span className="text-slate-500">Đồng tiền / SP</span>
            <strong className="text-slate-900 font-mono">
              {opp.currency_code} · {activeLinesCount} dòng
            </strong>
          </div>
          <div className="flex items-center justify-between gap-2 pt-1 border-t border-slate-100">
            <span className="text-slate-500 inline-flex items-center gap-1">
              <CalendarClock className="h-3.5 w-3.5" />
              Hạn Next Action
            </span>
            <strong className={`tabular-nums ${isOverdueNa ? "text-red-700" : "text-slate-900"}`}>
              {opp.next_action_due_date ?? "Chưa đặt"}
            </strong>
          </div>
          {opp.is_on_hold && (
            <div className="flex items-center gap-1 text-amber-800 text-[11px] pt-0.5">
              <PauseCircle className="h-3.5 w-3.5 shrink-0" />
              Đang tạm hoãn (giữ nguyên giai đoạn)
            </div>
          )}
        </div>
      </div>
    </aside>
  );
}
