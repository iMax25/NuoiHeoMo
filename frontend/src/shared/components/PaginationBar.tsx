import type { ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight } from "lucide-react";

import { apiFetch } from "@/shared/api/client";

export const DEFAULT_PAGE_SIZE = 15;

interface UiConfigResponse {
  default_page_size: number;
}

/**
 * Shared dynamic records/page setting configured by IT / Director via `ui.default_page_size`.
 * Every list table across the CRM uses this unified value.
 */
export function useDefaultPageSize(): number {
  const { data } = useQuery({
    queryKey: ["catalogs", "ui-config"],
    queryFn: () => apiFetch<UiConfigResponse>("/catalogs/ui-config"),
    staleTime: 60_000,
  });
  const val = data?.default_page_size;
  if (typeof val === "number" && Number.isFinite(val) && val >= 5 && val <= 100) {
    return val;
  }
  return DEFAULT_PAGE_SIZE;
}

/**
 * Scrollable table viewport so increasing `ui.default_page_size` (e.g. 25, 50, 100)
 * scrolls smoothly INSIDE the table box while keeping filters, pagination, and Sidebar fixed.
 */
export function TableScrollArea({
  children,
  maxHeightClassName = "max-h-[calc(100vh-235px)]",
}: {
  children: ReactNode;
  maxHeightClassName?: string;
}) {
  return (
    <div className={`overflow-auto ${maxHeightClassName}`}>
      {children}
    </div>
  );
}

interface PaginationBarProps {
  page: number;
  totalPages: number;
  totalItems?: number;
  pageSize?: number;
  itemLabel?: string;
  onPageChange: (nextPage: number) => void;
}

function buildPageTokens(current: number, total: number): Array<number | "ellipsis"> {
  if (total <= 7) {
    return Array.from({ length: total }, (_, i) => i + 1);
  }
  const tokens: Array<number | "ellipsis"> = [1];
  const start = Math.max(2, current - 1);
  const end = Math.min(total - 1, current + 1);

  if (start > 2) tokens.push("ellipsis");
  for (let p = start; p <= end; p += 1) {
    tokens.push(p);
  }
  if (end < total - 1) tokens.push("ellipsis");
  tokens.push(total);
  return tokens;
}

export function PaginationBar({
  page,
  totalPages,
  totalItems,
  pageSize = DEFAULT_PAGE_SIZE,
  itemLabel = "bản ghi",
  onPageChange,
}: PaginationBarProps) {
  const safeTotalPages = Math.max(1, totalPages);
  const safePage = Math.min(Math.max(1, page), safeTotalPages);

  if (totalItems !== undefined && totalItems === 0) {
    return null;
  }

  const startRow = totalItems !== undefined ? (safePage - 1) * pageSize + 1 : null;
  const endRow =
    totalItems !== undefined ? Math.min(safePage * pageSize, totalItems) : null;
  const tokens = buildPageTokens(safePage, safeTotalPages);

  return (
    <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-100 text-xs text-slate-600">
      <span className="tabular-nums">
        {totalItems !== undefined && startRow !== null && endRow !== null
          ? `Hiển thị ${startRow}–${endRow} / ${totalItems} ${itemLabel} (${pageSize}/trang) · Trang ${safePage}/${safeTotalPages}`
          : `Trang ${safePage} / ${safeTotalPages}`}
      </span>

      <div className="flex flex-wrap items-center gap-1">
        <button
          type="button"
          disabled={safePage <= 1}
          onClick={() => onPageChange(Math.max(1, safePage - 1))}
          className="min-h-[44px] sm:min-h-0 inline-flex items-center justify-center gap-0.5 rounded-md border border-slate-200 bg-white px-3 sm:px-2 py-2 sm:py-1 font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
        >
          <ChevronLeft className="h-3.5 w-3.5" />
          Trước
        </button>

        {tokens.map((tok, idx) =>
          tok === "ellipsis" ? (
            <span key={`e-${idx}`} className="px-1 text-slate-400 select-none">
              …
            </span>
          ) : (
            <button
              key={tok}
              type="button"
              onClick={() => onPageChange(tok)}
              aria-current={tok === safePage ? "page" : undefined}
              className={`min-h-[44px] min-w-[44px] sm:min-h-0 sm:min-w-[26px] inline-flex items-center justify-center rounded-md border px-2 py-2 sm:py-1 font-medium tabular-nums transition-colors ${
                tok === safePage
                  ? "bg-brand-600 text-white border-brand-600 shadow-sm"
                  : "bg-white text-slate-700 border-slate-200 hover:bg-slate-50"
              }`}
            >
              {tok}
            </button>
          )
        )}

        <button
          type="button"
          disabled={safePage >= safeTotalPages}
          onClick={() => onPageChange(Math.min(safeTotalPages, safePage + 1))}
          className="min-h-[44px] sm:min-h-0 inline-flex items-center justify-center gap-0.5 rounded-md border border-slate-200 bg-white px-3 sm:px-2 py-2 sm:py-1 font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
        >
          Sau
          <ChevronRight className="h-3.5 w-3.5" />
        </button>
      </div>
    </div>
  );
}
