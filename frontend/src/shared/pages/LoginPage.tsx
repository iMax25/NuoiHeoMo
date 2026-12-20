import { useEffect, useState, type FormEvent } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { AlertTriangle, Eye, EyeOff, Lock, Mail, Shield } from "lucide-react";

import { ApiClientError, apiFetch } from "@/shared/api/client";
import { useAuth } from "@/shared/auth/AuthContext";
import { POST_LOGIN_REDIRECT_KEY, resolveLandingPath } from "@/shared/auth/navigation";
import { useToast } from "@/shared/components/ToastProvider";

interface EntraConfigResponse {
  mode: "oidc" | "mock";
  configured?: boolean;
  allow_local_auth?: boolean;
  tenant_id_configured?: boolean;
  client_id?: string | null;
  redirect_uri?: string | null;
}

interface EntraAuthorizeResponse {
  authorization_url: string;
  state: string;
}

function MicrosoftLogo() {
  return (
    <svg className="h-4 w-4 shrink-0" viewBox="0 0 21 21" aria-hidden="true">
      <rect x="1" y="1" width="9" height="9" fill="#f25022" />
      <rect x="11" y="1" width="9" height="9" fill="#7fba00" />
      <rect x="1" y="11" width="9" height="9" fill="#00a4ef" />
      <rect x="11" y="11" width="9" height="9" fill="#ffb900" />
    </svg>
  );
}

export function LoginPage() {
  const { loginLocal, loginMockEntra } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const location = useLocation();
  const fromPath = (location.state as { from?: string } | null)?.from;

  const [entraConfig, setEntraConfig] = useState<EntraConfigResponse | null>(null);
  const [entraEmail, setEntraEmail] = useState("");
  const [localEmail, setLocalEmail] = useState("");
  const [localPassword, setLocalPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showLocalForm, setShowLocalForm] = useState(false);
  const [submittingEntra, setSubmittingEntra] = useState(false);
  const [submittingLocal, setSubmittingLocal] = useState(false);

  useEffect(() => {
    let active = true;
    void apiFetch<EntraConfigResponse>("/auth/entra/config", { method: "GET" }, false)
      .then((cfg) => {
        if (active) setEntraConfig(cfg);
      })
      .catch(() => {
        if (active) setEntraConfig({ mode: "mock", allow_local_auth: true });
      });
    return () => {
      active = false;
    };
  }, []);

  const isOidcMode = entraConfig?.mode === "oidc";
  const isOidcConfigured = Boolean(entraConfig?.configured);

  async function handleOidcRedirect(e: FormEvent) {
    e.preventDefault();
    setSubmittingEntra(true);
    try {
      const hint = entraEmail.trim();
      const res = await apiFetch<EntraAuthorizeResponse>(
        "/auth/entra/authorize",
        {
          method: "POST",
          body: JSON.stringify(hint ? { login_hint: hint } : {}),
        },
        false
      );
      if (fromPath && fromPath !== "/login") {
        sessionStorage.setItem(POST_LOGIN_REDIRECT_KEY, fromPath);
      } else {
        sessionStorage.removeItem(POST_LOGIN_REDIRECT_KEY);
      }
      window.location.assign(res.authorization_url);
    } catch (err) {
      toast.error(
        err instanceof ApiClientError
          ? err.message
          : "Không thể khởi tạo đăng nhập Microsoft 365 / Outlook."
      );
      setSubmittingEntra(false);
    }
  }

  async function handleMockEntraLogin(e: FormEvent) {
    e.preventDefault();
    setSubmittingEntra(true);
    try {
      const me = await loginMockEntra(entraEmail);
      navigate(resolveLandingPath(me, fromPath), { replace: true });
    } catch (err) {
      toast.error(
        err instanceof ApiClientError ? err.message : "Đăng nhập tài khoản công ty thất bại."
      );
    } finally {
      setSubmittingEntra(false);
    }
  }

  async function handleLocalLogin(e: FormEvent) {
    e.preventDefault();
    setSubmittingLocal(true);
    try {
      const me = await loginLocal(localEmail, localPassword);
      navigate(resolveLandingPath(me, fromPath), { replace: true });
    } catch (err) {
      toast.error(err instanceof ApiClientError ? err.message : "Đăng nhập nội bộ thất bại.");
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
          <p className="text-sm text-slate-500">
            Đăng nhập bằng tài khoản Microsoft 365 / Outlook công ty
          </p>
        </div>

        {isOidcMode ? (
          <form onSubmit={handleOidcRedirect} className="space-y-3">
            {!isOidcConfigured && (
              <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900 flex items-start gap-2">
                <AlertTriangle className="h-4 w-4 text-amber-600 shrink-0 mt-0.5" />
                <div>
                  <p className="font-semibold">Chưa cấu hình khóa Azure App Registration</p>
                  <p className="mt-0.5 text-amber-800">
                    Bộ phận IT cần điền đủ <code className="font-mono">ENTRA_TENANT_ID</code>,{" "}
                    <code className="font-mono">ENTRA_CLIENT_ID</code>,{" "}
                    <code className="font-mono">ENTRA_CLIENT_SECRET</code> và{" "}
                    <code className="font-mono">ENTRA_REDIRECT_URI</code> trong tệp cấu hình môi trường.
                  </p>
                </div>
              </div>
            )}

            <label htmlFor="entra-email" className="block text-xs font-medium text-slate-700">
              Email Outlook công ty (tùy chọn — điền sẵn khi chuyển sang Microsoft)
            </label>
            <div className="relative">
              <Mail className="h-4 w-4 text-slate-400 absolute left-3 top-3" />
              <input
                id="entra-email"
                name="entraEmail"
                type="email"
                autoComplete="email"
                value={entraEmail}
                onChange={(e) => setEntraEmail(e.target.value)}
                placeholder="ten@vietdelta.com.vn"
                className="w-full rounded-lg border border-slate-300 pl-9 pr-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-brand-500"
              />
            </div>

            <button
              type="submit"
              disabled={submittingEntra || submittingLocal || !isOidcConfigured}
              className="w-full flex items-center justify-center gap-2.5 rounded-lg bg-brand-600 hover:bg-brand-700 disabled:opacity-60 text-white font-medium text-sm py-2.5 transition-colors"
            >
              <MicrosoftLogo />
              {submittingEntra
                ? "Đang chuyển sang Microsoft 365..."
                : "Đăng nhập bằng Microsoft 365 / Outlook"}
            </button>
          </form>
        ) : (
          <form onSubmit={handleMockEntraLogin} className="space-y-3">
            <div className="flex items-center justify-between gap-2">
              <label htmlFor="entra-email" className="block text-xs font-medium text-slate-700">
                Địa chỉ thư điện tử công ty (Đăng nhập một lần)
              </label>
              <span className="rounded-full bg-slate-100 text-slate-600 px-2 py-0.5 text-[10px] font-medium">
                Dev Mock SSO
              </span>
            </div>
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
        )}

        <div className="border-t border-slate-200 pt-4">
          <button
            type="button"
            onClick={() => setShowLocalForm((v) => !v)}
            className="text-xs text-slate-500 hover:text-slate-800 underline"
          >
            {showLocalForm
              ? "Ẩn đăng nhập bằng mật khẩu nội bộ"
              : entraConfig?.allow_local_auth === false
                ? "Đăng nhập tài khoản cứu hộ IT (dự phòng)"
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
