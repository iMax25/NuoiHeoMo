import { useState } from "react";


export interface ChartDatum {
  key: string;
  label: string;
  value: number;
  color?: string;
}

export interface TrendPoint {
  label: string;
  primary: number;
  secondary?: number;
}

export interface GroupedSeries {
  key: string;
  label: string;
  color: string;
}

export interface GroupedDatum {
  label: string;
  subLabel?: string;
  values: Record<string, number>;
}

const DEFAULT_PALETTE = [
  "#3b82f6", // blue
  "#10b981", // emerald
  "#f59e0b", // amber
  "#8b5cf6", // violet
  "#06b6d4", // cyan
  "#ef4444", // red
  "#6366f1", // indigo
  "#14b8a6", // teal
];

/* -------------------------------------------------------------------------- */
/* 1. Donut Chart                                                             */
/* -------------------------------------------------------------------------- */
interface DonutChartProps {
  data: ChartDatum[];
  centerLabel?: string;
  emptyText?: string;
}

export function DonutChart({
  data,
  centerLabel,
  emptyText,
}: DonutChartProps) {
  const [hoveredKey, setHoveredKey] = useState<string | null>(null);
  const total = data.reduce((acc, item) => acc + item.value, 0);
  const resolvedCenterLabel = centerLabel ?? "Tổng khách hàng";
  const resolvedEmptyText =
    emptyText ?? "Chưa có dữ liệu trong phạm vi hiện tại.";

  if (total === 0) {
    return (
      <div className="flex flex-col items-center justify-center py-10 text-xs text-slate-400">
        <div className="h-28 w-28 rounded-full border-[14px] border-slate-100 flex items-center justify-center mb-3">
          <span className="text-lg font-bold text-slate-300">0</span>
        </div>
        <p>{resolvedEmptyText}</p>
      </div>
    );
  }

  const radius = 58;
  const strokeWidth = 22;
  const circumference = 2 * Math.PI * radius;

  let cumulative = 0;
  const slices = data
    .filter((d) => d.value > 0)
    .map((item, idx) => {
      const fraction = item.value / total;
      const dashLength = fraction * circumference;
      const dashOffset = -cumulative * circumference;
      cumulative += fraction;
      return {
        ...item,
        color: item.color ?? DEFAULT_PALETTE[idx % DEFAULT_PALETTE.length],
        fraction,
        dashLength,
        dashOffset,
      };
    });

  const activeSlice = slices.find((s) => s.key === hoveredKey) ?? null;

  return (
    <div className="flex flex-col sm:flex-row items-center gap-6">
      <div className="relative shrink-0">
        <svg viewBox="0 0 160 160" className="w-40 h-40 -rotate-90">
          <circle
            cx="80"
            cy="80"
            r={radius}
            fill="transparent"
            stroke="#f1f5f9"
            strokeWidth={strokeWidth}
          />
          {slices.map((s) => {
            const isHovered = hoveredKey === s.key;
            const isDimmed = hoveredKey !== null && !isHovered;
            return (
              <circle
                key={s.key}
                cx="80"
                cy="80"
                r={radius}
                fill="transparent"
                stroke={s.color}
                strokeWidth={isHovered ? strokeWidth + 4 : strokeWidth}
                strokeDasharray={`${Math.max(s.dashLength - 1.5, 0.5)} ${circumference}`}
                strokeDashoffset={s.dashOffset}
                className="transition-all duration-200 cursor-pointer"
                style={{ opacity: isDimmed ? 0.35 : 1 }}
                onMouseEnter={() => setHoveredKey(s.key)}
                onMouseLeave={() => setHoveredKey(null)}
              />
            );
          })}
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none text-center px-3 tabular-nums">
          <span className="text-2xl font-bold text-slate-900">
            {activeSlice ? activeSlice.value : total}
          </span>
          <span className="text-[11px] text-slate-500 leading-tight max-w-[92px] truncate">
            {activeSlice ? `${(activeSlice.fraction * 100).toFixed(0)}%` : resolvedCenterLabel}
          </span>
        </div>
      </div>

      <div className="w-full space-y-2">
        {data.map((item, idx) => {
          const color = item.color ?? DEFAULT_PALETTE[idx % DEFAULT_PALETTE.length];
          const pct = total > 0 ? Math.round((item.value / total) * 100) : 0;
          const isHovered = hoveredKey === item.key;
          return (
            <div
              key={item.key}
              onMouseEnter={() => setHoveredKey(item.key)}
              onMouseLeave={() => setHoveredKey(null)}
              className={`flex items-center justify-between gap-2 px-2.5 py-1.5 rounded-lg transition-colors cursor-default ${
                isHovered ? "bg-slate-100" : "hover:bg-slate-50"
              }`}
            >
              <div className="flex items-center gap-2 min-w-0">
                <span
                  className="h-2.5 w-2.5 rounded-full shrink-0"
                  style={{ backgroundColor: color }}
                />
                <span className="text-xs sm:text-sm text-slate-700 truncate">{item.label}</span>
              </div>
              <div className="flex items-center gap-2 shrink-0 text-xs">
                <span className="font-semibold text-slate-900">{item.value}</span>
                <span className="text-slate-400 w-9 text-right">{pct}%</span>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* 2. Horizontal Bar Chart (Funnel / Breakdown / Alert Severity)              */
/* -------------------------------------------------------------------------- */
interface HorizontalBarChartProps {
  data: ChartDatum[];
  emptyText?: string;
  showPercentOfTotal?: boolean;
}

export function HorizontalBarChart({
  data,
  emptyText = "Chưa có dữ liệu.",
  showPercentOfTotal = true,
}: HorizontalBarChartProps) {
  const maxVal = Math.max(...data.map((d) => d.value), 0);
  const total = data.reduce((acc, d) => acc + d.value, 0);

  if (data.length === 0) {
    return <p className="text-xs text-slate-400 py-8 text-center">{emptyText}</p>;
  }

  return (
    <div className="space-y-3">
      {data.map((item, idx) => {
        const color = item.color ?? DEFAULT_PALETTE[idx % DEFAULT_PALETTE.length];
        const widthPct = maxVal > 0 ? Math.max((item.value / maxVal) * 100, item.value > 0 ? 4 : 0) : 0;
        const sharePct = total > 0 ? Math.round((item.value / total) * 100) : 0;
        return (
          <div key={item.key} className="space-y-1">
            <div className="flex items-center justify-between text-xs sm:text-sm">
              <span className="text-slate-700 font-medium truncate pr-2">{item.label}</span>
              <span className="shrink-0 tabular-nums">
                <strong className="text-slate-900">{item.value}</strong>
                {showPercentOfTotal && total > 0 && (
                  <span className="text-slate-400 text-xs ml-1.5">({sharePct}%)</span>
                )}
              </span>
            </div>
            <div className="h-2.5 w-full rounded-full bg-slate-100 overflow-hidden">
              <div
                className="h-full rounded-full transition-all duration-500"
                style={{ width: `${widthPct}%`, backgroundColor: color }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* 3. Dual-Series Trend Area / Line Chart                                     */
/* -------------------------------------------------------------------------- */
interface TrendAreaChartProps {
  data: TrendPoint[];
  primaryLabel: string;
  secondaryLabel?: string;
  primaryColor?: string;
  secondaryColor?: string;
  valueFormatter?: (value: number) => string;
  tickFormatter?: (value: number) => string;
}

export function TrendAreaChart({
  data,
  primaryLabel,
  secondaryLabel,
  primaryColor = "#3b82f6",
  secondaryColor = "#10b981",
  valueFormatter,
  tickFormatter,
}: TrendAreaChartProps) {
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);
  const fmtVal = (v: number) => (valueFormatter ? valueFormatter(v) : String(v));
  const fmtTick = (v: number) => (tickFormatter ? tickFormatter(v) : String(Math.round(v)));

  if (data.length === 0) {
    return (
      <p className="text-xs text-slate-400 py-8 text-center">
        {"Chưa có dữ liệu xu hướng."}
      </p>
    );
  }

  const width = 520;
  const height = 185;
  const padLeft = tickFormatter ? 52 : 34;
  const padRight = 18;
  const padTop = 18;
  const padBottom = 30;
  const plotW = width - padLeft - padRight;
  const plotH = height - padTop - padBottom;

  const rawMax = Math.max(
    ...data.map((d) => Math.max(d.primary, d.secondary ?? 0)),
    4
  );
  const yMax = Math.ceil(rawMax / 4) * 4;
  const yTicks = [0, yMax * 0.25, yMax * 0.5, yMax * 0.75, yMax];

  const getX = (i: number) =>
    data.length === 1 ? padLeft + plotW / 2 : padLeft + (i / (data.length - 1)) * plotW;
  const getY = (val: number) => padTop + plotH - (val / yMax) * plotH;

  const primaryLine = data.map((d, i) => `${i === 0 ? "M" : "L"} ${getX(i)} ${getY(d.primary)}`).join(" ");
  const primaryArea = `${primaryLine} L ${getX(data.length - 1)} ${padTop + plotH} L ${getX(0)} ${padTop + plotH} Z`;

  const hasSecondary = Boolean(secondaryLabel);
  const secondaryLine = hasSecondary
    ? data.map((d, i) => `${i === 0 ? "M" : "L"} ${getX(i)} ${getY(d.secondary ?? 0)}`).join(" ")
    : "";

  const activePoint = hoveredIdx !== null ? data[hoveredIdx] : null;
  const activePctX = hoveredIdx !== null ? (getX(hoveredIdx) / width) * 100 : 50;
  const tooltipAlignClass =
    activePctX < 22 ? "translate-x-0" : activePctX > 78 ? "-translate-x-full" : "-translate-x-1/2";

  return (
    <div className="space-y-3">
      {/* Static Legend — never changes height on hover */}
      <div className="flex flex-wrap items-center gap-4 text-xs min-h-[20px]">
        <span className="flex items-center gap-1.5 text-slate-700">
          <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: primaryColor }} />
          {primaryLabel}
        </span>
        {secondaryLabel && (
          <span className="flex items-center gap-1.5 text-slate-700">
            <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: secondaryColor }} />
            {secondaryLabel}
          </span>
        )}
      </div>

      <div className="relative w-full overflow-x-auto">
        {activePoint && (
          <div
            className={`pointer-events-none absolute top-1 z-20 rounded-lg bg-slate-900/95 text-white shadow-lg px-3 py-2 text-[11px] whitespace-nowrap transition-opacity duration-150 ${tooltipAlignClass}`}
            style={{ left: `${Math.min(Math.max(activePctX, 6), 94)}%` }}
          >
            <p className="font-semibold text-slate-100 mb-1">
              {"Tháng"} {activePoint.label}
            </p>
            <div className="space-y-0.5 tabular-nums">
              <div className="flex items-center justify-between gap-4">
                <span className="flex items-center gap-1.5 text-slate-300">
                  <span
                    className="h-2 w-2 rounded-full"
                    style={{ backgroundColor: primaryColor }}
                  />
                  {primaryLabel}
                </span>
                <strong>{fmtVal(activePoint.primary)}</strong>
              </div>
              {secondaryLabel && (
                <div className="flex items-center justify-between gap-4">
                  <span className="flex items-center gap-1.5 text-slate-300">
                    <span
                      className="h-2 w-2 rounded-full"
                      style={{ backgroundColor: secondaryColor }}
                    />
                    {secondaryLabel}
                  </span>
                  <strong>{fmtVal(activePoint.secondary ?? 0)}</strong>
                </div>
              )}
            </div>
          </div>
        )}

        <svg
          viewBox={`0 0 ${width} ${height}`}
          preserveAspectRatio="xMidYMid meet"
          className="w-full max-h-[240px] h-auto min-w-[320px] block"
          onMouseLeave={() => setHoveredIdx(null)}
        >
          <defs>
            <linearGradient id="trendPrimaryFill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={primaryColor} stopOpacity="0.24" />
              <stop offset="100%" stopColor={primaryColor} stopOpacity="0.02" />
            </linearGradient>
          </defs>

          {/* Horizontal gridlines & Y ticks */}
          {yTicks.map((tick) => {
            const y = getY(tick);
            return (
              <g key={tick}>
                <line
                  x1={padLeft}
                  y1={y}
                  x2={width - padRight}
                  y2={y}
                  stroke="#e2e8f0"
                  strokeDasharray="3 3"
                />
                <text
                  x={padLeft - 6}
                  y={y + 3.5}
                  textAnchor="end"
                  fontSize="10"
                  fill="#94a3b8"
                >
                  {fmtTick(tick)}
                </text>
              </g>
            );
          })}

          {/* Area & lines */}
          <path d={primaryArea} fill="url(#trendPrimaryFill)" />
          <path d={primaryLine} fill="none" stroke={primaryColor} strokeWidth="2.5" strokeLinejoin="round" />

          {hasSecondary && (
            <path
              d={secondaryLine}
              fill="none"
              stroke={secondaryColor}
              strokeWidth="2.5"
              strokeDasharray="5 3"
              strokeLinejoin="round"
            />
          )}

          {/* Vertical guide on hover */}
          {hoveredIdx !== null && (
            <line
              x1={getX(hoveredIdx)}
              y1={padTop}
              x2={getX(hoveredIdx)}
              y2={padTop + plotH}
              stroke="#94a3b8"
              strokeDasharray="3 3"
            />
          )}

          {/* Data dots, X-axis labels & interactive hover zones */}
          {data.map((d, i) => {
            const x = getX(i);
            const isHovered = hoveredIdx === i;
            const zoneW = plotW / Math.max(data.length - 1, 1);
            return (
              <g key={d.label}>
                <circle
                  cx={x}
                  cy={getY(d.primary)}
                  r={isHovered ? 5.5 : 3.5}
                  fill="#ffffff"
                  stroke={primaryColor}
                  strokeWidth="2.5"
                />
                {hasSecondary && (
                  <circle
                    cx={x}
                    cy={getY(d.secondary ?? 0)}
                    r={isHovered ? 5.5 : 3.5}
                    fill="#ffffff"
                    stroke={secondaryColor}
                    strokeWidth="2.5"
                  />
                )}
                <text
                  x={x}
                  y={height - 8}
                  textAnchor="middle"
                  fontSize="10.5"
                  fontWeight={isHovered ? 700 : 500}
                  fill={isHovered ? "#0f172a" : "#64748b"}
                >
                  {d.label}
                </text>
                <rect
                  x={Math.max(padLeft, x - zoneW / 2)}
                  y={padTop}
                  width={zoneW}
                  height={plotH + padBottom}
                  fill="transparent"
                  className="cursor-pointer"
                  onMouseEnter={() => setHoveredIdx(i)}
                />
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* 4. Multi-Series Grouped Vertical Bar Chart                                 */
/* -------------------------------------------------------------------------- */
interface GroupedBarChartProps {
  data: GroupedDatum[];
  series: GroupedSeries[];
  emptyText?: string;
  valueFormatter?: (value: number) => string;
  tickFormatter?: (value: number) => string;
}

export function GroupedBarChart({
  data,
  series,
  emptyText = "Chưa có dữ liệu so sánh.",
  valueFormatter,
  tickFormatter,
}: GroupedBarChartProps) {
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);
  const fmtVal = (v: number) => (valueFormatter ? valueFormatter(v) : String(v));
  const fmtTick = (v: number) => (tickFormatter ? tickFormatter(v) : String(Math.round(v)));

  if (data.length === 0) {
    return <p className="text-xs text-slate-400 py-8 text-center">{emptyText}</p>;
  }

  const groupSlotW = Math.max(58, series.length * 16 + 22);
  const padLeft = tickFormatter ? 54 : 36;
  const padRight = 16;
  const padTop = 18;
  const padBottom = 38;
  const width = Math.max(
    data.length <= 3 ? 340 : 460,
    padLeft + padRight + data.length * groupSlotW
  );
  const height = 200;
  const plotW = width - padLeft - padRight;
  const plotH = height - padTop - padBottom;

  const rawMax = Math.max(
    ...data.flatMap((d) => series.map((s) => d.values[s.key] ?? 0)),
    4
  );
  const yMax = Math.ceil(rawMax / 4) * 4;
  const yTicks = [0, yMax * 0.25, yMax * 0.5, yMax * 0.75, yMax];

  const getY = (val: number) => padTop + plotH - (val / yMax) * plotH;
  const slotW = plotW / data.length;
  const barGap = 3;
  const barW = Math.min(18, Math.max(6, (slotW - 18 - barGap * (series.length - 1)) / series.length));
  const groupBarsW = series.length * barW + (series.length - 1) * barGap;

  const activeItem = hoveredIdx !== null ? data[hoveredIdx] : null;
  const activeBarPctX =
    hoveredIdx !== null ? ((padLeft + (hoveredIdx + 0.5) * slotW) / width) * 100 : 50;
  const barTooltipAlignClass =
    activeBarPctX < 22
      ? "translate-x-0"
      : activeBarPctX > 78
        ? "-translate-x-full"
        : "-translate-x-1/2";

  return (
    <div className="space-y-3">
      {/* Static Legend — never shifts layout on hover */}
      <div className="flex flex-wrap items-center gap-3.5 text-xs min-h-[20px]">
        {series.map((s) => (
          <span key={s.key} className="flex items-center gap-1.5 text-slate-700">
            <span className="h-2.5 w-2.5 rounded-sm" style={{ backgroundColor: s.color }} />
            {s.label}
          </span>
        ))}
      </div>

      <div className="w-full overflow-x-auto pb-1">
        <div
          className="relative mx-auto"
          style={{
            minWidth: data.length <= 3 ? "260px" : `${Math.min(width, 640)}px`,
            maxWidth: data.length <= 3 ? "580px" : undefined,
          }}
          onMouseLeave={() => setHoveredIdx(null)}
        >
          {activeItem && (
            <div
              className={`pointer-events-none absolute top-1 z-20 rounded-lg bg-slate-900/95 text-white shadow-lg px-3 py-2 text-[11px] whitespace-nowrap transition-opacity duration-150 ${barTooltipAlignClass}`}
              style={{ left: `${Math.min(Math.max(activeBarPctX, 4), 96)}%` }}
            >
              <p className="font-semibold text-slate-100 mb-1">
                {activeItem.label}
                {activeItem.subLabel ? ` · ${activeItem.subLabel}` : ""}
              </p>
              <div className="space-y-0.5 tabular-nums">
                {series.map((s) => (
                  <div key={s.key} className="flex items-center justify-between gap-4">
                    <span className="flex items-center gap-1.5 text-slate-300">
                      <span
                        className="h-2 w-2 rounded-sm"
                        style={{ backgroundColor: s.color }}
                      />
                      {s.label}
                    </span>
                    <strong>{fmtVal(activeItem.values[s.key] ?? 0)}</strong>
                  </div>
                ))}
              </div>
            </div>
          )}

          <svg
            viewBox={`0 0 ${width} ${height}`}
            preserveAspectRatio="xMidYMid meet"
            className="w-full max-h-[240px] h-auto block"
          >
            {/* Gridlines */}
            {yTicks.map((tick) => {
              const y = getY(tick);
              return (
                <g key={tick}>
                  <line
                    x1={padLeft}
                    y1={y}
                    x2={width - padRight}
                    y2={y}
                    stroke="#e2e8f0"
                    strokeDasharray="3 3"
                  />
                  <text x={padLeft - 6} y={y + 3.5} textAnchor="end" fontSize="10" fill="#94a3b8">
                    {fmtTick(tick)}
                  </text>
                </g>
              );
            })}

            {/* Grouped bars */}
            {data.map((item, idx) => {
              const slotX = padLeft + idx * slotW;
              const startX = slotX + (slotW - groupBarsW) / 2;
              const isHovered = hoveredIdx === idx;
              return (
                <g
                  key={`${item.label}-${idx}`}
                  className="cursor-pointer"
                  onMouseEnter={() => setHoveredIdx(idx)}
                >
                  <rect
                    x={slotX + 2}
                    y={padTop}
                    width={slotW - 4}
                    height={plotH}
                    rx="6"
                    fill={isHovered ? "#f8fafc" : "transparent"}
                  />
                  {series.map((s, sIdx) => {
                    const val = item.values[s.key] ?? 0;
                    const barH = (val / yMax) * plotH;
                    const bx = startX + sIdx * (barW + barGap);
                    const by = padTop + plotH - barH;
                    return (
                      <rect
                        key={s.key}
                        x={bx}
                        y={by}
                        width={barW}
                        height={Math.max(barH, val > 0 ? 2 : 0)}
                        rx="3"
                        fill={s.color}
                        opacity={hoveredIdx !== null && !isHovered ? 0.45 : 1}
                        className="transition-opacity duration-150"
                      />
                    );
                  })}
                  <text
                    x={slotX + slotW / 2}
                    y={height - 18}
                    textAnchor="middle"
                    fontSize="11"
                    fontWeight={isHovered ? 700 : 600}
                    fill={isHovered ? "#0f172a" : "#334155"}
                  >
                    {item.label}
                  </text>
                  {item.subLabel && (
                    <text
                      x={slotX + slotW / 2}
                      y={height - 5}
                      textAnchor="middle"
                      fontSize="9.5"
                      fill="#94a3b8"
                    >
                      {item.subLabel}
                    </text>
                  )}
                </g>
              );
            })}
          </svg>
        </div>
      </div>
    </div>
  );
}
