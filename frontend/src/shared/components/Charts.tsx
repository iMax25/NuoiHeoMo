import { useId, useState } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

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
  "#3366f0", // Viet Delta corporate blue
  "#10b981", // emerald
  "#f59e0b", // amber
  "#8b5cf6", // violet
  "#06b6d4", // cyan
  "#ef4444", // red
  "#6366f1", // indigo
  "#14b8a6", // teal
];

/* -------------------------------------------------------------------------- */
/* 1. Donut Chart (Recharts PieChart)                                         */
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
      <div className="flex flex-col items-center justify-center py-8 text-xs text-slate-400">
        <div className="h-28 w-28 rounded-full border-[14px] border-slate-100 flex items-center justify-center mb-3">
          <span className="text-lg font-bold text-slate-300">0</span>
        </div>
        <p>{resolvedEmptyText}</p>
      </div>
    );
  }

  const slices = data
    .filter((d) => d.value > 0)
    .map((item, idx) => ({
      ...item,
      color: item.color ?? DEFAULT_PALETTE[idx % DEFAULT_PALETTE.length],
      fraction: item.value / total,
    }));

  const activeSlice = slices.find((s) => s.key === hoveredKey) ?? null;

  return (
    <div className="flex flex-col sm:flex-row items-center gap-5">
      <div className="relative shrink-0 w-40 h-40">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={slices}
              dataKey="value"
              nameKey="label"
              cx="50%"
              cy="50%"
              innerRadius={48}
              outerRadius={70}
              paddingAngle={2.5}
              cornerRadius={5}
              stroke="none"
              isAnimationActive={false}
              onMouseLeave={() => setHoveredKey(null)}
            >
              {slices.map((s) => {
                const isHovered = hoveredKey === s.key;
                const isDimmed = hoveredKey !== null && !isHovered;
                return (
                  <Cell
                    key={s.key}
                    fill={s.color}
                    fillOpacity={isDimmed ? 0.32 : 1}
                    className="cursor-pointer transition-opacity duration-200"
                    onMouseEnter={() => setHoveredKey(s.key)}
                  />
                );
              })}
            </Pie>
          </PieChart>
        </ResponsiveContainer>
        <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none text-center px-3 tabular-nums">
          <span className="text-2xl font-bold text-slate-900">
            {activeSlice ? activeSlice.value : total}
          </span>
          <span className="text-[11px] text-slate-500 leading-tight max-w-[88px] truncate">
            {activeSlice
              ? `${Math.round(activeSlice.fraction * 100)}%`
              : resolvedCenterLabel}
          </span>
        </div>
      </div>

      <div className="w-full space-y-1.5">
        {data.map((item, idx) => {
          const color = item.color ?? DEFAULT_PALETTE[idx % DEFAULT_PALETTE.length];
          const pct = total > 0 ? Math.round((item.value / total) * 100) : 0;
          const isHovered = hoveredKey === item.key;
          return (
            <div
              key={item.key}
              onMouseEnter={() => setHoveredKey(item.key)}
              onMouseLeave={() => setHoveredKey(null)}
              className={`flex items-center justify-between gap-2 px-2.5 py-1.5 rounded-xl transition-colors cursor-default ${
                isHovered ? "bg-slate-100/90" : "hover:bg-slate-50"
              }`}
            >
              <div className="flex items-center gap-2 min-w-0">
                <span
                  className="h-2.5 w-2.5 rounded-full shrink-0"
                  style={{ backgroundColor: color }}
                />
                <span className="text-xs sm:text-[13px] text-slate-700 truncate">
                  {item.label}
                </span>
              </div>
              <div className="flex items-center gap-2 shrink-0 text-xs tabular-nums">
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
/* 2. Horizontal Bar Chart (Clean Progress Bars for Funnel / Breakdown)       */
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
        const widthPct =
          maxVal > 0 ? Math.max((item.value / maxVal) * 100, item.value > 0 ? 4 : 0) : 0;
        const sharePct = total > 0 ? Math.round((item.value / total) * 100) : 0;
        return (
          <div key={item.key} className="space-y-1.5">
            <div className="flex items-center justify-between text-xs sm:text-[13px]">
              <span className="text-slate-700 font-medium truncate pr-2">
                {item.label}
              </span>
              <span className="shrink-0 tabular-nums">
                <strong className="text-slate-900">{item.value}</strong>
                {showPercentOfTotal && total > 0 && (
                  <span className="text-slate-400 text-[11px] ml-1.5">({sharePct}%)</span>
                )}
              </span>
            </div>
            <div className="h-2 w-full rounded-full bg-slate-100/90 overflow-hidden">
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
/* 3. Dual-Series Smooth Trend Area / Line Chart (Recharts AreaChart)         */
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
  primaryColor = "#3366f0",
  secondaryColor = "#10b981",
  valueFormatter,
  tickFormatter,
}: TrendAreaChartProps) {
  const gradId = useId().replace(/:/g, "");
  const fmtVal = (v: number) => (valueFormatter ? valueFormatter(v) : String(v));
  const fmtTick = (v: number) => (tickFormatter ? tickFormatter(v) : String(Math.round(v)));

  if (data.length === 0) {
    return (
      <p className="text-xs text-slate-400 py-8 text-center">
        Chưa có dữ liệu xu hướng.
      </p>
    );
  }

  return (
    <div className="space-y-2.5">
      <div className="flex flex-wrap items-center gap-4 text-xs min-h-[20px]">
        <span className="flex items-center gap-1.5 text-slate-700 font-medium">
          <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: primaryColor }} />
          {primaryLabel}
        </span>
        {secondaryLabel && (
          <span className="flex items-center gap-1.5 text-slate-700 font-medium">
            <span
              className="h-2.5 w-2.5 rounded-full"
              style={{ backgroundColor: secondaryColor }}
            />
            {secondaryLabel}
          </span>
        )}
      </div>

      <div className="w-full h-[215px]">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart
            data={data}
            margin={{ top: 10, right: 12, left: tickFormatter ? 4 : -14, bottom: 0 }}
          >
            <defs>
              <linearGradient id={`areaGrad_${gradId}`} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={primaryColor} stopOpacity={0.22} />
                <stop offset="95%" stopColor={primaryColor} stopOpacity={0.01} />
              </linearGradient>
            </defs>
            <CartesianGrid
              vertical={false}
              stroke="#eef2f8"
              strokeDasharray="3 3"
            />
            <XAxis
              dataKey="label"
              axisLine={false}
              tickLine={false}
              tick={{ fill: "#64748b", fontSize: 11 }}
              dy={6}
            />
            <YAxis
              axisLine={false}
              tickLine={false}
              tick={{ fill: "#94a3b8", fontSize: 10.5 }}
              tickFormatter={fmtTick}
              width={tickFormatter ? 52 : 36}
            />
            <Tooltip
              cursor={{ stroke: "#cbd5e1", strokeWidth: 1, strokeDasharray: "3 3" }}
              content={({ active, payload, label }) => {
                if (!active || !payload?.length) return null;
                return (
                  <div className="rounded-xl bg-slate-900/95 text-white shadow-xl px-3 py-2 text-[11px] space-y-1 border border-slate-700/60">
                    <p className="font-semibold text-slate-100">Tháng {label}</p>
                    <div className="space-y-0.5 tabular-nums">
                      {payload.map((entry) => (
                        <div
                          key={String(entry.dataKey)}
                          className="flex items-center justify-between gap-4"
                        >
                          <span className="flex items-center gap-1.5 text-slate-300">
                            <span
                              className="h-2 w-2 rounded-full"
                              style={{ backgroundColor: String(entry.color) }}
                            />
                            {entry.name}
                          </span>
                          <strong>{fmtVal(Number(entry.value ?? 0))}</strong>
                        </div>
                      ))}
                    </div>
                  </div>
                );
              }}
            />
            <Area
              type="monotone"
              dataKey="primary"
              name={primaryLabel}
              stroke={primaryColor}
              strokeWidth={2.5}
              fill={`url(#areaGrad_${gradId})`}
              activeDot={{ r: 5, fill: "#ffffff", stroke: primaryColor, strokeWidth: 2.5 }}
              isAnimationActive={false}
            />
            {secondaryLabel && (
              <Area
                type="monotone"
                dataKey="secondary"
                name={secondaryLabel}
                stroke={secondaryColor}
                strokeWidth={2.25}
                strokeDasharray="5 3"
                fill="none"
                activeDot={{ r: 5, fill: "#ffffff", stroke: secondaryColor, strokeWidth: 2.5 }}
                isAnimationActive={false}
              />
            )}
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* 4. Multi-Series Grouped Vertical Bar Chart (Recharts BarChart)             */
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
  const fmtVal = (v: number) => (valueFormatter ? valueFormatter(v) : String(v));
  const fmtTick = (v: number) => (tickFormatter ? tickFormatter(v) : String(Math.round(v)));

  if (data.length === 0) {
    return <p className="text-xs text-slate-400 py-8 text-center">{emptyText}</p>;
  }

  const flatData = data.map((d) => ({
    label: d.label,
    subLabel: d.subLabel,
    ...d.values,
  }));

  return (
    <div className="space-y-2.5">
      <div className="flex flex-wrap items-center gap-3.5 text-xs min-h-[20px]">
        {series.map((s) => (
          <span key={s.key} className="flex items-center gap-1.5 text-slate-700 font-medium">
            <span className="h-2.5 w-2.5 rounded-sm" style={{ backgroundColor: s.color }} />
            {s.label}
          </span>
        ))}
      </div>

      <div className="w-full h-[215px]">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={flatData}
            barGap={4}
            margin={{ top: 10, right: 12, left: tickFormatter ? 4 : -14, bottom: 2 }}
          >
            <CartesianGrid vertical={false} stroke="#eef2f8" strokeDasharray="3 3" />
            <XAxis
              dataKey="label"
              axisLine={false}
              tickLine={false}
              tick={{ fill: "#334155", fontSize: 11, fontWeight: 500 }}
              dy={4}
            />
            <YAxis
              axisLine={false}
              tickLine={false}
              tick={{ fill: "#94a3b8", fontSize: 10.5 }}
              tickFormatter={fmtTick}
              width={tickFormatter ? 52 : 36}
            />
            <Tooltip
              cursor={{ fill: "#f1f5fe", radius: 8 }}
              content={({ active, payload }) => {
                if (!active || !payload?.length) return null;
                const row = payload[0]?.payload as { label?: string; subLabel?: string } | undefined;
                return (
                  <div className="rounded-xl bg-slate-900/95 text-white shadow-xl px-3 py-2 text-[11px] space-y-1 border border-slate-700/60">
                    <p className="font-semibold text-slate-100">
                      {row?.label}
                      {row?.subLabel ? ` · ${row.subLabel}` : ""}
                    </p>
                    <div className="space-y-0.5 tabular-nums">
                      {payload.map((entry) => (
                        <div
                          key={String(entry.dataKey)}
                          className="flex items-center justify-between gap-4"
                        >
                          <span className="flex items-center gap-1.5 text-slate-300">
                            <span
                              className="h-2 w-2 rounded-sm"
                              style={{ backgroundColor: String(entry.color) }}
                            />
                            {entry.name}
                          </span>
                          <strong>{fmtVal(Number(entry.value ?? 0))}</strong>
                        </div>
                      ))}
                    </div>
                  </div>
                );
              }}
            />
            {series.map((s) => (
              <Bar
                key={s.key}
                dataKey={s.key}
                name={s.label}
                fill={s.color}
                radius={[5, 5, 0, 0]}
                maxBarSize={26}
                isAnimationActive={false}
              />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* 5. Bento Semi-Circle Gauge (Inspired by Bento Fintech Status Card)         */
/* -------------------------------------------------------------------------- */
interface SemiCircleGaugeProps {
  /** Percentage from 0 to 100 */
  percent: number;
  label?: string;
  subLabel?: string;
  color?: string;
  trackColor?: string;
}

export function SemiCircleGauge({
  percent,
  label,
  subLabel,
  color = "#4f83fe",
  trackColor = "#e6eefc",
}: SemiCircleGaugeProps) {
  const clamped = Math.max(0, Math.min(100, Math.round(percent)));
  const gaugeData = [
    { name: "filled", value: clamped },
    { name: "rest", value: Math.max(0, 100 - clamped) },
  ];

  return (
    <div className="flex flex-col items-center">
      <div className="relative w-48 h-28">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={gaugeData}
              dataKey="value"
              cx="50%"
              cy="86%"
              startAngle={180}
              endAngle={0}
              innerRadius={56}
              outerRadius={76}
              cornerRadius={8}
              paddingAngle={0}
              stroke="none"
              isAnimationActive={false}
            >
              <Cell fill={color} />
              <Cell fill={trackColor} />
            </Pie>
          </PieChart>
        </ResponsiveContainer>
        <div className="absolute inset-x-0 bottom-2 flex flex-col items-center pointer-events-none tabular-nums">
          <span className="text-2xl font-bold text-slate-900 leading-none">
            {clamped}%
          </span>
          {label && (
            <span className="text-[11px] font-medium text-slate-500 mt-1">
              {label}
            </span>
          )}
        </div>
      </div>
      {subLabel && (
        <p className="text-xs text-slate-500 text-center mt-0.5">{subLabel}</p>
      )}
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* 6. Mini Bento KPI Sparkline (Line or Micro Bar)                            */
/* -------------------------------------------------------------------------- */
interface MiniSparklineProps {
  values: number[];
  variant?: "line" | "bar";
  color?: string;
  className?: string;
}

export function MiniSparkline({
  values,
  variant = "line",
  color = "#3366f0",
  className = "w-20 h-9",
}: MiniSparklineProps) {
  const safeValues = values.length > 0 ? values : [0, 0, 0, 0];
  const chartData = safeValues.map((v, i) => ({ i, v }));

  return (
    <div className={className} aria-hidden="true">
      <ResponsiveContainer width="100%" height="100%">
        {variant === "bar" ? (
          <BarChart data={chartData} margin={{ top: 2, right: 0, bottom: 2, left: 0 }}>
            <Bar
              dataKey="v"
              fill={color}
              radius={[3, 3, 3, 3]}
              maxBarSize={7}
              isAnimationActive={false}
            />
          </BarChart>
        ) : (
          <LineChart data={chartData} margin={{ top: 4, right: 3, bottom: 4, left: 3 }}>
            <Line
              type="monotone"
              dataKey="v"
              stroke={color}
              strokeWidth={2.25}
              dot={false}
              isAnimationActive={false}
            />
          </LineChart>
        )}
      </ResponsiveContainer>
    </div>
  );
}
