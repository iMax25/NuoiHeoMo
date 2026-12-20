import { useState } from "react";
import { Check, Copy } from "lucide-react";

import { cn } from "@/shared/lib/cn";
import { useToast } from "@/shared/components/ToastProvider";

interface QuickCopyButtonProps {
  value: string;
  label?: string;
  toastMessage?: string;
  className?: string;
  showText?: boolean;
}

export function QuickCopyButton({
  value,
  label = "Sao chép",
  toastMessage,
  className,
  showText = false,
}: QuickCopyButtonProps) {
  const [copied, setCopied] = useState(false);
  const toast = useToast();

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      if (toastMessage) {
        toast.success(toastMessage);
      }
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      toast.error("Không thể sao chép vào bộ nhớ tạm.");
    }
  }

  return (
    <button
      type="button"
      onClick={(e) => {
        e.stopPropagation();
        void handleCopy();
      }}
      title={copied ? "Đã sao chép" : label}
      aria-label={label}
      className={cn(
        "inline-flex items-center justify-center gap-1 rounded-md text-slate-400 hover:text-brand-700 hover:bg-brand-50 transition-colors",
        showText ? "px-2 py-1 text-[11px] font-medium" : "p-1",
        copied && "text-emerald-600 bg-emerald-50",
        className
      )}
    >
      {copied ? <Check className="h-3.5 w-3.5 shrink-0" /> : <Copy className="h-3.5 w-3.5 shrink-0" />}
      {showText && <span>{copied ? "Đã chép" : label}</span>}
    </button>
  );
}
