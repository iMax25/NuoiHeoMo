import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, Navigate, useParams } from "react-router-dom";
import {
  AlertTriangle,
  ArrowLeft,
  Clock,
  Coins,
  FileText,
  Layers,
  PackageCheck,
  PauseCircle,
  ShieldAlert,
  Swords,
  UserCheck,
  X,
} from "lucide-react";

import { fetchDepartmentAssignees } from "@/modules/01-buyer/api";
import {
  addCompetitor,
  createPriorityProposal,
  createStageRequest,
  fetchCompanyBankAccounts,
  fetchExportOrders,
  fetchOpportunity,
  fetchOpportunityOrderLinks,
  fetchStageHistory,
  linkOrderToOpportunity,
  reassignOpportunity,
  updateOpportunity,
  updateStageDirect,
} from "@/modules/02-opportunity/api";
import { OpportunityProfitTab } from "@/modules/02-opportunity/components/OpportunityProfitTab";
import { OpportunityQuotationsTab } from "@/modules/02-opportunity/components/OpportunityQuotationsTab";
import { OpportunityTimelineTab } from "@/modules/02-opportunity/components/OpportunityTimelineTab";
import {
  ACTIVE_PIPELINE_STAGES,
  DATA_COMPLETENESS_LABELS,
  OPPORTUNITY_STAGES_ORDER,
  OPPORTUNITY_STAGE_BADGE_CLASSES,
  OPPORTUNITY_STAGE_LABELS,
  OPPORTUNITY_STAGE_SHORT_LABELS,
  PRIORITY_BADGE_CLASSES,
  STAGE_REQUEST_KIND_LABELS,
  WON_TYPE_LABELS,
  type OpportunityPriority,
  type OpportunityStage,
  type StageRequestKind,
} from "@/modules/02-opportunity/types";
import { ApiClientError } from "@/shared/api/client";
import { useAuth } from "@/shared/auth/AuthContext";
import { TabBar } from "@/shared/components/TabBar";
import { formatNumberVi } from "@/shared/utils/format";

type DetailTab = "overview" | "profit" | "quotations" | "timeline" | "competitors" | "orders";

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export function OpportunityDetailPage() {
  const { oppId } = useParams<{ oppId: string }>();
  const isValidOppId = Boolean(oppId && UUID_RE.test(oppId));
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<DetailTab>("overview");
  const [banner, setBanner] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  // Direct stage change (1-5)
  const [directStage, setDirectStage] = useState<OpportunityStage>("inquiry_rfq_received");
  const [directStageReason, setDirectStageReason] = useState("");

  // Stage request (Won full deposit, Director Override, Lost, Restore Lost, On Hold, Resume)
  const [reqKind, setReqKind] = useState<StageRequestKind>("won_full_deposit");
  const [reqReason, setReqReason] = useState("");
  const [reqTargetStage, setReqTargetStage] = useState<OpportunityStage>("negotiation");
  const [depDue, setDepDue] = useState("");
  const [depRec, setDepRec] = useState("");
  const [depCurr, setDepCurr] = useState("USD");
  const [depDate, setDepDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [depAccId, setDepAccId] = useState("");
  const [overrideReason, setOverrideReason] = useState("");
  const [holdReviewDate, setHoldReviewDate] = useState("");

  // Priority proposal
  const [propPriority, setPropPriority] = useState<OpportunityPriority>("A");
  const [propPriorityReason, setPropPriorityReason] = useState("");

  // Reassign (Dept Mgr)
  const [newOwnerId, setNewOwnerId] = useState("");
  const [reassignReason, setReassignReason] = useState("");

  // Commercial info update
  const [editOpen, setEditOpen] = useState(false);
  const [editDestPort, setEditDestPort] = useState("");
  const [editIncoterms, setEditIncoterms] = useState("");
  const [editPaymentTerms, setEditPaymentTerms] = useState("");
  const [editNoNaReason, setEditNoNaReason] = useState("");

  // Competitor form
  const [compName, setCompName] = useState("");
  const [compCountry, setCompCountry] = useState("");
  const [compPrice, setCompPrice] = useState("");
  const [compAdv, setCompAdv] = useState("");
  const [compWhy, setCompWhy] = useState("");

  // Order Link form
  const [linkOrderId, setLinkOrderId] = useState("");

  const oppQuery = useQuery({
    queryKey: ["opportunity", oppId],
    queryFn: () => fetchOpportunity(oppId!),
    enabled: isValidOppId,
  });
  const stageHistQuery = useQuery({
    queryKey: ["opp-stage-history", oppId],
    queryFn: () => fetchStageHistory(oppId!),
    enabled: isValidOppId,
  });
  const bankAccsQuery = useQuery({
    queryKey: ["catalogs", "company-bank-accounts"],
    queryFn: fetchCompanyBankAccounts,
    enabled: isValidOppId,
  });

  const opp = oppQuery.data;

  const isDeptManagerOfOpp = Boolean(
    opp &&
      ((user?.role === "dept_manager" && user.department_id === opp.department_id) ||
        user?.role === "director" ||
        user?.has_director_authority)
  );
  const canEdit = Boolean(
    opp &&
      (isDeptManagerOfOpp ||
        (user?.role === "sales_rep" && opp.owner_user_id === user.user_id))
  );

  const assigneesQuery = useQuery({
    queryKey: ["dept-assignees", opp?.department_id],
    queryFn: () => fetchDepartmentAssignees(opp?.department_id),
    enabled: Boolean(opp && isDeptManagerOfOpp),
  });
  const orderLinksQuery = useQuery({
    queryKey: ["opp-order-links", oppId],
    queryFn: () => fetchOpportunityOrderLinks(oppId!),
    enabled: isValidOppId && tab === "orders",
  });
  const buyerOrdersQuery = useQuery({
    queryKey: ["export-orders-for-buyer", opp?.buyer_id],
    queryFn: () => fetchExportOrders({ buyer_id: opp!.buyer_id, page: 1, page_size: 50 }),
    enabled: Boolean(opp?.buyer_id && tab === "orders"),
  });

  function refreshOpp() {
    void queryClient.invalidateQueries({ queryKey: ["opportunity", oppId] });
    void queryClient.invalidateQueries({ queryKey: ["opp-stage-history", oppId] });
    void queryClient.invalidateQueries({ queryKey: ["opp-order-links", oppId] });
  }

  const directStageMut = useMutation({
    mutationFn: () =>
      updateStageDirect(opp!.id, directStage, directStageReason.trim() || "Cập nhật tiến độ Pipeline"),
    onSuccess: () => {
      setDirectStageReason("");
      setBanner({ type: "ok", text: "Đã chuyển giai đoạn Pipeline và lưu lịch sử." });
      refreshOpp();
    },
    onError: (e) =>
      setBanner({ type: "err", text: e instanceof ApiClientError ? e.message : "Chuyển giai đoạn thất bại." }),
  });

  const stageReqMut = useMutation({
    mutationFn: () =>
      createStageRequest(opp!.id, {
        request_kind: reqKind,
        proposal_reason: reqReason.trim(),
        target_stage: reqKind === "restore_lost" ? reqTargetStage : null,
        deposit_amount_due:
          reqKind === "won_full_deposit" || reqKind === "won_director_override" ? depDue.trim() || null : null,
        actual_deposit_received:
          reqKind === "won_full_deposit" || reqKind === "won_director_override" ? depRec.trim() || null : null,
        deposit_currency_code:
          reqKind === "won_full_deposit" || reqKind === "won_director_override" ? depCurr : null,
        deposit_received_date: reqKind === "won_full_deposit" ? depDate : null,
        receiving_company_account_id:
          reqKind === "won_full_deposit" ? depAccId || bankAccsQuery.data?.[0]?.id || null : null,
        override_reason: reqKind === "won_director_override" ? overrideReason.trim() || null : null,
        on_hold_review_date: reqKind === "on_hold" ? holdReviewDate || null : null,
      }),
    onSuccess: () => {
      setReqReason("");
      setOverrideReason("");
      setBanner({
        type: "ok",
        text: `Đã gửi đề xuất "${STAGE_REQUEST_KIND_LABELS[reqKind]}" lên cấp phê duyệt.`,
      });
      refreshOpp();
    },
    onError: (e) =>
      setBanner({ type: "err", text: e instanceof ApiClientError ? e.message : "Gửi đề xuất thất bại." }),
  });

  const priorityMut = useMutation({
    mutationFn: () =>
      createPriorityProposal(opp!.id, propPriority, propPriorityReason.trim() || "Đề xuất mức ưu tiên"),
    onSuccess: () => {
      setPropPriorityReason("");
      setBanner({ type: "ok", text: `Đã gửi đề xuất mức ưu tiên ${propPriority} chờ Trưởng phòng xác nhận.` });
      refreshOpp();
    },
    onError: (e) =>
      setBanner({ type: "err", text: e instanceof ApiClientError ? e.message : "Đề xuất ưu tiên thất bại." }),
  });

  const reassignMut = useMutation({
    mutationFn: () =>
      reassignOpportunity(opp!.id, newOwnerId, reassignReason.trim() || "Phân công lại người phụ trách"),
    onSuccess: () => {
      setReassignReason("");
      setBanner({ type: "ok", text: "Đã phân công / điều chuyển người phụ trách trong phòng." });
      refreshOpp();
    },
    onError: (e) =>
      setBanner({ type: "err", text: e instanceof ApiClientError ? e.message : "Phân công thất bại." }),
  });

  const updateInfoMut = useMutation({
    mutationFn: () =>
      updateOpportunity(opp!.id, {
        destination_port: editDestPort.trim() || null,
        incoterms: editIncoterms.trim() || null,
        payment_terms: editPaymentTerms.trim() || null,
        no_next_action_reason: editNoNaReason.trim() || null,
      }),
    onSuccess: () => {
      setEditOpen(false);
      setBanner({ type: "ok", text: "Đã cập nhật điều kiện thương mại & giao hàng." });
      refreshOpp();
    },
    onError: (e) =>
      setBanner({ type: "err", text: e instanceof ApiClientError ? e.message : "Cập nhật thất bại." }),
  });

  const addCompMut = useMutation({
    mutationFn: () =>
      addCompetitor(opp!.id, {
        competitor_name: compName.trim(),
        competitor_country_code: compCountry.trim().toUpperCase() || null,
        competitor_price: compPrice.trim() || null,
        competitor_currency_code: compPrice.trim() ? "USD" : null,
        competitor_advantages: compAdv.trim() || null,
        reason_buyer_chooses: compWhy.trim() || null,
      }),
    onSuccess: () => {
      setCompName("");
      setCompCountry("");
      setCompPrice("");
      setCompAdv("");
      setCompWhy("");
      setBanner({ type: "ok", text: "Đã thêm thông tin đối thủ cạnh tranh." });
      refreshOpp();
    },
    onError: (e) =>
      setBanner({ type: "err", text: e instanceof ApiClientError ? e.message : "Thêm đối thủ thất bại." }),
  });

  const linkOrdMut = useMutation({
    mutationFn: () => linkOrderToOpportunity(opp!.id, { order_id: linkOrderId }),
    onSuccess: () => {
      setLinkOrderId("");
      setBanner({ type: "ok", text: "Đã liên kết Đơn hàng xuất khẩu vào Cơ hội." });
      refreshOpp();
    },
    onError: (e) =>
      setBanner({ type: "err", text: e instanceof ApiClientError ? e.message : "Liên kết đơn hàng thất bại." }),
  });

  if (!isValidOppId) {
    return <Navigate to="/dashboard" replace />;
  }

  if (oppQuery.isLoading) {
    return (
      <div className="bg-white rounded-xl border border-slate-200 p-10 text-center text-sm text-slate-500">
        Đang tải hồ sơ Cơ hội kinh doanh...
      </div>
    );
  }

  if (!opp) {
    return (
      <div className="bg-amber-50 border border-amber-200 rounded-xl p-6 text-center space-y-2">
        <ShieldAlert className="h-8 w-8 text-amber-600 mx-auto" />
        <p className="text-sm font-semibold text-amber-900">Không tìm thấy Cơ hội kinh doanh trong phạm vi truy cập.</p>
        <Link to="/opportunities" className="text-xs text-brand-700 hover:underline">
          ← Quay lại danh sách Cơ hội
        </Link>
      </div>
    );
  }

  function handleStageReqSubmit(e: FormEvent) {
    e.preventDefault();
    stageReqMut.mutate();
  }

  return (
    <div className="space-y-3">
      {/* Top Header Strip */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="space-y-1">
            <Link
              to="/opportunities"
              className="inline-flex items-center gap-1 text-xs text-slate-500 hover:text-brand-600"
            >
              <ArrowLeft className="h-3.5 w-3.5" /> Danh sách Cơ hội
            </Link>
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-sm font-bold text-brand-700">{opp.opportunity_code}</span>
              <h1 className="text-base sm:text-lg font-bold text-slate-900">{opp.opportunity_name}</h1>
              <span
                className={`rounded-full px-2.5 py-0.5 text-[11px] font-bold ${
                  OPPORTUNITY_STAGE_BADGE_CLASSES[opp.pipeline_stage]
                }`}
              >
                {OPPORTUNITY_STAGE_SHORT_LABELS[opp.pipeline_stage]}
              </span>
              {opp.won_type && (
                <span
                  className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                    opp.won_type === "full_deposit"
                      ? "bg-emerald-100 text-emerald-800"
                      : "bg-amber-100 text-amber-900"
                  }`}
                >
                  {WON_TYPE_LABELS[opp.won_type]}
                </span>
              )}
              {opp.is_on_hold && (
                <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 text-amber-900 px-2 py-0.5 text-[11px] font-semibold">
                  <PauseCircle className="h-3.5 w-3.5" /> Tạm hoãn
                </span>
              )}
              {opp.priority && (
                <span
                  className={`rounded-full px-2 py-0.5 text-[11px] font-bold ${
                    PRIORITY_BADGE_CLASSES[opp.priority]
                  }`}
                >
                  Ưu tiên {opp.priority}
                </span>
              )}
              <span className="rounded bg-slate-100 px-2 py-0.5 text-[10px] font-medium text-slate-600">
                {DATA_COMPLETENESS_LABELS[opp.data_completeness]}
              </span>
            </div>
            <p className="text-xs text-slate-600">
              Khách hàng:{" "}
              <Link to={`/buyers/${opp.buyer_id}`} className="font-semibold text-brand-700 hover:underline">
                {opp.buyer_code} — {opp.buyer_display_name}
              </Link>{" "}
              · Phòng <strong>{opp.department_code}</strong> · Phụ trách:{" "}
              <strong>{opp.owner_full_name ?? "Chờ phân công lại"}</strong>
            </p>
          </div>
          <div className="flex flex-wrap gap-2 text-xs">
            <div className="rounded-lg bg-indigo-50 border border-indigo-200 px-3 py-1.5 text-right">
              <span className="text-[10px] text-indigo-700 block">LN dự kiến (USD)</span>
              <strong className="text-sm text-indigo-800 tabular-nums">
                {opp.is_profit_calculable && opp.estimated_profit_usd !== null
                  ? formatNumberVi(opp.estimated_profit_usd)
                  : "Chưa đủ DL"}
              </strong>
            </div>
            <div className="rounded-lg bg-emerald-50 border border-emerald-200 px-3 py-1.5 text-right">
              <span className="text-[10px] text-emerald-700 block">LN thực phân bổ (USD)</span>
              <strong className="text-sm text-emerald-800 tabular-nums">
                {formatNumberVi(opp.actual_allocated_profit_usd)}
              </strong>
            </div>
          </div>
        </div>

        {opp.is_post_dispute_locked && (
          <div className="rounded-lg bg-red-50 border border-red-200 px-3 py-2 text-xs text-red-800 flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 shrink-0" />
            <span>
              <strong>Khóa do tranh chấp khách hàng:</strong> Khách hàng thuộc Cơ hội này đã chuyển Ngừng khai thác theo kết quả tranh chấp. Vui lòng Trưởng phòng xác nhận đóng <strong>Lost</strong>.
            </span>
          </div>
        )}

        {/* 7-Stage Pipeline Progress Strip */}
        <div className="grid grid-cols-2 sm:grid-cols-7 gap-1 pt-1">
          {OPPORTUNITY_STAGES_ORDER.map((st, i) => {
            const isCurrent = opp.pipeline_stage === st;
            return (
              <div
                key={st}
                className={`rounded-lg px-2 py-1.5 text-center text-[10px] font-semibold border ${
                  isCurrent
                    ? "bg-brand-600 text-white border-brand-600 shadow-xs"
                    : "bg-slate-50 text-slate-600 border-slate-200"
                }`}
              >
                {i + 1}. {OPPORTUNITY_STAGE_SHORT_LABELS[st]}
              </div>
            );
          })}
        </div>
      </div>

      {banner && (
        <div
          className={`rounded-lg border px-3.5 py-2 text-xs flex items-center justify-between ${
            banner.type === "ok"
              ? "bg-emerald-50 border-emerald-200 text-emerald-800"
              : "bg-red-50 border-red-200 text-red-700"
          }`}
        >
          <span>{banner.text}</span>
          <button type="button" onClick={() => setBanner(null)}>
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      <TabBar
        activeId={tab}
        onChange={setTab}
        items={[
          { id: "overview", label: "Tổng quan & Pipeline", icon: Layers },
          { id: "profit", label: "Sản phẩm & LN dự kiến", icon: Coins, count: opp.line_items.filter((x) => x.is_active).length },
          { id: "quotations", label: "Báo giá", icon: FileText },
          { id: "timeline", label: "Timeline & Next Action", icon: Clock },
          { id: "competitors", label: "Đối thủ", icon: Swords, count: opp.competitors.filter((c) => c.is_active).length },
          { id: "orders", label: "Đơn hàng & LN thực", icon: PackageCheck },
        ]}
      />

      {/* TAB 1: Overview, Pipeline Transitions, Won/Override/Lost/On Hold, Priority & Reassign */}
      {tab === "overview" && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <div className="lg:col-span-7 space-y-4">
            {/* Commercial Terms */}
            <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-3 text-xs">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-slate-900">Thông tin thương mại & Giao hàng</h2>
                {canEdit && (
                  <button
                    type="button"
                    onClick={() => {
                      setEditDestPort(opp.destination_port ?? "");
                      setEditIncoterms(opp.incoterms ?? "");
                      setEditPaymentTerms(opp.payment_terms ?? "");
                      setEditNoNaReason(opp.no_next_action_reason ?? "");
                      setEditOpen((v) => !v);
                    }}
                    className="text-brand-600 hover:underline font-medium"
                  >
                    {editOpen ? "Đóng" : "Chỉnh sửa"}
                  </button>
                )}
              </div>
              {editOpen ? (
                <div className="space-y-2">
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                    <input
                      value={editIncoterms}
                      onChange={(e) => setEditIncoterms(e.target.value)}
                      placeholder="Incoterms (FOB, CIF...)"
                      className="rounded border border-slate-300 px-2.5 py-1.5"
                    />
                    <input
                      value={editDestPort}
                      onChange={(e) => setEditDestPort(e.target.value)}
                      placeholder="Cảng đến (Destination Port)"
                      className="rounded border border-slate-300 px-2.5 py-1.5"
                    />
                    <input
                      value={editPaymentTerms}
                      onChange={(e) => setEditPaymentTerms(e.target.value)}
                      placeholder="Điều khoản thanh toán"
                      className="rounded border border-slate-300 px-2.5 py-1.5"
                    />
                  </div>
                  <input
                    value={editNoNaReason}
                    onChange={(e) => setEditNoNaReason(e.target.value)}
                    placeholder="Lý do chưa có Next Action (nếu có)"
                    className="w-full rounded border border-slate-300 px-2.5 py-1.5"
                  />
                  <button
                    type="button"
                    onClick={() => updateInfoMut.mutate()}
                    className="rounded-lg bg-brand-600 text-white px-3.5 py-1.5 font-medium"
                  >
                    Lưu thay đổi
                  </button>
                </div>
              ) : (
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
                  <div>
                    <span className="text-slate-500 block">Tiền tệ giao dịch</span>
                    <strong className="font-mono">{opp.currency_code}</strong>
                  </div>
                  <div>
                    <span className="text-slate-500 block">Incoterms</span>
                    <strong>{opp.incoterms || "—"}</strong>
                  </div>
                  <div>
                    <span className="text-slate-500 block">Cảng đến</span>
                    <strong>{opp.destination_port || "—"}</strong>
                  </div>
                  <div>
                    <span className="text-slate-500 block">Thanh toán</span>
                    <strong>{opp.payment_terms || "—"}</strong>
                  </div>
                  <div>
                    <span className="text-slate-500 block">Nhu cầu mua hàng</span>
                    <span>{opp.buying_requirement || "—"}</span>
                  </div>
                  <div>
                    <span className="text-slate-500 block">Next Action kế tiếp</span>
                    <strong>{opp.next_action_due_date || opp.no_next_action_reason || "Chưa có"}</strong>
                  </div>
                </div>
              )}
            </div>

            {/* Flexible Pipeline Stage Move (Stages 1-5) */}
            {canEdit && opp.pipeline_stage !== "won" && opp.pipeline_stage !== "lost" && !opp.is_on_hold && (
              <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-2.5 text-xs">
                <h2 className="text-sm font-semibold text-slate-900">
                  Cập nhật giai đoạn Pipeline linh hoạt (Bước 1–5)
                </h2>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                  <select
                    value={directStage}
                    onChange={(e) => setDirectStage(e.target.value as OpportunityStage)}
                    className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5"
                  >
                    {ACTIVE_PIPELINE_STAGES.map((st) => (
                      <option key={st} value={st}>
                        {OPPORTUNITY_STAGE_LABELS[st]}
                      </option>
                    ))}
                  </select>
                  <input
                    value={directStageReason}
                    onChange={(e) => setDirectStageReason(e.target.value)}
                    placeholder="Ghi chú lý do chuyển bước *"
                    className="rounded-lg border border-slate-300 px-2.5 py-1.5"
                  />
                  <button
                    type="button"
                    disabled={directStageMut.isPending}
                    onClick={() => directStageMut.mutate()}
                    className="rounded-lg bg-brand-600 text-white px-3 py-1.5 font-medium"
                  >
                    Chuyển giai đoạn
                  </button>
                </div>
              </div>
            )}

            {/* Governance Stage Requests: Won Full Deposit / Director Override / Lost / Restore Lost / On Hold */}
            {canEdit && (
              <form
                onSubmit={handleStageReqSubmit}
                className="bg-white rounded-xl border border-slate-200 p-4 space-y-2.5 text-xs"
              >
                <h2 className="text-sm font-semibold text-slate-900">
                  Đề xuất Won (đủ Deposit / Director Override), Lost, Khôi phục hoặc Tạm hoãn
                </h2>
                <select
                  value={reqKind}
                  onChange={(e) => setReqKind(e.target.value as StageRequestKind)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-medium"
                >
                  <option value="won_full_deposit">Xác nhận Won — Đã nhận đủ tiền Deposit (Trưởng phòng duyệt)</option>
                  <option value="won_director_override">Ngoại lệ Won — Chưa đủ Deposit (Chỉ Giám đốc duyệt)</option>
                  <option value="lost">Đề xuất đóng Thất bại (Lost)</option>
                  <option value="restore_lost">Khôi phục Cơ hội từ Lost (bảo toàn lịch sử)</option>
                  <option value="on_hold">Tạm hoãn theo đuổi (On Hold — giữ nguyên giai đoạn cũ)</option>
                  <option value="resume_from_hold">Mở lại Cơ hội từ Tạm hoãn</option>
                </select>

                {(reqKind === "won_full_deposit" || reqKind === "won_director_override") && (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 rounded-lg bg-slate-50 p-3 border border-slate-200">
                    <input
                      required
                      value={depDue}
                      onChange={(e) => setDepDue(e.target.value)}
                      placeholder="Số tiền Deposit phải nhận *"
                      className="rounded border border-slate-300 bg-white px-2.5 py-1.5"
                    />
                    <input
                      required
                      value={depRec}
                      onChange={(e) => setDepRec(e.target.value)}
                      placeholder="Số tiền Deposit thực tế đã nhận *"
                      className="rounded border border-slate-300 bg-white px-2.5 py-1.5"
                    />
                    <select
                      value={depCurr}
                      onChange={(e) => setDepCurr(e.target.value)}
                      className="rounded border border-slate-300 bg-white px-2.5 py-1.5 font-mono"
                    >
                      {["USD", "EUR", "VND"].map((c) => (
                        <option key={c} value={c}>
                          {c}
                        </option>
                      ))}
                    </select>
                    {reqKind === "won_full_deposit" && (
                      <>
                        <input
                          required
                          type="date"
                          value={depDate}
                          onChange={(e) => setDepDate(e.target.value)}
                          className="rounded border border-slate-300 bg-white px-2.5 py-1.5"
                        />
                        <select
                          required
                          value={depAccId || bankAccsQuery.data?.[0]?.id || ""}
                          onChange={(e) => setDepAccId(e.target.value)}
                          className="sm:col-span-2 rounded border border-slate-300 bg-white px-2.5 py-1.5"
                        >
                          {(bankAccsQuery.data ?? []).map((a) => (
                            <option key={a.id} value={a.id}>
                              {a.account_code} — {a.bank_name} ({a.account_number} · {a.currency_code})
                            </option>
                          ))}
                        </select>
                      </>
                    )}
                    {reqKind === "won_director_override" && (
                      <input
                        required
                        value={overrideReason}
                        onChange={(e) => setOverrideReason(e.target.value)}
                        placeholder="Lý do ngoại lệ Director Override bắt buộc *"
                        className="sm:col-span-2 rounded border border-amber-300 bg-white px-2.5 py-1.5"
                      />
                    )}
                  </div>
                )}

                {reqKind === "restore_lost" && (
                  <select
                    value={reqTargetStage}
                    onChange={(e) => setReqTargetStage(e.target.value as OpportunityStage)}
                    className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5"
                  >
                    {ACTIVE_PIPELINE_STAGES.map((st) => (
                      <option key={st} value={st}>
                        Khôi phục về: {OPPORTUNITY_STAGE_LABELS[st]}
                      </option>
                    ))}
                  </select>
                )}

                {reqKind === "on_hold" && (
                  <input
                    type="date"
                    value={holdReviewDate}
                    onChange={(e) => setHoldReviewDate(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5"
                  />
                )}

                <textarea
                  required
                  rows={2}
                  value={reqReason}
                  onChange={(e) => setReqReason(e.target.value)}
                  placeholder="Lý do đề xuất *"
                  className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5"
                />
                <button
                  type="submit"
                  disabled={stageReqMut.isPending}
                  className="rounded-lg bg-slate-900 hover:bg-slate-800 text-white px-4 py-1.5 font-medium"
                >
                  Gửi đề xuất phê duyệt
                </button>
              </form>
            )}
          </div>

          {/* Right 5 cols: Priority, Reassignment & Stage History */}
          <div className="lg:col-span-5 space-y-4">
            {canEdit && (
              <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-2 text-xs">
                <h2 className="text-sm font-semibold text-slate-900">Đề xuất mức ưu tiên (Priority A / B / C)</h2>
                <div className="flex gap-2">
                  <select
                    value={propPriority}
                    onChange={(e) => setPropPriority(e.target.value as OpportunityPriority)}
                    className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5"
                  >
                    <option value="A">Mức A (Ưu tiên cao)</option>
                    <option value="B">Mức B (Trung bình)</option>
                    <option value="C">Mức C (Thấp)</option>
                  </select>
                  <input
                    value={propPriorityReason}
                    onChange={(e) => setPropPriorityReason(e.target.value)}
                    placeholder="Lý do đề xuất..."
                    className="flex-1 rounded-lg border border-slate-300 px-2.5 py-1.5"
                  />
                  <button
                    type="button"
                    onClick={() => priorityMut.mutate()}
                    className="rounded-lg bg-brand-600 text-white px-3 py-1.5 font-medium"
                  >
                    Gửi
                  </button>
                </div>
              </div>
            )}

            {isDeptManagerOfOpp && (
              <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-2 text-xs">
                <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-1.5">
                  <UserCheck className="h-4 w-4 text-brand-600" /> Phân công lại nhân sự trong phòng ({opp.department_code})
                </h2>
                <select
                  value={newOwnerId}
                  onChange={(e) => setNewOwnerId(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5"
                >
                  <option value="">-- Chọn nhân sự cùng phòng --</option>
                  {(assigneesQuery.data ?? []).map((a) => (
                    <option key={a.user_id} value={a.user_id}>
                      {a.full_name} ({a.email})
                    </option>
                  ))}
                </select>
                <div className="flex gap-2">
                  <input
                    value={reassignReason}
                    onChange={(e) => setReassignReason(e.target.value)}
                    placeholder="Lý do phân công lại..."
                    className="flex-1 rounded-lg border border-slate-300 px-2.5 py-1.5"
                  />
                  <button
                    type="button"
                    disabled={!newOwnerId}
                    onClick={() => reassignMut.mutate()}
                    className="rounded-lg bg-slate-800 disabled:opacity-50 text-white px-3 py-1.5 font-medium"
                  >
                    Phân công
                  </button>
                </div>
              </div>
            )}

            <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-2 text-xs">
              <h2 className="text-sm font-semibold text-slate-900">Lịch sử chuyển giai đoạn Pipeline</h2>
              <div className="space-y-2 max-h-80 overflow-y-auto">
                {(stageHistQuery.data ?? []).map((h) => {
                  const fromLabel = h.from_stage
                    ? (OPPORTUNITY_STAGE_SHORT_LABELS[h.from_stage as OpportunityStage] ?? h.from_stage)
                    : "Khởi tạo";
                  const toLabel =
                    OPPORTUNITY_STAGE_SHORT_LABELS[h.to_stage as OpportunityStage] ?? h.to_stage;
                  const wonLabel = h.won_type
                    ? (WON_TYPE_LABELS[h.won_type as keyof typeof WON_TYPE_LABELS] ?? h.won_type)
                    : null;
                  return (
                    <div key={h.id} className="border-b border-slate-100 pb-2">
                      <p className="font-semibold text-slate-900">
                        {fromLabel} → {toLabel}{" "}
                        {wonLabel && <span className="text-emerald-700">({wonLabel})</span>}
                      </p>
                      <p className="text-slate-600">{h.reason}</p>
                      <p className="text-[10px] text-slate-400">
                        {h.acted_by_name} · {new Date(h.acted_at).toLocaleString("vi-VN")}
                      </p>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: Line Items & Estimated Profit */}
      {tab === "profit" && (
        <OpportunityProfitTab
          opp={opp}
          canEdit={canEdit}
          isDeptManager={isDeptManagerOfOpp}
          onNotify={setBanner}
        />
      )}

      {/* TAB 3: Quotations */}
      {tab === "quotations" && (
        <OpportunityQuotationsTab opp={opp} canEdit={canEdit} onNotify={setBanner} />
      )}

      {/* TAB 4: Unified Timeline, Negotiations & Next Actions */}
      {tab === "timeline" && (
        <OpportunityTimelineTab
          opp={opp}
          canEdit={canEdit}
          isDeptManager={isDeptManagerOfOpp}
          onNotify={setBanner}
        />
      )}

      {/* TAB 5: Competitors */}
      {tab === "competitors" && (
        <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-4 text-xs">
          <h2 className="text-sm font-semibold text-slate-900">Đối thủ cạnh tranh trong thương vụ</h2>
          {canEdit && (
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 rounded-lg bg-slate-50 border border-slate-200 p-3">
              <input
                value={compName}
                onChange={(e) => setCompName(e.target.value)}
                placeholder="Tên đối thủ *"
                className="rounded border border-slate-300 bg-white px-2.5 py-1.5"
              />
              <input
                maxLength={2}
                value={compCountry}
                onChange={(e) => setCompCountry(e.target.value.toUpperCase())}
                placeholder="Mã quốc gia (VD: TH, ID)"
                className="rounded border border-slate-300 bg-white px-2.5 py-1.5 uppercase"
              />
              <input
                value={compPrice}
                onChange={(e) => setCompPrice(e.target.value)}
                placeholder="Giá chào đối thủ (USD)"
                className="rounded border border-slate-300 bg-white px-2.5 py-1.5"
              />
              <input
                value={compAdv}
                onChange={(e) => setCompAdv(e.target.value)}
                placeholder="Lợi thế của đối thủ"
                className="rounded border border-slate-300 bg-white px-2.5 py-1.5"
              />
              <input
                value={compWhy}
                onChange={(e) => setCompWhy(e.target.value)}
                placeholder="Lý do khách hàng cân nhắc đối thủ"
                className="rounded border border-slate-300 bg-white px-2.5 py-1.5"
              />
              <button
                type="button"
                disabled={!compName.trim()}
                onClick={() => addCompMut.mutate()}
                className="rounded-lg bg-brand-600 disabled:opacity-50 text-white px-3 py-1.5 font-medium"
              >
                + Thêm đối thủ
              </button>
            </div>
          )}
          <div className="space-y-2">
            {opp.competitors.filter((c) => c.is_active).length === 0 ? (
              <p className="text-slate-400">Chưa ghi nhận đối thủ cạnh tranh nào.</p>
            ) : (
              opp.competitors
                .filter((c) => c.is_active)
                .map((c) => (
                  <div key={c.id} className="rounded-lg border border-slate-200 p-3 space-y-1">
                    <div className="flex justify-between">
                      <strong className="text-slate-900">
                        {c.competitor_name} {c.competitor_country_code ? `(${c.competitor_country_code})` : ""}
                      </strong>
                      {c.competitor_price && (
                        <span className="font-mono font-semibold text-amber-800">
                          {formatNumberVi(c.competitor_price)} {c.competitor_currency_code ?? "USD"}
                        </span>
                      )}
                    </div>
                    {c.competitor_advantages && <p className="text-slate-600">Lợi thế: {c.competitor_advantages}</p>}
                    {c.reason_buyer_chooses && <p className="text-slate-600">Lý do khách cân nhắc: {c.reason_buyer_chooses}</p>}
                  </div>
                ))
            )}
          </div>
        </div>
      )}

      {/* TAB 6: Linked Export Orders & Actual Profit */}
      {tab === "orders" && (
        <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-4 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">
                Đơn hàng xuất khẩu liên kết (Quan hệ N–N) & Lợi nhuận thực phân bổ
              </h2>
              <p className="text-[11px] text-slate-500">
                Quản lý xác nhận & phân bổ 100% Lợi nhuận thực đơn hàng tại màn hình Đơn hàng xuất khẩu.
              </p>
            </div>
            <Link
              to={`/export-orders?buyer_id=${opp.buyer_id}`}
              className="rounded-lg bg-brand-600 text-white px-3 py-1.5 font-medium"
            >
              Mở quản lý Đơn hàng xuất khẩu →
            </Link>
          </div>

          {canEdit && (
            <div className="flex flex-wrap gap-2">
              <select
                value={linkOrderId}
                onChange={(e) => setLinkOrderId(e.target.value)}
                className="flex-1 min-w-[220px] rounded-lg border border-slate-300 bg-white px-2.5 py-1.5"
              >
                <option value="">-- Chọn Đơn hàng xuất khẩu của khách để liên kết --</option>
                {(buyerOrdersQuery.data?.items ?? []).map((od) => (
                  <option key={od.id} value={od.id}>
                    {od.order_code} ({od.confirmation_date}) — LN thực: {formatNumberVi(od.actual_order_profit_usd)} USD
                  </option>
                ))}
              </select>
              <button
                type="button"
                disabled={!linkOrderId || linkOrdMut.isPending}
                onClick={() => linkOrdMut.mutate()}
                className="rounded-lg bg-slate-800 disabled:opacity-50 text-white px-3.5 py-1.5 font-medium"
              >
                Liên kết Đơn hàng
              </button>
            </div>
          )}

          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="crm-thead">
                <tr>
                  <th className="px-3 py-2">Mã đơn hàng</th>
                  <th className="px-3 py-2">Ngày xác nhận</th>
                  <th className="px-3 py-2 text-right">Tổng LN thực đơn (USD)</th>
                  <th className="px-3 py-2 text-right">LN thực phân bổ cho Cơ hội (USD)</th>
                  <th className="px-3 py-2">Trạng thái phân bổ</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {(orderLinksQuery.data ?? []).length === 0 ? (
                  <tr>
                    <td colSpan={5} className="px-4 py-8 text-center text-slate-400">
                      Chưa có đơn hàng xuất khẩu nào liên kết với Cơ hội này.
                    </td>
                  </tr>
                ) : (
                  (orderLinksQuery.data ?? []).map((lk) => (
                    <tr key={lk.id}>
                      <td className="px-3 py-2 font-mono font-bold text-brand-700">{lk.order_code}</td>
                      <td className="px-3 py-2 tabular-nums">{lk.order_confirmation_date ?? "—"}</td>
                      <td className="px-3 py-2 text-right tabular-nums">
                        {lk.order_actual_profit_usd ? formatNumberVi(lk.order_actual_profit_usd) : "—"}
                      </td>
                      <td className="px-3 py-2 text-right tabular-nums font-bold text-emerald-700">
                        {formatNumberVi(lk.allocated_profit_usd)}
                      </td>
                      <td className="px-3 py-2">
                        {lk.allocation_status === "completed" || lk.allocation_status === "balanced"
                          ? "Đã phân bổ khớp 100%"
                          : lk.allocation_status === "pending"
                            ? "Chờ phân bổ"
                            : lk.allocation_status}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
