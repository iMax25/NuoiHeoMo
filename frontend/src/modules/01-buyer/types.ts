export type BuyerSource = string;

export type BuyerType = string;

export type BuyerStatus =
  | "newly_recorded"
  | "approaching"
  | "developing_relationship"
  | "has_opportunity"
  | "paused"
  | "stopped";

export type AssignmentStatus = "assigned" | "unassigned" | "pending_reassignment";

export interface ProductGroupBrief {
  id: string;
  code: string;
  name: string;
}

export interface BuyerContact {
  id: string;
  buyer_id: string;
  department_id: string;
  contact_name: string;
  job_title: string | null;
  email: string | null;
  phone: string | null;
  whatsapp: string | null;
  is_primary: boolean;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface PrimaryContactHistoryItem {
  id: string;
  buyer_id: string;
  previous_contact_id: string | null;
  previous_contact_name?: string | null;
  new_contact_id: string | null;
  new_contact_name?: string | null;
  changed_by_user_id: string;
  changed_by_user_name?: string | null;
  changed_at: string;
  reason: string | null;
}

export interface BuyerAssignmentHistoryItem {
  id: string;
  buyer_id: string;
  department_id: string;
  previous_owner_user_id: string | null;
  new_owner_user_id: string | null;
  previous_assignment_status: string | null;
  new_assignment_status: string;
  event_type: string;
  reason: string | null;
  acted_by_user_id: string;
  acted_at: string;
}

export interface AssigneeOption {
  user_id: string;
  full_name: string;
  email: string;
  role: string;
  department_id: string | null;
}

export type MasterVerificationStatus = "unverified" | "verified";

export interface Buyer {
  id: string;
  buyer_master_id: string | null;
  master_buyer_code: string | null;
  master_verification_status: MasterVerificationStatus | null;
  master_version: number | null;
  buyer_code: string;
  department_id: string;
  department_code: string | null;
  department_name: string | null;
  legal_name: string | null;
  trading_name: string | null;
  abbreviated_name: string | null;
  display_name: string;
  country_code: string;
  country_name: string | null;
  market_region_id: string;
  market_region_name: string | null;
  city_state_province: string | null;
  detailed_address: string | null;
  website: string | null;
  normalized_domain: string | null;
  buyer_source: BuyerSource;
  buyer_source_other_detail: string | null;
  buyer_type: BuyerType | null;
  buyer_type_other_detail: string | null;
  status: BuyerStatus;
  special_classification: string | null;
  potential_level: "A" | "B" | "C" | null;
  assignment_status: AssignmentStatus;
  owner_user_id: string | null;
  owner_full_name: string | null;
  product_interests: ProductGroupBrief[];
  primary_contact: BuyerContact | null;
  last_interaction_at: string | null;
  last_substantive_interaction_at: string | null;
  next_action_due_date: string | null;
  requires_next_action: boolean;
  has_overdue_next_action: boolean;
  created_at: string;
  created_by_user_id: string;
  updated_at: string;
  updated_by_user_id: string;
}

export interface BuyerCreatePayload {
  legal_name?: string | null;
  trading_name?: string | null;
  abbreviated_name?: string | null;
  country_code?: string | null;
  city_state_province?: string | null;
  detailed_address?: string | null;
  website?: string | null;
  buyer_source: BuyerSource;
  buyer_source_other_detail?: string | null;
  buyer_type?: BuyerType | null;
  buyer_type_other_detail?: string | null;
  product_group_ids: string[];
  department_id?: string | null;
  owner_user_id?: string | null;
  leave_unassigned?: boolean;
  initial_contact?: ContactCreatePayload | null;
}

export interface BuyerUpdatePayload {
  legal_name?: string | null;
  trading_name?: string | null;
  abbreviated_name?: string | null;
  country_code?: string;
  city_state_province?: string | null;
  detailed_address?: string | null;
  website?: string | null;
  buyer_source?: BuyerSource;
  buyer_source_other_detail?: string | null;
  buyer_type?: BuyerType | null;
  buyer_type_other_detail?: string | null;
  product_group_ids?: string[];
  expected_updated_at?: string | null;
}

export interface ContactCreatePayload {
  contact_name: string;
  job_title?: string | null;
  email?: string | null;
  phone?: string | null;
  whatsapp?: string | null;
  is_primary?: boolean;
  reason?: string | null;
}

export const BUYER_SOURCE_LABELS: Record<BuyerSource, string> = {
  alibaba: "Sàn Alibaba",
  tradesparq: "Dữ liệu Tradesparq",
  google_search: "Tìm kiếm trực tuyến",
  importer_website: "Trang web nhà nhập khẩu",
  company_importer_list: "Danh sách nhà nhập khẩu công ty",
  referral_relationship: "Giới thiệu / Quan hệ",
  trade_fair_exhibition: "Hội chợ / Triển lãm",
  other: "Nguồn khác",
};

export const BUYER_TYPE_LABELS: Record<BuyerType, string> = {
  importer: "Nhà nhập khẩu",
  distributor: "Nhà phân phối",
  wholesaler: "Đơn vị bán buôn",
  manufacturer: "Nhà sản xuất",
  trading_company: "Công ty thương mại",
  agent_broker: "Đại lý / Môi giới",
  retailer: "Đơn vị bán lẻ",
  other: "Loại khác",
};

export const BUYER_STATUS_LABELS: Record<BuyerStatus, string> = {
  newly_recorded: "Mới ghi nhận",
  approaching: "Đang tiếp cận",
  developing_relationship: "Đang phát triển quan hệ",
  has_opportunity: "Có cơ hội kinh doanh",
  paused: "Tạm ngưng theo đuổi",
  stopped: "Ngừng khai thác",
};

export const BUYER_STATUS_BADGE_CLASSES: Record<BuyerStatus, string> = {
  newly_recorded: "bg-slate-100 text-slate-700",
  approaching: "bg-sky-50 text-sky-700",
  developing_relationship: "bg-indigo-50 text-indigo-700",
  has_opportunity: "bg-emerald-50 text-emerald-700",
  paused: "bg-amber-50 text-amber-800",
  stopped: "bg-red-50 text-red-700",
};

export const POTENTIAL_LEVEL_BADGE_CLASSES: Record<PotentialLevel, string> = {
  A: "bg-emerald-100 text-emerald-800",
  B: "bg-sky-100 text-sky-800",
  C: "bg-slate-100 text-slate-700",
};

export const ASSIGNMENT_STATUS_LABELS: Record<AssignmentStatus, string> = {
  assigned: "Đã phân công",
  unassigned: "Chưa phân công",
  pending_reassignment: "Chờ phân công lại",
};

export const ASSIGNMENT_EVENT_LABELS: Record<string, string> = {
  initial_create: "Phân công khi tạo mới",
  created_assign: "Phân công khi tạo mới",
  assign: "Phân công phụ trách",
  reassign: "Điều chuyển phụ trách",
  revoke_priority: "Thu hồi quyền ưu tiên khai thác",
  employee_offboarded: "Chờ phân công lại (nhân sự nghỉ việc)",
  employee_transferred: "Chờ phân công lại (nhân sự chuyển phòng)",
  offboard_pending: "Chờ phân công lại (nhân sự nghỉ việc / chuyển phòng)",
};

export type SpecialClassification = "not_qualified" | "inactive_business";
export type PotentialLevel = "A" | "B" | "C";
export type InteractionType =
  | "email"
  | "whatsapp"
  | "phone_call"
  | "online_meeting"
  | "physical_meeting"
  | "quotation_follow_up"
  | "negotiation"
  | "other"
  | "meeting";
export type InteractionQuality = "ordinary" | "substantive";
export type StatusRequestKind =
  | "status_change"
  | "restore_status"
  | "special_classification"
  | "restore_special_classification";

export interface BuyerStatusRequest {
  id: string;
  buyer_id: string;
  buyer_code: string | null;
  buyer_display_name: string | null;
  department_id: string;
  request_kind: StatusRequestKind;
  target_status: BuyerStatus | null;
  target_special_classification: SpecialClassification | null;
  proposal_reason: string;
  proposed_by_user_id: string;
  proposed_by_name: string | null;
  proposed_at: string;
  decision_status: "pending" | "approved" | "rejected" | "cancelled";
  decided_by_user_id: string | null;
  decided_at: string | null;
  decision_note: string | null;
}

export interface BuyerStatusHistoryItem {
  id: string;
  buyer_id: string;
  department_id: string;
  field_changed: string;
  from_value: string | null;
  to_value: string | null;
  reason: string;
  request_id: string | null;
  acted_by_user_id: string;
  acted_at: string;
}

export interface BuyerPotentialProposal {
  id: string;
  buyer_id: string;
  buyer_code: string | null;
  buyer_display_name: string | null;
  department_id: string;
  proposed_level: PotentialLevel;
  criteria_product_fit: string | null;
  criteria_buying_scale: string | null;
  criteria_decision_maker_access: string | null;
  criteria_real_demand_evidence: string | null;
  proposal_reason: string;
  proposed_by_user_id: string;
  proposed_by_name: string | null;
  proposed_at: string;
  decision_status: "pending" | "approved" | "adjusted" | "rejected" | "cancelled";
  approved_level: PotentialLevel | null;
  decided_by_user_id: string | null;
  decided_at: string | null;
  decision_reason: string | null;
}

export interface BuyerPotentialHistoryItem {
  id: string;
  buyer_id: string;
  department_id: string;
  from_level: PotentialLevel | null;
  to_level: PotentialLevel;
  proposed_by_user_id: string | null;
  approved_by_user_id: string;
  reason: string;
  acted_at: string;
}

export interface BuyerActivity {
  id: string;
  buyer_id: string;
  department_id: string;
  contact_id: string | null;
  contact_name: string | null;
  activity_scope: "buyer_level" | "opportunity_level";
  opportunity_id: string | null;
  interaction_type: InteractionType;
  interaction_quality: InteractionQuality;
  quality_proposed_by_user_id: string;
  quality_adjusted_by_user_id: string | null;
  quality_adjusted_at: string | null;
  quality_adjustment_reason: string | null;
  occurred_at: string;
  summary: string;
  result: string | null;
  source: string;
  email_direction: string | null;
  email_subject: string | null;
  adjustment_requested?: boolean;
  adjustment_request_note?: string | null;
  created_by_user_id: string;
  created_by_name: string | null;
  created_at: string;
  updated_at?: string | null;
}

export interface BuyerActivityEditHistoryItem {
  id: string;
  activity_id: string;
  department_id: string;
  previous_payload: Record<string, unknown>;
  new_payload: Record<string, unknown>;
  edit_reason: string;
  edited_by_user_id: string;
  edited_by_name: string | null;
  edited_at: string;
}

export interface ActivityAttachment {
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

export interface BuyerNextAction {
  id: string;
  buyer_id: string;
  buyer_code: string | null;
  buyer_display_name: string | null;
  department_id: string;
  assigned_user_id: string;
  assigned_user_name: string | null;
  source_activity_id: string | null;
  action_description: string;
  due_date: string;
  status: "pending" | "completed" | "rescheduled" | "cancelled";
  is_overdue: boolean;
  is_due_today: boolean;
  completed_at: string | null;
  completion_result: string | null;
  reschedule_count: number;
  last_reschedule_reason: string | null;
  previous_due_date: string | null;
  created_by_user_id: string;
  created_at: string;
  updated_at: string;
}

export const SPECIAL_CLASSIFICATION_LABELS: Record<SpecialClassification, string> = {
  not_qualified: "Không phù hợp",
  inactive_business: "Ngừng hoạt động kinh doanh",
};

export const INTERACTION_TYPE_LABELS: Record<InteractionType, string> = {
  email: "Thư điện tử (Email)",
  whatsapp: "Nhắn tin WhatsApp",
  phone_call: "Cuộc gọi điện thoại",
  online_meeting: "Họp trực tuyến",
  physical_meeting: "Gặp trực tiếp",
  quotation_follow_up: "Theo dõi báo giá",
  negotiation: "Đàm phán thương mại",
  other: "Hình thức khác",
  meeting: "Cuộc họp / Gặp mặt",
};

export const UNIFIED_INTERACTION_TYPES: Exclude<InteractionType, "meeting">[] = [
  "email",
  "whatsapp",
  "phone_call",
  "online_meeting",
  "physical_meeting",
  "quotation_follow_up",
  "negotiation",
  "other",
];

export const INTERACTION_QUALITY_LABELS: Record<InteractionQuality, string> = {
  ordinary: "Tương tác thông thường",
  substantive: "Tương tác thực chất",
};

export interface DuplicateBuyerSummary {
  id: string;
  buyer_code: string;
  display_name: string;
  country_code: string;
  department_id: string;
  department_code: string;
  status: string;
}

export interface DuplicateMasterSummary {
  id: string;
  master_buyer_code: string;
  display_name: string;
  country_code: string;
  website: string | null;
  verification_status: MasterVerificationStatus;
}

export interface BuyerDuplicateFlag {
  id: string;
  scope:
    | "intra_department"
    | "cross_department_same_group"
    | "cross_group"
    | "master_level";
  match_level: "definite" | "possible";
  status: "open" | "confirmed_not_duplicate" | "merged" | "monitoring";
  match_signals: Record<string, unknown>;
  buyer_a: DuplicateBuyerSummary | null;
  buyer_b: DuplicateBuyerSummary | null;
  master_a?: DuplicateMasterSummary | null;
  master_b?: DuplicateMasterSummary | null;
  review_note: string | null;
  reviewed_at: string | null;
  created_at: string;
}

export type LifecycleStage = "new_buyer" | "transacted_buyer" | "repeat_buyer";

export const LIFECYCLE_STAGE_LABELS: Record<LifecycleStage, string> = {
  new_buyer: "Khách hàng mới (0 đơn)",
  transacted_buyer: "Khách hàng giao dịch 1 lần (= 1 đơn)",
  repeat_buyer: "Khách hàng tái giao dịch (≥ 2 đơn)",
};

export interface Buyer360Profile {
  overview: {
    buyer_master_id: string | null;
    master_buyer_code: string | null;
    master_verification_status: MasterVerificationStatus | null;
    buyer_code: string;
    display_name: string;
    status: BuyerStatus;
    special_classification: SpecialClassification | null;
    potential_level: PotentialLevel | null;
    lifecycle_stage: LifecycleStage;
    department_id: string;
    department_code: string | null;
    department_name: string | null;
    owner_user_id: string | null;
    owner_full_name: string | null;
    assignment_status: AssignmentStatus;
    product_interests: ProductGroupBrief[];
    active_opportunity_count: number;
    latest_substantive_interaction_at: string | null;
    last_order_date: string | null;
    cumulative_order_profit: string;
    currency_code: string;
    legacy_buyer_codes: string[];
    legacy_master_codes: string[];
  };
  company_information: Buyer;
  opportunities: {
    connected: boolean;
    message: string | null;
    items: Array<{
      opportunity_id: string;
      opportunity_code: string;
      title: string;
      stage: string;
      expected_value: string;
      expected_profit: string;
      currency_code: string;
      is_active: boolean;
    }>;
  };
  order_history: {
    connected: boolean;
    message: string | null;
    lifecycle_stage: LifecycleStage;
    total_orders: number;
    repeat_orders: number;
    cumulative_profit: string;
    currency_code: string;
    last_order_date: string | null;
    orders: Array<{
      order_id: string;
      order_code: string;
      confirmation_date: string;
      product_group: string;
      market_region: string;
      order_profit: string;
      currency_code: string;
      salesperson_id: string;
      department_id: string;
      opportunity_id: string | null;
    }>;
  };
}

export type ImportResolutionAction =
  | "pending"
  | "create_new"
  | "skip"
  | "verified_update";

export interface ImportRow {
  id: string;
  row_number: number;
  raw_payload: Record<string, string | null>;
  normalized_payload: Record<string, unknown> | null;
  validation_errors: string[];
  matched_master_id: string | null;
  duplicate_candidates: Array<Record<string, unknown>>;
  resolution_action: ImportResolutionAction;
  target_buyer_id: string | null;
  created_buyer_id: string | null;
}

// ---------------- Phase M1-MD (Plan A): Management-Only Buyer Master Data Types ----------------

export interface BuyerMasterPublic {
  id: string;
  master_buyer_code: string;
  legal_name: string | null;
  trading_name: string | null;
  abbreviated_name: string | null;
  display_name: string;
  country_code: string;
  country_name: string | null;
  market_region_id: string;
  market_region_name: string | null;
  city_state_province: string | null;
  detailed_address: string | null;
  website: string | null;
  normalized_domain: string | null;
  buyer_type: BuyerType | null;
  buyer_type_other_detail: string | null;
  verification_status: MasterVerificationStatus;
  version: number;
  active_department_count: number;
  created_at: string;
  updated_at: string;
}

export interface BuyerMasterUpdatePayload {
  legal_name?: string | null;
  trading_name?: string | null;
  abbreviated_name?: string | null;
  country_code?: string;
  city_state_province?: string | null;
  detailed_address?: string | null;
  website?: string | null;
  buyer_type?: BuyerType | null;
  buyer_type_other_detail?: string | null;
  reason?: string | null;
  expected_version?: number;
}

export interface BuyerMasterEditHistoryItem {
  id: string;
  buyer_master_id: string;
  before_data: Record<string, unknown>;
  after_data: Record<string, unknown>;
  change_reason: string | null;
  change_request_id: string | null;
  acted_by_user_id: string | null;
  acted_by_name: string | null;
  acted_at: string;
}

export interface MultiDeptBuyerAccount {
  buyer_id: string;
  buyer_code: string;
  department_id: string;
  department_code: string | null;
  department_name: string | null;
  group_id: string | null;
  group_code: string | null;
  owner_user_id: string | null;
  owner_full_name: string | null;
  status: string;
  potential_level: string | null;
  buyer_source: string;
  active_opportunity_count: number;
  total_orders: number;
  cumulative_profit_usd: string;
  last_substantive_interaction_at: string | null;
  created_at: string;
}

export interface MultiDeptMasterItem {
  master: BuyerMasterPublic;
  active_department_count: number;
  total_active_opportunities: number;
  total_orders: number;
  total_profit_usd: string;
  currency_code: string;
  department_accounts: MultiDeptBuyerAccount[];
}

export interface MasterOverview360 {
  master: BuyerMasterPublic;
  legacy_master_codes: string[];
  active_department_count: number;
  total_active_opportunities: number;
  total_orders: number;
  total_profit_usd: string;
  currency_code: string;
  department_accounts: MultiDeptBuyerAccount[];
  edit_history: BuyerMasterEditHistoryItem[];
}

export interface ImportJobSummary {
  id: string;
  department_id: string;
  uploaded_by_user_id: string;
  file_name: string;
  status: string;
  total_rows: number;
  valid_rows: number;
  error_rows: number;
  duplicate_warning_rows: number;
  imported_rows: number;
  skipped_rows: number;
  confirmed_by_dept_mgr_id: string | null;
  confirmed_at: string | null;
  confirmation_note: string | null;
  created_at: string;
  completed_at: string | null;
}

export interface ImportJobPreview extends ImportJobSummary {
  rows: ImportRow[];
}

export type AlertStatus =
  | "new"
  | "accepted"
  | "in_progress"
  | "completed"
  | "no_action_required";

export interface GovernanceAlert {
  id: string;
  alert_type: string;
  department_id: string | null;
  group_id: string | null;
  buyer_id: string | null;
  buyer_code: string | null;
  buyer_display_name: string | null;
  title: string;
  message: string;
  current_level: string;
  assigned_to_user_id: string;
  assigned_to_name: string | null;
  can_update_status?: boolean;
  status: AlertStatus;
  resolution_reason: string | null;
  escalation_count: number;
  due_at: string | null;
  created_at: string;
  updated_at: string;
}

export type ReportType =
  | "buyer_database"
  | "buyer_development"
  | "buyer_ownership"
  | "buyer_potential"
  | "customer_retention"
  | "buyer_performance";

export type ReportPeriod =
  | "today"
  | "this_week"
  | "this_month"
  | "this_quarter"
  | "this_year"
  | "custom";

export interface ReportResult {
  report_type: ReportType;
  period: ReportPeriod;
  start_utc: string;
  end_utc: string;
  compare_previous: boolean;
  data_scope: string;
  metrics: Record<string, unknown>;
  rows: Array<Record<string, unknown>>;
}

export const ALERT_STATUS_LABELS: Record<AlertStatus, string> = {
  new: "Mới",
  accepted: "Đã tiếp nhận",
  in_progress: "Đang xử lý",
  completed: "Hoàn thành",
  no_action_required: "Không cần xử lý",
};

export const REPORT_TYPE_LABELS: Record<ReportType, string> = {
  buyer_database: "1. Cơ sở dữ liệu khách hàng",
  buyer_development: "2. Phát triển khách hàng",
  buyer_ownership: "3. Phân công & Phụ trách khách hàng",
  buyer_potential: "4. Xếp hạng tiềm năng (A / B / C)",
  customer_retention: "5. Giữ chân & Nguy cơ mất khách hàng",
  buyer_performance: "6. Hiệu quả khai thác khách hàng",
};
