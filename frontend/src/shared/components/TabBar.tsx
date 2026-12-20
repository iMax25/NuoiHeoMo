import type { LucideIcon } from "lucide-react";

export interface TabItem<T extends string = string> {
  id: T;
  label: string;
  count?: number;
  icon?: LucideIcon;
  disabled?: boolean;
}

interface TabBarProps<T extends string> {
  items: Array<TabItem<T>>;
  activeId: T;
  onChange: (id: T) => void;
  /**
   * - `primary`: Main page-level tabs (unified Viet Delta underline style with count pill).
   * - `segmented`: Secondary/sub-level tabs or inline toggles inside cards/panels.
   */
  variant?: "primary" | "segmented";
  className?: string;
}

export function TabBar<T extends string>({
  items,
  activeId,
  onChange,
  variant = "primary",
  className = "",
}: TabBarProps<T>) {
  if (variant === "segmented") {
    return (
      <div
        role="tablist"
        className={`inline-flex flex-wrap items-center rounded-lg bg-slate-100 border border-slate-200/80 p-0.5 text-xs ${className}`}
      >
        {items.map((item) => {
          const Icon = item.icon;
          const active = item.id === activeId;
          return (
            <button
              key={item.id}
              type="button"
              role="tab"
              aria-selected={active}
              disabled={item.disabled}
              onClick={() => onChange(item.id)}
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md font-medium whitespace-nowrap transition-all disabled:opacity-40 disabled:cursor-not-allowed ${
                active
                  ? "bg-white text-brand-700 shadow-sm font-semibold"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              {Icon && <Icon className="h-3.5 w-3.5 shrink-0" />}
              <span>{item.label}</span>
              {item.count !== undefined && (
                <span
                  className={`rounded-full px-1.5 py-0.2 text-[10px] font-semibold tabular-nums ${
                    active ? "bg-brand-100 text-brand-700" : "bg-slate-200/80 text-slate-600"
                  }`}
                >
                  {item.count}
                </span>
              )}
            </button>
          );
        })}
      </div>
    );
  }

  return (
    <div
      role="tablist"
      className={`border-b border-slate-200 flex items-center gap-1 overflow-x-auto overflow-y-hidden ${className}`}
    >
      {items.map((item) => {
        const Icon = item.icon;
        const active = item.id === activeId;
        return (
          <button
            key={item.id}
            type="button"
            role="tab"
            aria-selected={active}
            disabled={item.disabled}
            onClick={() => onChange(item.id)}
            className={`relative inline-flex items-center gap-1.5 px-3 py-2 text-xs sm:text-[13px] font-medium whitespace-nowrap border-b-2 transition-colors rounded-t-md disabled:opacity-40 disabled:cursor-not-allowed ${
              active
                ? "border-brand-600 text-brand-700 bg-brand-50/60 font-semibold"
                : "border-transparent text-slate-600 hover:text-slate-900 hover:bg-slate-100/70"
            }`}
          >
            {Icon && (
              <Icon
                className={`h-3.5 w-3.5 shrink-0 ${
                  active ? "text-brand-600" : "text-slate-400"
                }`}
              />
            )}
            <span>{item.label}</span>
            {item.count !== undefined && (
              <span
                className={`rounded-full px-1.5 py-0.5 text-[10px] leading-none font-semibold tabular-nums ${
                  active ? "bg-brand-100 text-brand-700" : "bg-slate-200/80 text-slate-600"
                }`}
              >
                {item.count}
              </span>
            )}
          </button>
        );
      })}
    </div>
  );
}
