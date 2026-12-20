import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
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
  GitMerge,
  Globe2,
  KeyRound,
  LayoutDashboard,
  LogOut,
  Mail,
  Menu,
  PackageCheck,
  PanelLeftClose,
  PanelLeftOpen,
  Settings,
  ShieldCheck,
  SlidersHorizontal,
  Tag,
  UserCog,
  Users,
  X,
} from "lucide-react";

import { useAuth } from "@/shared/auth/AuthContext";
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
        !pathname.startsWith("/buyers/approvals") &&
        !pathname.startsWith("/buyers/outlook") &&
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

export function AppShell({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState<boolean>(readInitialCollapsed);

  const canViewAdmin = Boolean(
    user &&
      (user.role === "director" || user.role === "it_admin" || user.has_director_authority)
  );
  const canViewDeptThresholds = Boolean(
    user &&
      (user.role === "dept_manager" ||
        user.role === "group_manager" ||
        user.role === "director" ||
        user.role === "it_admin" ||
        user.has_director_authority)
  );

  const navGroups: NavGroup[] = useMemo(() => {
    if (!user) return [];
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
            to: "/buyers/outlook",
            label: "Đồng bộ thư điện tử",
            icon: Mail,
            visible: user.role === "sales_rep" || user.role === "dept_manager",
          },
          {
            to: "/buyers/approvals",
            label: "Phê duyệt đề xuất",
            icon: ClipboardCheck,
            visible: canApprove,
          },
          {
            to: "/buyers/duplicates",
            label: "Trùng lặp & Tranh chấp",
            icon: GitMerge,
            visible: canApprove,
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
          {
            to: "/buyers/alerts",
            label: "Cảnh báo & Chuyển cấp",
            icon: BellRing,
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
          },
          {
            to: "/opportunities/reports",
            label: "Báo cáo (6 nhóm)",
            icon: FileBarChart2,
            visible: user.role !== "it_admin",
          },
          {
            to: "/opportunities/alerts",
            label: "Cảnh báo Cơ hội",
            icon: BellRing,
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
            label: "Ngưỡng & Xuất dữ liệu",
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
            visible: canViewAdmin,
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
  }, [user, canViewAdmin, canViewDeptThresholds]);

  const activeGroupId = useMemo(() => {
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
    // QA NEW-05 / UX 4.1 #2: Navigate to /login with state: null BEFORE clearing user so ProtectedRoute
    // never stores the previous user's route/Buyer UUID in location.state.from.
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

  function renderNavList(isMobile: boolean) {
    const collapsed = !isMobile && sidebarCollapsed;
    return navGroups.map((group) => {
      const GroupIcon = group.icon;
      const isDirectLink = Boolean(group.to && !group.children);
      const isGroupActive = group.id === activeGroupId;
      const isOpen = Boolean(openGroups[group.id]);

      if (isDirectLink && group.to) {
        const active = isNavPathActive(location.pathname, group.to);
        return (
          <Link
            key={group.id}
            to={group.to}
            onClick={isMobile ? () => setMobileMenuOpen(false) : undefined}
            title={collapsed ? group.label : undefined}
            aria-label={group.label}
            className={`flex items-center rounded-lg text-sm font-medium transition-colors ${
              isMobile ? "min-h-[44px] gap-3 px-3 py-2" : collapsed ? "justify-center px-2 py-2.5" : "gap-3 px-3 py-2.5"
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

      // Collapsed desktop sidebar: show single clean parent icon button; clicking expands sidebar & group
      if (collapsed) {
        return (
          <button
            key={group.id}
            type="button"
            onClick={() => handleCollapsedGroupClick(group)}
            title={`${group.label} (bấm để mở rộng)`}
            aria-label={group.label}
            className={`w-full relative flex items-center justify-center rounded-lg px-2 py-2.5 transition-colors ${
              isGroupActive
                ? "bg-brand-600 text-white shadow-sm"
                : "text-brand-100/85 hover:bg-brand-900/80 hover:text-white"
            }`}
          >
            <GroupIcon className="h-4 w-4 shrink-0" />
          </button>
        );
      }

      return (
        <div key={group.id} className="space-y-0.5">
          <button
            type="button"
            aria-expanded={isOpen}
            onClick={() => toggleGroup(group.id)}
            className={`w-full flex items-center justify-between gap-2 rounded-lg text-sm font-semibold transition-colors ${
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
            <div className="ml-4 pl-2.5 border-l border-brand-800/80 space-y-0.5 py-0.5">
              {group.children.map((child) => {
                const ChildIcon = child.icon;
                const active = isNavPathActive(location.pathname, child.to);
                return (
                  <Link
                    key={child.to}
                    to={child.to}
                    onClick={isMobile ? () => setMobileMenuOpen(false) : undefined}
                    className={`flex items-center rounded-lg font-medium transition-colors ${
                      isMobile
                        ? "min-h-[42px] gap-2.5 px-2.5 py-2 text-sm"
                        : "gap-2.5 px-2.5 py-1.5 text-[13px]"
                    } ${
                      active
                        ? "bg-brand-600 text-white shadow-sm"
                        : "text-brand-100/80 hover:bg-brand-900/80 hover:text-white"
                    }`}
                  >
                    <ChildIcon className="h-3.5 w-3.5 shrink-0" />
                    <span className="truncate">{child.label}</span>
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
    <div className="h-screen overflow-hidden bg-slate-50 flex flex-col lg:flex-row">
      {/* Desktop Sidebar — always pinned to viewport height & collapsible */}
      <aside
        className={`hidden lg:flex lg:flex-col lg:h-screen bg-brand-950 text-slate-100 shrink-0 transition-[width] duration-200 ease-out ${
          sidebarCollapsed ? "lg:w-[72px]" : "lg:w-[272px]"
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
                <span className="inline-flex items-center gap-1 rounded bg-brand-900 px-2 py-0.5 text-[11px] text-brand-100">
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
            className={`flex items-center justify-center rounded-lg bg-brand-900 hover:bg-brand-800 text-xs font-medium text-white transition-colors ${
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
        <div className="flex items-center gap-2">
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
          <span className="text-sm font-semibold">Viet Delta</span>
        </div>
        <div className="flex items-center gap-1.5 min-w-0">
          <span
            className="text-[11px] rounded bg-brand-900 px-2 py-1 text-brand-100 truncate max-w-[175px]"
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
            <nav aria-label="Điều hướng phân hệ" className="flex-1 overflow-y-auto scrollbar-dark py-3 space-y-1.5">
              {renderNavList(true)}
            </nav>
            <button
              type="button"
              onClick={handleLogout}
              className="min-h-[44px] flex items-center justify-center gap-2 rounded-lg bg-brand-900 hover:bg-brand-800 px-3 py-2.5 text-sm font-medium text-white"
            >
              <LogOut className="h-4 w-4" />
              Đăng xuất
            </button>
          </div>
        </div>
      )}

      {/* Main Content — independent scroll container so sidebar never moves */}
      <div className="flex-1 flex flex-col min-w-0 min-h-0 overflow-hidden">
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
        <main className="flex-1 min-h-0 overflow-y-auto px-4 py-3 sm:px-5 sm:py-3.5 lg:px-6 lg:py-3.5">
          <div className="max-w-7xl w-full mx-auto">{children}</div>
        </main>
      </div>
    </div>
  );
}
