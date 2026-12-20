import { useState, type ReactNode } from "react";
import {
  flexRender,
  getCoreRowModel,
  getSortedRowModel,
  useReactTable,
  type ColumnDef,
  type SortingState,
  type VisibilityState,
} from "@tanstack/react-table";
import { ArrowUpDown, Columns3 } from "lucide-react";

import { cn } from "@/shared/lib/cn";

export interface DataTableColumnMeta {
  headerClassName?: string;
  cellClassName?: string;
  /** Label shown inside the Column Visibility menu when header is custom JSX */
  columnLabel?: string;
}

interface DataTableProps<TData> {
  data: TData[];
  columns: ColumnDef<TData, unknown>[];
  getRowId?: (row: TData) => string;
  /** Pin the first column on horizontal scroll (Sticky Left Column) */
  stickyFirstColumn?: boolean;
  /** Optional click handler (e.g. opens Side Drawer preview) */
  onRowClick?: (row: TData) => void;
  selectedRowId?: string | null;
  /** Enable client-side column sorting on current page */
  enableSorting?: boolean;
  /** Show column visibility toggle toolbar (useful for dense 10+ column tables in M3–M8) */
  enableColumnVisibility?: boolean;
  initialColumnVisibility?: VisibilityState;
  /** Mobile card renderer for viewports < md */
  mobileCardRender?: (row: TData) => ReactNode;
  emptyState?: ReactNode;
  mobileEmptyState?: ReactNode;
  toolbarExtra?: ReactNode;
  footer?: ReactNode;
  className?: string;
}

/**
 * Standardized NuoiHeoMo Enterprise DataTable powered by TanStack Table v8.
 * Supports Sticky Left Column, column visibility controls, optional row drawer selection,
 * tabular numerals, and responsive mobile card fallback.
 */
export function DataTable<TData>({
  data,
  columns,
  getRowId,
  stickyFirstColumn = true,
  onRowClick,
  selectedRowId,
  enableSorting = false,
  enableColumnVisibility = false,
  initialColumnVisibility = {},
  mobileCardRender,
  emptyState,
  mobileEmptyState,
  toolbarExtra,
  footer,
  className,
}: DataTableProps<TData>) {
  const [sorting, setSorting] = useState<SortingState>([]);
  const [columnVisibility, setColumnVisibility] = useState<VisibilityState>(
    initialColumnVisibility
  );
  const [columnsMenuOpen, setColumnsMenuOpen] = useState(false);

  const table = useReactTable({
    data,
    columns,
    getRowId,
    state: {
      sorting: enableSorting ? sorting : [],
      columnVisibility,
    },
    onSortingChange: enableSorting ? setSorting : undefined,
    onColumnVisibilityChange: setColumnVisibility,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: enableSorting ? getSortedRowModel() : undefined,
  });

  const rows = table.getRowModel().rows;
  const visibleLeafColumns = table.getVisibleLeafColumns();

  return (
    <div
      className={cn(
        "bg-white rounded-2xl border border-slate-200/80 shadow-bento overflow-hidden",
        className
      )}
    >
      {(enableColumnVisibility || toolbarExtra) && (
        <div className="px-3.5 py-2 border-b border-slate-100 bg-slate-50/50 flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="flex flex-wrap items-center gap-2">{toolbarExtra}</div>
          {enableColumnVisibility && (
            <div className="relative">
              <button
                type="button"
                onClick={() => setColumnsMenuOpen((v) => !v)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-600 hover:bg-slate-50 hover:text-slate-900"
              >
                <Columns3 className="h-3.5 w-3.5" />
                Ẩn/hiện cột
              </button>
              {columnsMenuOpen && (
                <>
                  <div
                    className="fixed inset-0 z-20"
                    onClick={() => setColumnsMenuOpen(false)}
                  />
                  <div className="absolute right-0 mt-1.5 z-30 w-52 rounded-xl border border-slate-200 bg-white p-2 shadow-lg space-y-1">
                    <p className="px-2 py-1 text-[10px] font-semibold uppercase tracking-wide text-slate-400">
                      Hiển thị cột bảng
                    </p>
                    {table
                      .getAllLeafColumns()
                      .filter((col) => col.getCanHide())
                      .map((col) => {
                        const meta = col.columnDef.meta as DataTableColumnMeta | undefined;
                        const label =
                          meta?.columnLabel ??
                          (typeof col.columnDef.header === "string"
                            ? col.columnDef.header
                            : col.id);
                        return (
                          <label
                            key={col.id}
                            className="flex items-center gap-2 rounded-lg px-2 py-1 text-xs text-slate-700 hover:bg-slate-50 cursor-pointer"
                          >
                            <input
                              type="checkbox"
                              checked={col.getIsVisible()}
                              onChange={col.getToggleVisibilityHandler()}
                              className="rounded border-slate-300 text-brand-600 focus:ring-brand-500"
                            />
                            <span className="truncate">{label}</span>
                          </label>
                        );
                      })}
                  </div>
                </>
              )}
            </div>
          )}
        </div>
      )}

      {/* Desktop Dense Clean Table */}
      <div className={cn(mobileCardRender ? "hidden md:block" : "block", "overflow-x-auto")}>
        <table
          className={cn(
            "w-full text-xs text-left",
            stickyFirstColumn && "crm-sticky-first"
          )}
        >
          <thead className="crm-thead">
            {table.getHeaderGroups().map((headerGroup) => (
              <tr key={headerGroup.id}>
                {headerGroup.headers.map((header) => {
                  const meta = header.column.columnDef.meta as
                    | DataTableColumnMeta
                    | undefined;
                  const canSort = enableSorting && header.column.getCanSort();
                  return (
                    <th
                      key={header.id}
                      className={cn(
                        "px-3.5 py-2 whitespace-nowrap",
                        meta?.headerClassName
                      )}
                    >
                      {header.isPlaceholder ? null : canSort ? (
                        <button
                          type="button"
                          onClick={header.column.getToggleSortingHandler()}
                          className="inline-flex items-center gap-1 hover:text-brand-700"
                        >
                          {flexRender(
                            header.column.columnDef.header,
                            header.getContext()
                          )}
                          <ArrowUpDown className="h-3 w-3 opacity-60" />
                        </button>
                      ) : (
                        flexRender(
                          header.column.columnDef.header,
                          header.getContext()
                        )
                      )}
                    </th>
                  );
                })}
              </tr>
            ))}
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rows.length === 0 ? (
              <tr>
                <td
                  colSpan={Math.max(visibleLeafColumns.length, 1)}
                  className="px-4 py-10 text-center"
                >
                  {emptyState ?? (
                    <p className="text-sm text-slate-400">Không có dữ liệu phù hợp.</p>
                  )}
                </td>
              </tr>
            ) : (
              rows.map((row) => {
                const isSelected = Boolean(selectedRowId && row.id === selectedRowId);
                return (
                  <tr
                    key={row.id}
                    onClick={
                      onRowClick
                        ? (e) => {
                            const target = e.target as HTMLElement | null;
                            if (target?.closest("a, button, input, select, label")) {
                              return;
                            }
                            onRowClick(row.original);
                          }
                        : undefined
                    }
                    className={cn(
                      onRowClick && "cursor-pointer",
                      isSelected && "crm-row-selected"
                    )}
                  >
                    {row.getVisibleCells().map((cell) => {
                      const meta = cell.column.columnDef.meta as
                        | DataTableColumnMeta
                        | undefined;
                      return (
                        <td
                          key={cell.id}
                          className={cn("px-3.5 py-2.5 align-middle", meta?.cellClassName)}
                        >
                          {flexRender(cell.column.columnDef.cell, cell.getContext())}
                        </td>
                      );
                    })}
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>

      {/* Mobile Responsive Card View */}
      {mobileCardRender && (
        <div className="md:hidden divide-y divide-slate-100">
          {rows.length === 0
            ? mobileEmptyState ?? (
                <p className="p-6 text-center text-xs text-slate-400">
                  Không có dữ liệu phù hợp.
                </p>
              )
            : rows.map((row) => (
                <div key={row.id}>{mobileCardRender(row.original)}</div>
              ))}
        </div>
      )}

      {footer && <div className="px-3.5 pb-2.5">{footer}</div>}
    </div>
  );
}
