import { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, ShieldAlert, X } from "lucide-react";

export interface ConfirmDetailItem {
  label: string;
  value: string;
}

export interface ConfirmModalConfig {
  title: string;
  description?: string;
  variant?: "primary" | "warning" | "danger";
  confirmLabel?: string;
  details: ConfirmDetailItem[];
  onConfirm: () => unknown | Promise<unknown>;
}

interface ConfirmModalProps {
  config: ConfirmModalConfig | null;
  isSubmitting?: boolean;
  onClose: () => void;
}

export function ConfirmModal({ config, isSubmitting = false, onClose }: ConfirmModalProps) {
  const [localSubmitting, setLocalSubmitting] = useState(false);
  const busy = isSubmitting || localSubmitting;

  useEffect(() => {
    if (!config) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !busy) onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [config, busy, onClose]);

  if (!config) return null;

  const variant = config.variant ?? "primary";
  const Icon =
    variant === "danger"
      ? ShieldAlert
      : variant === "warning"
        ? AlertTriangle
        : CheckCircle2;

  const iconStyle =
    variant === "danger"
      ? "bg-red-100 text-red-600"
      : variant === "warning"
        ? "bg-amber-100 text-amber-700"
        : "bg-brand-100 text-brand-700";

  const confirmBtnStyle =
    variant === "danger"
      ? "bg-red-600 hover:bg-red-700 text-white"
      : variant === "warning"
        ? "bg-amber-600 hover:bg-amber-700 text-white"
        : "bg-brand-600 hover:bg-brand-700 text-white";

  async function handleConfirm() {
    if (!config || busy) return;
    setLocalSubmitting(true);
    try {
      await config.onConfirm();
    } catch {
      // Errors are surfaced by the caller's mutation / banner handlers.
    } finally {
      setLocalSubmitting(false);
      onClose();
    }
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="confirm-modal-title"
      className="fixed inset-0 z-[60] flex items-center justify-center bg-slate-950/55 p-4 backdrop-blur-[1px]"
    >
      <div className="bg-white rounded-2xl shadow-xl border border-slate-200 w-full max-w-md max-h-[90vh] flex flex-col overflow-hidden">
        {/* Header */}
        <div className="shrink-0 px-5 py-4 border-b border-slate-100 flex items-start justify-between gap-3">
          <div className="flex items-start gap-3">
            <span className={`p-2 rounded-xl shrink-0 ${iconStyle}`}>
              <Icon className="h-5 w-5" />
            </span>
            <div>
              <h3
                id="confirm-modal-title"
                className="text-sm sm:text-base font-bold text-slate-900"
              >
                {config.title}
              </h3>
              {config.description && (
                <p className="text-xs text-slate-500 mt-0.5 leading-relaxed">
                  {config.description}
                </p>
              )}
            </div>
          </div>
          <button
            type="button"
            disabled={busy}
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 disabled:opacity-40"
            aria-label="Đóng"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Summary Preview */}
        <div className="flex-1 min-h-0 px-5 py-4 space-y-2.5 overflow-y-auto">
          <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
            Thông tin xác nhận trước khi thực hiện
          </p>
          <dl className="rounded-xl bg-slate-50 border border-slate-200 divide-y divide-slate-200/70 text-xs">
            {config.details.map((item, idx) => (
              <div
                key={`${item.label}-${idx}`}
                className="px-3.5 py-2 flex items-start justify-between gap-4"
              >
                <dt className="text-slate-500 shrink-0">{item.label}</dt>
                <dd className="font-semibold text-slate-900 text-right break-words">
                  {item.value || "—"}
                </dd>
              </div>
            ))}
          </dl>
        </div>

        {/* Actions */}
        <div className="shrink-0 px-5 py-3.5 bg-slate-50 border-t border-slate-200 flex items-center justify-end gap-2">
          <button
            type="button"
            disabled={busy}
            onClick={onClose}
            className="rounded-lg border border-slate-300 bg-white hover:bg-slate-100 text-slate-700 px-3.5 py-1.5 text-xs font-medium disabled:opacity-50"
          >
            Hủy bỏ
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => void handleConfirm()}
            className={`rounded-lg px-4 py-1.5 text-xs font-semibold shadow-sm disabled:opacity-50 transition-colors ${confirmBtnStyle}`}
          >
            {busy ? "Đang xử lý..." : (config.confirmLabel ?? "Xác nhận thực hiện")}
          </button>
        </div>
      </div>
    </div>
  );
}
