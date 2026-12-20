import type { HTMLAttributes } from "react";
import { cva, type VariantProps } from "class-variance-authority";

import { cn } from "@/shared/lib/cn";

export const badgeVariants = cva(
  "inline-flex items-center gap-1 rounded-full font-semibold whitespace-nowrap transition-colors",
  {
    variants: {
      variant: {
        default: "bg-slate-100 text-slate-700",
        brand: "bg-brand-50 text-brand-700 ring-1 ring-inset ring-brand-200/70",
        success: "bg-emerald-50 text-emerald-700 ring-1 ring-inset ring-emerald-200/70",
        warning: "bg-amber-50 text-amber-800 ring-1 ring-inset ring-amber-200/80",
        danger: "bg-red-50 text-red-700 ring-1 ring-inset ring-red-200/70",
        info: "bg-sky-50 text-sky-700 ring-1 ring-inset ring-sky-200/70",
        purple: "bg-violet-50 text-violet-700 ring-1 ring-inset ring-violet-200/70",
      },
      size: {
        xs: "px-2 py-0.5 text-[10px]",
        sm: "px-2.5 py-0.5 text-[11px]",
        md: "px-3 py-1 text-xs",
      },
    },
    defaultVariants: {
      variant: "default",
      size: "xs",
    },
  }
);

export interface BadgeProps
  extends HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

export function Badge({ className, variant, size, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ variant, size }), className)} {...props} />;
}
