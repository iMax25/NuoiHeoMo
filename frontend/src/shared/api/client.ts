import type { ApiErrorEnvelope, TokenResponse } from "@/shared/types/api";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api/v1";

const ACCESS_TOKEN_KEY = "nhm_access_token";
const REFRESH_TOKEN_KEY = "nhm_refresh_token";

export class ApiClientError extends Error {
  public readonly status: number;
  public readonly code: string;
  public readonly requestId?: string;
  public readonly details?: Record<string, unknown>;

  constructor(
    status: number,
    code: string,
    message: string,
    requestId?: string,
    details?: Record<string, unknown>
  ) {
    super(message);
    this.status = status;
    this.code = code;
    this.requestId = requestId;
    this.details = details;
  }
}

export function getAccessToken(): string | null {
  return localStorage.getItem(ACCESS_TOKEN_KEY);
}

export function getRefreshToken(): string | null {
  return localStorage.getItem(REFRESH_TOKEN_KEY);
}

export function storeTokens(tokens: TokenResponse): void {
  localStorage.setItem(ACCESS_TOKEN_KEY, tokens.access_token);
  localStorage.setItem(REFRESH_TOKEN_KEY, tokens.refresh_token);
}

export function clearTokens(): void {
  localStorage.removeItem(ACCESS_TOKEN_KEY);
  localStorage.removeItem(REFRESH_TOKEN_KEY);
}

async function tryRefreshTokens(): Promise<boolean> {
  const refreshToken = getRefreshToken();
  if (!refreshToken) return false;
  const resp = await fetch(`${API_BASE_URL}/auth/refresh`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: refreshToken }),
  });
  if (!resp.ok) {
    clearTokens();
    return false;
  }
  const tokens = (await resp.json()) as TokenResponse;
  storeTokens(tokens);
  return true;
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  retryOnUnauthorized = true
): Promise<T> {
  const headers = new Headers(options.headers);
  if (!headers.has("Content-Type") && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  const token = getAccessToken();
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const resp = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  if (resp.status === 401 && retryOnUnauthorized) {
    const refreshed = await tryRefreshTokens();
    if (refreshed) {
      return apiFetch<T>(path, options, false);
    }
  }

  if (resp.status === 204) {
    return undefined as T;
  }

  if (!resp.ok) {
    let parsed: ApiErrorEnvelope | null = null;
    try {
      parsed = (await resp.json()) as ApiErrorEnvelope;
    } catch {
      parsed = null;
    }
    throw new ApiClientError(
      resp.status,
      parsed?.error?.code ?? `HTTP_${resp.status}`,
      parsed?.error?.message ?? "Yêu cầu thất bại.",
      parsed?.error?.request_id,
      parsed?.error?.details
    );
  }

  return (await resp.json()) as T;
}

export async function apiDownloadBlob(
  path: string,
  options: RequestInit = {},
  retryOnUnauthorized = true
): Promise<Blob> {
  const headers = new Headers(options.headers);
  if (!headers.has("Content-Type") && options.body && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  const token = getAccessToken();
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  const resp = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });
  if (resp.status === 401 && retryOnUnauthorized) {
    const refreshed = await tryRefreshTokens();
    if (refreshed) {
      return apiDownloadBlob(path, options, false);
    }
  }
  if (!resp.ok) {
    let parsed: ApiErrorEnvelope | null = null;
    try {
      parsed = (await resp.json()) as ApiErrorEnvelope;
    } catch {
      parsed = null;
    }
    throw new ApiClientError(
      resp.status,
      parsed?.error?.code ?? `HTTP_${resp.status}`,
      parsed?.error?.message ?? "Tải file thất bại.",
      parsed?.error?.request_id,
      parsed?.error?.details
    );
  }
  return resp.blob();
}
