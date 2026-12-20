import type { ReactNode } from "react";
import * as DialogPrimitive from "@radix-ui/react-dialog";
import { X } from "lucide-react";

import { cn } from "@/shared/lib/cn";

interface SheetProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: ReactNode;
  description?: ReactNode;
  headerBadges?: ReactNode;
  headerActions?: ReactNode;
  footer?: ReactNode;
  children: ReactNode;
  widthClassName?: string;
}

/**
 * Accessible Radix Dialog-based Right Side Drawer (Shadcn Sheet pattern).
 * Takes ~45–50% viewport width on desktop while keeping the underlying list scroll & filters intact.
 */
export function Sheet({
  open,
  onOpenChange,
  title,
  description,
  headerBadges,
  headerActions,
  footer,
  children,
  widthClassName = "w-full sm:w-[540px] lg:w-[620px] xl:w-[46vw] max-w-[740px]",
}: SheetProps) {
  return (
    <DialogPrimitive.Root open={open} onOpenChange={onOpenChange}>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 z-50 bg-slate-950/35 backdrop-blur-[1.5px] transition-opacity" />
        <DialogPrimitive.Content
          className={cn(
            "fixed inset-y-0 right-0 z-50 flex flex-col bg-[#F4F7FE] shadow-2xl border-l border-slate-200/90 focus:outline-none animate-sheet-in",
            widthClassName
          )}
        >
          <div className="shrink-0 bg-white border-b border-slate-200/80 px-5 py-3.5 flex items-start justify-between gap-3">
            <div className="min-w-0 space-y-1">
              <DialogPrimitive.Title className="text-base font-bold text-slate-900 leading-snug">
                {title}
              </DialogPrimitive.Title>
              {description && (
                <DialogPrimitive.Description className="text-xs text-slate-500">
                  {description}
                </DialogPrimitive.Description>
              )}
              {headerBadges && (
                <div className="flex flex-wrap items-center gap-1.5 pt-1">
                  {headerBadges}
                </div>
              )}
            </div>
            <div className="flex items-center gap-1.5 shrink-0">
              {headerActions}
              <DialogPrimitive.Close
                aria-label="Đóng ngăn kéo"
                className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-slate-400 hover:bg-slate-100 hover:text-slate-700 transition-colors"
              >
                <X className="h-4 w-4" />
              </DialogPrimitive.Close>
            </div>
          </div>

          <div className="flex-1 min-h-0 overflow-y-auto p-4 sm:p-5 space-y-4">
            {children}
          </div>

          {footer && (
            <div className="shrink-0 bg-white border-t border-slate-200/80 px-5 py-3 flex flex-wrap items-center justify-between gap-2">
              {footer}
            </div>
          )}
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}
