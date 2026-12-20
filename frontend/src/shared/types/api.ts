export type UserRole =
  | "sales_rep"
  | "dept_manager"
  | "group_manager"
  | "director"
  | "director_assistant"
  | "it_admin";

export type DelegationAccessLevel =
  | "read_only"
  | "read_and_export"
  | "full_director_authority";

export type DelegationScopeType = "company" | "groups" | "departments";

export interface ApiErrorEnvelope {
  error: {
    code: string;
    message: string;
    details: Record<string, unknown>;
    request_id: string;
  };
}

export interface PaginationMeta {
  page: number;
  page_size: number;
  total_items: number;
  total_pages: number;
}

export interface PaginatedResponse<T> {
  items: T[];
  pagination: PaginationMeta;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in_seconds: number;
}

export interface ActiveDelegation {
  grant_id: string;
  access_level: DelegationAccessLevel;
  scope_type: DelegationScopeType;
  scope_ids: string[];
  allowed_report_types: string[];
  expires_at: string;
}

export interface CurrentUser {
  user_id: string;
  email: string;
  full_name: string;
  role: UserRole;
  department_id: string | null;
  department_code?: string | null;
  department_name?: string | null;
  group_id: string | null;
  group_code?: string | null;
  group_name?: string | null;
  data_scope: string;
  has_director_authority: boolean;
  can_export_buyer_excel?: boolean;
  can_export_opportunity_excel?: boolean;
  can_export_reports?: boolean;
  allowed_department_ids: string[] | null;
  active_delegations: ActiveDelegation[];
}

export interface SalesGroup {
  id: string;
  code: string;
  name: string;
  manager_user_id: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface Department {
  id: string;
  group_id: string;
  code: string;
  name: string;
  manager_user_id: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface MarketRegion {
  id: string;
  code: string;
  name: string;
  display_order: number;
  is_active: boolean;
}

export interface Country {
  code: string;
  name: string;
  market_region_id: string;
  is_active: boolean;
}

export interface ProductGroup {
  id: string;
  code: string;
  name: string;
  display_order: number;
  is_active: boolean;
}

export interface BuyerSourceCatalog {
  code: string;
  name: string;
  requires_other_detail: boolean;
  display_order: number;
  is_active: boolean;
}

export interface BuyerTypeCatalog {
  code: string;
  name: string;
  requires_other_detail: boolean;
  display_order: number;
  is_active: boolean;
}

export interface SystemSetting {
  key: string;
  value_json: Record<string, unknown>;
  description: string;
  updated_by_user_id: string | null;
  updated_at: string;
}

export interface RoleExportPolicy {
  role: UserRole;
  can_export_buyer_excel: boolean;
  can_export_opportunity_excel: boolean;
  can_export_reports: boolean;
  updated_by_user_id: string | null;
  updated_at: string;
}

export interface ProductCatalog {
  id: string;
  product_group_id: string;
  code: string;
  name: string;
  default_unit: string | null;
  description: string | null;
  display_order: number;
  is_active: boolean;
}

export interface ExportCostCategoryCatalog {
  code: string;
  name: string;
  display_order: number;
  is_active: boolean;
}

export interface ExchangeRateCatalog {
  id: string;
  from_currency: string;
  to_currency: string;
  rate: string;
  effective_date: string;
  source_note: string | null;
  is_active: boolean;
  created_by_user_id: string | null;
  created_at: string;
}

export interface CompanyBankAccountCatalog {
  id: string;
  account_code: string;
  bank_name: string;
  account_number: string;
  account_holder: string;
  currency_code: string;
  is_active: boolean;
}

export interface AttachmentItem {
  id: string;
  module_name: string;
  entity_type: string;
  entity_id: string;
  department_id: string;
  file_name: string;
  content_type: string;
  file_size_bytes: number;
  sha256_checksum: string;
  uploaded_by_user_id: string;
  uploaded_at: string;
}

export const ROLE_LABELS: Record<UserRole, string> = {
  sales_rep: "Nhân viên kinh doanh",
  dept_manager: "Trưởng phòng",
  group_manager: "Trưởng nhóm",
  director: "Giám đốc",
  director_assistant: "Trợ lý Giám đốc",
  it_admin: "Quản trị kỹ thuật",
};
