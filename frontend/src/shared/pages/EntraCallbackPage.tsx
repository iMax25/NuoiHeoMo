import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { AlertTriangle, Loader2 } from "lucide-react";

import { ApiClientError } from "@/shared/api/client";
import { useAuth } from "@/shared/auth/AuthContext";
import { POST_LOGIN_REDIRECT_KEY, resolveLandingPath } from "@/shared/auth/navigation";

export function EntraCallbackPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const { loginEntraOidc } = useAuth();
  const handledRef = useRef(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  useEffect(() => {
    if (handledRef.current) return;
    handledRef.current = true;

    const oauthError = searchParams.get("error");
    const oauthErrorDesc = searchParams.get("error_description");
    if (oauthError) {
      if (oauthError === "access_denied") {
        setErrorMessage("Bạn đã hủy thao tác đăng nhập Microsoft 365 / Outlook.");
      } else {
        setErrorMessage(
          oauthErrorDesc
            ? `Microsoft 365 từ chối đăng nhập (${oauthError}): ${oauthErrorDesc}`
            : `Microsoft 365 từ chối đăng nhập (${oauthError}).`
        );
      }
      return;
    }

    const code = searchParams.get("code");
    const state = searchParams.get("state");
    if (!code || !state) {
      setErrorMessage(
        "Liên kết phản hồi từ Microsoft 365 thiếu mã xác thực (code/state). Vui lòng thử đăng nhập lại."
      );
      return;
    }

    void (async () => {
      try {
        const me = await loginEntraOidc(code, state);
        const savedFrom = sessionStorage.getItem(POST_LOGIN_REDIRECT_KEY);
        sessionStorage.removeItem(POST_LOGIN_REDIRECT_KEY);
        navigate(resolveLandingPath(me, savedFrom), { replace: true });
      } catch (err) {
        sessionStorage.removeItem(POST_LOGIN_REDIRECT_KEY);
        setErrorMessage(
          err instanceof ApiClientError
            ? err.message
            : "Xác thực tài khoản Microsoft 365 / Outlook thất bại. Vui lòng thử lại."
        );
      }
    })();
  }, [loginEntraOidc, navigate, searchParams]);

  return (
    <main className="min-h-screen flex items-center justify-center bg-gradient-to-br from-brand-50 via-slate-50 to-brand-100/60 p-4">
      <div className="w-full max-w-md bg-white rounded-2xl shadow-md border border-brand-100 p-6 sm:p-8 text-center space-y-4">
        <img
          src="/viet-delta-logo.jpg"
          alt="Viet Delta"
          className="mx-auto h-16 w-16 rounded-full object-cover shadow-sm ring-2 ring-brand-200"
        />

        {errorMessage ? (
          <>
            <div className="mx-auto h-10 w-10 rounded-full bg-red-50 flex items-center justify-center text-red-600">
              <AlertTriangle className="h-5 w-5" />
            </div>
            <h1 className="text-lg font-bold text-slate-900">
              Đăng nhập Microsoft 365 không thành công
            </h1>
            <p className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg p-3 text-left">
              {errorMessage}
            </p>
            <Link
              to="/login"
              replace
              className="inline-flex items-center justify-center w-full rounded-lg bg-brand-600 hover:bg-brand-700 text-white font-medium text-sm py-2.5 transition-colors"
            >
              Quay lại trang đăng nhập
            </Link>
          </>
        ) : (
          <>
            <div className="mx-auto h-10 w-10 rounded-full bg-brand-50 flex items-center justify-center text-brand-600">
              <Loader2 className="h-5 w-5 animate-spin" />
            </div>
            <h1 className="text-lg font-bold text-slate-900">
              Đang hoàn tất xác thực Microsoft 365...
            </h1>
            <p className="text-xs text-slate-500">
              Hệ thống đang xác minh định danh Outlook công ty và tải phân quyền làm việc của bạn.
            </p>
          </>
        )}
      </div>
    </main>
  );
}
