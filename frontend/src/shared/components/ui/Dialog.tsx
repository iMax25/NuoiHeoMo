import type { ReactNode } from "react";
import * as DialogPrimitive from "@radix-ui/react-dialog";
import { X } from "lucide-react";

import { cn } from "@/shared/lib/cn";

interface ModalDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title?: ReactNode;
  description?: ReactNode;
  headerActions?: ReactNode;
  children: ReactNode;
  contentClassName?: string;
  hideHeader?: boolean;
}

export function ModalDialog({
  open,
  onOpenChange,
  title,
  description,
  headerActions,
  children,
  contentClassName = "w-[94vw] max-w-2xl",
  hideHeader = false,
}: ModalDialogProps) {
  return (
    <DialogPrimitive.Root open={open} onOpenChange={onOpenChange}>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 z-50 bg-slate-950/45 backdrop-blur-[2px]" />
        <DialogPrimitive.Content
          className={cn(
            "fixed left-1/2 top-1/2 z-50 -translate-x-1/2 -translate-y-1/2 bg-white rounded-2xl border border-slate-200/90 shadow-2xl focus:outline-none overflow-hidden flex flex-col max-h-[90vh] animate-dialog-in",
            contentClassName
          )}
        >
          {hideHeader ? (
            <>
              <DialogPrimitive.Title className="sr-only">
                {title ?? "Hộp thoại"}
              </DialogPrimitive.Title>
              <DialogPrimitive.Description className="sr-only">
                {description ?? "Nội dung hộp thoại"}
              </DialogPrimitive.Description>
            </>
          ) : (
            <div className="shrink-0 px-5 py-3.5 border-b border-slate-200/80 flex items-center justify-between gap-3">
              <div className="min-w-0">
                <DialogPrimitive.Title className="text-sm sm:text-base font-bold text-slate-900 truncate">
                  {title}
                </DialogPrimitive.Title>
                {description && (
                  <DialogPrimitive.Description className="text-xs text-slate-500 truncate mt-0.5">
                    {description}
                  </DialogPrimitive.Description>
                )}
              </div>
              <div className="flex items-center gap-1.5 shrink-0">
                {headerActions}
                <DialogPrimitive.Close
                  aria-label="Đóng"
                  className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-slate-400 hover:bg-slate-100 hover:text-slate-700 transition-colors"
                >
                  <X className="h-4 w-4" />
                </DialogPrimitive.Close>
              </div>
            </div>
          )}
          {children}
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}
