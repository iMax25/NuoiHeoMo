import type { CurrentUser } from "@/shared/types/api";

export const POST_LOGIN_REDIRECT_KEY = "nhm_post_login_redirect";

export function canAccessPath(me: CurrentUser | null, path: string): boolean {
  if (!me) return false;
  const clean = path.split("?")[0];
  if (clean.startsWith("/admin/dept-thresholds")) {
    return (
      me.role === "dept_manager" ||
      me.role === "group_manager" ||
      me.role === "director" ||
      me.role === "it_admin" ||
      me.has_director_authority
    );
  }
  if (clean.startsWith("/admin/delegations")) {
    return me.role === "director" || me.has_director_authority;
  }
  if (clean.startsWith("/admin/")) {
    return me.role === "director" || me.role === "it_admin" || me.has_director_authority;
  }
  if (clean.startsWith("/buyers/masters")) {
    return (
      me.role === "group_manager" ||
      me.role === "director" ||
      (me.role === "director_assistant" && me.active_delegations.length > 0)
    );
  }
  if (clean.startsWith("/buyers/imports")) {
    return (
      me.role === "dept_manager" ||
      me.role === "group_manager" ||
      me.role === "director" ||
      me.has_director_authority
    );
  }
  if (
    clean.startsWith("/opportunities/approvals") ||
    clean.startsWith("/buyers/approvals") ||
    clean.startsWith("/buyers/duplicates")
  ) {
    return (
      me.role === "dept_manager" ||
      me.role === "group_manager" ||
      me.role === "director" ||
      (me.role === "director_assistant" && me.active_delegations.length > 0)
    );
  }
  if (clean === "/buyers") {
    return me.role !== "it_admin";
  }
  if (
    clean.startsWith("/dashboard") ||
    clean.startsWith("/alerts") ||
    clean.startsWith("/buyers/reports") ||
    clean.startsWith("/buyers/alerts") ||
    clean.startsWith("/buyers/") ||
    clean.startsWith("/opportunities") ||
    clean.startsWith("/export-orders")
  ) {
    if (me.role === "it_admin") return false;
    if (me.role === "director_assistant") return me.active_delegations.length > 0;
    return true;
  }
  return false;
}

export function resolveLandingPath(me: CurrentUser | null, fromPath?: string | null): string {
  if (
    fromPath &&
    fromPath !== "/login" &&
    !fromPath.startsWith("/auth/entra/callback") &&
    canAccessPath(me, fromPath)
  ) {
    return fromPath;
  }
  if (me?.role === "it_admin") {
    return "/admin/org";
  }
  if (me?.role === "director_assistant" && me.active_delegations.length === 0) {
    return "/buyers";
  }
  return "/dashboard";
}
