import { apiFetch } from "@/shared/api/client";

export interface UnifiedDueAgendaItem {
  id: string;
  next_action_id: string;
  kind: "buyer" | "opportunity";
  entity_id: string;
  title: string;
  description: string;
  due_date: string;
  is_overdue: boolean;
  assigned_user_id?: string | null;
  assigned_user_name?: string | null;
  priority?: "A" | "B" | "C" | null;
}

export interface MergedMonthlyTrendItem {
  month: string;
  new_buyers: number;
  new_opportunities: number;
  estimated_profit_usd: string;
  actual_order_profit_usd: string;
}

export interface GroupCrossComparisonItem {
  group_id: string;
  group_code: string;
  group_name: string;
  department_count: number;
  total_buyers: number;
  total_opportunities: number;
  won_total: number;
  estimated_profit_usd: string;
  actual_order_profit_usd: string;
}

export interface UnifiedDashboardResponse {
  view: string;
  buyer: Record<string, unknown>;
  opportunity: Record<string, unknown>;
  due_agenda: {
    buyer_count: number;
    opportunity_count: number;
    total_count: number;
    items: UnifiedDueAgendaItem[];
  };
  cross_module: {
    merged_monthly_trend: MergedMonthlyTrendItem[];
    group_cross_comparison: GroupCrossComparisonItem[];
    buyer_open_alerts: number;
    opportunity_open_alerts: number;
    total_open_alerts: number;
    buyer_pending_approvals?: number;
    opportunity_pending_approvals?: number;
    export_order_pending_approvals?: number;
    total_pending_approvals?: number;
  };
}

export function fetchUnifiedDashboard(): Promise<UnifiedDashboardResponse> {
  return apiFetch<UnifiedDashboardResponse>("/dashboard/unified");
}
