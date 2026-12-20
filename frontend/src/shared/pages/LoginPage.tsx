import { useState, type FormEvent } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { Eye, EyeOff, Lock, Mail, Shield } from "lucide-react";

import { ApiClientError } from "@/shared/api/client";
import { useAuth } from "@/shared/auth/AuthContext";
import type { CurrentUser } from "@/shared/types/api";

export function LoginPage() {
  const { loginLocal, loginMockEntra } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const fromPath = (location.state as { from?: string } | null)?.from;

  const [entraEmail, setEntraEmail] = useState("");
  const [localEmail, setLocalEmail] = useState("");
  const [localPassword, setLocalPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showLocalForm, setShowLocalForm] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [submittingEntra, setSubmittingEntra] = useState(false);
  const [submittingLocal, setSubmittingLocal] = useState(false);

  function canAccessPath(me: CurrentUser | null, path: string): boolean {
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
    if (clean.startsWith("/admin/")) {
      return me.role === "director" || me.role === "it_admin" || me.has_director_authority;
    }
    if (clean.startsWith("/buyers/imports")) {
      return (
        me.role === "dept_manager" ||
        me.role === "group_manager" ||
        me.role === "director" ||
        me.has_director_authority
      );
    }
    if (clean.startsWith("/buyers/outlook")) {
      return me.role === "sales_rep" || me.role === "dept_manager";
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

  function resolveLandingPath(me: CurrentUser | null): string {
    if (fromPath && fromPath !== "/login" && canAccessPath(me, fromPath)) {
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

  async function handleEntraLogin(e: FormEvent) {
    e.preventDefault();
    setErrorMsg(null);
    setSubmittingEntra(true);
    try {
      const me = await loginMockEntra(entraEmail);
      navigate(resolveLandingPath(me), { replace: true });
    } catch (err) {
      setErrorMsg(
        err instanceof ApiClientError ? err.message : "Đăng nhập tài khoản công ty thất bại."
      );
    } finally {
      setSubmittingEntra(false);
    }
  }

  async function handleLocalLogin(e: FormEvent) {
    e.preventDefault();
    setErrorMsg(null);
    setSubmittingLocal(true);
    try {
      const me = await loginLocal(localEmail, localPassword);
      navigate(resolveLandingPath(me), { replace: true });
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Đăng nhập nội bộ thất bại.");
    } finally {
      setSubmittingLocal(false);
    }
  }

  return (
    <main className="min-h-screen flex items-center justify-center bg-gradient-to-br from-brand-50 via-slate-50 to-brand-100/60 p-4">
      <div className="w-full max-w-md bg-white rounded-2xl shadow-md border border-brand-100 p-6 sm:p-8 space-y-6">
        <div className="text-center space-y-2.5">
          <img
            src="/viet-delta-logo.jpg"
            alt="Viet Delta"
            className="mx-auto h-20 w-20 rounded-full object-cover shadow-sm ring-2 ring-brand-200"
          />
          <h1 className="text-xl font-bold text-brand-950">
            Hệ thống Quản lý Khách hàng Viet Delta
          </h1>
          <p className="text-sm text-slate-500">Đăng nhập bằng tài khoản thư điện tử công ty</p>
        </div>

        {errorMsg && (
          <div className="rounded-lg bg-red-50 border border-red-200 px-3.5 py-2.5 text-sm text-red-700">
            {errorMsg}
          </div>
        )}

        <form onSubmit={handleEntraLogin} className="space-y-3">
          <label htmlFor="entra-email" className="block text-xs font-medium text-slate-700">
            Địa chỉ thư điện tử công ty (Đăng nhập một lần)
          </label>
          <div className="relative">
            <Mail className="h-4 w-4 text-slate-400 absolute left-3 top-3" />
            <input
              id="entra-email"
              name="entraEmail"
              type="email"
              required
              autoComplete="email"
              value={entraEmail}
              onChange={(e) => setEntraEmail(e.target.value)}
              placeholder="ten@vietdelta.com.vn"
              className="w-full rounded-lg border border-slate-300 pl-9 pr-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-brand-500"
            />
          </div>
          <button
            type="submit"
            disabled={submittingEntra || submittingLocal}
            className="w-full flex items-center justify-center gap-2 rounded-lg bg-brand-600 hover:bg-brand-700 disabled:opacity-60 text-white font-medium text-sm py-2.5 transition-colors"
          >
            <Shield className="h-4 w-4" />
            {submittingEntra ? "Đang xác thực..." : "Đăng nhập bằng tài khoản công ty"}
          </button>
        </form>

        <div className="border-t border-slate-200 pt-4">
          <button
            type="button"
            onClick={() => setShowLocalForm((v) => !v)}
            className="text-xs text-slate-500 hover:text-slate-800 underline"
          >
            {showLocalForm
              ? "Ẩn đăng nhập bằng mật khẩu nội bộ"
              : "Đăng nhập bằng mật khẩu nội bộ (dự phòng)"}
          </button>

          {showLocalForm && (
            <form onSubmit={handleLocalLogin} className="mt-4 space-y-3">
              <input
                id="local-email"
                name="localEmail"
                type="email"
                required
                autoComplete="username"
                aria-label="Email đăng nhập nội bộ"
                value={localEmail}
                onChange={(e) => setLocalEmail(e.target.value)}
                placeholder="ten@vietdelta.com.vn"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-brand-500"
              />
              <div className="relative">
                <Lock className="h-4 w-4 text-slate-400 absolute left-3 top-3" />
                <input
                  id="local-password"
                  name="localPassword"
                  type={showPassword ? "text" : "password"}
                  required
                  autoComplete="current-password"
                  aria-label="Mật khẩu nội bộ"
                  value={localPassword}
                  onChange={(e) => setLocalPassword(e.target.value)}
                  placeholder="Nhập mật khẩu"
                  className="w-full rounded-lg border border-slate-300 pl-9 pr-10 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-brand-500"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  aria-label={showPassword ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
                  className="absolute right-2.5 top-2 p-1 rounded text-slate-400 hover:text-slate-700"
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
              <button
                type="submit"
                disabled={submittingEntra || submittingLocal}
                className="w-full rounded-lg bg-slate-800 hover:bg-slate-900 disabled:opacity-60 text-white text-sm font-medium py-2"
              >
                {submittingLocal ? "Đang đăng nhập..." : "Đăng nhập nội bộ"}
              </button>
            </form>
          )}
        </div>
      </div>
    </main>
  );
}
