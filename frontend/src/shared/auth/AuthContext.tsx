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
  storeTokens,
} from "@/shared/api/client";
import type { CurrentUser, TokenResponse } from "@/shared/types/api";

interface AuthContextValue {
  user: CurrentUser | null;
  isLoading: boolean;
  loginLocal: (email: string, password: string) => Promise<CurrentUser | null>;
  loginMockEntra: (email: string) => Promise<CurrentUser | null>;
  logout: () => Promise<void>;
  refreshProfile: () => Promise<CurrentUser | null>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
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

  const logout = useCallback(async () => {
    try {
      await apiFetch<void>("/auth/logout", { method: "POST" });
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
      logout,
      refreshProfile,
    }),
    [user, isLoading, loginLocal, loginMockEntra, logout, refreshProfile]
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
