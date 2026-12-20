import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  BellRing,
  Briefcase,
  Building2,
  ChevronDown,
  ClipboardCheck,
  Coins,
  FileBarChart2,
  FileSearch,
  FileSpreadsheet,
  Globe2,
  KeyRound,
  LayoutDashboard,
  LogOut,
  Menu,
  PackageCheck,
  PanelLeftClose,
  PanelLeftOpen,
  RefreshCw,
  Search,
  Settings,
  ShieldCheck,
  SlidersHorizontal,
  Tag,
  UserCog,
  Users,
  X,
} from "lucide-react";

import { fetchUnifiedDashboard } from "@/shared/api/dashboard";
import { useAuth } from "@/shared/auth/AuthContext";
import { CommandPalette } from "@/shared/components/CommandPalette";
import { ROLE_LABELS } from "@/shared/types/api";

const SIDEBAR_STORAGE_KEY = "nuoiheomo_sidebar_collapsed";
const OPEN_GROUPS_STORAGE_KEY = "nuoiheomo_sidebar_open_groups";

function readInitialCollapsed(): boolean {
  try {
    return window.localStorage.getItem(SIDEBAR_STORAGE_KEY) === "true";
  } catch {
    return false;
  }
}

function readInitialOpenGroups(): Record<string, boolean> | null {
  try {
    const raw = window.localStorage.getItem(OPEN_GROUPS_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Record<string, boolean>;
    return parsed && typeof parsed === "object" ? parsed : null;
  } catch {
    return null;
  }
}

interface NavChildItem {
  to: string;
  label: string;
  icon: typeof Users;
  visible: boolean;
  badgeCount?: number;
  badgeTone?: "amber" | "red";
}

interface NavGroup {
  id: string;
  label: string;
  icon: typeof Users;
  visible: boolean;
  /** Direct link when this module currently has a single top-level destination */
  to?: string;
  children?: NavChildItem[];
}

const DELEGATION_LEVEL_LABELS: Record<string, string> = {
  read_only: "Chỉ xem",
  read_and_export: "Xem và xuất dữ liệu",
  full_director_authority: "Toàn quyền Giám đốc",
};

function isNavPathActive(pathname: string, to: string): boolean {
  if (to === "/buyers") {
    return (
      pathname === "/buyers" ||
      (pathname.startsWith("/buyers/") &&
        !pathname.startsWith("/buyers/masters") &&
        !pathname.startsWith("/buyers/approvals") &&
        !pathname.startsWith("/buyers/duplicates") &&
        !pathname.startsWith("/buyers/imports") &&
        !pathname.startsWith("/buyers/reports") &&
        !pathname.startsWith("/buyers/alerts"))
    );
  }
  if (to === "/opportunities") {
    return (
      pathname === "/opportunities" ||
      (pathname.startsWith("/opportunities/") &&
        !pathname.startsWith("/opportunities/approvals") &&
        !pathname.startsWith("/opportunities/reports") &&
        !pathname.startsWith("/opportunities/alerts"))
    );
  }
  return pathname.startsWith(to);
}

function resolveCurrentPageTitle(pathname: string): string {
  if (pathname.startsWith("/dashboard")) return "Tổng quan kinh doanh";
  if (pathname.startsWith("/alerts")) return "Trung tâm Cảnh báo";
  if (pathname.startsWith("/buyers/masters")) return "Quản trị Master Buyer";
  if (pathname.startsWith("/buyers/approvals")) return "Phê duyệt đề xuất Khách hàng";
  if (pathname.startsWith("/buyers/duplicates")) return "Trung tâm Cảnh báo";
  if (pathname.startsWith("/buyers/imports")) return "Nhập dữ liệu bảng tính";
  if (pathname.startsWith("/buyers/reports")) return "Báo cáo Khách hàng";
  if (pathname.startsWith("/buyers/alerts")) return "Trung tâm Cảnh báo";
  if (pathname.startsWith("/buyers/")) return "Hồ sơ Khách hàng 360°";
  if (pathname === "/buyers") return "Danh sách Khách hàng";
  if (pathname.startsWith("/opportunities/approvals")) return "Phê duyệt Cơ hội & Báo giá";
  if (pathname.startsWith("/opportunities/reports")) return "Báo cáo Cơ hội & Lợi nhuận";
  if (pathname.startsWith("/opportunities/alerts")) return "Trung tâm Cảnh báo";
  if (pathname.startsWith("/opportunities/")) return "Chi tiết Cơ hội kinh doanh";
  if (pathname === "/opportunities") return "Cơ hội kinh doanh & Pipeline";
  if (pathname.startsWith("/export-orders")) return "Đơn hàng xuất khẩu";
  if (pathname.startsWith("/admin/org")) return "Quản trị Nhóm & Phòng";
  if (pathname.startsWith("/admin/geo")) return "Quốc gia & Thị trường";
  if (pathname.startsWith("/admin/buyer-masters")) return "Danh mục Khách hàng";
  if (pathname.startsWith("/admin/opp-masters")) return "Sản phẩm, Tỷ giá & TK cọc";
  if (pathname.startsWith("/admin/users")) return "Tài khoản & Nhân sự";
  if (pathname.startsWith("/admin/policies")) return "Ngưỡng & Chính sách xuất";
  if (pathname.startsWith("/admin/dept-thresholds")) return "Ngưỡng cảnh báo cấp phòng";
  if (pathname.startsWith("/admin/delegations")) return "Ủy quyền Trợ lý Giám đốc";
  if (pathname.startsWith("/admin/audit")) return "Nhật ký hệ thống";
  return "Viet Delta CRM";
}

export function AppShell({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState<boolean>(readInitialCollapsed);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [refreshing, setRefreshing] = useState(false);

  const canViewBusiness = Boolean(
    user &&
      user.role !== "it_admin" &&
      !(user.role === "director_assistant" && user.active_delegations.length === 0)
  );

  // Share the cached unified dashboard snapshot to power live Sidebar badges without extra calls
  const badgeSummaryQuery = useQuery({
    queryKey: ["dashboard", "unified", user?.user_id],
    queryFn: fetchUnifiedDashboard,
    enabled: canViewBusiness,
    staleTime: 60_000,
  });

  const cross = badgeSummaryQuery.data?.cross_module;
  const buyerPendingApprovals = cross?.buyer_pending_approvals ?? 0;
  const buyerOpenAlerts = cross?.buyer_open_alerts ?? 0;
  const oppPendingApprovals =
    (cross?.opportunity_pending_approvals ?? 0) +
    (cross?.export_order_pending_approvals ?? 0);
  const oppOpenAlerts = cross?.opportunity_open_alerts ?? 0;
  const totalOpenAlerts = cross?.total_open_alerts ?? buyerOpenAlerts + oppOpenAlerts;

  const canViewAdmin = Boolean(
    user &&
      (user.role === "director" || user.role === "it_admin" || user.has_director_authority)
  );
  const canManageDelegations = Boolean(
    user && (user.role === "director" || user.has_director_authority)
  );
  const canViewDeptThresholds = Boolean(
    user &&
      (user.role === "dept_manager" ||
        user.role === "group_manager" ||
        user.role === "director" ||
        user.has_director_authority)
  );

  const navGroups: NavGroup[] = useMemo(() => {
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

    const groups: NavGroup[] = [
      {
        id: "module_dashboard",
        label: "Tổng quan",
        icon: LayoutDashboard,
        to: "/dashboard",
        visible: user.role !== "it_admin",
      },
      {
        id: "module_buyer",
        label: "Khách hàng (Buyer)",
        icon: Users,
        visible: user.role !== "it_admin",
        children: [
          {
            to: "/buyers",
            label: "Danh sách khách hàng",
            icon: Users,
            visible: user.role !== "it_admin",
          },
          {
            to: "/buyers/masters",
            label: "Master Buyer (Dữ liệu chủ)",
            icon: Building2,
            visible: canObserveMaster,
          },
          {
            to: "/buyers/approvals",
            label: "Phê duyệt đề xuất",
            icon: ClipboardCheck,
            visible: canApprove,
            badgeCount: buyerPendingApprovals,
            badgeTone: "amber",
          },
          {
            to: "/buyers/imports",
            label: "Nhập dữ liệu bảng tính",
            icon: FileSpreadsheet,
            visible: canImport,
          },
          {
            to: "/buyers/reports",
            label: "Báo cáo (6 nhóm)",
            icon: FileBarChart2,
            visible: user.role !== "it_admin",
          },
        ].filter((c) => c.visible),
      },
      {
        id: "module_opportunity",
        label: "Cơ hội kinh doanh",
        icon: Briefcase,
        visible: user.role !== "it_admin",
        children: [
          {
            to: "/opportunities",
            label: "Danh sách & Pipeline",
            icon: Briefcase,
            visible: user.role !== "it_admin",
          },
          {
            to: "/opportunities/approvals",
            label: "Phê duyệt & Báo giá",
            icon: ClipboardCheck,
            visible: canApprove,
            badgeCount: oppPendingApprovals,
            badgeTone: "amber",
          },
          {
            to: "/opportunities/reports",
            label: "Báo cáo (6 nhóm)",
            icon: FileBarChart2,
            visible: user.role !== "it_admin",
          },
        ].filter((c) => c.visible),
      },
      {
        id: "module_export_order",
        label: "Đơn hàng xuất khẩu",
        icon: PackageCheck,
        to: "/export-orders",
        visible: user.role !== "it_admin",
      },
      {
        id: "module_admin",
        label: "Quản trị & Nhật ký",
        icon: Settings,
        visible: canViewAdmin || canViewDeptThresholds,
        children: [
          {
            to: "/admin/org",
            label: "Nhóm & Phòng",
            icon: Building2,
            visible: canViewAdmin,
          },
          {
            to: "/admin/geo",
            label: "Quốc gia & Thị trường",
            icon: Globe2,
            visible: canViewAdmin,
          },
          {
            to: "/admin/buyer-masters",
            label: "Danh mục khách hàng",
            icon: Tag,
            visible: canViewAdmin,
          },
          {
            to: "/admin/opp-masters",
            label: "Sản phẩm, Tỷ giá & TK cọc",
            icon: Coins,
            visible: canViewAdmin,
          },
          {
            to: "/admin/users",
            label: "Tài khoản & Nhân sự",
            icon: UserCog,
            visible: canViewAdmin,
          },
          {
            to: "/admin/policies",
            label:
              user.role === "it_admin"
                ? "Tham số kỹ thuật"
                : "Ngưỡng & Xuất dữ liệu",
            icon: SlidersHorizontal,
            visible: canViewAdmin,
          },
          {
            to: "/admin/dept-thresholds",
            label: "Ngưỡng cảnh báo cấp phòng",
            icon: BellRing,
            visible: canViewDeptThresholds,
          },
          {
            to: "/admin/delegations",
            label: "Ủy quyền Trợ lý Giám đốc",
            icon: KeyRound,
            visible: canManageDelegations,
          },
          {
            to: "/admin/audit",
            label: "Nhật ký hệ thống",
            icon: FileSearch,
            visible: canViewAdmin,
          },
        ].filter((c) => c.visible),
      },
    ];
    return groups.filter((g) => g.visible && (!g.children || g.children.length > 0));
  }, [
    user,
    canViewAdmin,
    canManageDelegations,
    canViewDeptThresholds,
    buyerPendingApprovals,
    oppPendingApprovals,
  ]);

  const activeGroupId = useMemo(() => {
    if (location.pathname.startsWith("/alerts")) return "";
    for (const g of navGroups) {
      if (g.to && isNavPathActive(location.pathname, g.to)) return g.id;
      if (g.children?.some((c) => isNavPathActive(location.pathname, c.to))) return g.id;
    }
    return navGroups[0]?.id ?? "module_dashboard";
  }, [navGroups, location.pathname]);

  const [openGroups, setOpenGroups] = useState<Record<string, boolean>>(() => {
    const saved = readInitialOpenGroups();
    if (saved) return { ...saved, [activeGroupId]: true };
    return { [activeGroupId]: true };
  });

  // Always auto-expand the parent module when navigating into one of its child pages
  useEffect(() => {
    if (!activeGroupId) return;
    setOpenGroups((prev) => {
      if (prev[activeGroupId]) return prev;
      const next = { ...prev, [activeGroupId]: true };
      try {
        window.localStorage.setItem(OPEN_GROUPS_STORAGE_KEY, JSON.stringify(next));
      } catch {
        // Ignore storage errors
      }
      return next;
    });
  }, [activeGroupId]);

  function toggleGroup(groupId: string) {
    setOpenGroups((prev) => {
      const next = { ...prev, [groupId]: !prev[groupId] };
      try {
        window.localStorage.setItem(OPEN_GROUPS_STORAGE_KEY, JSON.stringify(next));
      } catch {
        // Ignore storage errors
      }
      return next;
    });
  }

  function handleCollapsedGroupClick(group: NavGroup) {
    setSidebarCollapsed(false);
    try {
      window.localStorage.setItem(SIDEBAR_STORAGE_KEY, "false");
    } catch {
      // Ignore storage errors
    }
    setOpenGroups((prev) => {
      const next = { ...prev, [group.id]: true };
      try {
        window.localStorage.setItem(OPEN_GROUPS_STORAGE_KEY, JSON.stringify(next));
      } catch {
        // Ignore storage errors
      }
      return next;
    });
  }

  function handleLogout() {
    setMobileMenuOpen(false);
    navigate("/login", { replace: true, state: null });
    void logout();
  }

  function toggleSidebar() {
    setSidebarCollapsed((prev) => {
      const next = !prev;
      try {
        window.localStorage.setItem(SIDEBAR_STORAGE_KEY, String(next));
      } catch {
        // Ignore storage errors
      }
      return next;
    });
  }

  async function handleGlobalRefresh() {
    setRefreshing(true);
    try {
      await queryClient.invalidateQueries();
    } finally {
      window.setTimeout(() => setRefreshing(false), 450);
    }
  }

  if (!user) return <>{children}</>;

  const roleLabel = ROLE_LABELS[user.role] ?? user.role;
  const orgParts: string[] = [];
  if (user.department_code) {
    orgParts.push(`Phòng ${user.department_code}`);
  } else if (user.department_name) {
    orgParts.push(user.department_name);
  }
  if (user.group_name) {
    orgParts.push(user.group_name);
  } else if (user.group_code) {
    orgParts.push(`Nhóm ${user.group_code.replace(/^GROUP_/, "")}`);
  }
  const orgScopeLabel = orgParts.join(" · ");
  const mobileScopeTag = user.department_code
    ? `Phòng ${user.department_code}`
    : user.group_name ??
      (user.group_code ? `Nhóm ${user.group_code.replace(/^GROUP_/, "")}` : "");
  const userInitials = user.full_name
    .trim()
    .split(/\s+/)
    .slice(-2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");
  const currentPageTitle = resolveCurrentPageTitle(location.pathname);

  function renderNavList(isMobile: boolean) {
    const collapsed = !isMobile && sidebarCollapsed;
    return navGroups.map((group) => {
      const GroupIcon = group.icon;
      const isDirectLink = Boolean(group.to && !group.children);
      const isGroupActive = group.id === activeGroupId;
      const isOpen = Boolean(openGroups[group.id]);
      const groupBadgeTotal = (group.children ?? []).reduce(
        (sum, c) => sum + (c.badgeCount ?? 0),
        0
      );

      if (isDirectLink && group.to) {
        const active = isNavPathActive(location.pathname, group.to);
        return (
          <Link
            key={group.id}
            to={group.to}
            onClick={isMobile ? () => setMobileMenuOpen(false) : undefined}
            title={collapsed ? group.label : undefined}
            aria-label={group.label}
            className={`flex items-center rounded-xl text-sm font-medium transition-colors ${
              isMobile
                ? "min-h-[44px] gap-3 px-3 py-2"
                : collapsed
                  ? "justify-center px-2 py-2.5"
                  : "gap-3 px-3 py-2.5"
            } ${
              active
                ? "bg-brand-600 text-white shadow-sm"
                : "text-brand-100/90 hover:bg-brand-900/80 hover:text-white"
            }`}
          >
            <GroupIcon className="h-4 w-4 shrink-0" />
            {!collapsed && <span className="truncate">{group.label}</span>}
          </Link>
        );
      }

      if (collapsed) {
        return (
          <button
            key={group.id}
            type="button"
            onClick={() => handleCollapsedGroupClick(group)}
            title={`${group.label}${groupBadgeTotal > 0 ? ` (${groupBadgeTotal} cần chú ý)` : ""} — bấm để mở rộng`}
            aria-label={group.label}
            className={`w-full relative flex items-center justify-center rounded-xl px-2 py-2.5 transition-colors ${
              isGroupActive
                ? "bg-brand-600 text-white shadow-sm"
                : "text-brand-100/85 hover:bg-brand-900/80 hover:text-white"
            }`}
          >
            <GroupIcon className="h-4 w-4 shrink-0" />
            {groupBadgeTotal > 0 && (
              <span
                aria-hidden="true"
                className="absolute top-1.5 right-2.5 h-2 w-2 rounded-full bg-amber-400 ring-2 ring-brand-950"
              />
            )}
          </button>
        );
      }

      return (
        <div key={group.id} className="space-y-0.5">
          <button
            type="button"
            aria-expanded={isOpen}
            onClick={() => toggleGroup(group.id)}
            className={`w-full flex items-center justify-between gap-2 rounded-xl text-sm font-semibold transition-colors ${
              isMobile ? "min-h-[44px] px-3 py-2" : "px-3 py-2.5"
            } ${
              isGroupActive && !isOpen
                ? "bg-brand-800 text-white shadow-xs"
                : isGroupActive
                  ? "bg-brand-900/70 text-white"
                  : "text-brand-100/90 hover:bg-brand-900/70 hover:text-white"
            }`}
          >
            <span className="flex items-center gap-3 min-w-0">
              <GroupIcon className="h-4 w-4 shrink-0 text-brand-300" />
              <span className="truncate">{group.label}</span>
            </span>
            <span className="flex items-center gap-1.5 shrink-0">
              {!isOpen && groupBadgeTotal > 0 && (
                <span className="rounded-full bg-amber-400/20 text-amber-200 px-1.5 py-0.5 text-[10px] font-bold tabular-nums">
                  {groupBadgeTotal > 99 ? "99+" : groupBadgeTotal}
                </span>
              )}
              {isGroupActive && !isOpen && (
                <span
                  aria-hidden="true"
                  className="h-1.5 w-1.5 rounded-full bg-emerald-400"
                />
              )}
              <ChevronDown
                className={`h-4 w-4 text-brand-300/80 transition-transform duration-200 ${
                  isOpen ? "rotate-0" : "-rotate-90"
                }`}
              />
            </span>
          </button>

          {isOpen && group.children && (
            <div className="ml-3 pl-2 border-l border-brand-800/80 space-y-0.5 py-0.5">
              {group.children.map((child) => {
                const ChildIcon = child.icon;
                const active = isNavPathActive(location.pathname, child.to);
                const count = child.badgeCount ?? 0;
                return (
                  <Link
                    key={child.to}
                    to={child.to}
                    title={child.label}
                    onClick={isMobile ? () => setMobileMenuOpen(false) : undefined}
                    className={`flex items-center justify-between gap-2 rounded-lg font-medium transition-colors ${
                      isMobile
                        ? "min-h-[42px] px-2.5 py-2 text-sm"
                        : "px-2.5 py-1.5 text-[13px]"
                    } ${
                      active
                        ? "bg-brand-600 text-white shadow-sm"
                        : "text-brand-100/80 hover:bg-brand-900/80 hover:text-white"
                    }`}
                  >
                    <span className="flex items-center gap-2 min-w-0">
                      <ChildIcon className="h-3.5 w-3.5 shrink-0" />
                      <span className="truncate">{child.label}</span>
                    </span>
                    {count > 0 && (
                      <span
                        className={`shrink-0 rounded-full px-1.5 py-0.5 text-[10px] leading-none font-bold tabular-nums ${
                          active
                            ? "bg-white/25 text-white"
                            : child.badgeTone === "red"
                              ? "bg-red-500/25 text-red-200"
                              : "bg-amber-400/25 text-amber-200"
                        }`}
                      >
                        {count > 99 ? "99+" : count}
                      </span>
                    )}
                  </Link>
                );
              })}
            </div>
          )}
        </div>
      );
    });
  }

  return (
    <div className="h-screen overflow-hidden bg-[#F4F7FE] flex flex-col lg:flex-row">
      {/* Desktop Sidebar — Viet Delta Navy Branding (pinned & collapsible) */}
      <aside
        className={`hidden lg:flex lg:flex-col lg:h-screen bg-brand-950 text-slate-100 shrink-0 transition-[width] duration-200 ease-out shadow-lg ${
          sidebarCollapsed ? "lg:w-[72px]" : "lg:w-[286px]"
        }`}
      >
        <div
          className={`border-b border-brand-900 flex items-center shrink-0 ${
            sidebarCollapsed
              ? "flex-col gap-2 px-2 py-3"
              : "justify-between gap-2 px-4 py-3.5"
          }`}
        >
          <div className="flex items-center gap-3 min-w-0">
            <img
              src="/viet-delta-logo.jpg"
              alt="Viet Delta"
              className="h-9 w-9 rounded-full object-cover bg-white p-0.5 shrink-0 ring-2 ring-brand-500/40"
            />
            {!sidebarCollapsed && (
              <div className="min-w-0">
                <p className="text-sm font-semibold truncate text-white">
                  Viet Delta CRM
                </p>
                <p className="text-xs text-brand-200/80 truncate">
                  Quản trị Xuất khẩu
                </p>
              </div>
            )}
          </div>
          <button
            type="button"
            onClick={toggleSidebar}
            title={sidebarCollapsed ? "Mở rộng menu" : "Thu gọn menu"}
            aria-label={sidebarCollapsed ? "Mở rộng menu" : "Thu gọn menu"}
            className="p-1.5 rounded-lg text-brand-200 hover:text-white hover:bg-brand-900 transition-colors shrink-0"
          >
            {sidebarCollapsed ? (
              <PanelLeftOpen className="h-4 w-4" />
            ) : (
              <PanelLeftClose className="h-4 w-4" />
            )}
          </button>
        </div>

        <nav
          aria-label="Điều hướng phân hệ"
          className={`flex-1 min-h-0 overflow-y-auto scrollbar-dark py-3 space-y-1.5 ${
            sidebarCollapsed ? "px-2" : "px-3"
          }`}
        >
          {renderNavList(false)}
        </nav>

        <div
          className={`border-t border-brand-900 shrink-0 bg-brand-950 ${
            sidebarCollapsed ? "p-2.5 flex flex-col items-center gap-2" : "p-4 space-y-2.5"
          }`}
        >
          {sidebarCollapsed ? (
            <div
              title={
                orgScopeLabel
                  ? `${user.full_name} (${roleLabel} — ${orgScopeLabel})`
                  : `${user.full_name} (${roleLabel})`
              }
              className="h-8 w-8 rounded-full bg-brand-800 text-brand-100 text-xs font-semibold flex items-center justify-center select-none"
            >
              {userInitials || "VD"}
            </div>
          ) : (
            <div className="text-xs space-y-1">
              <p className="font-medium text-white truncate">{user.full_name}</p>
              <p className="text-brand-200/75 truncate">{user.email}</p>
              <div className="flex flex-wrap items-center gap-1 pt-0.5">
                <span className="inline-flex items-center gap-1 rounded-md bg-brand-900 px-2 py-0.5 text-[11px] text-brand-100">
                  <Building2 className="h-3 w-3 shrink-0" />
                  {roleLabel}
                </span>
              </div>
              {orgScopeLabel && (
                <p className="text-[11px] text-brand-200/85 truncate" title={orgScopeLabel}>
                  {orgScopeLabel}
                </p>
              )}
            </div>
          )}
          <button
            type="button"
            onClick={handleLogout}
            title="Đăng xuất"
            aria-label="Đăng xuất"
            className={`flex items-center justify-center rounded-xl bg-brand-900 hover:bg-brand-800 text-xs font-medium text-white transition-colors ${
              sidebarCollapsed ? "w-9 h-9 p-0" : "w-full gap-2 px-3 py-2"
            }`}
          >
            <LogOut className="h-3.5 w-3.5 shrink-0" />
            {!sidebarCollapsed && <span>Đăng xuất</span>}
          </button>
        </div>
      </aside>

      {/* Mobile Top Header */}
      <header className="lg:hidden shrink-0 z-30 bg-brand-950 text-white px-3 h-14 flex items-center justify-between shadow-sm">
        <div className="flex items-center gap-2 min-w-0">
          <button
            type="button"
            aria-label="Mở trình đơn điều hướng"
            aria-expanded={mobileMenuOpen}
            onClick={() => setMobileMenuOpen((v) => !v)}
            className="min-h-[44px] min-w-[44px] inline-flex items-center justify-center rounded-lg hover:bg-brand-900"
          >
            {mobileMenuOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
          <img
            src="/viet-delta-logo.jpg"
            alt="Viet Delta"
            className="h-7 w-7 rounded-full object-cover bg-white p-0.5 shrink-0"
          />
          <span className="text-sm font-semibold truncate">Viet Delta</span>
        </div>
        <div className="flex items-center gap-1.5 shrink-0">
          <button
            type="button"
            onClick={() => setPaletteOpen(true)}
            aria-label="Tìm kiếm nhanh"
            className="min-h-[40px] min-w-[40px] inline-flex items-center justify-center rounded-lg bg-brand-900/90 text-brand-100 hover:bg-brand-800"
          >
            <Search className="h-4 w-4" />
          </button>
          {canViewBusiness && (
            <Link
              to="/alerts"
              aria-label="Trung tâm cảnh báo"
              title={
                totalOpenAlerts > 0
                  ? `${totalOpenAlerts} cảnh báo đang mở`
                  : "Trung tâm cảnh báo"
              }
              className={`relative min-h-[40px] min-w-[40px] inline-flex items-center justify-center rounded-lg transition-colors ${
                location.pathname.startsWith("/alerts")
                  ? "bg-brand-600 text-white"
                  : "bg-brand-900/90 text-brand-100 hover:bg-brand-800"
              }`}
            >
              <BellRing className="h-4 w-4" />
              {totalOpenAlerts > 0 && (
                <span className="absolute -top-1 -right-1 min-w-[17px] h-[17px] px-1 rounded-full bg-red-500 text-white text-[10px] font-bold flex items-center justify-center tabular-nums">
                  {totalOpenAlerts > 99 ? "99+" : totalOpenAlerts}
                </span>
              )}
            </Link>
          )}
          <span
            className="text-[11px] rounded-md bg-brand-900 px-2 py-1 text-brand-100 truncate max-w-[125px]"
            title={mobileScopeTag ? `${mobileScopeTag} · ${roleLabel}` : roleLabel}
          >
            {mobileScopeTag ? `${mobileScopeTag} · ${roleLabel}` : roleLabel}
          </span>
        </div>
      </header>

      {/* Mobile Slide-Over Drawer */}
      {mobileMenuOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Trình đơn điều hướng"
          className="lg:hidden fixed inset-0 z-40 flex"
        >
          <div
            className="fixed inset-0 bg-slate-950/50"
            onClick={() => setMobileMenuOpen(false)}
          />
          <div className="relative z-50 w-[296px] max-w-[86vw] bg-brand-950 text-slate-100 flex flex-col p-4">
            <div className="pb-4 border-b border-brand-900 flex items-start justify-between gap-2">
              <div className="flex items-center gap-3 min-w-0">
                <img
                  src="/viet-delta-logo.jpg"
                  alt="Viet Delta"
                  className="h-9 w-9 rounded-full object-cover bg-white p-0.5 shrink-0"
                />
                <div className="min-w-0">
                  <p className="font-semibold text-sm truncate">{user.full_name}</p>
                  <p className="text-xs text-brand-200/75 truncate">{user.email}</p>
                  <p className="text-[11px] text-brand-100 mt-0.5 truncate">{roleLabel}</p>
                  {orgScopeLabel && (
                    <p className="text-[11px] text-brand-200/90 truncate" title={orgScopeLabel}>
                      {orgScopeLabel}
                    </p>
                  )}
                </div>
              </div>
              <button
                type="button"
                aria-label="Đóng trình đơn"
                onClick={() => setMobileMenuOpen(false)}
                className="min-h-[44px] min-w-[44px] -mt-1 -mr-1 inline-flex items-center justify-center rounded-lg text-brand-200 hover:bg-brand-900 hover:text-white shrink-0"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <nav
              aria-label="Điều hướng phân hệ"
              className="flex-1 overflow-y-auto scrollbar-dark py-3 space-y-1.5"
            >
              {renderNavList(true)}
            </nav>
            <button
              type="button"
              onClick={handleLogout}
              className="min-h-[44px] flex items-center justify-center gap-2 rounded-xl bg-brand-900 hover:bg-brand-800 px-3 py-2.5 text-sm font-medium text-white"
            >
              <LogOut className="h-4 w-4" />
              Đăng xuất
            </button>
          </div>
        </div>
      )}

      {/* Main Content Area — Slim Bento Topbar + Scrollable Canvas */}
      <div className="flex-1 flex flex-col min-w-0 min-h-0 overflow-hidden">
        {/* Desktop Slim Bento Topbar */}
        <header className="hidden lg:flex shrink-0 h-14 bg-[#F4F7FE]/90 backdrop-blur-sm border-b border-slate-200/70 px-6 items-center justify-between gap-4 z-20">
          <div className="min-w-0 flex items-center gap-2.5">
            <span className="text-sm font-bold text-slate-900 truncate">
              {currentPageTitle}
            </span>
            {orgScopeLabel && (
              <span className="rounded-full bg-white border border-slate-200/80 px-2.5 py-0.5 text-[11px] font-medium text-slate-600 shadow-2xs truncate">
                {orgScopeLabel}
              </span>
            )}
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {/* Pill Command Palette Trigger (Ctrl+K) */}
            <button
              type="button"
              onClick={() => setPaletteOpen(true)}
              className="group flex items-center justify-between gap-3 w-72 xl:w-80 rounded-full bg-white border border-slate-200/85 hover:border-brand-300 shadow-bento px-3.5 py-1.5 text-xs text-slate-400 hover:text-slate-600 transition-all"
            >
              <span className="flex items-center gap-2 truncate">
                <Search className="h-3.5 w-3.5 text-slate-400 group-hover:text-brand-600 transition-colors shrink-0" />
                <span className="truncate">
                  {canViewBusiness
                    ? "Tìm nhanh Buyer, Cơ hội, Đơn hàng..."
                    : "Tìm nhanh mục quản trị..."}
                </span>
              </span>
              <kbd className="shrink-0 rounded-full bg-slate-900 text-white px-2 py-0.5 text-[10px] font-semibold tracking-wide">
                Ctrl K
              </kbd>
            </button>

            <button
              type="button"
              onClick={() => void handleGlobalRefresh()}
              title="Làm mới dữ liệu trang hiện tại"
              aria-label="Làm mới dữ liệu"
              className="h-9 w-9 rounded-full bg-white border border-slate-200/85 hover:border-brand-300 shadow-bento inline-flex items-center justify-center text-slate-600 hover:text-brand-700 transition-all"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? "animate-spin text-brand-600" : ""}`} />
            </button>

            {canViewBusiness && (
              <Link
                to="/alerts"
                title={
                  totalOpenAlerts > 0
                    ? `Trung tâm cảnh báo (${totalOpenAlerts} đang mở)`
                    : "Trung tâm cảnh báo"
                }
                aria-label="Trung tâm cảnh báo"
                className={`relative h-9 w-9 rounded-full border shadow-bento inline-flex items-center justify-center transition-all ${
                  location.pathname.startsWith("/alerts")
                    ? "bg-brand-600 border-brand-600 text-white"
                    : "bg-white border-slate-200/85 hover:border-brand-300 text-slate-600 hover:text-brand-700"
                }`}
              >
                <BellRing className="h-4 w-4" />
                {totalOpenAlerts > 0 && (
                  <span className="absolute -top-1 -right-1 min-w-[18px] h-[18px] px-1 rounded-full bg-red-500 text-white text-[10px] font-bold flex items-center justify-center tabular-nums shadow-sm">
                    {totalOpenAlerts > 99 ? "99+" : totalOpenAlerts}
                  </span>
                )}
              </Link>
            )}

            <div
              title={`${user.full_name} · ${roleLabel}${orgScopeLabel ? ` · ${orgScopeLabel}` : ""}`}
              className="h-9 w-9 rounded-full bg-gradient-to-br from-brand-600 to-brand-800 text-white text-xs font-bold flex items-center justify-center shadow-sm select-none ring-2 ring-white"
            >
              {userInitials || "VD"}
            </div>
          </div>
        </header>

        {user.active_delegations.length > 0 && (
          <div className="shrink-0 bg-amber-50 border-b border-amber-200 px-4 py-2 text-xs text-amber-900 flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 shrink-0 text-amber-600" />
            <span>
              Đang hoạt động theo quyền ủy quyền của Giám đốc (
              {user.active_delegations
                .map((d) => DELEGATION_LEVEL_LABELS[d.access_level] ?? d.access_level)
                .join(", ")}
              ). Mọi thao tác đều được ghi nhật ký hệ thống.
            </span>
          </div>
        )}

        <main className="flex-1 min-h-0 overflow-y-auto px-4 py-3.5 sm:px-5 sm:py-4 lg:px-6 lg:py-4">
          <div className="max-w-7xl w-full mx-auto">{children}</div>
        </main>
      </div>

      <CommandPalette open={paletteOpen} onOpenChange={setPaletteOpen} />
    </div>
  );
}
