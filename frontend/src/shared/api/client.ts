import type { ApiErrorEnvelope, TokenResponse } from "@/shared/types/api";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api/v1";

const ACCESS_TOKEN_KEY = "nhm_access_token";
const REFRESH_TOKEN_KEY = "nhm_refresh_token";

const VALIDATION_FIELD_LABELS: Record<string, string> = {
  company_name: "Tên công ty",
  legal_name: "Tên pháp lý",
  trading_name: "Tên giao dịch",
  country_code: "Quốc gia",
  destination_country_code: "Quốc gia đích",
  buyer_source: "Nguồn khách hàng",
  buyer_id: "Khách hàng",
  product_group_id: "Nhóm sản phẩm",
  product_name: "Tên sản phẩm",
  quantity: "Số lượng",
  unit_selling_price: "Đơn giá bán",
  unit_purchasing_price: "Đơn giá mua",
  estimated_selling_amount: "Doanh thu dự kiến",
  estimated_purchasing_amount: "Giá mua dự kiến",
  original_amount: "Số tiền chi phí",
  proposed_rate: "Tỷ giá đề xuất",
  actual_export_revenue: "Doanh thu thực",
  actual_purchasing_cost: "Giá mua thực",
  actual_export_cost: "Chi phí xuất khẩu thực",
  deposit_amount_due: "Số tiền Deposit phải nhận",
  actual_deposit_received: "Số tiền Deposit thực nhận",
  deposit_received_date: "Ngày nhận Deposit",
  receiving_company_account_id: "Tài khoản nhận Deposit",
  override_reason: "Lý do ngoại lệ Director Override",
  proposal_reason: "Lý do đề xuất",
  decision_note: "Ghi chú phê duyệt",
  decision_reason: "Lý do phê duyệt",
  reason: "Lý do",
  edit_reason: "Lý do chỉnh sửa",
  adjustment_reason: "Lý do điều chỉnh",
  resolution_reason: "Lý do xử lý",
  note: "Ghi chú",
  summary: "Nội dung tóm tắt",
  result: "Kết quả thực hiện",
  action_description: "Nội dung Next Action",
  due_date: "Ngày đến hạn",
  new_due_date: "Ngày dời lịch mới",
  topic: "Chủ đề đàm phán",
  date_from: "Từ ngày",
  date_to: "Đến ngày",
  email: "Thư điện tử",
  full_name: "Họ và tên",
  password: "Mật khẩu",
  purpose: "Mục đích ủy quyền",
  comment: "Ý kiến xử lý",
};

function formatValidationDetailMessage(
  errItem: Record<string, unknown>
): string | null {
  const rawMsg = String(errItem.msg ?? "").trim();
  if (!rawMsg) return null;

  const cleaned = rawMsg.replace(/^(Value error|Assertion failed),\s*/i, "").trim();
  const loc = Array.isArray(errItem.loc) ? errItem.loc : [];
  const fieldKey = [...loc]
    .reverse()
    .find((part) => typeof part === "string" && part !== "body" && part !== "query") as
    | string
    | undefined;
  const fieldLabel = fieldKey ? VALIDATION_FIELD_LABELS[fieldKey] : undefined;

  // Custom Vietnamese validation messages from @model_validator / @field_validator
  if (/[^\x00-\x7F]/.test(cleaned)) {
    return cleaned;
  }

  const minLenMatch = cleaned.match(/String should have at least (\d+) character/i);
  if (minLenMatch) {
    return fieldLabel
      ? `${fieldLabel} phải có tối thiểu ${minLenMatch[1]} ký tự.`
      : `Trường dữ liệu phải có tối thiểu ${minLenMatch[1]} ký tự.`;
  }
  const maxLenMatch = cleaned.match(/String should have at most (\d+) character/i);
  if (maxLenMatch) {
    return fieldLabel
      ? `${fieldLabel} vượt quá giới hạn ${maxLenMatch[1]} ký tự.`
      : `Trường dữ liệu vượt quá giới hạn ${maxLenMatch[1]} ký tự.`;
  }
  const gtMatch = cleaned.match(/Input should be greater than (-?[\d.]+)/i);
  if (gtMatch) {
    return fieldLabel
      ? `${fieldLabel} phải lớn hơn ${gtMatch[1]}.`
      : `Giá trị phải lớn hơn ${gtMatch[1]}.`;
  }
  const geMatch = cleaned.match(/Input should be greater than or equal to (-?[\d.]+)/i);
  if (geMatch) {
    return fieldLabel
      ? `${fieldLabel} phải lớn hơn hoặc bằng ${geMatch[1]}.`
      : `Giá trị phải lớn hơn hoặc bằng ${geMatch[1]}.`;
  }
  if (/Field required/i.test(cleaned)) {
    return fieldLabel
      ? `Vui lòng nhập đầy đủ trường ${fieldLabel}.`
      : "Vui lòng nhập đầy đủ các trường bắt buộc.";
  }
  if (/valid decimal|valid number|valid integer/i.test(cleaned)) {
    return fieldLabel
      ? `${fieldLabel} phải là một số hợp lệ.`
      : "Giá trị số nhập vào chưa hợp lệ.";
  }
  if (/valid date/i.test(cleaned)) {
    return fieldLabel
      ? `${fieldLabel} chưa đúng định dạng ngày hợp lệ.`
      : "Ngày nhập vào chưa hợp lệ.";
  }
  if (/valid email/i.test(cleaned)) {
    return "Địa chỉ thư điện tử chưa đúng định dạng.";
  }

  return fieldLabel ? `${fieldLabel}: ${cleaned}` : cleaned;
}

function extractApiErrorMessage(
  parsed: ApiErrorEnvelope | null,
  fallback: string
): string {
  const baseMessage = parsed?.error?.message ?? fallback;
  if (parsed?.error?.code === "VALIDATION_ERROR") {
    const errors = parsed.error.details?.errors;
    if (Array.isArray(errors) && errors.length > 0) {
      const first = errors[0];
      if (first && typeof first === "object") {
        const formatted = formatValidationDetailMessage(
          first as Record<string, unknown>
        );
        if (formatted) {
          return formatted;
        }
      }
    }
  }
  return baseMessage;
}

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

type SessionExpiredHandler = () => void;

let inFlightRefresh: Promise<boolean> | null = null;
let sessionExpiredHandler: SessionExpiredHandler | null = null;

export function setSessionExpiredHandler(
  handler: SessionExpiredHandler | null
): void {
  sessionExpiredHandler = handler;
}

function notifySessionExpired(): void {
  clearTokens();
  sessionExpiredHandler?.();
}

async function performTokenRefresh(
  failedAccessToken: string | null
): Promise<boolean> {
  const run = async (): Promise<boolean> => {
    // Another request (same tab or another tab) already rotated tokens after this request started.
    const currentAccessToken = getAccessToken();
    if (
      failedAccessToken &&
      currentAccessToken &&
      currentAccessToken !== failedAccessToken
    ) {
      return true;
    }

    const refreshToken = getRefreshToken();
    if (!refreshToken) {
      notifySessionExpired();
      return false;
    }

    try {
      const resp = await fetch(`${API_BASE_URL}/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: refreshToken }),
      });
      if (!resp.ok) {
        if (resp.status === 401 || resp.status === 403) {
          notifySessionExpired();
        }
        return false;
      }
      const tokens = (await resp.json()) as TokenResponse;
      storeTokens(tokens);
      return true;
    } catch {
      return false;
    }
  };

  const locks = typeof navigator !== "undefined" ? navigator.locks : undefined;
  if (locks && typeof locks.request === "function") {
    return locks.request("nhm_auth_token_refresh", run);
  }
  return run();
}

async function tryRefreshTokens(
  failedAccessToken: string | null
): Promise<boolean> {
  const currentAccessToken = getAccessToken();
  if (
    failedAccessToken &&
    currentAccessToken &&
    currentAccessToken !== failedAccessToken
  ) {
    return true;
  }

  if (!inFlightRefresh) {
    inFlightRefresh = performTokenRefresh(failedAccessToken).finally(() => {
      inFlightRefresh = null;
    });
  }
  return inFlightRefresh;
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

  if (resp.status === 401) {
    if (retryOnUnauthorized) {
      const refreshed = await tryRefreshTokens(token);
      if (refreshed) {
        return apiFetch<T>(path, options, false);
      }
    } else if (!path.startsWith("/auth/")) {
      notifySessionExpired();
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
      extractApiErrorMessage(parsed, "Yêu cầu thất bại."),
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
  if (resp.status === 401) {
    if (retryOnUnauthorized) {
      const refreshed = await tryRefreshTokens(token);
      if (refreshed) {
        return apiDownloadBlob(path, options, false);
      }
    } else if (!path.startsWith("/auth/")) {
      notifySessionExpired();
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
      extractApiErrorMessage(parsed, "Tải file thất bại."),
      parsed?.error?.request_id,
      parsed?.error?.details
    );
  }
  return resp.blob();
}
