import { useEffect, useState } from "react";
import { Clock } from "lucide-react";

import { cn } from "@/shared/lib/cn";
import { countryCodeToFlag, getBuyerLocalTime } from "@/shared/utils/countryTimezone";

interface BuyerTimezoneClockProps {
  countryCode?: string | null;
  countryName?: string | null;
  cityOrPort?: string | null;
  variant?: "pill" | "card";
  className?: string;
}

export function BuyerTimezoneClock({
  countryCode,
  countryName,
  cityOrPort,
  variant = "pill",
  className,
}: BuyerTimezoneClockProps) {
  const [now, setNow] = useState(() => new Date());

  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 30_000);
    return () => window.clearInterval(timer);
  }, []);

  const info = getBuyerLocalTime(countryCode, cityOrPort, countryName, now);
  if (!info) return null;

  const flag = countryCodeToFlag(countryCode);
  const dotClass =
    info.businessStatus === "business"
      ? "bg-emerald-500"
      : info.businessStatus === "off_hours"
        ? "bg-amber-400"
        : "bg-slate-400";
  const badgeClass =
    info.businessStatus === "business"
      ? "bg-emerald-50 text-emerald-700 border-emerald-200/80"
      : info.businessStatus === "off_hours"
        ? "bg-amber-50 text-amber-800 border-amber-200/80"
        : "bg-slate-100 text-slate-600 border-slate-200";

  if (variant === "card") {
    return (
      <div
        className={cn(
          "rounded-2xl border border-slate-200/75 bg-white shadow-bento p-3.5 space-y-1.5",
          className
        )}
      >
        <div className="flex items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-slate-500">
            <Clock className="h-3.5 w-3.5 text-brand-600" />
            Giờ địa phương khách hàng
          </span>
          <span
            className={cn(
              "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-semibold",
              badgeClass
            )}
          >
            <span className={cn("h-1.5 w-1.5 rounded-full", dotClass)} />
            {info.businessStatusLabel}
          </span>
        </div>
        <div className="flex items-baseline justify-between gap-2">
          <span className="text-lg font-bold text-slate-900 tabular-nums tracking-tight">
            {info.formattedTime}
            <span className="ml-1.5 text-xs font-medium text-slate-500">
              ({info.shortZone})
            </span>
          </span>
          <span className="text-[11px] text-slate-600 truncate">
            {flag ? `${flag} ` : ""}
            {info.weekday}, {info.locationLabel}
          </span>
        </div>
      </div>
    );
  }

  return (
    <span
      title={`Giờ hiện tại tại ${info.locationLabel} (${info.timeZone}) — ${info.businessStatusLabel}`}
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium tabular-nums",
        badgeClass,
        className
      )}
    >
      <span className={cn("h-1.5 w-1.5 rounded-full shrink-0", dotClass)} />
      <Clock className="h-3 w-3 shrink-0 opacity-75" />
      <span>
        {info.formattedTime} · {info.locationLabel}
      </span>
    </span>
  );
}
