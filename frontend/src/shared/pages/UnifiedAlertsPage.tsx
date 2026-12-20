import { Fragment, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  BellRing,
  Briefcase,
  CalendarClock,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Eye,
  GitMerge,
  History,
  RefreshCw,
  Search,
  SlidersHorizontal,
  Users,
} from "lucide-react";

import {
  fetchAlerts,
  fetchDuplicateFlags,
  triggerAlertSweep,
  updateAlertStatus,
} from "@/modules/01-buyer/api";
import { DuplicatesAndDisputesPage } from "@/modules/01-buyer/pages/DuplicatesAndDisputesPage";
import { ALERT_STATUS_LABELS, type AlertStatus } from "@/modules/01-buyer/types";
import {
  fetchOpportunityAlertHistory,
  fetchOpportunityAlerts,
  triggerOpportunityAlertSweep,
  updateOpportunityAlertStatus,
} from "@/modules/02-opportunity/api";
import {
  OPP_ALERT_STATUS_LABELS,
  OPP_ALERT_TYPE_LABELS,
  type OpportunityAlertStatus,
} from "@/modules/02-opportunity/types";
import { ApiClientError } from "@/shared/api/client";
import { fetchUnifiedDashboard } from "@/shared/api/dashboard";
import { useAuth } from "@/shared/auth/AuthContext";
import { ConfirmModal, type ConfirmModalConfig } from "@/shared/components/ConfirmModal";
import { DueAgendaPanel } from "@/shared/components/DueAgendaPanel";
import { PaginationBar, useDefaultPageSize } from "@/shared/components/PaginationBar";
import { TabBar } from "@/shared/components/TabBar";
import { useToast } from "@/shared/components/ToastProvider";
import { ROLE_LABELS, type UserRole } from "@/shared/types/api";

type AlertsTab = "all" | "todo" | "duplicates";

type UnifiedAlertStatus = AlertStatus;

interface UnifiedAlertRow {
  uid: string;
  id: string;
  source: "buyer" | "opportunity" | "duplicate_dispute";
  apiSource: "buyer" | "opportunity";
  alertType: string;
  title: string;
  message: string;
  typeLabel?: string;
  status: UnifiedAlertStatus;
  current_level: string;
  escalation_count: number;
  assigneeLabel: string | null;
  canUpdateStatus: boolean;
  entityTo: string | null;
  entityLabel: string | null;
  resolution_reason: string | null;
  created_at: string;
}

const OPEN_STATUSES = new Set<string>(["new", "accepted", "in_progress"]);
const CLOSED_STATUSES = new Set<string>(["completed", "no_action_required"]);
const DUPLICATE_DISPUTE_ALERT_TYPES = new Set<string>([
  "duplicate_intra_dept",
  "duplicate_cross_dept",
  "duplicate_master_level",
]);
const DUPLICATE_DISPUTE_TYPE_LABELS: Record<string, string> = {
  duplicate_intra_dept: "Trùng khách hàng trong phòng",
  duplicate_cross_dept: "Quan sát trùng liên phòng",
  duplicate_master_level: "Nghi trùng tầng Master Buyer",
};
const BUYER_ALERT_TYPE_LABELS: Record<string, string> = {
  next_action_overdue: "Quá hạn Next Action (KH)",
  next_action_due_soon: "Sắp đến hạn Next Action (KH)",
  buyer_unattended: "Khách hàng chưa chăm sóc",
  priority_risk: "Nguy cơ mất quyền ưu tiên",
  churn_risk: "Nguy cơ mất giao dịch",
  buyer_pending_reassignment: "Khách hàng chờ phân công lại",
};

const STATUS_BADGE_CLASSES: Record<string, string> = {
  new: "bg-red-50 text-red-700 border border-red-200/80",
  accepted: "bg-sky-50 text-sky-700 border border-sky-200/80",
  in_progress: "bg-amber-50 text-amber-800 border border-amber-200/80",
  completed: "bg-emerald-50 text-emerald-700 border border-emerald-200/80",
  no_action_required: "bg-slate-100 text-slate-600 border border-slate-200",
};

const ALERT_EVENT_LABELS: Record<string, string> = {
  created: "Phát sinh cảnh báo",
  status_changed: "Cập nhật trạng thái",
  escalated: "Chuyển cấp xử lý",
  auto_completed: "Tự động hoàn thành",
  reassigned_hr_event: "Bàn giao do biến động nhân sự",
};

function parseTab(
  raw: string | null,
  canViewDuplicates: boolean,
  showTodo: boolean
): AlertsTab {
  if (raw === "todo" && showTodo) return "todo";
  if (raw === "duplicates" && canViewDuplicates) return "duplicates";
  return "all";
}

function OppAlertHistoryPanel({ alertId }: { alertId: string }) {
  const historyQuery = useQuery({
    queryKey: ["opportunity-alert-history", alertId],
    queryFn: () => fetchOpportunityAlertHistory(alertId),
  });

  if (historyQuery.isLoading) {
    return (
      <p className="text-[11px] text-slate-500 py-1">
        Đang tải lịch sử chuyển trạng thái & chuyển cấp...
      </p>
    );
  }
  if (historyQuery.isError) {
    return (
      <p className="text-[11px] text-red-600 py-1">
        {historyQuery.error instanceof ApiClientError
          ? historyQuery.error.message
          : "Không thể tải lịch sử cảnh báo."}
      </p>
    );
  }
  const items = historyQuery.data ?? [];
  if (items.length === 0) {
    return <p className="text-[11px] text-slate-400 py-1">Chưa có lịch sử xử lý.</p>;
  }

  return (
    <div className="space-y-1.5">
      <p className="text-[11px] font-semibold text-slate-700 flex items-center gap-1">
        <History className="h-3.5 w-3.5 text-brand-600" />
        Lịch sử xử lý & chuyển cấp ({items.length})
      </p>
      <ul className="divide-y divide-slate-200/70 rounded-xl border border-slate-200 bg-white">
        {items.map((h) => {
          const fromSt = h.from_status
            ? (OPP_ALERT_STATUS_LABELS[h.from_status as OpportunityAlertStatus] ?? h.from_status)
            : null;
          const toSt = h.to_status
            ? (OPP_ALERT_STATUS_LABELS[h.to_status as OpportunityAlertStatus] ?? h.to_status)
            : null;
          const fromLvl = h.from_level
            ? (ROLE_LABELS[h.from_level as UserRole] ?? h.from_level)
            : null;
          const toLvl = h.to_level
            ? (ROLE_LABELS[h.to_level as UserRole] ?? h.to_level)
            : null;
          return (
            <li key={h.id} className="px-3 py-2 text-[11px] space-y-0.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold text-slate-800">
                  {ALERT_EVENT_LABELS[h.event_type] ?? h.event_type}
                  {fromSt && toSt && fromSt !== toSt
                    ? `: ${fromSt} → ${toSt}`
                    : toSt
                      ? `: ${toSt}`
                      : ""}
                  {fromLvl && toLvl && fromLvl !== toLvl ? ` · Cấp: ${fromLvl} → ${toLvl}` : ""}
                </span>
                <span className="text-slate-400 tabular-nums">
                  {new Date(h.acted_at).toLocaleString("vi-VN")}
                </span>
              </div>
              <p className="text-slate-600">
                Người thực hiện: <strong>{h.acted_by_name ?? "Hệ thống tự động"}</strong>
                {h.assigned_to_name ? ` · Người tiếp nhận: ${h.assigned_to_name}` : ""}
              </p>
              {h.note && <p className="text-slate-600">Ghi chú: {h.note}</p>}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

export function UnifiedAlertsPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const pageSize = useDefaultPageSize();
  const [searchParams, setSearchParams] = useSearchParams();
  const canViewDuplicates =
    user !== null &&
    (user.role === "dept_manager" ||
      user.role === "group_manager" ||
      user.role === "director" ||
      (user.role === "director_assistant" && user.active_delegations.length > 0));

  const showTodo =
    user !== null && (user.role === "sales_rep" || user.role === "dept_manager");

  const rawTabParam = searchParams.get("tab");
  const activeTab = parseTab(rawTabParam, canViewDuplicates, showTodo);

  const [statusFilter, setStatusFilter] = useState<string>("open");
  const [sourceFilter, setSourceFilter] = useState<string>(() =>
    rawTabParam === "buyer" || rawTabParam === "opportunity" ? rawTabParam : ""
  );
  const [alertTypeFilter, setAlertTypeFilter] = useState<string>("");
  const [searchText, setSearchText] = useState("");
  const [page, setPage] = useState(1);
  const [statusChoiceMap, setStatusChoiceMap] = useState<Record<string, UnifiedAlertStatus>>({});
  const [reasonMap, setReasonMap] = useState<Record<string, string>>({});
  const [expandedHistoryIds, setExpandedHistoryIds] = useState<Record<string, boolean>>({});
  const [confirmCfg, setConfirmCfg] = useState<ConfirmModalConfig | null>(null);
  const { notify: setBanner } = useToast();

  // Backward-compatible deep links (?tab=buyer or ?tab=opportunity -> filter inside "all")
  useEffect(() => {
    if (rawTabParam === "buyer" || rawTabParam === "opportunity") {
      setSourceFilter(rawTabParam);
      setAlertTypeFilter("");
      setPage(1);
    }
  }, [rawTabParam]);

  function handleTabChange(nextTab: AlertsTab) {
    setPage(1);
    const next = new URLSearchParams(searchParams);
    if (nextTab === "all") next.delete("tab");
    else next.set("tab", nextTab);
    setSearchParams(next, { replace: true });
  }

  function applyQuickSourceFilter(nextSource: "" | "buyer" | "opportunity") {
    handleTabChange("all");
    setSourceFilter(nextSource);
    setAlertTypeFilter("");
    setStatusFilter("open");
    setPage(1);
  }

  const canViewDeptThresholds =
    user?.role === "dept_manager" ||
    user?.role === "group_manager" ||
    user?.role === "director" ||
    user?.has_director_authority;

  const canSweep =
    user !== null &&
    (user.role === "dept_manager" ||
      user.role === "group_manager" ||
      user.role === "director" ||
      user.has_director_authority);

  const buyerAlertsQuery = useQuery({
    queryKey: ["alerts", user?.user_id, "assigned-to-me"],
    queryFn: () => fetchAlerts({ assigned_to_me: true }),
  });

  const oppAlertsQuery = useQuery({
    queryKey: ["opportunity-alerts", user?.user_id, "assigned-to-me"],
    queryFn: () => fetchOpportunityAlerts({ assigned_to_me: true }),
  });

  const duplicateFlagsQuery = useQuery({
    queryKey: ["buyers", "duplicates"],
    queryFn: () => fetchDuplicateFlags(),
    enabled: canViewDuplicates,
  });

  const unifiedAgendaQuery = useQuery({
    queryKey: ["dashboard", "unified", user?.user_id],
    queryFn: fetchUnifiedDashboard,
    enabled: showTodo,
    staleTime: 30_000,
  });

  const dueAgendaItems = unifiedAgendaQuery.data?.due_agenda.items ?? [];
  const dueAgendaCount = unifiedAgendaQuery.data?.due_agenda.total_count ?? dueAgendaItems.length;
  const dueAgendaOverdueCount = dueAgendaItems.filter((i) => i.is_overdue).length;

  const activeDuplicateCount = useMemo(() => {
    if (!canViewDuplicates) return 0;
    return (duplicateFlagsQuery.data ?? []).filter((f) =>
      ["open", "monitoring"].includes(f.status)
    ).length;
  }, [canViewDuplicates, duplicateFlagsQuery.data]);

  const canSelectNoActionRequired = user !== null && user.role !== "sales_rep";
  const allowedStatusOptions = (
    Object.entries(ALERT_STATUS_LABELS) as [AlertStatus, string][]
  ).filter(([k]) => canSelectNoActionRequired || k !== "no_action_required");

  const sweepAllMutation = useMutation({
    mutationFn: async () => {
      const [buyerRes, oppRes] = await Promise.all([
        triggerAlertSweep(),
        triggerOpportunityAlertSweep(),
      ]);
      return { buyerRes, oppRes };
    },
    onSuccess: ({ buyerRes, oppRes }) => {
      const created = buyerRes.created_alerts + oppRes.created_alerts;
      const escalated = buyerRes.escalated_alerts + oppRes.escalated_alerts;
      setBanner({
        type: "ok",
        text: `Đã quét toàn bộ cảnh báo: ${created} cảnh báo mới, ${escalated} cảnh báo chuyển cấp (KH: ${buyerRes.created_alerts} mới · Cơ hội: ${oppRes.created_alerts} mới).`,
      });
      void queryClient.invalidateQueries({ queryKey: ["alerts"] });
      void queryClient.invalidateQueries({ queryKey: ["opportunity-alerts"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard", "unified"] });
    },
    onError: (err) =>
      setBanner({
        type: "err",
        text: err instanceof ApiClientError ? err.message : "Quét cảnh báo thất bại.",
      }),
  });

  const updateAlertMutation = useMutation({
    mutationFn: async (p: {
      source: "buyer" | "opportunity";
      id: string;
      status: UnifiedAlertStatus;
      reason?: string;
    }) => {
      if (p.source === "buyer") {
        await updateAlertStatus(p.id, p.status, p.reason);
      } else {
        await updateOpportunityAlertStatus(
          p.id,
          p.status as OpportunityAlertStatus,
          p.reason
        );
      }
    },
    onSuccess: (_data, vars) => {
      setBanner({ type: "ok", text: "Đã cập nhật trạng thái xử lý cảnh báo." });
      void queryClient.invalidateQueries({ queryKey: ["alerts"] });
      void queryClient.invalidateQueries({ queryKey: ["opportunity-alerts"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard", "unified"] });
      if (vars.source === "opportunity") {
        void queryClient.invalidateQueries({
          queryKey: ["opportunity-alert-history", vars.id],
        });
      }
    },
    onError: (err) =>
      setBanner({
        type: "err",
        text: err instanceof ApiClientError ? err.message : "Cập nhật cảnh báo thất bại.",
      }),
  });

  const buyerRows = useMemo<UnifiedAlertRow[]>(
    () =>
      (buyerAlertsQuery.data ?? []).map((a) => {
        const isDupOrDispute = DUPLICATE_DISPUTE_ALERT_TYPES.has(a.alert_type);
        return {
          uid: `buyer-${a.id}`,
          id: a.id,
          source: isDupOrDispute ? "duplicate_dispute" : "buyer",
          apiSource: "buyer",
          alertType: a.alert_type,
          title: a.title,
          message: a.message,
          typeLabel: isDupOrDispute
            ? (DUPLICATE_DISPUTE_TYPE_LABELS[a.alert_type] ?? "Trùng lặp Khách hàng")
            : (BUYER_ALERT_TYPE_LABELS[a.alert_type] ?? a.alert_type),
          status: a.status,
          current_level: a.current_level,
          escalation_count: a.escalation_count,
          assigneeLabel: a.assigned_to_name ?? a.assigned_to_user_id,
          canUpdateStatus: Boolean(a.can_update_status) && !CLOSED_STATUSES.has(a.status),
          entityTo:
            a.alert_type === "duplicate_master_level"
              ? "/buyers/masters?tab=directory"
              : isDupOrDispute
                ? "/alerts?tab=duplicates"
                : a.buyer_id
                  ? `/buyers/${a.buyer_id}`
                  : null,
          entityLabel:
            a.alert_type === "duplicate_master_level"
              ? "Mở quản trị & hợp nhất Master Buyer"
              : isDupOrDispute
                ? "Mở xử lý tại Trùng lặp Khách hàng"
                : a.buyer_id
                  ? `${a.buyer_code ? `${a.buyer_code} · ` : ""}${a.buyer_display_name ?? a.buyer_id}`
                  : null,
          resolution_reason: a.resolution_reason,
          created_at: a.created_at,
        };
      }),
    [buyerAlertsQuery.data]
  );

  const oppRows = useMemo<UnifiedAlertRow[]>(
    () =>
      (oppAlertsQuery.data ?? []).map((al) => ({
        uid: `opp-${al.id}`,
        id: al.id,
        source: "opportunity",
        apiSource: "opportunity",
        alertType: al.alert_type,
        title: al.title,
        message: al.message,
        typeLabel: OPP_ALERT_TYPE_LABELS[al.alert_type] ?? al.alert_type,
        status: al.status as UnifiedAlertStatus,
        current_level: al.current_level,
        escalation_count: al.escalation_count,
        assigneeLabel: al.assigned_to_name ?? null,
        canUpdateStatus: Boolean(al.can_update_status) && !CLOSED_STATUSES.has(al.status),
        entityTo: al.opportunity_id ? `/opportunities/${al.opportunity_id}` : null,
        entityLabel: al.opportunity_id ? "Mở chi tiết Cơ hội" : null,
        resolution_reason: al.resolution_reason,
        created_at: al.created_at,
      })),
    [oppAlertsQuery.data]
  );

  const allMerged = useMemo(
    () =>
      [...buyerRows, ...oppRows].sort(
        (a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
      ),
    [buyerRows, oppRows]
  );

  const buyerGeneralOpenCount = allMerged.filter(
    (r) => r.source === "buyer" && OPEN_STATUSES.has(r.status)
  ).length;
  const dupDisputeAlertOpenCount = allMerged.filter(
    (r) => r.source === "duplicate_dispute" && OPEN_STATUSES.has(r.status)
  ).length;
  const oppOpenCount = allMerged.filter(
    (r) => r.source === "opportunity" && OPEN_STATUSES.has(r.status)
  ).length;
  const totalOpenCount = buyerGeneralOpenCount + dupDisputeAlertOpenCount + oppOpenCount;
  const closedCount = allMerged.length - totalOpenCount;

  const alertTypeOptions = useMemo(() => {
    const entries: Array<[string, string]> = [];
    if (!sourceFilter || sourceFilter === "buyer") {
      entries.push(...Object.entries(BUYER_ALERT_TYPE_LABELS));
    }
    if (!sourceFilter || sourceFilter === "opportunity") {
      entries.push(...Object.entries(OPP_ALERT_TYPE_LABELS));
    }
    if (canViewDuplicates && (!sourceFilter || sourceFilter === "duplicate_dispute")) {
      entries.push(...Object.entries(DUPLICATE_DISPUTE_TYPE_LABELS));
    }
    return entries;
  }, [sourceFilter, canViewDuplicates]);

  const filteredAll = useMemo(() => {
    const q = searchText.trim().toLowerCase();
    return allMerged.filter((row) => {
      if (sourceFilter && row.source !== sourceFilter) return false;
      if (alertTypeFilter && row.alertType !== alertTypeFilter) return false;
      if (statusFilter === "open" && !OPEN_STATUSES.has(row.status)) return false;
      if (statusFilter && statusFilter !== "open" && row.status !== statusFilter) return false;
      if (q) {
        const hay = `${row.title} ${row.message} ${row.entityLabel ?? ""} ${row.typeLabel ?? ""} ${row.assigneeLabel ?? ""}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [allMerged, sourceFilter, alertTypeFilter, statusFilter, searchText]);

  const totalPages = Math.max(1, Math.ceil(filteredAll.length / pageSize));
  const safePage = Math.min(page, totalPages);
  const pagedAll = filteredAll.slice((safePage - 1) * pageSize, safePage * pageSize);

  const isLoadingAll = buyerAlertsQuery.isLoading || oppAlertsQuery.isLoading;
  const hasErrorAll = buyerAlertsQuery.isError && oppAlertsQuery.isError;

  function promptUpdate(row: UnifiedAlertRow) {
    const chosenStatus = statusChoiceMap[row.uid] ?? row.status;
    const reason = (reasonMap[row.uid] ?? "").trim();
    if (chosenStatus === "no_action_required" && !reason) {
      setBanner({
        type: "err",
        text: "Bắt buộc nhập lý do khi chọn trạng thái Không cần xử lý.",
      });
      return;
    }
    setConfirmCfg({
      title: "Xác nhận cập nhật trạng thái cảnh báo",
      variant: chosenStatus === "no_action_required" ? "warning" : "primary",
      confirmLabel: "Cập nhật",
      details: [
        {
          label: "Phân hệ",
          value:
            row.source === "duplicate_dispute"
              ? "Trùng lặp Khách hàng"
              : row.source === "buyer"
                ? "Khách hàng (Buyer)"
                : "Cơ hội kinh doanh",
        },
        { label: "Cảnh báo", value: row.title },
        { label: "Trạng thái mới", value: ALERT_STATUS_LABELS[chosenStatus] },
        { label: "Ghi chú / Lý do", value: reason || "—" },
      ],
      onConfirm: () =>
        updateAlertMutation.mutateAsync({
          source: row.apiSource,
          id: row.id,
          status: chosenStatus,
          reason: reason || undefined,
        }),
    });
  }

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2.5">
        <div>
          <h1 className="text-lg sm:text-xl font-bold text-slate-900 flex items-center gap-2">
            <BellRing className="h-5 w-5 text-brand-600 shrink-0" />
            Trung tâm Cảnh báo & Chuyển cấp
          </h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Tập trung toàn bộ cảnh báo Khách hàng & Cơ hội · Quy trình 4 cấp (Nhân viên → Trưởng phòng → Trưởng nhóm → Giám đốc), không tự đổi người phụ trách
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 shrink-0">
          {canViewDeptThresholds && (
            <Link
              to="/admin/dept-thresholds"
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 px-3 py-1.5 text-xs font-medium shadow-2xs"
            >
              <SlidersHorizontal className="h-3.5 w-3.5" />
              Ngưỡng cảnh báo cấp phòng
            </Link>
          )}
          {canSweep && (
            <button
              type="button"
              disabled={sweepAllMutation.isPending}
              onClick={() => sweepAllMutation.mutate()}
              className="inline-flex items-center gap-1.5 rounded-xl bg-brand-600 hover:bg-brand-700 disabled:opacity-60 text-white px-3.5 py-1.5 text-xs font-semibold shadow-sm"
            >
              <RefreshCw
                className={`h-3.5 w-3.5 ${sweepAllMutation.isPending ? "animate-spin" : ""}`}
              />
              Quét tất cả cảnh báo
            </button>
          )}
        </div>
      </div>

      {/* Bento Summary Strip */}
      <div
        className={`grid grid-cols-2 gap-3 ${
          showTodo && canViewDuplicates ? "md:grid-cols-3 lg:grid-cols-5" : "lg:grid-cols-4"
        }`}
      >
        <button
          type="button"
          onClick={() => applyQuickSourceFilter("")}
          className={`bento-card-interactive p-3.5 text-left flex items-center justify-between gap-2 ${
            activeTab === "all" && sourceFilter === "" ? "ring-2 ring-brand-500/35 border-brand-300" : ""
          }`}
        >
          <div>
            <p className="text-[11px] font-medium text-slate-500">Cảnh báo cần xử lý (mở)</p>
            <p
              className={`text-xl font-bold tabular-nums mt-0.5 ${
                totalOpenCount > 0 ? "text-red-600" : "text-slate-900"
              }`}
            >
              {totalOpenCount}
            </p>
          </div>
          <span
            className={`p-2 rounded-xl ${
              totalOpenCount > 0 ? "bg-red-50 text-red-600" : "bg-slate-100 text-slate-400"
            }`}
          >
            <AlertTriangle className="h-4 w-4" />
          </span>
        </button>

        {showTodo && (
          <button
            type="button"
            onClick={() => handleTabChange("todo")}
            className={`bento-card-interactive p-3.5 text-left flex items-center justify-between gap-2 ${
              activeTab === "todo" ? "ring-2 ring-brand-500/35 border-brand-300" : ""
            }`}
          >
            <div>
              <p className="text-[11px] font-medium text-slate-500">Việc hôm nay & Quá hạn</p>
              <p
                className={`text-xl font-bold tabular-nums mt-0.5 ${
                  dueAgendaOverdueCount > 0 ? "text-red-600" : "text-brand-700"
                }`}
              >
                {dueAgendaCount}
              </p>
            </div>
            <span
              className={`p-2 rounded-xl ${
                dueAgendaOverdueCount > 0
                  ? "bg-red-50 text-red-600"
                  : "bg-sky-50 text-sky-600"
              }`}
            >
              <CalendarClock className="h-4 w-4" />
            </span>
          </button>
        )}

        <button
          type="button"
          onClick={() => applyQuickSourceFilter("buyer")}
          className={`bento-card-interactive p-3.5 text-left flex items-center justify-between gap-2 ${
            activeTab === "all" && sourceFilter === "buyer"
              ? "ring-2 ring-brand-500/35 border-brand-300"
              : ""
          }`}
        >
          <div>
            <p className="text-[11px] font-medium text-slate-500">Cảnh báo Khách hàng (mở)</p>
            <p className="text-xl font-bold text-brand-700 tabular-nums mt-0.5">
              {buyerGeneralOpenCount}
            </p>
          </div>
          <span className="p-2 rounded-xl bg-brand-50 text-brand-600">
            <Users className="h-4 w-4" />
          </span>
        </button>

        <button
          type="button"
          onClick={() => applyQuickSourceFilter("opportunity")}
          className={`bento-card-interactive p-3.5 text-left flex items-center justify-between gap-2 ${
            activeTab === "all" && sourceFilter === "opportunity"
              ? "ring-2 ring-indigo-500/35 border-indigo-300"
              : ""
          }`}
        >
          <div>
            <p className="text-[11px] font-medium text-slate-500">Cảnh báo Cơ hội (mở)</p>
            <p className="text-xl font-bold text-indigo-700 tabular-nums mt-0.5">
              {oppOpenCount}
            </p>
          </div>
          <span className="p-2 rounded-xl bg-indigo-50 text-indigo-600">
            <Briefcase className="h-4 w-4" />
          </span>
        </button>

        {canViewDuplicates ? (
          <button
            type="button"
            onClick={() => handleTabChange("duplicates")}
            className={`bento-card-interactive p-3.5 text-left flex items-center justify-between gap-2 ${
              activeTab === "duplicates" ? "ring-2 ring-violet-500/35 border-violet-300" : ""
            }`}
          >
            <div>
              <p className="text-[11px] font-medium text-slate-500">Trùng lặp Khách hàng (mở)</p>
              <p className="text-xl font-bold text-violet-700 tabular-nums mt-0.5">
                {dupDisputeAlertOpenCount}
              </p>
            </div>
            <span className="p-2 rounded-xl bg-violet-50 text-violet-600">
              <GitMerge className="h-4 w-4" />
            </span>
          </button>
        ) : !showTodo ? (
          <button
            type="button"
            onClick={() => {
              handleTabChange("all");
              setStatusFilter("completed");
            }}
            className="bento-card-interactive p-3.5 text-left flex items-center justify-between gap-2"
          >
            <div>
              <p className="text-[11px] font-medium text-slate-500">Đã xử lý / Đóng</p>
              <p className="text-xl font-bold text-emerald-700 tabular-nums mt-0.5">
                {closedCount}
              </p>
            </div>
            <span className="p-2 rounded-xl bg-emerald-50 text-emerald-600">
              <CheckCircle2 className="h-4 w-4" />
            </span>
          </button>
        ) : null}
      </div>

      {/* Unified Minimal Tabs (only truly distinct workspaces) */}
      <TabBar
        variant="primary"
        activeId={activeTab}
        onChange={handleTabChange}
        items={[
          { id: "all", label: "Tất cả cảnh báo", icon: BellRing, count: totalOpenCount },
          ...(showTodo
            ? [
                {
                  id: "todo" as const,
                  label: "Việc hôm nay & Quá hạn",
                  icon: CalendarClock,
                  count: dueAgendaCount,
                },
              ]
            : []),
          ...(canViewDuplicates
            ? [
                {
                  id: "duplicates" as const,
                  label: "Trùng lặp Khách hàng",
                  icon: GitMerge,
                  count: activeDuplicateCount,
                },
              ]
            : []),
        ]}
      />

      {/* TAB 1: Unified All-Module Alerts Feed (strictly alerts assigned to current user) */}
      {activeTab === "all" && (
        <div className="space-y-3">
          <div className="bento-card p-3 flex flex-wrap items-center gap-2">
            <div className="relative flex-1 min-w-[200px]">
              <Search className="h-3.5 w-3.5 text-slate-400 absolute left-3 top-2.5" />
              <input
                type="text"
                value={searchText}
                onChange={(e) => {
                  setSearchText(e.target.value);
                  setPage(1);
                }}
                placeholder="Tìm theo tiêu đề, nội dung cảnh báo, mã khách hàng..."
                className="w-full rounded-xl border border-slate-200 bg-[#F8FAFF] focus:bg-white pl-9 pr-3 py-1.5 text-xs focus:outline-none focus:ring-2 focus:ring-brand-500/30"
              />
            </div>
            <select
              aria-label="Lọc theo nhóm nguồn cảnh báo"
              value={sourceFilter}
              onChange={(e) => {
                setSourceFilter(e.target.value);
                setAlertTypeFilter("");
                setPage(1);
              }}
              className="rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs"
            >
              <option value="">Tất cả phân hệ</option>
              <option value="buyer">Khách hàng (Buyer)</option>
              <option value="opportunity">Cơ hội kinh doanh</option>
              {canViewDuplicates && (
                <option value="duplicate_dispute">Trùng lặp Khách hàng</option>
              )}
            </select>
            <select
              aria-label="Lọc theo loại cảnh báo"
              value={alertTypeFilter}
              onChange={(e) => {
                setAlertTypeFilter(e.target.value);
                setPage(1);
              }}
              className="rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs"
            >
              <option value="">Tất cả loại cảnh báo</option>
              {alertTypeOptions.map(([k, label]) => (
                <option key={k} value={k}>
                  {label}
                </option>
              ))}
            </select>
            <select
              aria-label="Lọc theo trạng thái cảnh báo"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
              className="rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs"
            >
              <option value="open">Đang mở (chưa xử lý xong)</option>
              <option value="">Tất cả trạng thái</option>
              {(Object.entries(ALERT_STATUS_LABELS) as [AlertStatus, string][]).map(
                ([k, label]) => (
                  <option key={k} value={k}>
                    {label}
                  </option>
                )
              )}
            </select>
          </div>

          {hasErrorAll ? (
            <div className="rounded-2xl bg-red-50 border border-red-200 p-6 text-center text-sm text-red-700">
              Không thể tải danh sách cảnh báo trong phạm vi hiện tại.
            </div>
          ) : isLoadingAll ? (
            <div className="bento-card p-8 text-center text-sm text-slate-500">
              Đang tải toàn bộ cảnh báo...
            </div>
          ) : filteredAll.length === 0 ? (
            <div className="bento-card p-8 text-center space-y-1.5">
              <CheckCircle2 className="h-8 w-8 text-emerald-500 mx-auto" />
              <p className="text-sm font-semibold text-slate-800">
                Không có cảnh báo nào cần xử lý
              </p>
              <p className="text-xs text-slate-500">
                Mọi cảnh báo thuộc thẩm quyền của bạn đều đã được xử lý hoặc chưa phát sinh.
              </p>
            </div>
          ) : (
            <>
              {/* Desktop Unified Table */}
              <div className="hidden md:block bento-card overflow-hidden">
                <div className="overflow-x-auto">
                  <table className="w-full text-xs text-left">
                    <thead className="crm-thead">
                      <tr>
                        <th className="px-3.5 py-2 whitespace-nowrap">Phân hệ & Cấp</th>
                        <th className="px-3.5 py-2">Nội dung cảnh báo</th>
                        <th className="px-3.5 py-2 whitespace-nowrap">Trạng thái</th>
                        <th className="px-3.5 py-2 whitespace-nowrap">Cập nhật xử lý</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {pagedAll.map((row) => {
                        const chosenStatus = statusChoiceMap[row.uid] ?? row.status;
                        const isExpanded = Boolean(expandedHistoryIds[row.uid]);
                        return (
                          <Fragment key={row.uid}>
                            <tr className="align-top">
                              <td className="px-3.5 py-2.5 whitespace-nowrap space-y-1">
                                <span
                                  className={`inline-block rounded-full px-2 py-0.5 text-[10px] font-bold ${
                                    row.source === "duplicate_dispute"
                                      ? "bg-violet-50 text-violet-700"
                                      : row.source === "buyer"
                                        ? "bg-brand-50 text-brand-700"
                                        : "bg-indigo-50 text-indigo-700"
                                  }`}
                                >
                                  {row.source === "duplicate_dispute"
                                    ? "Trùng lặp"
                                    : row.source === "buyer"
                                      ? "Khách hàng"
                                      : "Cơ hội"}
                                </span>
                                <div className="flex flex-wrap items-center gap-1">
                                  <span className="inline-block rounded-full bg-amber-100 text-amber-900 px-2 py-0.5 text-[10px] font-semibold">
                                    {ROLE_LABELS[row.current_level as UserRole] ??
                                      row.current_level}
                                  </span>
                                  {row.escalation_count > 0 && (
                                    <span
                                      title={`Cảnh báo đã tự động chuyển cấp ${row.escalation_count} lần do quá hạn ở cấp trước`}
                                      className="inline-block rounded-full bg-red-100 text-red-700 px-2 py-0.5 text-[10px] font-semibold"
                                    >
                                      Chuyển cấp lần {row.escalation_count}
                                    </span>
                                  )}
                                </div>
                                <p className="text-[10px] text-slate-400 tabular-nums">
                                  {new Date(row.created_at).toLocaleString("vi-VN")}
                                </p>
                              </td>

                              <td className="px-3.5 py-2.5 max-w-[380px]">
                                {row.typeLabel && (
                                  <span className="inline-block rounded bg-slate-100 text-slate-700 px-1.5 py-0.5 text-[10px] font-semibold mb-1">
                                    {row.typeLabel}
                                  </span>
                                )}
                                <p className="font-semibold text-slate-900 break-words">
                                  {row.title}
                                </p>
                                <p className="text-[11px] text-slate-600 break-words mt-0.5">
                                  {row.message}
                                </p>
                                <div className="flex flex-wrap items-center gap-3 mt-1">
                                  {row.entityTo && row.entityLabel && (
                                    <Link
                                      to={row.entityTo}
                                      className="text-[11px] font-semibold text-brand-700 hover:underline"
                                    >
                                      {row.entityLabel} →
                                    </Link>
                                  )}
                                  {row.assigneeLabel && (
                                    <span className="text-[11px] text-slate-500">
                                      Người nhận: <strong>{row.assigneeLabel}</strong>
                                    </span>
                                  )}
                                  {row.source === "opportunity" && (
                                    <button
                                      type="button"
                                      onClick={() =>
                                        setExpandedHistoryIds((prev) => ({
                                          ...prev,
                                          [row.uid]: !prev[row.uid],
                                        }))
                                      }
                                      className="inline-flex items-center gap-1 text-[11px] text-slate-600 hover:text-brand-700 font-medium"
                                    >
                                      <History className="h-3 w-3" />
                                      {isExpanded ? "Ẩn lịch sử" : "Lịch sử"}
                                      {isExpanded ? (
                                        <ChevronUp className="h-3 w-3" />
                                      ) : (
                                        <ChevronDown className="h-3 w-3" />
                                      )}
                                    </button>
                                  )}
                                </div>
                              </td>

                              <td className="px-3.5 py-2.5 whitespace-nowrap">
                                <span
                                  className={`inline-block rounded-full px-2.5 py-0.5 text-[10px] font-semibold ${
                                    STATUS_BADGE_CLASSES[row.status] ?? "bg-slate-100 text-slate-700"
                                  }`}
                                >
                                  {ALERT_STATUS_LABELS[row.status] ?? row.status}
                                </span>
                                {row.resolution_reason && (
                                  <p
                                    className="text-[11px] text-slate-500 mt-1 max-w-[160px] truncate"
                                    title={row.resolution_reason}
                                  >
                                    Lý do: {row.resolution_reason}
                                  </p>
                                )}
                              </td>

                              <td className="px-3.5 py-2.5 whitespace-nowrap">
                                {row.canUpdateStatus ? (
                                  <div className="flex items-center gap-1.5">
                                    <select
                                      aria-label="Chọn trạng thái mới"
                                      value={chosenStatus}
                                      onChange={(e) =>
                                        setStatusChoiceMap((p) => ({
                                          ...p,
                                          [row.uid]: e.target.value as UnifiedAlertStatus,
                                        }))
                                      }
                                      className="min-w-[135px] rounded-lg border border-slate-200 px-2 py-1 text-[11px] bg-white"
                                    >
                                      {allowedStatusOptions.map(([k, label]) => (
                                        <option key={k} value={k}>
                                          {label}
                                        </option>
                                      ))}
                                    </select>
                                    <input
                                      value={reasonMap[row.uid] ?? ""}
                                      onChange={(e) =>
                                        setReasonMap((p) => ({
                                          ...p,
                                          [row.uid]: e.target.value,
                                        }))
                                      }
                                      placeholder={
                                        chosenStatus === "no_action_required"
                                          ? "Lý do *"
                                          : "Ghi chú..."
                                      }
                                      className="w-36 rounded-lg border border-slate-200 px-2 py-1 text-[11px]"
                                    />
                                    <button
                                      type="button"
                                      disabled={updateAlertMutation.isPending}
                                      onClick={() => promptUpdate(row)}
                                      className="rounded-lg bg-brand-600 hover:bg-brand-700 text-white px-2.5 py-1 text-[11px] font-semibold"
                                    >
                                      Lưu
                                    </button>
                                  </div>
                                ) : CLOSED_STATUSES.has(row.status) ? (
                                  <span className="inline-flex items-center gap-1 rounded-lg bg-slate-100 px-2.5 py-1 text-[11px] font-medium text-slate-600">
                                    Đã đóng (khóa chỉnh sửa)
                                  </span>
                                ) : (
                                  <div className="rounded-xl bg-slate-50 border border-slate-200/80 px-3 py-1.5 space-y-0.5 max-w-[240px]">
                                    <p className="inline-flex items-center gap-1 text-[11px] font-semibold text-slate-600">
                                      <Eye className="h-3.5 w-3.5 text-slate-400 shrink-0" />
                                      Giám sát (chỉ xem)
                                    </p>
                                    <p className="text-[10px] text-slate-500 whitespace-normal leading-snug">
                                      Thuộc cấp:{" "}
                                      <strong>
                                        {ROLE_LABELS[row.current_level as UserRole] ??
                                          row.current_level}
                                      </strong>
                                      {row.assigneeLabel ? ` · ${row.assigneeLabel}` : ""}
                                    </p>
                                  </div>
                                )}
                              </td>
                            </tr>
                            {row.source === "opportunity" && isExpanded && (
                              <tr className="bg-slate-50/70">
                                <td colSpan={4} className="px-4 py-3">
                                  <OppAlertHistoryPanel alertId={row.id} />
                                </td>
                              </tr>
                            )}
                          </Fragment>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
                <div className="px-3.5 pb-2.5 bg-white">
                  <PaginationBar
                    page={safePage}
                    totalPages={totalPages}
                    totalItems={filteredAll.length}
                    pageSize={pageSize}
                    itemLabel="cảnh báo"
                    onPageChange={setPage}
                  />
                </div>
              </div>

              {/* Mobile Unified Cards */}
              <div className="md:hidden space-y-3">
                {pagedAll.map((row) => {
                  const chosenStatus = statusChoiceMap[row.uid] ?? row.status;
                  return (
                    <div key={row.uid} className="bento-card p-4 space-y-2.5 text-xs">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span
                            className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                              row.source === "duplicate_dispute"
                                ? "bg-violet-50 text-violet-700"
                                : row.source === "buyer"
                                  ? "bg-brand-50 text-brand-700"
                                  : "bg-indigo-50 text-indigo-700"
                            }`}
                          >
                            {row.source === "duplicate_dispute"
                              ? "Trùng lặp"
                              : row.source === "buyer"
                                ? "Khách hàng"
                                : "Cơ hội"}
                          </span>
                          <span className="rounded-full bg-amber-100 text-amber-900 px-2 py-0.5 text-[10px] font-semibold">
                            {ROLE_LABELS[row.current_level as UserRole] ?? row.current_level}
                          </span>
                          {row.escalation_count > 0 && (
                            <span className="rounded-full bg-red-100 text-red-700 px-2 py-0.5 text-[10px] font-semibold">
                              Chuyển cấp lần {row.escalation_count}
                            </span>
                          )}
                          <span
                            className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                              STATUS_BADGE_CLASSES[row.status] ?? "bg-slate-100 text-slate-700"
                            }`}
                          >
                            {ALERT_STATUS_LABELS[row.status] ?? row.status}
                          </span>
                        </div>
                        <span className="text-[11px] text-slate-400 tabular-nums">
                          {new Date(row.created_at).toLocaleDateString("vi-VN")}
                        </span>
                      </div>

                      <div>
                        <p className="font-semibold text-sm text-slate-900">{row.title}</p>
                        <p className="text-slate-600 mt-0.5">{row.message}</p>
                        {row.entityTo && row.entityLabel && (
                          <Link
                            to={row.entityTo}
                            className="inline-block mt-1 font-semibold text-brand-700 hover:underline"
                          >
                            {row.entityLabel} →
                          </Link>
                        )}
                      </div>

                      {row.canUpdateStatus ? (
                        <div className="flex flex-col gap-2 pt-2 border-t border-slate-100">
                          <select
                            value={chosenStatus}
                            onChange={(e) =>
                              setStatusChoiceMap((p) => ({
                                ...p,
                                [row.uid]: e.target.value as UnifiedAlertStatus,
                              }))
                            }
                            className="rounded-xl border border-slate-200 px-2.5 py-2 text-xs bg-white"
                          >
                            {allowedStatusOptions.map(([k, label]) => (
                              <option key={k} value={k}>
                                {label}
                              </option>
                            ))}
                          </select>
                          <input
                            value={reasonMap[row.uid] ?? ""}
                            onChange={(e) =>
                              setReasonMap((p) => ({ ...p, [row.uid]: e.target.value }))
                            }
                            placeholder={
                              chosenStatus === "no_action_required"
                                ? "Bắt buộc ghi lý do *"
                                : "Ghi chú kết quả xử lý..."
                            }
                            className="rounded-xl border border-slate-200 px-3 py-2 text-xs"
                          />
                          <button
                            type="button"
                            disabled={updateAlertMutation.isPending}
                            onClick={() => promptUpdate(row)}
                            className="min-h-[40px] rounded-xl bg-brand-600 text-white px-3.5 py-2 text-xs font-semibold"
                          >
                            Cập nhật trạng thái
                          </button>
                        </div>
                      ) : CLOSED_STATUSES.has(row.status) ? (
                        <div className="rounded-xl bg-slate-50 border border-slate-200/80 px-3 py-2 text-[11px] text-slate-500">
                          Cảnh báo đã đóng (khóa chỉnh sửa).
                        </div>
                      ) : (
                        <div className="rounded-xl bg-slate-50 border border-slate-200/80 px-3 py-2 flex items-center gap-2 text-[11px] text-slate-600">
                          <Eye className="h-3.5 w-3.5 text-slate-400 shrink-0" />
                          <span>
                            Chế độ giám sát (chỉ xem) · Thuộc cấp{" "}
                            <strong>
                              {ROLE_LABELS[row.current_level as UserRole] ?? row.current_level}
                            </strong>
                            {row.assigneeLabel ? ` (${row.assigneeLabel})` : ""}
                          </span>
                        </div>
                      )}
                    </div>
                  );
                })}
                <PaginationBar
                  page={safePage}
                  totalPages={totalPages}
                  totalItems={filteredAll.length}
                  pageSize={pageSize}
                  itemLabel="cảnh báo"
                  onPageChange={setPage}
                />
              </div>
            </>
          )}
        </div>
      )}

      {/* TAB 2 (Operational roles): Today & Overdue Next Actions */}
      {activeTab === "todo" && showTodo && (
        <DueAgendaPanel
          items={dueAgendaItems}
          isLoading={unifiedAgendaQuery.isLoading}
          isError={unifiedAgendaQuery.isError}
          showAssignee={user?.role === "dept_manager"}
        />
      )}

      {/* TAB 3: Duplicates & Disputes (Management roles only — hidden from sales_rep) */}
      {activeTab === "duplicates" && canViewDuplicates && (
        <DuplicatesAndDisputesPage embedded />
      )}

      <ConfirmModal config={confirmCfg} onClose={() => setConfirmCfg(null)} />
    </div>
  );
}
