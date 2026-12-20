import { useEffect, useState } from "react";
import { Bookmark, BookmarkPlus, Trash2, X } from "lucide-react";

import { useAuth } from "@/shared/auth/AuthContext";
import { cn } from "@/shared/lib/cn";

export interface SavedViewPreset {
  id: string;
  label: string;
  params: Record<string, string>;
  badgeTone?: "default" | "danger" | "warning" | "success" | "brand";
}

interface StoredCustomView {
  id: string;
  label: string;
  params: Record<string, string>;
}

interface SavedViewsBarProps {
  /** Storage namespace, e.g. "buyers" or "opportunities" */
  scopeKey: string;
  presets: SavedViewPreset[];
  /** Current normalized filter map (non-empty keys only, excluding `page`) */
  currentParams: Record<string, string>;
  onApplyView: (params: Record<string, string>) => void;
  className?: string;
}

function normalizeParams(params: Record<string, string>): Record<string, string> {
  const out: Record<string, string> = {};
  Object.keys(params)
    .sort()
    .forEach((k) => {
      const val = params[k]?.trim();
      if (val && k !== "page") {
        out[k] = val;
      }
    });
  return out;
}

function paramsEqual(a: Record<string, string>, b: Record<string, string>): boolean {
  const na = normalizeParams(a);
  const nb = normalizeParams(b);
  const keysA = Object.keys(na);
  const keysB = Object.keys(nb);
  if (keysA.length !== keysB.length) return false;
  return keysA.every((k) => na[k] === nb[k]);
}

export function SavedViewsBar({
  scopeKey,
  presets,
  currentParams,
  onApplyView,
  className,
}: SavedViewsBarProps) {
  const { user } = useAuth();
  const storageKey = `nuoiheomo_saved_views_${scopeKey}_${user?.user_id ?? "anon"}`;

  const [customViews, setCustomViews] = useState<StoredCustomView[]>([]);
  const [savingOpen, setSavingOpen] = useState(false);
  const [newLabel, setNewLabel] = useState("");

  useEffect(() => {
    try {
      const raw = window.localStorage.getItem(storageKey);
      if (!raw) {
        setCustomViews([]);
        return;
      }
      const parsed = JSON.parse(raw) as StoredCustomView[];
      setCustomViews(Array.isArray(parsed) ? parsed : []);
    } catch {
      setCustomViews([]);
    }
  }, [storageKey]);

  const normalizedCurrent = normalizeParams(currentParams);
  const hasCurrentFilters = Object.keys(normalizedCurrent).length > 0;

  function persist(next: StoredCustomView[]) {
    setCustomViews(next);
    try {
      window.localStorage.setItem(storageKey, JSON.stringify(next));
    } catch {
      // Ignore storage quota errors
    }
  }

  function handleSaveCurrentView() {
    const trimmed = newLabel.trim();
    if (!trimmed || !hasCurrentFilters) return;
    const created: StoredCustomView = {
      id: `custom_${Date.now()}`,
      label: trimmed,
      params: normalizedCurrent,
    };
    persist([...customViews, created]);
    setNewLabel("");
    setSavingOpen(false);
  }

  function handleDeleteView(id: string) {
    persist(customViews.filter((v) => v.id !== id));
  }

  return (
    <div className={cn("flex flex-wrap items-center gap-1.5", className)}>
      {presets.map((preset) => {
        const active = paramsEqual(normalizedCurrent, preset.params);
        return (
          <button
            key={preset.id}
            type="button"
            onClick={() => onApplyView(preset.params)}
            className={cn(
              "inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium transition-all border",
              active
                ? "bg-brand-600 text-white border-brand-600 shadow-xs"
                : preset.badgeTone === "danger"
                  ? "bg-white text-red-700 border-red-200/80 hover:bg-red-50"
                  : preset.badgeTone === "warning"
                    ? "bg-white text-amber-800 border-amber-200/80 hover:bg-amber-50"
                    : "bg-white text-slate-600 border-slate-200/80 hover:bg-slate-50 hover:text-slate-900"
            )}
          >
            {preset.label}
          </button>
        );
      })}

      {customViews.map((view) => {
        const active = paramsEqual(normalizedCurrent, view.params);
        return (
          <div
            key={view.id}
            className={cn(
              "inline-flex items-center rounded-full border text-xs font-medium transition-all overflow-hidden",
              active
                ? "bg-brand-600 text-white border-brand-600 shadow-xs"
                : "bg-indigo-50/70 text-indigo-800 border-indigo-200/80 hover:bg-indigo-100/70"
            )}
          >
            <button
              type="button"
              onClick={() => onApplyView(view.params)}
              className="inline-flex items-center gap-1 pl-2.5 pr-1.5 py-1"
            >
              <Bookmark className="h-3 w-3 shrink-0" />
              <span>{view.label}</span>
            </button>
            <button
              type="button"
              onClick={() => handleDeleteView(view.id)}
              title={`Xóa bộ lọc "${view.label}"`}
              aria-label={`Xóa bộ lọc ${view.label}`}
              className={cn(
                "pr-2 pl-1 py-1 transition-colors",
                active ? "hover:text-red-200" : "text-indigo-400 hover:text-red-600"
              )}
            >
              <Trash2 className="h-3 w-3" />
            </button>
          </div>
        );
      })}

      {hasCurrentFilters && !savingOpen && (
        <button
          type="button"
          onClick={() => setSavingOpen(true)}
          className="inline-flex items-center gap-1 rounded-full border border-dashed border-brand-300 bg-brand-50/50 hover:bg-brand-50 px-2.5 py-1 text-[11px] font-medium text-brand-700 transition-colors"
        >
          <BookmarkPlus className="h-3.5 w-3.5" />
          Lưu bộ lọc
        </button>
      )}

      {savingOpen && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            handleSaveCurrentView();
          }}
          className="inline-flex items-center gap-1 rounded-full bg-white border border-brand-300 pl-3 pr-1 py-0.5 shadow-sm"
        >
          <input
            type="text"
            value={newLabel}
            onChange={(e) => setNewLabel(e.target.value)}
            placeholder="Tên tab lọc nhanh..."
            autoFocus
            maxLength={32}
            className="w-36 text-xs text-slate-800 focus:outline-none bg-transparent"
          />
          <button
            type="submit"
            disabled={!newLabel.trim()}
            className="rounded-full bg-brand-600 text-white px-2.5 py-0.5 text-[11px] font-medium disabled:opacity-40"
          >
            Lưu
          </button>
          <button
            type="button"
            onClick={() => {
              setSavingOpen(false);
              setNewLabel("");
            }}
            aria-label="Hủy lưu bộ lọc"
            className="p-1 text-slate-400 hover:text-slate-700"
          >
            <X className="h-3 w-3" />
          </button>
        </form>
      )}
    </div>
  );
}
