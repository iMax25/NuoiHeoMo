import { apiDownloadBlob, apiFetch } from "@/shared/api/client";
import { runAsyncExportJob } from "@/shared/api/jobs";
import type {
  AttachmentItem,
  CompanyBankAccountCatalog,
  ExchangeRateCatalog,
  ExportCostCategoryCatalog,
  PaginatedResponse,
  ProductCatalog,
} from "@/shared/types/api";
import type {
  ActivityEditHistoryItem,
  DepartmentAlertThresholdItem,
  ExportCostAllocationSummary,
  ExportCostItem,
  ExportOrder,
  ExportOrderProfitAdjustment,
  FxRateRequest,
  LineItemHistoryItem,
  NegotiationNote,
  NegotiationTopic,
  Opportunity,
  OpportunityActivityPayload,
  OpportunityAlertHistoryItem,
  OpportunityAlertItem,
  OpportunityAlertStatus,
  OpportunityCompetitor,
  OpportunityMetricGroup,
  OpportunityNextAction,
  OpportunityOrderLink,
  OpportunityPriority,
  OpportunityPriorityProposal,
  OpportunityStageHistory,
  OpportunityStageRequest,
  PostWonEvent,
  PostWonEventType,
  PricingMode,
  ProfitVersion,
  Quotation,
  StageRequestKind,
  TimelineEvent,
} from "./types";

// ---------------- Shared Catalogs for Module 2 ----------------

export function fetchProducts(productGroupId?: string): Promise<ProductCatalog[]> {
  const qs = new URLSearchParams({ active_only: "true" });
  if (productGroupId) qs.set("product_group_id", productGroupId);
  return apiFetch<ProductCatalog[]>(`/catalogs/products?${qs.toString()}`);
}

export function fetchExportCostCategories(): Promise<ExportCostCategoryCatalog[]> {
  return apiFetch<ExportCostCategoryCatalog[]>("/catalogs/export-cost-categories?active_only=true");
}

export function fetchExchangeRates(): Promise<ExchangeRateCatalog[]> {
  return apiFetch<ExchangeRateCatalog[]>("/catalogs/exchange-rates?active_only=true");
}

export function fetchCompanyBankAccounts(): Promise<CompanyBankAccountCatalog[]> {
  return apiFetch<CompanyBankAccountCatalog[]>("/catalogs/company-bank-accounts?active_only=true");
}

export function uploadAttachment(payload: {
  module_name: string;
  entity_type: string;
  entity_id: string;
  department_id?: string | null;
  file: File;
}): Promise<AttachmentItem> {
  const form = new FormData();
  form.append("module_name", payload.module_name);
  form.append("entity_type", payload.entity_type);
  form.append("entity_id", payload.entity_id);
  if (payload.department_id) form.append("department_id", payload.department_id);
  form.append("file", payload.file);
  return apiFetch<AttachmentItem>("/attachments", { method: "POST", body: form });
}

export function downloadAttachmentBlob(attachmentId: string): Promise<Blob> {
  return apiDownloadBlob(`/attachments/${attachmentId}/download`, { method: "GET" });
}

// ---------------- Opportunities CRUD, Line Items & Competitors ----------------

export interface OpportunityListParams {
  q?: string;
  buyer_id?: string;
  group_id?: string;
  department_id?: string;
  owner_user_id?: string;
  country_code?: string;
  product_group_id?: string;
  pipeline_stage?: string;
  priority?: string;
  is_on_hold?: boolean;
  won_type?: string;
  estimated_profit_min?: string;
  estimated_profit_max?: string;
  page?: number;
  page_size?: number;
}

export function fetchOpportunities(
  params: OpportunityListParams = {}
): Promise<PaginatedResponse<Opportunity>> {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
  });
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetch<PaginatedResponse<Opportunity>>(`/opportunities${suffix}`);
}

export function fetchOpportunity(oppId: string): Promise<Opportunity> {
  return apiFetch<Opportunity>(`/opportunities/${oppId}`);
}

export interface LineItemCreatePayload {
  product_group_id: string;
  product_id?: string | null;
  product_name?: string | null;
  product_specification?: string | null;
  quantity?: string | null;
  unit?: string | null;
  packaging?: string | null;
  pricing_mode: PricingMode;
  currency_code: string;
  target_unit_price?: string | null;
  target_amount?: string | null;
  unit_selling_price?: string | null;
  unit_purchasing_price?: string | null;
  estimated_selling_amount?: string | null;
  estimated_purchasing_amount?: string | null;
  required_delivery_time?: string | null;
  notes?: string | null;
}

export function createOpportunity(
  payload: {
    buyer_id: string;
    line_items: LineItemCreatePayload[];
    opportunity_name?: string | null;
    primary_contact_id?: string | null;
    owner_user_id?: string | null;
    buying_requirement?: string | null;
    expected_purchase_time?: string | null;
    expected_purchase_date?: string | null;
    destination_country_code?: string | null;
    destination_port?: string | null;
    incoterms?: string | null;
    expected_delivery_time?: string | null;
    final_destination?: string | null;
    currency_code?: string;
    payment_terms?: string | null;
    payment_details?: string | null;
  },
  idempotencyKey?: string
): Promise<Opportunity> {
  return apiFetch<Opportunity>("/opportunities", {
    method: "POST",
    headers: idempotencyKey ? { "Idempotency-Key": idempotencyKey } : undefined,
    body: JSON.stringify(payload),
  });
}

export function updateOpportunity(
  oppId: string,
  payload: Record<string, unknown>
): Promise<Opportunity> {
  return apiFetch<Opportunity>(`/opportunities/${oppId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function reassignOpportunity(
  oppId: string,
  owner_user_id: string,
  reason: string
): Promise<Opportunity> {
  return apiFetch<Opportunity>(`/opportunities/${oppId}/reassign`, {
    method: "POST",
    body: JSON.stringify({ owner_user_id, reason }),
  });
}

export async function exportOpportunitiesExcelBlob(): Promise<Blob> {
  const { blob } = await runAsyncExportJob("/opportunities/export-jobs");
  return blob;
}

export function addLineItem(
  oppId: string,
  payload: LineItemCreatePayload
): Promise<Opportunity> {
  return apiFetch<Opportunity>(`/opportunities/${oppId}/line-items`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateLineItem(
  oppId: string,
  lineItemId: string,
  payload: Record<string, unknown>
): Promise<Opportunity> {
  return apiFetch<Opportunity>(`/opportunities/${oppId}/line-items/${lineItemId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function removeLineItem(
  oppId: string,
  lineItemId: string,
  reason: string
): Promise<Opportunity> {
  return apiFetch<Opportunity>(`/opportunities/${oppId}/line-items/${lineItemId}/remove`, {
    method: "POST",
    body: JSON.stringify({ reason }),
  });
}

export function fetchLineItemHistory(oppId: string): Promise<LineItemHistoryItem[]> {
  return apiFetch<LineItemHistoryItem[]>(`/opportunities/${oppId}/line-items/history`);
}

export function addCompetitor(
  oppId: string,
  payload: {
    competitor_name: string;
    competitor_country_code?: string | null;
    competitor_price?: string | null;
    competitor_currency_code?: string | null;
    competitor_price_unit?: string | null;
    competitor_advantages?: string | null;
    reason_buyer_chooses?: string | null;
    notes?: string | null;
  }
): Promise<OpportunityCompetitor> {
  return apiFetch<OpportunityCompetitor>(`/opportunities/${oppId}/competitors`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateCompetitor(
  oppId: string,
  competitorId: string,
  payload: Record<string, unknown>
): Promise<OpportunityCompetitor> {
  return apiFetch<OpportunityCompetitor>(`/opportunities/${oppId}/competitors/${competitorId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

// ---------------- Pipeline, Priority & Stage Approvals ----------------

export function updateStageDirect(
  oppId: string,
  pipeline_stage: string,
  reason: string
): Promise<Opportunity> {
  return apiFetch<Opportunity>(`/opportunities/${oppId}/stage`, {
    method: "POST",
    body: JSON.stringify({ pipeline_stage, reason }),
  });
}

export function createStageRequest(
  oppId: string,
  payload: {
    request_kind: StageRequestKind;
    proposal_reason: string;
    target_stage?: string | null;
    deposit_amount_due?: string | null;
    actual_deposit_received?: string | null;
    deposit_currency_code?: string | null;
    deposit_received_date?: string | null;
    receiving_company_account_id?: string | null;
    accounting_verification_note?: string | null;
    override_reason?: string | null;
    override_conditions?: string | null;
    on_hold_review_date?: string | null;
  }
): Promise<OpportunityStageRequest> {
  return apiFetch<OpportunityStageRequest>(`/opportunities/${oppId}/stage-requests`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchStageRequests(params?: {
  decision_status?: string;
  request_kind?: string;
  opportunity_id?: string;
}): Promise<OpportunityStageRequest[]> {
  const qs = new URLSearchParams();
  if (params?.decision_status) qs.set("decision_status", params.decision_status);
  if (params?.request_kind) qs.set("request_kind", params.request_kind);
  if (params?.opportunity_id) qs.set("opportunity_id", params.opportunity_id);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetch<OpportunityStageRequest[]>(`/opportunity-stage-requests${suffix}`);
}

export function decideStageRequest(
  requestId: string,
  payload: {
    decision: "approved" | "rejected";
    decision_note?: string | null;
    accounting_verification_note?: string | null;
    override_conditions?: string | null;
  }
): Promise<OpportunityStageRequest> {
  return apiFetch<OpportunityStageRequest>(`/opportunity-stage-requests/${requestId}/decide`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchStageHistory(oppId: string): Promise<OpportunityStageHistory[]> {
  return apiFetch<OpportunityStageHistory[]>(`/opportunities/${oppId}/stage-history`);
}

export function createPriorityProposal(
  oppId: string,
  proposed_priority: OpportunityPriority,
  proposal_reason: string
): Promise<OpportunityPriorityProposal> {
  return apiFetch<OpportunityPriorityProposal>(`/opportunities/${oppId}/priority-proposals`, {
    method: "POST",
    body: JSON.stringify({ proposed_priority, proposal_reason }),
  });
}

export function fetchPriorityProposals(params?: {
  decision_status?: string;
  opportunity_id?: string;
}): Promise<OpportunityPriorityProposal[]> {
  const qs = new URLSearchParams();
  if (params?.decision_status) qs.set("decision_status", params.decision_status);
  if (params?.opportunity_id) qs.set("opportunity_id", params.opportunity_id);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetch<OpportunityPriorityProposal[]>(`/opportunity-priority-proposals${suffix}`);
}

export function decidePriorityProposal(
  proposalId: string,
  payload: {
    decision: "approved" | "adjusted" | "rejected";
    approved_priority?: OpportunityPriority | null;
    decision_reason: string;
  }
): Promise<OpportunityPriorityProposal> {
  return apiFetch<OpportunityPriorityProposal>(
    `/opportunity-priority-proposals/${proposalId}/decide`,
    { method: "POST", body: JSON.stringify(payload) }
  );
}

// ---------------- Estimated Profit, Export Costs, FX & Profit Versions ----------------

export function fetchExportCosts(oppId: string): Promise<ExportCostItem[]> {
  return apiFetch<ExportCostItem[]>(`/opportunities/${oppId}/export-costs`);
}

export function addExportCost(
  oppId: string,
  payload: {
    cost_category_code: string;
    cost_name: string;
    original_currency_code: string;
    original_amount: string;
    service_provider?: string | null;
    notes?: string | null;
  }
): Promise<ExportCostItem> {
  return apiFetch<ExportCostItem>(`/opportunities/${oppId}/export-costs`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function removeExportCost(oppId: string, costId: string): Promise<{ status: string }> {
  return apiFetch<{ status: string }>(`/opportunities/${oppId}/export-costs/${costId}/remove`, {
    method: "POST",
  });
}

export function fetchCostAllocations(oppId: string): Promise<ExportCostAllocationSummary> {
  return apiFetch<ExportCostAllocationSummary>(`/opportunities/${oppId}/export-cost-allocations`);
}

export function updateCostAllocations(
  oppId: string,
  payload: {
    allocations: Array<{
      line_item_id: string;
      allocated_amount_usd: string;
      allocation_note?: string | null;
    }>;
    reason: string;
  }
): Promise<ExportCostAllocationSummary> {
  return apiFetch<ExportCostAllocationSummary>(`/opportunities/${oppId}/export-cost-allocations`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export function createFxRateRequest(
  oppId: string,
  payload: { from_currency: string; proposed_rate: string; reason: string }
): Promise<FxRateRequest> {
  return apiFetch<FxRateRequest>(`/opportunities/${oppId}/fx-rate-requests`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchFxRateRequests(params?: {
  decision_status?: string;
  opportunity_id?: string;
}): Promise<FxRateRequest[]> {
  const qs = new URLSearchParams();
  if (params?.decision_status) qs.set("decision_status", params.decision_status);
  if (params?.opportunity_id) qs.set("opportunity_id", params.opportunity_id);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetch<FxRateRequest[]>(`/opportunity-fx-rate-requests${suffix}`);
}

export function decideFxRateRequest(
  requestId: string,
  decision: "approved" | "rejected",
  decision_note?: string
): Promise<FxRateRequest> {
  return apiFetch<FxRateRequest>(`/opportunity-fx-rate-requests/${requestId}/decide`, {
    method: "POST",
    body: JSON.stringify({ decision, decision_note: decision_note || null }),
  });
}

export function fetchProfitVersions(oppId: string): Promise<ProfitVersion[]> {
  return apiFetch<ProfitVersion[]>(`/opportunities/${oppId}/profit-versions`);
}

export function createProfitVersion(
  oppId: string,
  adjustment_reason: string,
  submit_for_confirmation = true
): Promise<ProfitVersion> {
  return apiFetch<ProfitVersion>(`/opportunities/${oppId}/profit-versions`, {
    method: "POST",
    body: JSON.stringify({ adjustment_reason, submit_for_confirmation }),
  });
}

export function confirmProfitVersion(
  versionId: string,
  decision: "confirmed" | "adjustment_requested",
  note: string
): Promise<ProfitVersion> {
  return apiFetch<ProfitVersion>(`/opportunity-profit-versions/${versionId}/confirm`, {
    method: "POST",
    body: JSON.stringify({ decision, note }),
  });
}

export function compareProfitVersions(
  oppId: string,
  version_a: number,
  version_b: number
): Promise<Record<string, unknown>> {
  return apiFetch<Record<string, unknown>>(
    `/opportunities/${oppId}/profit-versions/compare?version_a=${version_a}&version_b=${version_b}`
  );
}

// ---------------- Quotations ----------------

export function fetchOpportunityQuotations(oppId: string): Promise<Quotation[]> {
  return apiFetch<Quotation[]>(`/opportunities/${oppId}/quotations`);
}

export function fetchAllQuotations(approval_status?: string): Promise<Quotation[]> {
  const qs = approval_status ? `?approval_status=${encodeURIComponent(approval_status)}` : "";
  return apiFetch<Quotation[]>(`/quotations${qs}`);
}

export function createQuotation(
  oppId: string,
  payload: Record<string, unknown>
): Promise<Quotation> {
  return apiFetch<Quotation>(`/opportunities/${oppId}/quotations`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function submitQuotation(quotationId: string, comment?: string): Promise<Quotation> {
  return apiFetch<Quotation>(`/quotations/${quotationId}/submit`, {
    method: "POST",
    body: JSON.stringify({ comment: comment || null }),
  });
}

export function decideQuotation(
  quotationId: string,
  action:
    | "approved"
    | "forwarded_to_group"
    | "endorsed_to_director"
    | "revision_requested"
    | "rejected",
  comment: string
): Promise<Quotation> {
  return apiFetch<Quotation>(`/quotations/${quotationId}/decide`, {
    method: "POST",
    body: JSON.stringify({ action, comment }),
  });
}

export function markQuotationSent(
  quotationId: string,
  sent_channel: "outlook_email" | "whatsapp" | "other",
  note?: string
): Promise<Quotation> {
  return apiFetch<Quotation>(`/quotations/${quotationId}/mark-sent`, {
    method: "POST",
    body: JSON.stringify({ sent_channel, note: note || null }),
  });
}

export function downloadQuotationPdfBlob(quotationId: string): Promise<Blob> {
  return apiDownloadBlob(`/quotations/${quotationId}/pdf`, { method: "GET" });
}

// ---------------- Engagement: Timeline, Activities, Negotiations & Next Actions ----------------

export function fetchTimeline(oppId: string, eventKind?: string): Promise<TimelineEvent[]> {
  const qs = eventKind ? `?event_kind=${encodeURIComponent(eventKind)}` : "";
  return apiFetch<TimelineEvent[]>(`/opportunities/${oppId}/timeline${qs}`);
}

export function createOpportunityActivity(
  oppId: string,
  payload: OpportunityActivityPayload
): Promise<{ activity_id: string; linked_opportunity_ids: string[]; next_action_id: string | null }> {
  return apiFetch(`/opportunities/${oppId}/activities`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function linkExistingActivity(
  oppId: string,
  activity_id: string
): Promise<{ opportunity_id: string; activity_id: string; status: string }> {
  return apiFetch(`/opportunities/${oppId}/activities/link`, {
    method: "POST",
    body: JSON.stringify({ activity_id }),
  });
}

export function editBuyerActivity(
  activityId: string,
  payload: { summary?: string; result?: string; edit_reason: string }
): Promise<Record<string, unknown>> {
  return apiFetch(`/buyer-activities/${activityId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function fetchActivityEditHistory(activityId: string): Promise<ActivityEditHistoryItem[]> {
  return apiFetch<ActivityEditHistoryItem[]>(`/buyer-activities/${activityId}/edit-history`);
}

export function requestActivityAdjustment(
  activityId: string,
  note: string
): Promise<Record<string, unknown>> {
  return apiFetch(`/buyer-activities/${activityId}/request-adjustment`, {
    method: "POST",
    body: JSON.stringify({ note }),
  });
}

export function fetchNegotiationNotes(oppId: string): Promise<NegotiationNote[]> {
  return apiFetch<NegotiationNote[]>(`/opportunities/${oppId}/negotiation-notes`);
}

export function createNegotiationNote(
  oppId: string,
  payload: {
    topic: NegotiationTopic;
    summary: string;
    previous_terms?: string | null;
    agreed_or_proposed_terms?: string | null;
  }
): Promise<NegotiationNote> {
  return apiFetch<NegotiationNote>(`/opportunities/${oppId}/negotiation-notes`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchOpportunityNextActions(oppId: string): Promise<OpportunityNextAction[]> {
  return apiFetch<OpportunityNextAction[]>(`/opportunities/${oppId}/next-actions`);
}

export function createOpportunityNextAction(
  oppId: string,
  payload: {
    action_description: string;
    due_date: string;
    priority: OpportunityPriority;
  }
): Promise<OpportunityNextAction> {
  return apiFetch<OpportunityNextAction>(`/opportunities/${oppId}/next-actions`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function completeOpportunityNextAction(
  naId: string,
  result: string,
  follow_up_action_description?: string | null,
  follow_up_due_date?: string | null
): Promise<OpportunityNextAction> {
  return apiFetch<OpportunityNextAction>(`/opportunity-next-actions/${naId}/complete`, {
    method: "POST",
    body: JSON.stringify({
      result,
      follow_up_action_description: follow_up_action_description || null,
      follow_up_due_date: follow_up_due_date || null,
    }),
  });
}

export function rescheduleOpportunityNextAction(
  naId: string,
  new_due_date: string,
  reason: string
): Promise<OpportunityNextAction> {
  return apiFetch<OpportunityNextAction>(`/opportunity-next-actions/${naId}/reschedule`, {
    method: "POST",
    body: JSON.stringify({ new_due_date, reason }),
  });
}

// ---------------- Export Orders (05-export-order Core) & Order Links ----------------

export function fetchExportOrders(params?: {
  buyer_id?: string;
  profit_confirmation_status?: string;
  page?: number;
  page_size?: number;
}): Promise<PaginatedResponse<ExportOrder>> {
  const qs = new URLSearchParams();
  if (params?.buyer_id) qs.set("buyer_id", params.buyer_id);
  if (params?.profit_confirmation_status)
    qs.set("profit_confirmation_status", params.profit_confirmation_status);
  if (params?.page) qs.set("page", String(params.page));
  if (params?.page_size) qs.set("page_size", String(params.page_size));
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetch<PaginatedResponse<ExportOrder>>(`/export-orders${suffix}`);
}

export function createExportOrder(payload: {
  buyer_id: string;
  is_direct_buyer_order: boolean;
  confirmation_date?: string | null;
  primary_product_group_id: string;
  currency_code: string;
  actual_export_revenue: string;
  actual_purchasing_cost: string;
  actual_export_cost: string;
  notes?: string | null;
}): Promise<ExportOrder> {
  return apiFetch<ExportOrder>("/export-orders", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateDraftExportOrder(
  orderId: string,
  payload: Record<string, unknown>
): Promise<ExportOrder> {
  return apiFetch<ExportOrder>(`/export-orders/${orderId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function submitExportOrderProfit(orderId: string): Promise<ExportOrder> {
  return apiFetch<ExportOrder>(`/export-orders/${orderId}/submit-profit`, { method: "POST" });
}

export function confirmExportOrderProfit(orderId: string, note?: string): Promise<ExportOrder> {
  return apiFetch<ExportOrder>(`/export-orders/${orderId}/confirm-profit`, {
    method: "POST",
    body: JSON.stringify({ note: note || null }),
  });
}

export function requestOrderProfitAdjustment(
  orderId: string,
  payload: {
    currency_code?: string | null;
    actual_export_revenue: string;
    actual_purchasing_cost: string;
    actual_export_cost: string;
    reason: string;
  }
): Promise<ExportOrderProfitAdjustment> {
  return apiFetch<ExportOrderProfitAdjustment>(`/export-orders/${orderId}/profit-adjustments`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchOrderProfitAdjustments(
  decision_status?: string
): Promise<ExportOrderProfitAdjustment[]> {
  const qs = decision_status ? `?decision_status=${encodeURIComponent(decision_status)}` : "";
  return apiFetch<ExportOrderProfitAdjustment[]>(`/export-order-profit-adjustments${qs}`);
}

export function decideOrderProfitAdjustment(
  adjustmentId: string,
  decision: "approved" | "rejected",
  decision_note: string
): Promise<ExportOrderProfitAdjustment> {
  return apiFetch<ExportOrderProfitAdjustment>(
    `/export-order-profit-adjustments/${adjustmentId}/decide`,
    { method: "POST", body: JSON.stringify({ decision, decision_note }) }
  );
}

export function recordPostWonEvent(
  orderId: string,
  payload: {
    event_type: PostWonEventType;
    event_date?: string | null;
    description: string;
    update_order_status?: "confirmed" | "modified" | "cancelled" | null;
  }
): Promise<PostWonEvent> {
  return apiFetch<PostWonEvent>(`/export-orders/${orderId}/post-won-events`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchOpportunityOrderLinks(oppId: string): Promise<OpportunityOrderLink[]> {
  return apiFetch<OpportunityOrderLink[]>(`/opportunities/${oppId}/order-links`);
}

export function linkOrderToOpportunity(
  oppId: string,
  payload: { order_id: string; allocated_profit_usd?: string | null; allocation_note?: string | null }
): Promise<OpportunityOrderLink> {
  return apiFetch<OpportunityOrderLink>(`/opportunities/${oppId}/order-links`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchOrderLinksForOrder(orderId: string): Promise<{
  order_id: string;
  order_code: string;
  actual_order_profit_usd: string;
  total_allocated_usd: string;
  unallocated_usd: string;
  is_balanced: boolean;
  links: OpportunityOrderLink[];
}> {
  return apiFetch(`/export-orders/${orderId}/order-links`);
}

export function allocateOrderProfit(
  orderId: string,
  payload: {
    allocations: Array<{
      opportunity_id: string;
      allocated_profit_usd: string;
      allocation_note?: string | null;
    }>;
    confirm_complete: boolean;
    reason: string;
  }
): Promise<Record<string, unknown>> {
  return apiFetch(`/export-orders/${orderId}/profit-allocations`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

// ---------------- Alerts, Thresholds, Dashboards & 6 Metric Group Reports ----------------

export function fetchOpportunityAlerts(params?: {
  status?: string;
  alert_type?: string;
  assigned_to_me?: boolean;
}): Promise<OpportunityAlertItem[]> {
  const qs = new URLSearchParams();
  if (params?.status) qs.set("status", params.status);
  if (params?.alert_type) qs.set("alert_type", params.alert_type);
  if (params?.assigned_to_me) qs.set("assigned_to_me", "true");
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetch<OpportunityAlertItem[]>(`/opportunity-alerts${suffix}`);
}

export function fetchOpportunityAlertHistory(
  alertId: string
): Promise<OpportunityAlertHistoryItem[]> {
  return apiFetch<OpportunityAlertHistoryItem[]>(`/opportunity-alerts/${alertId}/history`);
}

export function updateOpportunityAlertStatus(
  alertId: string,
  status: OpportunityAlertStatus,
  resolution_reason?: string
): Promise<Record<string, unknown>> {
  return apiFetch(`/opportunity-alerts/${alertId}/status`, {
    method: "PATCH",
    body: JSON.stringify({ status, resolution_reason: resolution_reason || null }),
  });
}

export function triggerOpportunityAlertSweep(): Promise<{
  created_alerts: number;
  escalated_alerts: number;
}> {
  return apiFetch("/opportunity-alerts/run-sweep", { method: "POST" });
}

export function fetchDepartmentThresholds(
  departmentId?: string
): Promise<DepartmentAlertThresholdItem[]> {
  const qs = departmentId ? `?department_id=${encodeURIComponent(departmentId)}` : "";
  return apiFetch<DepartmentAlertThresholdItem[]>(`/department-alert-thresholds${qs}`);
}

export function upsertDepartmentThreshold(
  payload: { setting_key: string; value: string | number; reason: string },
  departmentId?: string
): Promise<Record<string, unknown>> {
  const qs = departmentId ? `?department_id=${encodeURIComponent(departmentId)}` : "";
  return apiFetch(`/department-alert-thresholds${qs}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export interface OpportunityReportFilters {
  period: string;
  date_from?: string;
  date_to?: string;
  compare_previous?: boolean;
  group_id?: string;
  department_id?: string;
  owner_user_id?: string;
  buyer_id?: string;
  country_code?: string;
  product_group_id?: string;
  pipeline_stage?: string;
  priority?: string;
  outcome_status?: string;
  estimated_profit_min?: string;
  estimated_profit_max?: string;
  actual_order_profit_min?: string;
  actual_order_profit_max?: string;
}

function buildReportQueryString(filters: OpportunityReportFilters): string {
  const qs = new URLSearchParams();
  Object.entries(filters).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
  });
  return qs.toString();
}

export function fetchOpportunityReport(
  metricGroup: OpportunityMetricGroup,
  filters: OpportunityReportFilters
): Promise<Record<string, unknown>> {
  return apiFetch<Record<string, unknown>>(
    `/opportunity-reports/${metricGroup}?${buildReportQueryString(filters)}`
  );
}

export async function exportOpportunityReportBlob(
  metricGroup: OpportunityMetricGroup,
  fileFormat: "xlsx" | "pdf",
  filters: OpportunityReportFilters
): Promise<Blob> {
  const qs = buildReportQueryString(filters);
  const { blob } = await runAsyncExportJob(
    `/opportunity-reports/${metricGroup}/export-jobs?file_format=${fileFormat}&${qs}`
  );
  return blob;
}
