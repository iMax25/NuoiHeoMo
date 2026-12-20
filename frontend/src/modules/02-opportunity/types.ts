import type { InteractionQuality, InteractionType } from "@/modules/01-buyer/types";

export type OpportunityStage =
  | "identified_need"
  | "inquiry_rfq_received"
  | "sourcing_costing"
  | "quotation_sent"
  | "negotiation"
  | "won"
  | "lost";

export type OpportunityWonType = "full_deposit" | "director_override";
export type OpportunityPriority = "A" | "B" | "C";
export type DataCompleteness = "incomplete" | "updating" | "basic_complete";
export type PricingMode = "unit_based" | "lump_sum";

export type QuotationStatus =
  | "draft"
  | "pending_dept_approval"
  | "pending_group_review"
  | "pending_director_approval"
  | "revision_requested"
  | "approved"
  | "rejected"
  | "sent"
  | "superseded";

export type NegotiationTopic =
  | "selling_price"
  | "spec_quality"
  | "quantity"
  | "packaging_label"
  | "delivery_time"
  | "incoterms"
  | "payment_terms"
  | "special_agreements";

export type OpportunityNextActionStatus =
  | "not_started"
  | "in_progress"
  | "completed"
  | "cancelled";

export type StageRequestKind =
  | "won_full_deposit"
  | "won_director_override"
  | "lost"
  | "restore_lost"
  | "on_hold"
  | "resume_from_hold";

export type ExportOrderStatus = "confirmed" | "modified" | "cancelled";
export type ProfitConfirmationStatus =
  | "draft"
  | "pending_confirmation"
  | "confirmed"
  | "adjustment_pending";

export type PostWonEventType =
  | "order_cancelled"
  | "quantity_changed"
  | "value_changed"
  | "other_post_won";

export type OpportunityMetricGroup =
  | "new_opportunities"
  | "pipeline_by_stage"
  | "actual_conversion_rate"
  | "estimated_revenue"
  | "profit_comparison"
  | "engagement_and_next_actions";

export type OpportunityAlertStatus =
  | "new"
  | "accepted"
  | "in_progress"
  | "completed"
  | "no_action_required";

export const OPPORTUNITY_STAGES_ORDER: OpportunityStage[] = [
  "identified_need",
  "inquiry_rfq_received",
  "sourcing_costing",
  "quotation_sent",
  "negotiation",
  "won",
  "lost",
];

export const ACTIVE_PIPELINE_STAGES: OpportunityStage[] = [
  "identified_need",
  "inquiry_rfq_received",
  "sourcing_costing",
  "quotation_sent",
  "negotiation",
];

export const OPPORTUNITY_STAGE_LABELS: Record<OpportunityStage, string> = {
  identified_need: "1. Đã xác định nhu cầu",
  inquiry_rfq_received: "2. Đã nhận RFQ / Yêu cầu báo giá",
  sourcing_costing: "3. Tìm nguồn & Tính giá",
  quotation_sent: "4. Đã gửi báo giá",
  negotiation: "5. Đang đàm phán",
  won: "6. Thành công (Won)",
  lost: "7. Thất bại (Lost)",
};

export const OPPORTUNITY_STAGE_SHORT_LABELS: Record<OpportunityStage, string> = {
  identified_need: "Xác định nhu cầu",
  inquiry_rfq_received: "Nhận RFQ",
  sourcing_costing: "Tìm nguồn & Tính giá",
  quotation_sent: "Đã gửi báo giá",
  negotiation: "Đàm phán",
  won: "Thành công",
  lost: "Thất bại",
};

export const OPPORTUNITY_STAGE_BADGE_CLASSES: Record<OpportunityStage, string> = {
  identified_need: "bg-slate-100 text-slate-700",
  inquiry_rfq_received: "bg-sky-50 text-sky-700",
  sourcing_costing: "bg-indigo-50 text-indigo-700",
  quotation_sent: "bg-violet-50 text-violet-700",
  negotiation: "bg-amber-50 text-amber-800",
  won: "bg-emerald-100 text-emerald-800",
  lost: "bg-red-50 text-red-700",
};

export const WON_TYPE_LABELS: Record<OpportunityWonType, string> = {
  full_deposit: "Won đủ Deposit",
  director_override: "Won ngoại lệ (Giám đốc duyệt)",
};

export const PRIORITY_BADGE_CLASSES: Record<OpportunityPriority, string> = {
  A: "bg-emerald-100 text-emerald-800",
  B: "bg-sky-100 text-sky-800",
  C: "bg-slate-100 text-slate-700",
};

export const DATA_COMPLETENESS_LABELS: Record<DataCompleteness, string> = {
  incomplete: "Thiếu thông tin",
  updating: "Đang cập nhật",
  basic_complete: "Đủ thông tin cơ bản",
};

export const DATA_COMPLETENESS_BADGE_CLASSES: Record<DataCompleteness, string> = {
  incomplete: "bg-amber-50 text-amber-800 border border-amber-200",
  updating: "bg-sky-50 text-sky-800 border border-sky-200",
  basic_complete: "bg-emerald-50 text-emerald-800 border border-emerald-200",
};

export const QUOTATION_STATUS_LABELS: Record<QuotationStatus, string> = {
  draft: "Bản nháp",
  pending_dept_approval: "Chờ Trưởng phòng duyệt",
  pending_group_review: "Chờ Trưởng nhóm xem xét",
  pending_director_approval: "Chờ Giám đốc duyệt",
  revision_requested: "Yêu cầu chỉnh sửa",
  approved: "Đã phê duyệt",
  rejected: "Từ chối",
  sent: "Đã gửi khách hàng",
  superseded: "Đã thay thế",
};

export const QUOTATION_STATUS_BADGE_CLASSES: Record<QuotationStatus, string> = {
  draft: "bg-slate-100 text-slate-700",
  pending_dept_approval: "bg-amber-100 text-amber-800",
  pending_group_review: "bg-orange-100 text-orange-800",
  pending_director_approval: "bg-purple-100 text-purple-800",
  revision_requested: "bg-yellow-100 text-yellow-800",
  approved: "bg-emerald-100 text-emerald-800",
  rejected: "bg-red-100 text-red-700",
  sent: "bg-blue-100 text-blue-800",
  superseded: "bg-slate-100 text-slate-500",
};

export const STAGE_REQUEST_KIND_LABELS: Record<StageRequestKind, string> = {
  won_full_deposit: "Xác nhận Won (đủ Deposit)",
  won_director_override: "Ngoại lệ Won (Director Override)",
  lost: "Đóng Thất bại (Lost)",
  restore_lost: "Khôi phục từ Lost",
  on_hold: "Tạm hoãn (On Hold)",
  resume_from_hold: "Mở lại từ Tạm hoãn",
};

export const NEGOTIATION_TOPIC_LABELS: Record<NegotiationTopic, string> = {
  selling_price: "Giá bán",
  spec_quality: "Quy cách / Chất lượng",
  quantity: "Số lượng",
  packaging_label: "Đóng gói / Nhãn mác",
  delivery_time: "Thời gian giao hàng",
  incoterms: "Điều kiện giao hàng (Incoterms)",
  payment_terms: "Điều khoản thanh toán",
  special_agreements: "Thỏa thuận đặc biệt",
};

export const EXPORT_ORDER_STATUS_LABELS: Record<ExportOrderStatus, string> = {
  confirmed: "Đã xác nhận",
  modified: "Đã điều chỉnh hậu Won",
  cancelled: "Hủy hậu Won",
};

export const PROFIT_CONFIRM_LABELS: Record<ProfitConfirmationStatus, string> = {
  draft: "Bản nháp",
  pending_confirmation: "Chờ Trưởng phòng xác nhận",
  confirmed: "Đã xác nhận & Khóa sửa",
  adjustment_pending: "Chờ duyệt điều chỉnh",
};

export const POST_WON_EVENT_LABELS: Record<PostWonEventType, string> = {
  order_cancelled: "Hủy đơn hàng sau Won",
  quantity_changed: "Thay đổi số lượng sau Won",
  value_changed: "Thay đổi giá trị sau Won",
  other_post_won: "Sự kiện phát sinh khác sau Won",
};

export const METRIC_GROUP_LABELS: Record<OpportunityMetricGroup, string> = {
  new_opportunities: "1. Số cơ hội mới",
  pipeline_by_stage: "2. Pipeline theo 7 giai đoạn",
  actual_conversion_rate: "3. Tỷ lệ chuyển đổi thực tế",
  estimated_revenue: "4. Doanh thu dự kiến",
  profit_comparison: "5. Lợi nhuận dự kiến vs Thực tế",
  engagement_and_next_actions: "6. Tương tác & Next Action",
};

export const OPP_ALERT_STATUS_LABELS: Record<OpportunityAlertStatus, string> = {
  new: "Mới phát sinh",
  accepted: "Đã tiếp nhận",
  in_progress: "Đang xử lý",
  completed: "Đã hoàn thành",
  no_action_required: "Không cần xử lý",
};

export const OPP_NEXT_ACTION_STATUS_LABELS: Record<string, string> = {
  not_started: "Chưa bắt đầu",
  in_progress: "Đang thực hiện",
  completed: "Đã hoàn thành",
  overdue: "Quá hạn",
  cancelled: "Đã hủy",
};

export const QUOTATION_APPROVAL_ACTION_LABELS: Record<string, string> = {
  submitted: "Đã trình phê duyệt",
  approved: "Đã phê duyệt",
  forwarded_to_group: "Chuyển Trưởng nhóm xem xét",
  endorsed_to_director: "Trưởng nhóm xác nhận trình Giám đốc",
  revision_requested: "Yêu cầu chỉnh sửa",
  rejected: "Từ chối",
};

export const ORDER_ALLOCATION_STATUS_LABELS: Record<string, string> = {
  pending: "Chờ phân bổ",
  balanced: "Đã phân bổ khớp 100%",
  balanced_confirmed: "Đã phân bổ khớp 100%",
  completed: "Đã phân bổ khớp 100%",
};

export const OPP_ALERT_TYPE_LABELS: Record<string, string> = {
  opp_no_substantive_activity: "Không có tương tác thực chất (CH)",
  opp_next_action_due_soon: "Sắp đến hạn Next Action (CH)",
  opp_next_action_overdue: "Quá hạn Next Action (CH)",
  opp_stage_stalled: "Giai đoạn Pipeline đứng yên quá lâu",
  opp_profit_dropped: "Lợi nhuận dự kiến giảm mạnh",
  opp_approval_pending_overdue: "Đề xuất / Báo giá chờ duyệt quá hạn",
  opp_pending_reassignment: "Cơ hội chờ phân công lại (nhân sự)",
  opp_buyer_stopped: "Khóa cơ hội do Khách hàng ngừng khai thác",
};

export interface OpportunityLineItem {
  id: string;
  opportunity_id: string;
  line_no: number;
  product_group_id: string;
  product_group_name: string | null;
  product_id: string | null;
  product_name: string;
  product_specification: string | null;
  quantity: string | null;
  unit: string | null;
  packaging: string | null;
  pricing_mode: PricingMode;
  currency_code: string;
  target_unit_price: string | null;
  target_amount: string | null;
  unit_selling_price: string | null;
  unit_purchasing_price: string | null;
  estimated_selling_amount: string | null;
  estimated_purchasing_amount: string | null;
  exchange_rate_to_usd: string;
  rate_effective_date: string | null;
  estimated_selling_usd: string | null;
  estimated_purchasing_usd: string | null;
  allocated_export_cost_usd: string;
  estimated_profit_usd: string | null;
  is_calculable: boolean;
  required_delivery_time: string | null;
  notes: string | null;
  is_active: boolean;
  removed_at: string | null;
  removal_reason: string | null;
}

export interface LineItemHistoryItem {
  id: string;
  opportunity_id: string;
  line_item_id: string;
  action: string;
  before_data: Record<string, unknown> | null;
  after_data: Record<string, unknown> | null;
  reason: string | null;
  acted_by_user_id: string;
  acted_by_name: string | null;
  acted_at: string;
}

export interface OpportunityCompetitor {
  id: string;
  opportunity_id: string;
  competitor_name: string;
  competitor_country_code: string | null;
  competitor_price: string | null;
  competitor_currency_code: string | null;
  competitor_price_unit: string | null;
  competitor_advantages: string | null;
  reason_buyer_chooses: string | null;
  notes: string | null;
  is_active: boolean;
  created_at: string;
}

export interface Opportunity {
  id: string;
  opportunity_code: string;
  opportunity_name: string;
  department_id: string;
  department_code: string | null;
  department_name: string | null;
  buyer_id: string;
  buyer_code: string | null;
  buyer_master_id?: string | null;
  master_buyer_code?: string | null;
  buyer_display_name: string | null;
  buyer_country_code: string | null;
  primary_contact_id: string | null;
  owner_user_id: string | null;
  owner_full_name: string | null;
  assignment_status: string;
  pipeline_stage: OpportunityStage;
  stage_entered_at: string;
  is_on_hold: boolean;
  on_hold_reason: string | null;
  on_hold_review_date: string | null;
  on_hold_since: string | null;
  won_type: OpportunityWonType | null;
  won_at: string | null;
  lost_at: string | null;
  lost_reason: string | null;
  is_post_dispute_locked: boolean;
  priority: OpportunityPriority | null;
  data_completeness: DataCompleteness;
  buying_requirement: string | null;
  expected_purchase_time: string | null;
  expected_purchase_date: string | null;
  destination_country_code: string | null;
  destination_port: string | null;
  incoterms: string | null;
  expected_delivery_time: string | null;
  final_destination: string | null;
  currency_code: string;
  payment_terms: string | null;
  payment_details: string | null;
  custom_exchange_rate: string | null;
  custom_exchange_rate_currency: string | null;
  current_profit_version_no: number;
  estimated_revenue_usd: string | null;
  estimated_purchasing_cost_usd: string | null;
  estimated_export_cost_usd: string;
  allocated_export_cost_usd: string;
  unallocated_export_cost_usd: string;
  estimated_profit_usd: string | null;
  is_profit_calculable: boolean;
  profit_status_message: string | null;
  profit_confirmed_by_user_id: string | null;
  profit_confirmed_at: string | null;
  actual_allocated_profit_usd: string;
  last_activity_at: string | null;
  last_substantive_activity_at: string | null;
  next_action_due_date: string | null;
  no_next_action_reason: string | null;
  line_items: OpportunityLineItem[];
  competitors: OpportunityCompetitor[];
  created_at: string;
  created_by_user_id: string;
  updated_at: string;
  updated_by_user_id: string;
}

export interface OpportunityStageRequest {
  id: string;
  opportunity_id: string;
  opportunity_code: string | null;
  opportunity_name: string | null;
  department_id: string;
  request_kind: StageRequestKind;
  from_stage: string;
  target_stage: string | null;
  proposal_reason: string;
  deposit_amount_due: string | null;
  actual_deposit_received: string | null;
  outstanding_deposit: string | null;
  deposit_currency_code: string | null;
  deposit_received_date: string | null;
  receiving_company_account_id: string | null;
  accounting_verification_note: string | null;
  override_reason: string | null;
  override_conditions: string | null;
  on_hold_review_date: string | null;
  proposed_by_user_id: string;
  proposed_by_name: string | null;
  proposed_at: string;
  decision_status: string;
  decided_by_user_id: string | null;
  decided_by_name: string | null;
  decided_at: string | null;
  decision_note: string | null;
}

export interface OpportunityStageHistory {
  id: string;
  opportunity_id: string;
  from_stage: string | null;
  to_stage: string;
  event_type: string;
  won_type: string | null;
  reason: string;
  request_id: string | null;
  acted_by_user_id: string;
  acted_by_name: string | null;
  acted_at: string;
}

export interface OpportunityPriorityProposal {
  id: string;
  opportunity_id: string;
  opportunity_code: string | null;
  opportunity_name: string | null;
  department_id: string;
  proposed_priority: OpportunityPriority;
  proposal_reason: string;
  proposed_by_user_id: string;
  proposed_by_name: string | null;
  proposed_at: string;
  decision_status: string;
  approved_priority: OpportunityPriority | null;
  decided_by_user_id: string | null;
  decided_at: string | null;
  decision_reason: string | null;
}

export interface ExportCostItem {
  id: string;
  opportunity_id: string;
  cost_category_code: string;
  cost_category_name: string | null;
  cost_name: string;
  original_currency_code: string;
  original_amount: string;
  exchange_rate_to_usd: string;
  rate_effective_date: string;
  amount_usd: string;
  service_provider: string | null;
  notes: string | null;
  is_active: boolean;
  created_at: string;
}

export interface ExportCostAllocationSummary {
  total_export_cost_usd: string;
  total_allocated_usd: string;
  unallocated_usd: string;
  is_balanced: boolean;
  warning_message: string | null;
  allocations: Array<{
    line_item_id: string;
    product_name: string;
    allocated_amount_usd: string;
    allocation_note: string | null;
  }>;
}

export interface FxRateRequest {
  id: string;
  opportunity_id: string;
  opportunity_code: string | null;
  department_id: string;
  from_currency: string;
  to_currency: string;
  system_rate_snapshot: string;
  proposed_rate: string;
  deviation_pct: string;
  required_approver_role: string;
  reason: string;
  proposed_by_user_id: string;
  proposed_by_name: string | null;
  proposed_at: string;
  decision_status: string;
  decided_by_user_id: string | null;
  decided_at: string | null;
  decision_note: string | null;
}

export interface ProfitVersion {
  id: string;
  opportunity_id: string;
  version_no: number;
  estimated_revenue_usd: string;
  estimated_purchasing_cost_usd: string;
  estimated_export_cost_usd: string;
  estimated_profit_usd: string;
  unallocated_export_cost_usd: string;
  line_items_snapshot: Array<Record<string, unknown>>;
  export_costs_snapshot: Array<Record<string, unknown>>;
  exchange_rates_snapshot: Record<string, { rate_to_usd: string; effective_date?: string }>;
  adjustment_reason: string;
  confirmation_status: string;
  confirmed_by_user_id: string | null;
  confirmed_at: string | null;
  confirmation_note: string | null;
  created_by_user_id: string;
  created_by_name: string | null;
  created_at: string;
}

export interface QuotationItem {
  id: string;
  line_item_id: string | null;
  line_no: number;
  product_group_id: string;
  product_name: string;
  product_specification: string | null;
  quantity: string | null;
  unit: string | null;
  packaging: string | null;
  unit_selling_price: string | null;
  total_selling_amount: string;
  notes: string | null;
}

export interface QuotationApproval {
  id: string;
  step_role: string;
  action: string;
  actor_user_id: string;
  actor_name: string | null;
  comment: string | null;
  acted_at: string;
}

export interface Quotation {
  id: string;
  opportunity_id: string;
  opportunity_code: string | null;
  opportunity_name: string | null;
  department_id: string;
  version_no: number;
  quotation_code: string;
  quotation_date: string;
  currency_code: string;
  exchange_rate_to_usd: string;
  incoterms: string | null;
  payment_terms: string | null;
  payment_details: string | null;
  delivery_time: string | null;
  validity_date: string | null;
  commercial_terms_note: string | null;
  total_selling_amount: string;
  total_selling_usd: string;
  linked_profit_version_id: string | null;
  estimated_profit_usd: string | null;
  estimated_margin_pct: string | null;
  file_attachment_id: string | null;
  approval_status: QuotationStatus;
  requires_executive_approval: boolean;
  escalation_trigger_reason: string | null;
  prepared_by_user_id: string;
  prepared_by_name: string | null;
  approved_by_user_id: string | null;
  approved_by_name: string | null;
  approved_at: string | null;
  sent_at: string | null;
  sent_by_user_id: string | null;
  sent_channel: string | null;
  supersedes_quotation_id: string | null;
  items: QuotationItem[];
  approvals: QuotationApproval[];
  created_at: string;
  updated_at: string;
}

export interface NegotiationNote {
  id: string;
  opportunity_id: string;
  topic: NegotiationTopic;
  summary: string;
  previous_terms: string | null;
  agreed_or_proposed_terms: string | null;
  occurred_at: string;
  edit_history: Array<Record<string, unknown>>;
  created_by_user_id: string;
  created_by_name: string | null;
  created_at: string;
  updated_at: string;
}

export interface OpportunityNextAction {
  id: string;
  opportunity_id: string;
  opportunity_code: string | null;
  opportunity_name: string | null;
  department_id: string;
  source_activity_id: string | null;
  action_description: string;
  responsible_user_id: string;
  responsible_user_name: string | null;
  due_date: string;
  priority: OpportunityPriority;
  status: OpportunityNextActionStatus;
  display_status: string;
  is_overdue: boolean;
  is_due_today: boolean;
  result: string | null;
  completed_at: string | null;
  reschedule_count: number;
  previous_due_date: string | null;
  last_reschedule_reason: string | null;
  created_at: string;
  updated_at: string;
}

export interface TimelineEvent {
  kind: "activity" | "quotation" | "negotiation" | "stage_change" | "profit_version" | "next_action";
  sub_type: string;
  id: string;
  occurred_at: string;
  actor_name: string | null;
  title: string;
  summary: string;
  details: Record<string, unknown>;
}

export interface ActivityEditHistoryItem {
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

export interface OpportunityOrderLink {
  id: string;
  link_code: string;
  department_id: string;
  opportunity_id: string;
  opportunity_code: string | null;
  opportunity_name: string | null;
  order_id: string;
  order_code: string | null;
  order_confirmation_date: string | null;
  order_actual_profit_usd: string | null;
  order_profit_status: string | null;
  allocated_profit_usd: string;
  allocation_note: string | null;
  allocation_status: string;
  is_active: boolean;
  created_at: string;
}

export interface ExportOrderProfitAdjustment {
  id: string;
  order_id: string;
  order_code: string | null;
  department_id: string;
  before_data: Record<string, string>;
  proposed_data: Record<string, string>;
  reason: string;
  proposed_by_user_id: string;
  proposed_by_name: string | null;
  proposed_at: string;
  decision_status: string;
  decided_by_user_id: string | null;
  decided_by_name: string | null;
  decided_at: string | null;
  decision_note: string | null;
}

export interface PostWonEvent {
  id: string;
  order_id: string;
  department_id: string;
  event_type: PostWonEventType;
  event_date: string;
  description: string;
  impact_details: Record<string, unknown> | null;
  recorded_by_user_id: string;
  recorded_by_name: string | null;
  recorded_at: string;
}

export interface ExportOrder {
  id: string;
  order_code: string;
  department_id: string;
  department_code: string | null;
  department_name: string | null;
  buyer_id: string;
  buyer_code: string | null;
  buyer_master_id?: string | null;
  master_buyer_code?: string | null;
  buyer_display_name: string | null;
  owner_user_id: string;
  owner_full_name: string | null;
  is_direct_buyer_order: boolean;
  confirmation_date: string;
  primary_product_group_id: string;
  primary_product_group_name: string | null;
  market_region_id: string;
  market_region_name: string | null;
  order_status: ExportOrderStatus;
  currency_code: string;
  exchange_rate_to_usd: string;
  rate_effective_date: string;
  actual_export_revenue: string;
  actual_purchasing_cost: string;
  actual_export_cost: string;
  actual_order_profit: string;
  actual_export_revenue_usd: string;
  actual_purchasing_cost_usd: string;
  actual_export_cost_usd: string;
  actual_order_profit_usd: string;
  profit_confirmation_status: ProfitConfirmationStatus;
  profit_proposed_by_user_id: string | null;
  profit_proposed_at: string | null;
  profit_confirmed_by_user_id: string | null;
  profit_confirmed_by_name: string | null;
  profit_confirmed_at: string | null;
  profit_confirmation_note: string | null;
  notes: string | null;
  post_won_events: PostWonEvent[];
  profit_adjustments: ExportOrderProfitAdjustment[];
  created_at: string;
  updated_at: string;
}

export interface OpportunityAlertItem {
  id: string;
  alert_type: string;
  department_id: string | null;
  department_code?: string | null;
  opportunity_id: string | null;
  opportunity_code?: string | null;
  title: string;
  message: string;
  current_level: string;
  assigned_to_user_id: string;
  assigned_to_name?: string | null;
  can_update_status?: boolean;
  status: OpportunityAlertStatus;
  escalation_count: number;
  resolution_reason: string | null;
  due_at: string;
  created_at: string;
  updated_at: string;
}

export interface OpportunityAlertHistoryItem {
  id: string;
  event_type: string;
  from_status: string | null;
  to_status: string | null;
  from_level: string | null;
  to_level: string | null;
  assigned_to_user_id: string | null;
  assigned_to_name: string | null;
  acted_by_user_id: string | null;
  acted_by_name: string | null;
  note: string | null;
  acted_at: string;
}

export interface DepartmentAlertThresholdItem {
  setting_key: string;
  description: string;
  default_value: unknown;
  min_value: unknown;
  max_value: unknown;
  department_value: unknown;
  effective_value: unknown;
}

export interface OpportunityActivityPayload {
  contact_id?: string | null;
  interaction_type: InteractionType;
  interaction_quality: InteractionQuality;
  is_unanswered_outreach?: boolean;
  occurred_at?: string | null;
  summary: string;
  result?: string | null;
  additional_opportunity_ids?: string[];
  next_action_description?: string | null;
  next_action_due_date?: string | null;
  next_action_priority?: OpportunityPriority;
}
