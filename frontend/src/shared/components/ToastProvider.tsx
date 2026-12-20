import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { AlertTriangle, CheckCircle2, Info, X, XCircle } from "lucide-react";

export type ToastVariant = "success" | "error" | "warning" | "info";

export type NotifyPayload =
  | {
      type: "ok" | "err" | ToastVariant;
      text: string;
      durationMs?: number;
    }
  | null;

interface ToastItem {
  id: string;
  variant: ToastVariant;
  text: string;
  durationMs: number;
  createdAt: number;
}

export interface ToastContextValue {
  notify: (payload: NotifyPayload) => void;
  success: (text: string, durationMs?: number) => void;
  error: (text: string, durationMs?: number) => void;
  warning: (text: string, durationMs?: number) => void;
  info: (text: string, durationMs?: number) => void;
  dismiss: (id: string) => void;
  clearAll: () => void;
}

const ToastContext = createContext<ToastContextValue | null>(null);

const MAX_TOASTS = 5;
const DEDUPE_WINDOW_MS = 600;

function resolveVariant(type: "ok" | "err" | ToastVariant): ToastVariant {
  if (type === "ok") return "success";
  if (type === "err") return "error";
  return type;
}

function defaultDuration(variant: ToastVariant): number {
  return variant === "error" || variant === "warning" ? 6500 : 4500;
}

function nextToastId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `toast-${Date.now()}-${Math.random().toString(36).slice(2, 9)}`;
}

const VARIANT_STYLES: Record<
  ToastVariant,
  {
    border: string;
    iconBg: string;
    iconColor: string;
    title: string;
    Icon: typeof CheckCircle2;
  }
> = {
  success: {
    border: "border-l-emerald-500 border-emerald-200/90",
    iconBg: "bg-emerald-50",
    iconColor: "text-emerald-600",
    title: "Thành công",
    Icon: CheckCircle2,
  },
  error: {
    border: "border-l-red-500 border-red-200/90",
    iconBg: "bg-red-50",
    iconColor: "text-red-600",
    title: "Lỗi",
    Icon: XCircle,
  },
  warning: {
    border: "border-l-amber-500 border-amber-200/90",
    iconBg: "bg-amber-50",
    iconColor: "text-amber-600",
    title: "Lưu ý",
    Icon: AlertTriangle,
  },
  info: {
    border: "border-l-sky-500 border-sky-200/90",
    iconBg: "bg-sky-50",
    iconColor: "text-sky-600",
    title: "Thông báo",
    Icon: Info,
  },
};

function ToastCard({
  item,
  onDismiss,
}: {
  item: ToastItem;
  onDismiss: (id: string) => void;
}) {
  const [paused, setPaused] = useState(false);
  const remainingRef = useRef(item.durationMs);
  const startedAtRef = useRef(Date.now());

  useEffect(() => {
    if (paused) return;
    startedAtRef.current = Date.now();
    const timer = window.setTimeout(() => {
      onDismiss(item.id);
    }, Math.max(250, remainingRef.current));
    return () => {
      window.clearTimeout(timer);
      const elapsed = Date.now() - startedAtRef.current;
      remainingRef.current = Math.max(250, remainingRef.current - elapsed);
    };
  }, [item.id, paused, onDismiss]);

  const style = VARIANT_STYLES[item.variant];
  const Icon = style.Icon;
  const isUrgent = item.variant === "error" || item.variant === "warning";

  return (
    <div
      role={isUrgent ? "alert" : "status"}
      aria-live={isUrgent ? "assertive" : "polite"}
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      className={`pointer-events-auto animate-toast-in flex items-start gap-2.5 rounded-xl bg-white border border-l-4 ${style.border} px-3.5 py-3 shadow-lg shadow-slate-900/10 text-slate-800`}
    >
      <span
        className={`mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg ${style.iconBg} ${style.iconColor}`}
      >
        <Icon className="h-4 w-4" />
      </span>
      <div className="min-w-0 flex-1">
        <p className="text-[11px] font-bold uppercase tracking-wide text-slate-500">
          {style.title}
        </p>
        <p className="mt-0.5 text-xs sm:text-[13px] leading-snug text-slate-800 break-words">
          {item.text}
        </p>
      </div>
      <button
        type="button"
        aria-label="Đóng thông báo"
        onClick={() => onDismiss(item.id)}
        className="shrink-0 rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700 transition-colors"
      >
        <X className="h-3.5 w-3.5" />
      </button>
    </div>
  );
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const dismiss = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const clearAll = useCallback(() => {
    setToasts([]);
  }, []);

  const push = useCallback(
    (variant: ToastVariant, text: string, durationMs?: number) => {
      const clean = text.trim();
      if (!clean) return;
      const now = Date.now();
      const item: ToastItem = {
        id: nextToastId(),
        variant,
        text: clean,
        durationMs: durationMs ?? defaultDuration(variant),
        createdAt: now,
      };
      setToasts((prev) => {
        const recentDup = prev.find(
          (t) =>
            t.variant === variant &&
            t.text === clean &&
            now - t.createdAt < DEDUPE_WINDOW_MS
        );
        if (recentDup) return prev;
        const next = [...prev, item];
        return next.length > MAX_TOASTS ? next.slice(next.length - MAX_TOASTS) : next;
      });
    },
    []
  );

  const notify = useCallback(
    (payload: NotifyPayload) => {
      if (!payload) return;
      push(resolveVariant(payload.type), payload.text, payload.durationMs);
    },
    [push]
  );

  const success = useCallback(
    (text: string, durationMs?: number) => push("success", text, durationMs),
    [push]
  );
  const error = useCallback(
    (text: string, durationMs?: number) => push("error", text, durationMs),
    [push]
  );
  const warning = useCallback(
    (text: string, durationMs?: number) => push("warning", text, durationMs),
    [push]
  );
  const info = useCallback(
    (text: string, durationMs?: number) => push("info", text, durationMs),
    [push]
  );

  const value = useMemo<ToastContextValue>(
    () => ({
      notify,
      success,
      error,
      warning,
      info,
      dismiss,
      clearAll,
    }),
    [notify, success, error, warning, info, dismiss, clearAll]
  );

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div
        role="region"
        aria-label="Thông báo hệ thống"
        className="pointer-events-none fixed inset-x-3 top-3 sm:inset-x-auto sm:top-4 sm:right-4 z-[100] flex flex-col gap-2 sm:w-[400px]"
      >
        {toasts.map((item) => (
          <ToastCard key={item.id} item={item} onDismiss={dismiss} />
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast(): ToastContextValue {
  const ctx = useContext(ToastContext);
  if (!ctx) {
    throw new Error("useToast phải được gọi bên trong ToastProvider.");
  }
  return ctx;
}
