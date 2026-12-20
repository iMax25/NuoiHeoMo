import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { useQueryClient } from "@tanstack/react-query";

import {
  apiFetch,
  clearTokens,
  getAccessToken,
  setSessionExpiredHandler,
  storeTokens,
} from "@/shared/api/client";
import { useToast } from "@/shared/components/ToastProvider";
import type { CurrentUser, TokenResponse } from "@/shared/types/api";

interface AuthContextValue {
  user: CurrentUser | null;
  isLoading: boolean;
  loginLocal: (email: string, password: string) => Promise<CurrentUser | null>;
  loginMockEntra: (email: string) => Promise<CurrentUser | null>;
  loginEntraOidc: (code: string, state: string) => Promise<CurrentUser | null>;
  logout: () => Promise<void>;
  refreshProfile: () => Promise<CurrentUser | null>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [user, setUser] = useState<CurrentUser | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);

  const refreshProfile = useCallback(async (): Promise<CurrentUser | null> => {
    const token = getAccessToken();
    if (!token) {
      queryClient.clear();
      setUser(null);
      setIsLoading(false);
      return null;
    }
    try {
      const me = await apiFetch<CurrentUser>("/auth/me");
      setUser((prev) => {
        if (prev && prev.user_id !== me.user_id) {
          queryClient.clear();
        }
        return me;
      });
      return me;
    } catch {
      clearTokens();
      queryClient.clear();
      setUser(null);
      return null;
    } finally {
      setIsLoading(false);
    }
  }, [queryClient]);

  useEffect(() => {
    setSessionExpiredHandler(() => {
      queryClient.clear();
      setUser(null);
      setIsLoading(false);
      toast.warning("Phiên đăng nhập đã hết hạn hoặc bị thu hồi. Vui lòng đăng nhập lại.");
    });
    const onStorage = (e: StorageEvent) => {
      if (e.key === "nhm_access_token" && !e.newValue) {
        queryClient.clear();
        setUser(null);
      }
    };
    window.addEventListener("storage", onStorage);
    return () => {
      setSessionExpiredHandler(null);
      window.removeEventListener("storage", onStorage);
    };
  }, [queryClient, toast]);

  useEffect(() => {
    void refreshProfile();
  }, [refreshProfile]);

  const loginLocal = useCallback(
    async (email: string, password: string): Promise<CurrentUser | null> => {
      queryClient.clear();
      const tokens = await apiFetch<TokenResponse>(
        "/auth/local/login",
        {
          method: "POST",
          body: JSON.stringify({ email, password }),
        },
        false
      );
      storeTokens(tokens);
      return refreshProfile();
    },
    [queryClient, refreshProfile]
  );

  const loginMockEntra = useCallback(
    async (email: string): Promise<CurrentUser | null> => {
      queryClient.clear();
      const tokens = await apiFetch<TokenResponse>(
        "/auth/entra/callback",
        {
          method: "POST",
          body: JSON.stringify({ mock_email: email }),
        },
        false
      );
      storeTokens(tokens);
      return refreshProfile();
    },
    [queryClient, refreshProfile]
  );

  const loginEntraOidc = useCallback(
    async (code: string, state: string): Promise<CurrentUser | null> => {
      queryClient.clear();
      const tokens = await apiFetch<TokenResponse>(
        "/auth/entra/callback",
        {
          method: "POST",
          body: JSON.stringify({ code, state }),
        },
        false
      );
      storeTokens(tokens);
      return refreshProfile();
    },
    [queryClient, refreshProfile]
  );

  const logout = useCallback(async () => {
    try {
      if (getAccessToken()) {
        await apiFetch<void>("/auth/logout", { method: "POST" }, false);
      }
    } catch {
      // Clear local session regardless of network state
    } finally {
      clearTokens();
      queryClient.clear();
      setUser(null);
    }
  }, [queryClient]);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      isLoading,
      loginLocal,
      loginMockEntra,
      loginEntraOidc,
      logout,
      refreshProfile,
    }),
    [user, isLoading, loginLocal, loginMockEntra, loginEntraOidc, logout, refreshProfile]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth phải được gọi bên trong AuthProvider.");
  }
  return ctx;
}
