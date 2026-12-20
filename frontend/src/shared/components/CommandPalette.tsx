import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  BellRing,
  Briefcase,
  Building2,
  ClipboardCheck,
  Coins,
  CornerDownLeft,
  FileBarChart2,
  FileSearch,
  FileSpreadsheet,
  GitMerge,
  Globe2,
  KeyRound,
  LayoutDashboard,
  Loader2,
  PackageCheck,
  Search,
  SlidersHorizontal,
  Tag,
  UserCog,
  Users,
} from "lucide-react";

import { fetchBuyers } from "@/modules/01-buyer/api";
import { BUYER_STATUS_LABELS } from "@/modules/01-buyer/types";
import { fetchExportOrders, fetchOpportunities } from "@/modules/02-opportunity/api";
import { OPPORTUNITY_STAGE_SHORT_LABELS } from "@/modules/02-opportunity/types";
import { useAuth } from "@/shared/auth/AuthContext";
import { ModalDialog } from "@/shared/components/ui/Dialog";
import { cn } from "@/shared/lib/cn";
import { formatNumberVi } from "@/shared/utils/format";

interface PaletteItem {
  id: string;
  section: "pages" | "buyers" | "opportunities" | "orders";
  title: string;
  subtitle?: string;
  badge?: string;
  to: string;
  icon: typeof Users;
}

interface CommandPaletteProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function CommandPalette({ open, onOpenChange }: CommandPaletteProps) {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [query, setQuery] = useState("");
  const [debouncedQuery, setDebouncedQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);

  // Global Ctrl+K / Cmd+K shortcut
  useEffect(() => {
    function handleGlobalKeyDown(e: KeyboardEvent) {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        onOpenChange(!open);
      }
    }
    window.addEventListener("keydown", handleGlobalKeyDown);
    return () => window.removeEventListener("keydown", handleGlobalKeyDown);
  }, [open, onOpenChange]);

  useEffect(() => {
    if (!open) {
      setQuery("");
      setDebouncedQuery("");
      setActiveIndex(0);
    }
  }, [open]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedQuery(query.trim());
    }, 220);
    return () => window.clearTimeout(timer);
  }, [query]);

  const canQueryBusiness = Boolean(
    user &&
      user.role !== "it_admin" &&
      !(user.role === "director_assistant" && user.active_delegations.length === 0)
  );
  const shouldSearchEntities = open && canQueryBusiness && debouncedQuery.length >= 2;

  const buyersSearchQuery = useQuery({
    queryKey: ["cmd-palette", "buyers", user?.user_id, debouncedQuery],
    queryFn: () => fetchBuyers({ q: debouncedQuery, page: 1, page_size: 5 }),
    enabled: shouldSearchEntities,
    staleTime: 20_000,
  });

  const oppsSearchQuery = useQuery({
    queryKey: ["cmd-palette", "opportunities", user?.user_id, debouncedQuery],
    queryFn: () => fetchOpportunities({ q: debouncedQuery, page: 1, page_size: 5 }),
    enabled: shouldSearchEntities,
    staleTime: 20_000,
  });

  const ordersQuery = useQuery({
    queryKey: ["cmd-palette", "orders", user?.user_id],
    queryFn: () => fetchExportOrders({ page: 1, page_size: 50 }),
    enabled: shouldSearchEntities,
    staleTime: 60_000,
  });

  // Authorized Quick Navigation Pages strictly matching AppShell RBAC
  const allowedPages = useMemo<PaletteItem[]>(() => {
    if (!user) return [];
    const canObserveMaster =
      user.role === "group_manager" ||
      user.role === "director" ||
      (user.role === "director_assistant" && user.active_delegations.length > 0);
    const canApprove =
      user.role === "dept_manager" ||
      user.role === "group_manager" ||
      user.role === "director" ||
      (user.role === "director_assistant" && user.active_delegations.length > 0);
    const canImport =
      user.role === "dept_manager" ||
      user.role === "group_manager" ||
      user.role === "director" ||
      user.has_director_authority;
    const canViewAdmin =
      user.role === "director" || user.role === "it_admin" || user.has_director_authority;
    const canManageDelegations =
      user.role === "director" || user.has_director_authority;
    const canViewDeptThresholds =
      user.role === "dept_manager" ||
      user.role === "group_manager" ||
      user.role === "director" ||
      user.role === "it_admin" ||
      user.has_director_authority;

    const list: PaletteItem[] = [];
    if (canQueryBusiness) {
      list.push(
        {
          id: "nav-dashboard",
          section: "pages",
          title: "Tổng quan hệ thống (Dashboard)",
          subtitle: "KPI hợp nhất Khách hàng, Cơ hội & Lợi nhuận",
          to: "/dashboard",
          icon: LayoutDashboard,
        },
        {
          id: "nav-buyers",
          section: "pages",
          title: "Danh sách khách hàng (Buyer)",
          subtitle: "Tra cứu, lọc, xem nhanh hồ sơ Buyer",
          to: "/buyers",
          icon: Users,
        },
        {
          id: "nav-opportunities",
          section: "pages",
          title: "Cơ hội kinh doanh & Pipeline",
          subtitle: "Bảng danh sách & Kanban 7 giai đoạn",
          to: "/opportunities",
          icon: Briefcase,
        },
        {
          id: "nav-export-orders",
          section: "pages",
          title: "Đơn hàng xuất khẩu & Lợi nhuận thực",
          subtitle: "Xác nhận lợi nhuận & phân bổ N–N",
          to: "/export-orders",
          icon: PackageCheck,
        }
      );
      if (canApprove) {
        list.push(
          {
            id: "nav-buyer-approvals",
            section: "pages",
            title: "Phê duyệt đề xuất Khách hàng",
            subtitle: "Tạm ngưng, ngừng khai thác, khôi phục & tiềm năng A/B/C",
            to: "/buyers/approvals",
            icon: ClipboardCheck,
          },
          {
            id: "nav-opp-approvals",
            section: "pages",
            title: "Phê duyệt Cơ hội & Báo giá",
            subtitle: "Won/Deposit, Director Override, Báo giá & Tỷ giá riêng",
            to: "/opportunities/approvals",
            icon: ClipboardCheck,
          },
          {
            id: "nav-duplicates",
            section: "pages",
            title: "Trùng lặp khách hàng",
            subtitle: "Hợp nhất nghi trùng trong phòng & quan sát trùng tầng Master",
            to: "/alerts?tab=duplicates",
            icon: GitMerge,
          }
        );
      }
      if (canObserveMaster) {
        list.push({
          id: "nav-buyer-masters",
          section: "pages",
          title: "Master Buyer (Dữ liệu chủ)",
          subtitle: "Quan sát khách hàng đa phòng, Master 360° & hợp nhất dữ liệu chủ",
          to: "/buyers/masters",
          icon: Building2,
        });
      }
      if (canImport) {
        list.push({
          id: "nav-imports",
          section: "pages",
          title: "Nhập dữ liệu khách hàng từ Excel",
          subtitle: "Tải mẫu chuẩn, xem trước & xác nhận nhập phòng",
          to: "/buyers/imports",
          icon: FileSpreadsheet,
        });
      }
      list.push(
        {
          id: "nav-buyer-reports",
          section: "pages",
          title: "Báo cáo Khách hàng (6 nhóm)",
          subtitle: "So sánh kỳ trước, xuất Excel/PDF",
          to: "/buyers/reports",
          icon: FileBarChart2,
        },
        {
          id: "nav-opp-reports",
          section: "pages",
          title: "Báo cáo Cơ hội & Lợi nhuận (6 nhóm)",
          subtitle: "Đối chiếu LN dự kiến vs LN thực tế",
          to: "/opportunities/reports",
          icon: FileBarChart2,
        },
        {
          id: "nav-alerts-center",
          section: "pages",
          title: "Trung tâm Cảnh báo & Chuyển cấp",
          subtitle: "Hợp nhất toàn bộ cảnh báo Khách hàng & Cơ hội (4 cấp)",
          to: "/alerts",
          icon: BellRing,
        }
      );
    }

    if (canViewAdmin) {
      list.push(
        {
          id: "nav-admin-org",
          section: "pages",
          title: "Quản trị Nhóm & Phòng kinh doanh",
          subtitle: "Cấu trúc Nhóm A / Nhóm B và 14 phòng",
          to: "/admin/org",
          icon: Building2,
        },
        {
          id: "nav-admin-geo",
          section: "pages",
          title: "Quản trị Quốc gia & Thị trường",
          subtitle: "Ánh xạ ISO quốc gia sang khu vực thị trường",
          to: "/admin/geo",
          icon: Globe2,
        },
        {
          id: "nav-admin-buyer-masters",
          section: "pages",
          title: "Danh mục khách hàng (Nguồn, Loại, Nhóm SP)",
          to: "/admin/buyer-masters",
          icon: Tag,
        },
        {
          id: "nav-admin-opp-masters",
          section: "pages",
          title: "Sản phẩm, Tỷ giá & Tài khoản nhận cọc",
          to: "/admin/opp-masters",
          icon: Coins,
        },
        {
          id: "nav-admin-users",
          section: "pages",
          title: "Tài khoản & Nhân sự",
          subtitle: "Tạo tài khoản, khóa nghỉ việc & chuyển phòng",
          to: "/admin/users",
          icon: UserCog,
        },
        {
          id: "nav-admin-policies",
          section: "pages",
          title: "Ngưỡng hệ thống, KPI lợi nhuận & Chính sách xuất",
          to: "/admin/policies",
          icon: SlidersHorizontal,
        },
        ...(canManageDelegations
          ? [
              {
                id: "nav-admin-delegations",
                section: "pages" as const,
                title: "Ủy quyền Trợ lý Giám đốc",
                to: "/admin/delegations",
                icon: KeyRound,
              },
            ]
          : []),
        {
          id: "nav-admin-audit",
          section: "pages",
          title: "Nhật ký hệ thống (Audit Logs)",
          to: "/admin/audit",
          icon: FileSearch,
        }
      );
    }

    if (canViewDeptThresholds) {
      list.push({
        id: "nav-admin-dept-thresholds",
        section: "pages",
        title: "Ngưỡng cảnh báo cấp phòng",
        to: "/admin/dept-thresholds",
        icon: BellRing,
      });
    }

    return list;
  }, [user, canQueryBusiness]);

  const flatItems = useMemo<PaletteItem[]>(() => {
    const qLower = query.trim().toLowerCase();
    const out: PaletteItem[] = [];

    if (shouldSearchEntities) {
      const buyers = buyersSearchQuery.data?.items ?? [];
      buyers.forEach((b) => {
        out.push({
          id: `buyer-${b.id}`,
          section: "buyers",
          title: `${b.buyer_code} — ${b.display_name}`,
          subtitle: `${b.country_name ?? b.country_code} · Phòng ${b.department_code ?? "—"} · ${b.owner_full_name ?? "Chưa phân công"}`,
          badge: BUYER_STATUS_LABELS[b.status],
          to: `/buyers/${b.id}`,
          icon: Users,
        });
      });

      const opps = oppsSearchQuery.data?.items ?? [];
      opps.forEach((o) => {
        out.push({
          id: `opp-${o.id}`,
          section: "opportunities",
          title: `${o.opportunity_code} — ${o.opportunity_name}`,
          subtitle: `${o.buyer_display_name ?? o.buyer_code} · Phòng ${o.department_code ?? "—"}`,
          badge: OPPORTUNITY_STAGE_SHORT_LABELS[o.pipeline_stage],
          to: `/opportunities/${o.id}`,
          icon: Briefcase,
        });
      });

      const matchedOrders = (ordersQuery.data?.items ?? [])
        .filter((od) => {
          const hay = `${od.order_code} ${od.buyer_display_name ?? ""} ${od.buyer_code ?? ""}`.toLowerCase();
          return hay.includes(qLower);
        })
        .slice(0, 4);
      matchedOrders.forEach((od) => {
        out.push({
          id: `order-${od.id}`,
          section: "orders",
          title: `${od.order_code} — ${od.buyer_display_name ?? od.buyer_code ?? "Đơn hàng"}`,
          subtitle: `Ngày XN: ${od.confirmation_date} · LN thực: ${formatNumberVi(od.actual_order_profit_usd)} USD`,
          badge: od.department_code ? `Phòng ${od.department_code}` : undefined,
          to: `/export-orders?order_id=${od.id}`,
          icon: PackageCheck,
        });
      });
    }

    const matchedPages = qLower
      ? allowedPages.filter((p) =>
          `${p.title} ${p.subtitle ?? ""}`.toLowerCase().includes(qLower)
        )
      : allowedPages.slice(0, 8);
    out.push(...matchedPages);

    return out;
  }, [
    query,
    shouldSearchEntities,
    buyersSearchQuery.data,
    oppsSearchQuery.data,
    ordersQuery.data,
    allowedPages,
  ]);

  useEffect(() => {
    setActiveIndex(0);
  }, [debouncedQuery, flatItems.length]);

  const isSearching =
    shouldSearchEntities &&
    (buyersSearchQuery.isFetching || oppsSearchQuery.isFetching || ordersQuery.isFetching);

  function selectItem(item: PaletteItem) {
    onOpenChange(false);
    navigate(item.to);
  }

  function handleKeyDown(e: React.KeyboardEvent<HTMLInputElement>) {
    if (flatItems.length === 0) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActiveIndex((prev) => (prev + 1) % flatItems.length);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActiveIndex((prev) => (prev - 1 + flatItems.length) % flatItems.length);
    } else if (e.key === "Enter") {
      e.preventDefault();
      const target = flatItems[activeIndex];
      if (target) selectItem(target);
    }
  }

  const sectionLabels: Record<PaletteItem["section"], string> = {
    buyers: "Khách hàng (Buyer)",
    opportunities: "Cơ hội kinh doanh",
    orders: "Đơn hàng xuất khẩu",
    pages: "Điều hướng nhanh",
  };

  const groupedSections = useMemo(() => {
    const order: PaletteItem["section"][] = [
      "buyers",
      "opportunities",
      "orders",
      "pages",
    ];
    return order
      .map((sec) => ({
        section: sec,
        label: sectionLabels[sec],
        items: flatItems.filter((item) => item.section === sec),
      }))
      .filter((g) => g.items.length > 0);
  }, [flatItems]);

  return (
    <ModalDialog
      open={open}
      onOpenChange={onOpenChange}
      hideHeader
      title="Tìm kiếm nhanh Viet Delta CRM"
      description="Tìm nhanh Khách hàng, Cơ hội, Đơn hàng hoặc chuyển nhanh giữa các màn hình"
      contentClassName="w-[94vw] max-w-2xl p-0"
    >
      <div className="flex items-center gap-3 px-4 py-3.5 border-b border-slate-200/80 bg-white">
        <Search className="h-4 w-4 text-brand-600 shrink-0" />
        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={handleKeyDown}
          autoFocus
          placeholder={
            canQueryBusiness
              ? "Nhập mã Buyer (VD-B...), tên công ty, mã Cơ hội (VD-OP...), mã Đơn hàng hoặc tên trang..."
              : "Nhập tên mục quản trị cần mở nhanh..."
          }
          className="flex-1 text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none bg-transparent"
        />
        {isSearching && <Loader2 className="h-4 w-4 animate-spin text-brand-500 shrink-0" />}
        <kbd className="hidden sm:inline-flex items-center rounded-md border border-slate-200 bg-slate-50 px-1.5 py-0.5 text-[10px] font-semibold text-slate-500">
          ESC
        </kbd>
      </div>

      <div className="flex-1 min-h-0 max-h-[60vh] overflow-y-auto p-2 space-y-3 bg-[#F8FAFF]/60">
        {flatItems.length === 0 ? (
          <div className="py-10 text-center space-y-1">
            <p className="text-sm font-medium text-slate-600">
              Không tìm thấy kết quả phù hợp trong phạm vi quyền của bạn.
            </p>
            <p className="text-xs text-slate-400">
              Thử nhập mã Buyer, tên khách hàng, mã Cơ hội hoặc từ khóa ngắn hơn.
            </p>
          </div>
        ) : (
          groupedSections.map((group) => (
            <div key={group.section} className="space-y-1">
              <p className="px-2.5 pt-1 text-[10px] font-bold uppercase tracking-wider text-slate-400">
                {group.label}
              </p>
              <div className="space-y-0.5">
                {group.items.map((item) => {
                  const Icon = item.icon;
                  const idx = flatItems.indexOf(item);
                  const isActive = idx === activeIndex;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onMouseEnter={() => setActiveIndex(idx)}
                      onClick={() => selectItem(item)}
                      className={cn(
                        "w-full flex items-center justify-between gap-3 rounded-xl px-3 py-2.5 text-left transition-colors",
                        isActive
                          ? "bg-brand-600 text-white shadow-sm"
                          : "bg-white/80 hover:bg-white text-slate-800"
                      )}
                    >
                      <div className="flex items-center gap-3 min-w-0">
                        <span
                          className={cn(
                            "h-8 w-8 rounded-lg flex items-center justify-center shrink-0",
                            isActive
                              ? "bg-white/15 text-white"
                              : "bg-brand-50 text-brand-600"
                          )}
                        >
                          <Icon className="h-4 w-4" />
                        </span>
                        <div className="min-w-0">
                          <p
                            className={cn(
                              "text-xs sm:text-[13px] font-semibold truncate",
                              isActive ? "text-white" : "text-slate-900"
                            )}
                          >
                            {item.title}
                          </p>
                          {item.subtitle && (
                            <p
                              className={cn(
                                "text-[11px] truncate",
                                isActive ? "text-brand-100" : "text-slate-500"
                              )}
                            >
                              {item.subtitle}
                            </p>
                          )}
                        </div>
                      </div>
                      <div className="flex items-center gap-2 shrink-0">
                        {item.badge && (
                          <span
                            className={cn(
                              "rounded-full px-2 py-0.5 text-[10px] font-semibold",
                              isActive
                                ? "bg-white/20 text-white"
                                : "bg-slate-100 text-slate-600"
                            )}
                          >
                            {item.badge}
                          </span>
                        )}
                        <ArrowRight
                          className={cn(
                            "h-3.5 w-3.5",
                            isActive ? "text-white" : "text-slate-300"
                          )}
                        />
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>
          ))
        )}
      </div>

      <div className="px-4 py-2 border-t border-slate-200/80 bg-white flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400">
        <div className="flex items-center gap-3">
          <span className="inline-flex items-center gap-1">
            <kbd className="rounded border border-slate-200 bg-slate-50 px-1 py-0.5 text-[10px] text-slate-600">
              ↑↓
            </kbd>
            Di chuyển
          </span>
          <span className="inline-flex items-center gap-1">
            <CornerDownLeft className="h-3 w-3" />
            Mở hồ sơ
          </span>
        </div>
        <span>Dữ liệu tìm kiếm luôn tuân thủ phân quyền phòng/nhóm</span>
      </div>
    </ModalDialog>
  );
}
