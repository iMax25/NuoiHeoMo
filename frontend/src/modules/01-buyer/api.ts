import { apiDownloadBlob, apiFetch } from "@/shared/api/client";
import type { PaginatedResponse } from "@/shared/types/api";
import type {
  AlertStatus,
  AssigneeOption,
  Buyer,
  Buyer360Profile,
  BuyerActivity,
  BuyerAssignmentHistoryItem,
  BuyerContact,
  BuyerCreatePayload,
  BuyerDispute,
  BuyerDuplicateFlag,
  BuyerNextAction,
  BuyerPotentialHistoryItem,
  BuyerPotentialProposal,
  BuyerStatus,
  BuyerStatusHistoryItem,
  BuyerStatusRequest,
  BuyerUpdatePayload,
  ContactCreatePayload,
  DisputeEvidenceType,
  GovernanceAlert,
  ImportJobPreview,
  ImportJobSummary,
  ImportRow,
  InteractionQuality,
  InteractionType,
  OutlookStatus,
  OutlookSyncRunResult,
  OutlookUnmatchedEmail,
  PotentialLevel,
  PrimaryContactHistoryItem,
  ReportPeriod,
  ReportResult,
  ReportType,
  SpecialClassification,
  StatusRequestKind,
} from "@/modules/01-buyer/types";

export interface BuyerListQuery {
  q?: string;
  country_code?: string;
  market_region_id?: string;
  buyer_type?: string;
  status?: string;
  potential_level?: string;
  assignment_status?: string;
  product_group_id?: string;
  department_id?: string;
  overdue_only?: boolean;
  page?: number;
  page_size?: number;
}

export function fetchBuyers(params: BuyerListQuery): Promise<PaginatedResponse<Buyer>> {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([key, val]) => {
    if (val !== undefined && val !== null && String(val).trim() !== "") {
      qs.set(key, String(val));
    }
  });
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetch<PaginatedResponse<Buyer>>(`/buyers${suffix}`);
}

export function fetchBuyer(buyerId: string): Promise<Buyer> {
  return apiFetch<Buyer>(`/buyers/${buyerId}`);
}

export function createBuyer(payload: BuyerCreatePayload): Promise<Buyer> {
  return apiFetch<Buyer>("/buyers", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateBuyer(buyerId: string, payload: BuyerUpdatePayload): Promise<Buyer> {
  return apiFetch<Buyer>(`/buyers/${buyerId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function fetchBuyerContacts(buyerId: string): Promise<BuyerContact[]> {
  return apiFetch<BuyerContact[]>(`/buyers/${buyerId}/contacts`);
}

export function createBuyerContact(
  buyerId: string,
  payload: ContactCreatePayload
): Promise<BuyerContact> {
  return apiFetch<BuyerContact>(`/buyers/${buyerId}/contacts`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateBuyerContact(
  buyerId: string,
  contactId: string,
  payload: Partial<Omit<ContactCreatePayload, "is_primary" | "reason">> & {
    is_active?: boolean;
  }
): Promise<BuyerContact> {
  return apiFetch<BuyerContact>(`/buyers/${buyerId}/contacts/${contactId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function setPrimaryContact(
  buyerId: string,
  contactId: string,
  reason?: string
): Promise<BuyerContact> {
  return apiFetch<BuyerContact>(`/buyers/${buyerId}/contacts/${contactId}/set-primary`, {
    method: "POST",
    body: JSON.stringify({ reason: reason || null }),
  });
}

export function fetchPrimaryContactHistory(
  buyerId: string
): Promise<PrimaryContactHistoryItem[]> {
  return apiFetch<PrimaryContactHistoryItem[]>(`/buyers/${buyerId}/primary-contact-history`);
}

export function assignBuyer(
  buyerId: string,
  ownerUserId: string,
  reason?: string
): Promise<Buyer> {
  return apiFetch<Buyer>(`/buyers/${buyerId}/assign`, {
    method: "POST",
    body: JSON.stringify({ owner_user_id: ownerUserId, reason: reason || null }),
  });
}

export function reassignBuyer(
  buyerId: string,
  newOwnerUserId: string,
  reason: string
): Promise<Buyer> {
  return apiFetch<Buyer>(`/buyers/${buyerId}/reassign`, {
    method: "POST",
    body: JSON.stringify({ new_owner_user_id: newOwnerUserId, reason }),
  });
}

export function revokeBuyerPriority(
  buyerId: string,
  reason: string,
  newOwnerUserId?: string | null
): Promise<Buyer> {
  return apiFetch<Buyer>(`/buyers/${buyerId}/revoke-priority`, {
    method: "POST",
    body: JSON.stringify({
      reason,
      new_owner_user_id: newOwnerUserId || null,
    }),
  });
}

export function fetchAssignmentHistory(
  buyerId: string
): Promise<BuyerAssignmentHistoryItem[]> {
  return apiFetch<BuyerAssignmentHistoryItem[]>(`/buyers/${buyerId}/assignment-history`);
}

export function fetchDepartmentAssignees(
  departmentId?: string | null
): Promise<AssigneeOption[]> {
  const qs = departmentId ? `?department_id=${encodeURIComponent(departmentId)}` : "";
  return apiFetch<AssigneeOption[]>(`/buyers/department-assignees${qs}`);
}

export function fetchNextActions(params?: {
  overdue_only?: boolean;
  due_on_or_before?: string;
  assigned_to_me?: boolean;
}): Promise<BuyerNextAction[]> {
  const qs = new URLSearchParams();
  if (params?.overdue_only) qs.set("overdue_only", "true");
  if (params?.due_on_or_before) qs.set("due_on_or_before", params.due_on_or_before);
  if (params?.assigned_to_me) qs.set("assigned_to_me", "true");
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetch<BuyerNextAction[]>(`/next-actions${suffix}`);
}

// ---------------- Phase 2 APIs ----------------

export function updateBuyerStatusDirect(
  buyerId: string,
  status: BuyerStatus,
  reason: string
): Promise<Buyer> {
  return apiFetch<Buyer>(`/buyers/${buyerId}/status`, {
    method: "POST",
    body: JSON.stringify({ status, reason }),
  });
}

export function createStatusRequest(
  buyerId: string,
  payload: {
    request_kind: StatusRequestKind;
    target_status?: BuyerStatus | null;
    target_special_classification?: SpecialClassification | null;
    proposal_reason: string;
  }
): Promise<BuyerStatusRequest> {
  return apiFetch<BuyerStatusRequest>(`/buyers/${buyerId}/status-requests`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchStatusRequests(params?: {
  decision_status?: string;
  buyer_id?: string;
}): Promise<BuyerStatusRequest[]> {
  const qs = new URLSearchParams();
  if (params?.decision_status) qs.set("decision_status", params.decision_status);
  if (params?.buyer_id) qs.set("buyer_id", params.buyer_id);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetch<BuyerStatusRequest[]>(`/buyer-status-requests${suffix}`);
}

export function decideStatusRequest(
  requestId: string,
  decision: "approved" | "rejected",
  decisionNote?: string
): Promise<BuyerStatusRequest> {
  return apiFetch<BuyerStatusRequest>(`/buyer-status-requests/${requestId}/decide`, {
    method: "POST",
    body: JSON.stringify({ decision, decision_note: decisionNote || null }),
  });
}

export function fetchStatusHistory(buyerId: string): Promise<BuyerStatusHistoryItem[]> {
  return apiFetch<BuyerStatusHistoryItem[]>(`/buyers/${buyerId}/status-history`);
}

export function createPotentialProposal(
  buyerId: string,
  payload: {
    proposed_level: PotentialLevel;
    criteria_product_fit?: string | null;
    criteria_buying_scale?: string | null;
    criteria_decision_maker_access?: string | null;
    criteria_real_demand_evidence?: string | null;
    proposal_reason: string;
  }
): Promise<BuyerPotentialProposal> {
  return apiFetch<BuyerPotentialProposal>(`/buyers/${buyerId}/potential-proposals`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchPotentialProposals(params?: {
  decision_status?: string;
  buyer_id?: string;
}): Promise<BuyerPotentialProposal[]> {
  const qs = new URLSearchParams();
  if (params?.decision_status) qs.set("decision_status", params.decision_status);
  if (params?.buyer_id) qs.set("buyer_id", params.buyer_id);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetch<BuyerPotentialProposal[]>(`/buyer-potential-proposals${suffix}`);
}

export function decidePotentialProposal(
  proposalId: string,
  payload: {
    decision: "approved" | "adjusted" | "rejected";
    approved_level?: PotentialLevel | null;
    decision_reason: string;
  }
): Promise<BuyerPotentialProposal> {
  return apiFetch<BuyerPotentialProposal>(
    `/buyer-potential-proposals/${proposalId}/decide`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export function fetchPotentialHistory(
  buyerId: string
): Promise<BuyerPotentialHistoryItem[]> {
  return apiFetch<BuyerPotentialHistoryItem[]>(`/buyers/${buyerId}/potential-history`);
}

export function fetchBuyerActivities(buyerId: string): Promise<BuyerActivity[]> {
  return apiFetch<BuyerActivity[]>(`/buyers/${buyerId}/activities`);
}

export function createBuyerActivity(
  buyerId: string,
  payload: {
    contact_id?: string | null;
    interaction_type: InteractionType;
    interaction_quality: InteractionQuality;
    is_unanswered_outreach?: boolean;
    summary: string;
    next_action?: { action_description: string; due_date: string } | null;
  }
): Promise<BuyerActivity> {
  return apiFetch<BuyerActivity>(`/buyers/${buyerId}/activities`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function adjustActivityQuality(
  activityId: string,
  interaction_quality: InteractionQuality,
  reason: string
): Promise<BuyerActivity> {
  return apiFetch<BuyerActivity>(`/buyer-activities/${activityId}/quality`, {
    method: "PATCH",
    body: JSON.stringify({ interaction_quality, reason }),
  });
}

export function fetchBuyerNextActions(buyerId: string): Promise<BuyerNextAction[]> {
  return apiFetch<BuyerNextAction[]>(`/buyers/${buyerId}/next-actions`);
}

export function createBuyerNextAction(
  buyerId: string,
  payload: { action_description: string; due_date: string }
): Promise<BuyerNextAction> {
  return apiFetch<BuyerNextAction>(`/buyers/${buyerId}/next-actions`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function completeNextAction(
  nextActionId: string,
  completion_result: string
): Promise<BuyerNextAction> {
  return apiFetch<BuyerNextAction>(`/next-actions/${nextActionId}/complete`, {
    method: "POST",
    body: JSON.stringify({ completion_result }),
  });
}

export function rescheduleNextAction(
  nextActionId: string,
  new_due_date: string,
  reason: string
): Promise<BuyerNextAction> {
  return apiFetch<BuyerNextAction>(`/next-actions/${nextActionId}/reschedule`, {
    method: "POST",
    body: JSON.stringify({ new_due_date, reason }),
  });
}

// ---------------- Phase 3: Microsoft 365 Outlook APIs ----------------

export function fetchOutlookStatus(): Promise<OutlookStatus> {
  return apiFetch<OutlookStatus>("/outlook/status");
}

export function triggerOutlookSyncNow(): Promise<OutlookSyncRunResult> {
  return apiFetch<OutlookSyncRunResult>("/outlook/sync-now", { method: "POST" });
}

export function fetchOutlookUnmatchedEmails(): Promise<OutlookUnmatchedEmail[]> {
  return apiFetch<OutlookUnmatchedEmail[]>("/outlook/unmatched-emails");
}

export function linkOutlookUnmatchedEmail(
  emailId: string,
  payload: {
    buyer_id: string;
    contact_id?: string | null;
    opportunity_id?: string | null;
    opportunity_ids?: string[];
    interaction_quality: InteractionQuality;
  }
): Promise<BuyerActivity> {
  return apiFetch<BuyerActivity>(`/outlook/unmatched-emails/${emailId}/link`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function ignoreOutlookUnmatchedEmail(emailId: string): Promise<void> {
  return apiFetch<void>(`/outlook/unmatched-emails/${emailId}/ignore`, {
    method: "POST",
  });
}

// ---------------- Phase 4: Duplicates, Merge & Disputes APIs ----------------

export function fetchDuplicateFlags(params?: {
  scope?: string;
  status?: string;
}): Promise<BuyerDuplicateFlag[]> {
  const qs = new URLSearchParams();
  if (params?.scope) qs.set("scope", params.scope);
  if (params?.status) qs.set("status", params.status);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetch<BuyerDuplicateFlag[]>(`/buyer-duplicates${suffix}`);
}

export function triggerDuplicateScan(): Promise<{ new_flags_created: number }> {
  return apiFetch<{ new_flags_created: number }>("/buyer-duplicates/scan", {
    method: "POST",
  });
}

export function dismissDuplicateFlag(
  flagId: string,
  note: string
): Promise<{ id: string; status: string }> {
  return apiFetch<{ id: string; status: string }>(`/buyer-duplicates/${flagId}/dismiss`, {
    method: "POST",
    body: JSON.stringify({ note }),
  });
}

export function mergeIntraDepartmentBuyers(payload: {
  target_buyer_id: string;
  source_buyer_ids: string[];
  reason: string;
}): Promise<Buyer> {
  return apiFetch<Buyer>("/buyers/merge", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchDisputes(): Promise<BuyerDispute[]> {
  return apiFetch<BuyerDispute[]>("/buyer-disputes");
}

export function createDispute(
  buyerIds: string[],
  openingNote?: string
): Promise<BuyerDispute> {
  return apiFetch<BuyerDispute>("/buyer-disputes", {
    method: "POST",
    body: JSON.stringify({
      buyer_ids: buyerIds,
      opening_note: openingNote || null,
    }),
  });
}

export function submitDisputeEvidence(
  disputeId: string,
  payload: {
    buyer_id: string;
    evidence_type: DisputeEvidenceType;
    description: string;
    attachment_url?: string | null;
  }
): Promise<BuyerDispute> {
  return apiFetch<BuyerDispute>(`/buyer-disputes/${disputeId}/evidences`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function resolveDispute(
  disputeId: string,
  winningBuyerId: string,
  resolutionReason: string
): Promise<BuyerDispute> {
  return apiFetch<BuyerDispute>(`/buyer-disputes/${disputeId}/resolve`, {
    method: "POST",
    body: JSON.stringify({
      winning_buyer_id: winningBuyerId,
      resolution_reason: resolutionReason,
    }),
  });
}

// ---------------- Phase 5: Buyer 360°, Excel Import & Export ----------------

export function fetchBuyerProfile360(buyerId: string): Promise<Buyer360Profile> {
  return apiFetch<Buyer360Profile>(`/buyers/${buyerId}/profile-360`);
}

export function exportBuyersExcelBlob(filters?: {
  country_code?: string;
  status?: string;
  department_id?: string;
}): Promise<Blob> {
  return apiDownloadBlob("/buyers/export", {
    method: "POST",
    body: JSON.stringify(filters ?? {}),
  });
}

export function downloadBuyerImportTemplateBlob(): Promise<Blob> {
  return apiDownloadBlob("/buyer-imports/template", { method: "GET" });
}

export function fetchImportJobs(): Promise<ImportJobSummary[]> {
  return apiFetch<ImportJobSummary[]>("/buyer-imports");
}

export function fetchImportJobPreview(jobId: string): Promise<ImportJobPreview> {
  return apiFetch<ImportJobPreview>(`/buyer-imports/${jobId}/preview`);
}

export function uploadBuyerImportExcel(
  file: File,
  departmentId?: string
): Promise<ImportJobPreview> {
  const form = new FormData();
  form.append("file", file);
  if (departmentId) {
    form.append("department_id", departmentId);
  }
  return apiFetch<ImportJobPreview>("/buyer-imports", {
    method: "POST",
    body: form,
  });
}

export function updateImportRowResolution(
  jobId: string,
  rowId: string,
  resolutionAction: "create_new" | "skip" | "verified_update",
  targetBuyerId?: string | null
): Promise<ImportRow> {
  return apiFetch<ImportRow>(`/buyer-imports/${jobId}/rows/${rowId}`, {
    method: "PATCH",
    body: JSON.stringify({
      resolution_action: resolutionAction,
      target_buyer_id: targetBuyerId || null,
    }),
  });
}

export function confirmBuyerImport(
  jobId: string,
  confirmationNote?: string
): Promise<ImportJobPreview> {
  return apiFetch<ImportJobPreview>(`/buyer-imports/${jobId}/confirm`, {
    method: "POST",
    body: JSON.stringify({ confirmation_note: confirmationNote || null }),
  });
}

// ---------------- Phase 6: Reports & Alerts ----------------

export function fetchReport(
  reportType: ReportType,
  params: {
    period: ReportPeriod;
    date_from?: string;
    date_to?: string;
    compare_previous?: boolean;
  }
): Promise<ReportResult> {
  const qs = new URLSearchParams();
  qs.set("period", params.period);
  if (params.date_from) qs.set("date_from", params.date_from);
  if (params.date_to) qs.set("date_to", params.date_to);
  qs.set("compare_previous", String(params.compare_previous ?? true));
  return apiFetch<ReportResult>(`/reports/${reportType}?${qs.toString()}`);
}

export function exportReportBlob(
  reportType: ReportType,
  payload: {
    file_format: "xlsx" | "pdf";
    period: ReportPeriod;
    date_from?: string;
    date_to?: string;
    compare_previous?: boolean;
  }
): Promise<Blob> {
  return apiDownloadBlob(`/reports/${reportType}/export`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchAlerts(params?: {
  status?: string;
  alert_type?: string;
}): Promise<GovernanceAlert[]> {
  const qs = new URLSearchParams();
  if (params?.status) qs.set("status", params.status);
  if (params?.alert_type) qs.set("alert_type", params.alert_type);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetch<GovernanceAlert[]>(`/alerts${suffix}`);
}

export function triggerAlertSweep(): Promise<{
  created_alerts: number;
  escalated_alerts: number;
  expired_delegation_grants: number;
}> {
  return apiFetch("/alerts/sweep", { method: "POST" });
}

export function updateAlertStatus(
  alertId: string,
  status: AlertStatus,
  resolutionReason?: string
): Promise<Record<string, unknown>> {
  return apiFetch(`/alerts/${alertId}/status`, {
    method: "PATCH",
    body: JSON.stringify({
      status,
      resolution_reason: resolutionReason || null,
    }),
  });
}
