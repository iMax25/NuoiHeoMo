import type { ReactNode } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { ShieldAlert } from "lucide-react";

import {
  ApprovalsQueuePage,
  BuyerDetailPage,
  BuyerImportPage,
  BuyerListPage,
  BuyerMasterGovernancePage,
  ReportsPage,
} from "@/modules/01-buyer";
import {
  ExportOrdersPage,
  OpportunityApprovalsPage,
  OpportunityDetailPage,
  OpportunityListPage,
  OpportunityReportsPage,
} from "@/modules/02-opportunity";
import { useAuth } from "@/shared/auth/AuthContext";
import { AppShell } from "@/shared/components/AppShell";
import { AdminCatalogsPage } from "@/shared/pages/AdminCatalogsPage";
import { EntraCallbackPage } from "@/shared/pages/EntraCallbackPage";
import { LoginPage } from "@/shared/pages/LoginPage";
import { UnifiedAlertsPage } from "@/shared/pages/UnifiedAlertsPage";
import { UnifiedDashboardPage } from "@/shared/pages/UnifiedDashboardPage";
import type { CurrentUser } from "@/shared/types/api";

function hasBusinessRead(u: CurrentUser): boolean {
  if (u.role === "it_admin") return false;
  if (u.role === "director_assistant") return u.active_delegations.length > 0;
  return true;
}

function canObserveMaster(u: CurrentUser): boolean {
  return (
    u.role === "group_manager" ||
    u.role === "director" ||
    (u.role === "director_assistant" && u.active_delegations.length > 0)
  );
}

function canViewApprovals(u: CurrentUser): boolean {
  return (
    u.role === "dept_manager" ||
    u.role === "group_manager" ||
    u.role === "director" ||
    (u.role === "director_assistant" && u.active_delegations.length > 0)
  );
}

function canViewDuplicates(u: CurrentUser): boolean {
  return (
    u.role === "dept_manager" ||
    u.role === "group_manager" ||
    u.role === "director" ||
    (u.role === "director_assistant" && u.active_delegations.length > 0)
  );
}

function canViewImports(u: CurrentUser): boolean {
  return (
    u.role === "dept_manager" ||
    u.role === "group_manager" ||
    u.role === "director" ||
    u.has_director_authority
  );
}

function canViewAdmin(u: CurrentUser): boolean {
  return u.role === "director" || u.role === "it_admin" || u.has_director_authority;
}

function canManageDelegations(u: CurrentUser): boolean {
  return u.role === "director" || u.has_director_authority;
}

function canViewDeptThresholds(u: CurrentUser): boolean {
  return (
    u.role === "dept_manager" ||
    u.role === "group_manager" ||
    u.role === "director" ||
    u.has_director_authority
  );
}

function ProtectedRoute({
  children,
  guard,
}: {
  children: ReactNode;
  guard?: (user: CurrentUser) => boolean;
}) {
  const { user, isLoading } = useAuth();
  const location = useLocation();
  if (isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center text-sm text-slate-500">
        Đang tải phiên làm việc...
      </div>
    );
  }
  if (!user) {
    return <Navigate to="/login" state={{ from: location.pathname + location.search }} replace />;
  }
  if (guard && !guard(user)) {
    return (
      <AppShell>
        <div className="max-w-lg mx-auto mt-12 rounded-xl bg-amber-50 border border-amber-200 p-6 text-center space-y-2">
          <ShieldAlert className="h-8 w-8 text-amber-600 mx-auto" />
          <h1 className="text-base font-bold text-amber-950">
            Không có quyền truy cập trang này
          </h1>
          <p className="text-sm text-amber-900">
            Vai trò hoặc phạm vi ủy quyền hiện tại của bạn không được phép truy cập chức năng này.
          </p>
        </div>
      </AppShell>
    );
  }
  return <AppShell>{children}</AppShell>;
}

function DefaultRedirect() {
  const { user, isLoading } = useAuth();
  if (isLoading) {
    return null;
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  if (user.role === "it_admin") {
    return <Navigate to="/admin/org" replace />;
  }
  if (user.role === "director_assistant" && user.active_delegations.length === 0) {
    return <Navigate to="/buyers" replace />;
  }
  return <Navigate to="/dashboard" replace />;
}

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/auth/entra/callback" element={<EntraCallbackPage />} />
      <Route
        path="/dashboard"
        element={
          <ProtectedRoute guard={hasBusinessRead}>
            <UnifiedDashboardPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/buyers"
        element={
          <ProtectedRoute guard={(u) => u.role !== "it_admin"}>
            <BuyerListPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/buyers/masters"
        element={
          <ProtectedRoute guard={canObserveMaster}>
            <BuyerMasterGovernancePage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/buyers/approvals"
        element={
          <ProtectedRoute guard={canViewApprovals}>
            <ApprovalsQueuePage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/buyers/duplicates"
        element={
          <ProtectedRoute guard={canViewDuplicates}>
            <Navigate to="/alerts?tab=duplicates" replace />
          </ProtectedRoute>
        }
      />
      <Route
        path="/buyers/imports"
        element={
          <ProtectedRoute guard={canViewImports}>
            <BuyerImportPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/buyers/reports"
        element={
          <ProtectedRoute guard={hasBusinessRead}>
            <ReportsPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/alerts"
        element={
          <ProtectedRoute guard={hasBusinessRead}>
            <UnifiedAlertsPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/buyers/alerts"
        element={<Navigate to="/alerts?tab=buyer" replace />}
      />
      <Route
        path="/buyers/:buyerId"
        element={
          <ProtectedRoute guard={hasBusinessRead}>
            <BuyerDetailPage />
          </ProtectedRoute>
        }
      />
      {/* Module 2: Opportunities & Minimal Export Orders Core */}
      <Route
        path="/opportunities"
        element={
          <ProtectedRoute guard={hasBusinessRead}>
            <OpportunityListPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/opportunities/approvals"
        element={
          <ProtectedRoute guard={canViewApprovals}>
            <OpportunityApprovalsPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/opportunities/reports"
        element={
          <ProtectedRoute guard={hasBusinessRead}>
            <OpportunityReportsPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/opportunities/alerts"
        element={<Navigate to="/alerts?tab=opportunity" replace />}
      />
      <Route
        path="/opportunities/:oppId"
        element={
          <ProtectedRoute guard={hasBusinessRead}>
            <OpportunityDetailPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/export-orders"
        element={
          <ProtectedRoute guard={hasBusinessRead}>
            <ExportOrdersPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/admin/catalogs"
        element={<Navigate to="/admin/org" replace />}
      />
      <Route
        path="/admin/org"
        element={
          <ProtectedRoute guard={canViewAdmin}>
            <AdminCatalogsPage key="org" section="org" />
          </ProtectedRoute>
        }
      />
      <Route
        path="/admin/geo"
        element={
          <ProtectedRoute guard={canViewAdmin}>
            <AdminCatalogsPage key="geo" section="geo" />
          </ProtectedRoute>
        }
      />
      <Route
        path="/admin/buyer-masters"
        element={
          <ProtectedRoute guard={canViewAdmin}>
            <AdminCatalogsPage key="buyer_masters" section="buyer_masters" />
          </ProtectedRoute>
        }
      />
      <Route
        path="/admin/opp-masters"
        element={
          <ProtectedRoute guard={canViewAdmin}>
            <AdminCatalogsPage key="opp_masters" section="opp_masters" />
          </ProtectedRoute>
        }
      />
      <Route
        path="/admin/users"
        element={
          <ProtectedRoute guard={canViewAdmin}>
            <AdminCatalogsPage key="users" section="users" />
          </ProtectedRoute>
        }
      />
      <Route
        path="/admin/policies"
        element={
          <ProtectedRoute guard={canViewAdmin}>
            <AdminCatalogsPage key="policies" section="policies" />
          </ProtectedRoute>
        }
      />
      <Route
        path="/admin/dept-thresholds"
        element={
          <ProtectedRoute guard={canViewDeptThresholds}>
            <AdminCatalogsPage key="dept_thresholds" section="dept_thresholds" />
          </ProtectedRoute>
        }
      />
      <Route
        path="/admin/delegations"
        element={
          <ProtectedRoute guard={canManageDelegations}>
            <AdminCatalogsPage key="delegations" section="delegations" />
          </ProtectedRoute>
        }
      />
      <Route
        path="/admin/audit"
        element={
          <ProtectedRoute guard={canViewAdmin}>
            <AdminCatalogsPage key="audit" section="audit" />
          </ProtectedRoute>
        }
      />
      <Route path="*" element={<DefaultRedirect />} />
    </Routes>
  );
}
