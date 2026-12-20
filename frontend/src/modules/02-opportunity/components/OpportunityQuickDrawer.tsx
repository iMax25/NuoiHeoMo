import { Link } from "react-router-dom";
import {
  ArrowUpRight,
  Building2,
  CalendarClock,
  Coins,
  Globe,
  Package,
  PauseCircle,
  UserCheck,
} from "lucide-react";

import {
  DATA_COMPLETENESS_BADGE_CLASSES,
  DATA_COMPLETENESS_LABELS,
  OPPORTUNITY_STAGES_ORDER,
  OPPORTUNITY_STAGE_BADGE_CLASSES,
  OPPORTUNITY_STAGE_SHORT_LABELS,
  PRIORITY_BADGE_CLASSES,
  WON_TYPE_LABELS,
  type Opportunity,
} from "@/modules/02-opportunity/types";
import { BuyerTimezoneClock } from "@/shared/components/BuyerTimezoneClock";
import { QuickCopyButton } from "@/shared/components/QuickCopyButton";
import { Sheet } from "@/shared/components/ui/Sheet";
import { countryCodeToFlag } from "@/shared/utils/countryTimezone";
import { formatNumberVi } from "@/shared/utils/format";

interface OpportunityQuickDrawerProps {
  opportunity: Opportunity | null;
  onClose: () => void;
}

export function OpportunityQuickDrawer({
  opportunity: opp,
  onClose,
}: OpportunityQuickDrawerProps) {
  const activeLines = (opp?.line_items ?? []).filter((ln) => ln.is_active);
  const flag = countryCodeToFlag(opp?.buyer_country_code ?? opp?.destination_country_code);
  const isOverdueNa = Boolean(
    opp?.next_action_due_date &&
      opp.pipeline_stage !== "won" &&
      opp.pipeline_stage !== "lost" &&
      opp.next_action_due_date < new Date().toISOString().slice(0, 10)
  );

  return (
    <Sheet
      open={Boolean(opp)}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
      title={
        opp ? (
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-xs font-bold text-brand-700 bg-brand-50 border border-brand-200/70 rounded-md px-2 py-0.5">
              {opp.opportunity_code}
            </span>
            <QuickCopyButton
              value={opp.opportunity_code}
              label="Sao chép mã cơ hội"
              toastMessage={`Đã sao chép mã ${opp.opportunity_code}`}
            />
            <span className="truncate">{opp.opportunity_name}</span>
          </div>
        ) : (
          "Xem nhanh Cơ hội kinh doanh"
        )
      }
      description={
        opp
          ? `${flag ? `${flag} ` : ""}${opp.buyer_display_name ?? opp.buyer_code} · Phòng ${opp.department_code ?? "—"}`
          : undefined
      }
      headerBadges={
        opp ? (
          <>
            <span
              className={`rounded-full px-2.5 py-0.5 text-[11px] font-bold ring-1 ring-inset ring-black/5 ${
                OPPORTUNITY_STAGE_BADGE_CLASSES[opp.pipeline_stage]
              }`}
            >
              {OPPORTUNITY_STAGE_SHORT_LABELS[opp.pipeline_stage]}
            </span>
            {opp.won_type && (
              <span
                className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ring-1 ring-inset ring-black/5 ${
                  opp.won_type === "full_deposit"
                    ? "bg-emerald-100 text-emerald-800"
                    : "bg-amber-100 text-amber-900"
                }`}
              >
                {WON_TYPE_LABELS[opp.won_type]}
              </span>
            )}
            {opp.is_on_hold && (
              <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 text-amber-900 px-2.5 py-0.5 text-[11px] font-semibold ring-1 ring-inset ring-amber-200">
                <PauseCircle className="h-3 w-3" /> Tạm hoãn
              </span>
            )}
            {opp.priority && (
              <span
                className={`rounded-full px-2.5 py-0.5 text-[11px] font-bold ring-1 ring-inset ring-black/5 ${
                  PRIORITY_BADGE_CLASSES[opp.priority]
                }`}
              >
                Ưu tiên {opp.priority}
              </span>
            )}
            <span
              className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ring-1 ring-inset ring-black/5 ${
                DATA_COMPLETENESS_BADGE_CLASSES[opp.data_completeness] ??
                "bg-slate-100 text-slate-600"
              }`}
            >
              {DATA_COMPLETENESS_LABELS[opp.data_completeness] ?? opp.data_completeness}
            </span>
          </>
        ) : undefined
      }
      footer={
        opp ? (
          <>
            <div className="flex items-center gap-2">
              <Link
                to={`/opportunities/${opp.id}`}
                onClick={onClose}
                className="inline-flex items-center gap-1.5 rounded-xl bg-brand-600 hover:bg-brand-700 text-white px-4 py-2 text-xs font-semibold shadow-sm transition-colors"
              >
                Mở chi tiết Cơ hội
                <ArrowUpRight className="h-3.5 w-3.5" />
              </Link>
              <Link
                to={`/buyers/${opp.buyer_id}`}
                onClick={onClose}
                className="inline-flex items-center gap-1 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 px-3 py-2 text-xs font-medium transition-colors"
              >
                Hồ sơ Buyer 360°
              </Link>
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
      {opp && (
        <>
          {/* Mini 7-Stage Pipeline Progress */}
          <div className="bento-card p-3 space-y-2">
            <p className="text-[11px] font-semibold text-slate-500">Tiến trình Pipeline (7 giai đoạn)</p>
            <div className="grid grid-cols-7 gap-1">
              {OPPORTUNITY_STAGES_ORDER.map((st, idx) => {
                const isCurrent = opp.pipeline_stage === st;
                const currentIdx = OPPORTUNITY_STAGES_ORDER.indexOf(opp.pipeline_stage);
                const isPast =
                  opp.pipeline_stage !== "lost" && idx < currentIdx && st !== "lost";
                return (
                  <div
                    key={st}
                    title={`${idx + 1}. ${OPPORTUNITY_STAGE_SHORT_LABELS[st]}`}
                    className={`h-2 rounded-full transition-colors ${
                      isCurrent
                        ? st === "lost"
                          ? "bg-red-500"
                          : st === "won"
                            ? "bg-emerald-500"
                            : "bg-brand-600"
                        : isPast
                          ? "bg-brand-300"
                          : "bg-slate-100"
                    }`}
                  />
                );
              })}
            </div>
            <p className="text-[11px] text-slate-600">
              Hiện tại:{" "}
              <strong className="text-slate-900">
                {OPPORTUNITY_STAGE_SHORT_LABELS[opp.pipeline_stage]}
              </strong>
            </p>
          </div>

          {/* Buyer Local Timezone */}
          <BuyerTimezoneClock
            variant="card"
            countryCode={opp.buyer_country_code ?? opp.destination_country_code}
            cityOrPort={opp.destination_port}
          />

          {/* Profit & Commercial KPIs */}
          <div className="grid grid-cols-2 gap-2.5">
            <div className="bento-card p-3.5">
              <p className="text-[11px] text-slate-500 flex items-center gap-1">
                <Coins className="h-3.5 w-3.5 text-indigo-500" />
                Lợi nhuận dự kiến (USD)
              </p>
              <p className="text-base font-bold text-indigo-700 tabular-nums mt-1">
                {opp.is_profit_calculable && opp.estimated_profit_usd !== null
                  ? formatNumberVi(opp.estimated_profit_usd)
                  : "Chưa đủ dữ liệu"}
              </p>
              {opp.estimated_revenue_usd && (
                <p className="text-[11px] text-slate-500 tabular-nums mt-0.5">
                  DT dự kiến: {formatNumberVi(opp.estimated_revenue_usd)} USD
                </p>
              )}
            </div>

            <div className="bento-card p-3.5">
              <p className="text-[11px] text-slate-500">LN thực phân bổ (USD)</p>
              <p className="text-base font-bold text-emerald-700 tabular-nums mt-1">
                {formatNumberVi(opp.actual_allocated_profit_usd)}
              </p>
              <p className="text-[11px] text-slate-500 mt-0.5">
                Đồng tiền gốc: <strong className="font-mono">{opp.currency_code}</strong>
              </p>
            </div>

            <div className="bento-card p-3">
              <p className="text-[11px] text-slate-500">Phụ trách & Phòng</p>
              <p className="text-xs font-semibold text-slate-800 mt-0.5 flex items-center gap-1 truncate">
                <UserCheck className="h-3.5 w-3.5 text-brand-600 shrink-0" />
                {opp.owner_full_name ?? "Chờ phân công lại"}
              </p>
              <p className="text-[11px] text-slate-500 flex items-center gap-1 mt-0.5">
                <Building2 className="h-3 w-3 shrink-0" />
                Phòng {opp.department_code ?? "—"}
              </p>
            </div>

            <div className="bento-card p-3">
              <p className="text-[11px] text-slate-500">Hạn Next Action</p>
              <p
                className={`text-xs font-semibold tabular-nums mt-0.5 flex items-center gap-1 ${
                  isOverdueNa ? "text-red-700" : "text-slate-800"
                }`}
              >
                <CalendarClock className="h-3.5 w-3.5 shrink-0" />
                {opp.next_action_due_date ?? "Chưa đặt"}
                {isOverdueNa && (
                  <span className="rounded-full bg-red-100 text-red-700 px-1.5 py-0.5 text-[10px]">
                    Quá hạn
                  </span>
                )}
              </p>
              <p className="text-[11px] text-slate-500 mt-0.5 truncate">
                Incoterms: <strong>{opp.incoterms || "—"}</strong>
              </p>
            </div>
          </div>

          {/* Commercial Terms */}
          <div className="bento-card p-4 space-y-2 text-xs">
            <h3 className="text-xs font-bold text-slate-900 uppercase tracking-wide flex items-center gap-1.5">
              <Globe className="h-3.5 w-3.5 text-brand-600" />
              Điều kiện giao hàng & Thanh toán
            </h3>
            <div className="grid grid-cols-2 gap-2 text-slate-600">
              <div>
                <span className="text-[11px] text-slate-400 block">Cảng đến / Quốc gia đích</span>
                <strong className="text-slate-800">
                  {[opp.destination_port, opp.destination_country_code].filter(Boolean).join(", ") ||
                    "—"}
                </strong>
              </div>
              <div>
                <span className="text-[11px] text-slate-400 block">Điều khoản thanh toán</span>
                <strong className="text-slate-800">{opp.payment_terms || "—"}</strong>
              </div>
            </div>
            {opp.buying_requirement && (
              <div className="pt-1.5 border-t border-slate-100">
                <span className="text-[11px] text-slate-400 block">Yêu cầu mua hàng</span>
                <p className="text-slate-700 mt-0.5">{opp.buying_requirement}</p>
              </div>
            )}
          </div>

          {/* Active Line Items */}
          <div className="bento-card p-4 space-y-2.5 text-xs">
            <h3 className="text-xs font-bold text-slate-900 uppercase tracking-wide flex items-center gap-1.5">
              <Package className="h-3.5 w-3.5 text-indigo-600" />
              Dòng sản phẩm ({activeLines.length})
            </h3>
            {activeLines.length === 0 ? (
              <p className="text-slate-400">Chưa có dòng sản phẩm hoạt động.</p>
            ) : (
              <div className="space-y-1.5">
                {activeLines.map((ln) => (
                  <div
                    key={ln.id}
                    className="rounded-xl bg-[#F8FAFF] border border-slate-200/70 p-2.5 flex items-center justify-between gap-2"
                  >
                    <div className="min-w-0">
                      <p className="font-semibold text-slate-900 truncate">{ln.product_name}</p>
                      <p className="text-[11px] text-slate-500 truncate">
                        {ln.product_group_name ?? "Sản phẩm"}
                        {ln.quantity ? ` · ${formatNumberVi(ln.quantity)} ${ln.unit ?? ""}` : ""}
                      </p>
                    </div>
                    <div className="text-right shrink-0 tabular-nums">
                      {ln.is_calculable && ln.estimated_profit_usd !== null ? (
                        <span className="font-bold text-indigo-700 block">
                          {formatNumberVi(ln.estimated_profit_usd)} USD
                        </span>
                      ) : (
                        <span className="text-[10px] text-amber-700">Chưa đủ giá</span>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </>
      )}
    </Sheet>
  );
}
