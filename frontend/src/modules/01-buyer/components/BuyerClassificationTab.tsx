import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Award, History, ShieldAlert } from "lucide-react";

import {
  cancelPotentialProposal,
  cancelStatusRequest,
  createPotentialProposal,
  createStatusRequest,
  fetchPotentialHistory,
  fetchPotentialProposals,
  fetchStatusHistory,
  fetchStatusRequests,
  updateBuyerPotentialDirect,
  updateBuyerSpecialClassificationDirect,
  updateBuyerStatusDirect,
} from "@/modules/01-buyer/api";
import {
  BUYER_STATUS_LABELS,
  SPECIAL_CLASSIFICATION_LABELS,
  type Buyer,
  type BuyerStatus,
  type PotentialLevel,
  type SpecialClassification,
} from "@/modules/01-buyer/types";
import { ApiClientError } from "@/shared/api/client";
import { useAuth } from "@/shared/auth/AuthContext";
import { useToast } from "@/shared/components/ToastProvider";

interface BuyerClassificationTabProps {
  buyer: Buyer;
  canEdit: boolean;
}

const STANDARD_STATUSES: BuyerStatus[] = [
  "newly_recorded",
  "approaching",
  "developing_relationship",
  "has_opportunity",
];

export function BuyerClassificationTab({
  buyer,
  canEdit,
}: BuyerClassificationTabProps) {
  const { user } = useAuth();
  const queryClient = useQueryClient();

  const isPausedOrStopped = buyer.status === "paused" || buyer.status === "stopped";
  const isSalesReopenBlocked = isPausedOrStopped && user?.role === "sales_rep";
  const isDeptManagerOrDirector =
    (user?.role === "dept_manager" && user.department_id === buyer.department_id) ||
    user?.role === "director" ||
    Boolean(user?.has_director_authority);

  const [directStatus, setDirectStatus] = useState<BuyerStatus>(
    STANDARD_STATUSES.includes(buyer.status) ? buyer.status : "approaching"
  );
  const [directReason, setDirectReason] = useState("");

  const [proposalTarget, setProposalTarget] = useState<string>(
    isPausedOrStopped ? "restore_status" : "paused"
  );
  const [restoreTargetStatus, setRestoreTargetStatus] = useState<BuyerStatus>("approaching");
  const [proposalReason, setProposalReason] = useState("");

  const [proposedLevel, setProposedLevel] = useState<PotentialLevel>("B");
  const [productFit, setProductFit] = useState("");
  const [buyingScale, setBuyingScale] = useState("");
  const [dmAccess, setDmAccess] = useState("");
  const [demandEvidence, setDemandEvidence] = useState("");
  const [potentialReason, setPotentialReason] = useState("");
  const { notify: setFeedback } = useToast();

  const statusHistoryQuery = useQuery({
    queryKey: ["buyers", "status-history", buyer.id],
    queryFn: () => fetchStatusHistory(buyer.id),
  });
  const potentialHistoryQuery = useQuery({
    queryKey: ["buyers", "potential-history", buyer.id],
    queryFn: () => fetchPotentialHistory(buyer.id),
  });
  const pendingStatusReqsQuery = useQuery({
    queryKey: ["buyers", "pending-status-requests", buyer.id],
    queryFn: () => fetchStatusRequests({ buyer_id: buyer.id, decision_status: "pending" }),
  });
  const pendingPotentialPropsQuery = useQuery({
    queryKey: ["buyers", "pending-potential-proposals", buyer.id],
    queryFn: () => fetchPotentialProposals({ buyer_id: buyer.id, decision_status: "pending" }),
  });

  const cancelStatusReqMutation = useMutation({
    mutationFn: (requestId: string) => cancelStatusRequest(requestId),
    onSuccess: () => {
      setFeedback({ type: "ok", text: "Đã hủy đề xuất trạng thái đang chờ duyệt." });
      void queryClient.invalidateQueries({ queryKey: ["buyers"] });
    },
    onError: (err) =>
      setFeedback({
        type: "err",
        text: err instanceof ApiClientError ? err.message : "Hủy đề xuất thất bại.",
      }),
  });

  const cancelPotentialPropMutation = useMutation({
    mutationFn: (proposalId: string) => cancelPotentialProposal(proposalId),
    onSuccess: () => {
      setFeedback({ type: "ok", text: "Đã hủy đề xuất tiềm năng đang chờ duyệt." });
      void queryClient.invalidateQueries({ queryKey: ["buyers"] });
    },
    onError: (err) =>
      setFeedback({
        type: "err",
        text: err instanceof ApiClientError ? err.message : "Hủy đề xuất thất bại.",
      }),
  });

  const directStatusMutation = useMutation({
    mutationFn: () => updateBuyerStatusDirect(buyer.id, directStatus, directReason),
    onSuccess: () => {
      setDirectReason("");
      setFeedback({
        type: "ok",
        text: "Đã cập nhật trạng thái khách hàng.",
      });
      void queryClient.invalidateQueries({ queryKey: ["buyers"] });
    },
    onError: (err) =>
      setFeedback({
        type: "err",
        text:
          err instanceof ApiClientError
            ? err.message
            : "Cập nhật trạng thái thất bại.",
      }),
  });

  const statusProposalMutation = useMutation({
    mutationFn: async () => {
      // Dept Manager / Director can directly apply status / special classification in 1 step
      if (isDeptManagerOrDirector) {
        if (proposalTarget === "paused" || proposalTarget === "stopped") {
          return updateBuyerStatusDirect(buyer.id, proposalTarget, proposalReason);
        }
        if (proposalTarget === "restore_status") {
          return updateBuyerStatusDirect(buyer.id, restoreTargetStatus, proposalReason);
        }
        if (proposalTarget === "restore") {
          return updateBuyerSpecialClassificationDirect(buyer.id, null, proposalReason);
        }
        return updateBuyerSpecialClassificationDirect(
          buyer.id,
          proposalTarget as SpecialClassification,
          proposalReason
        );
      }
      if (proposalTarget === "paused" || proposalTarget === "stopped") {
        return createStatusRequest(buyer.id, {
          request_kind: "status_change",
          target_status: proposalTarget,
          proposal_reason: proposalReason,
        });
      }
      if (proposalTarget === "restore_status") {
        return createStatusRequest(buyer.id, {
          request_kind: "restore_status",
          target_status: restoreTargetStatus,
          proposal_reason: proposalReason,
        });
      }
      if (proposalTarget === "restore") {
        return createStatusRequest(buyer.id, {
          request_kind: "restore_special_classification",
          proposal_reason: proposalReason,
        });
      }
      return createStatusRequest(buyer.id, {
        request_kind: "special_classification",
        target_special_classification: proposalTarget as SpecialClassification,
        proposal_reason: proposalReason,
      });
    },
    onSuccess: () => {
      setProposalReason("");
      setFeedback({
        type: "ok",
        text: isDeptManagerOrDirector
          ? "Đã cập nhật trạng thái / phân loại đặc biệt trực tiếp và lưu lịch sử."
          : "Đã gửi đề xuất chờ Trưởng phòng phê duyệt.",
      });
      void queryClient.invalidateQueries({ queryKey: ["buyers"] });
    },
    onError: (err) =>
      setFeedback({
        type: "err",
        text:
          err instanceof ApiClientError
            ? err.message
            : "Gửi đề xuất thất bại.",
      }),
  });

  const potentialMutation = useMutation({
    mutationFn: async () => {
      if (isDeptManagerOrDirector) {
        return updateBuyerPotentialDirect(buyer.id, {
          potential_level: proposedLevel,
          reason: potentialReason,
          criteria_real_demand_evidence: demandEvidence || null,
        });
      }
      return createPotentialProposal(buyer.id, {
        proposed_level: proposedLevel,
        criteria_product_fit: productFit || null,
        criteria_buying_scale: buyingScale || null,
        criteria_decision_maker_access: dmAccess || null,
        criteria_real_demand_evidence: demandEvidence || null,
        proposal_reason: potentialReason,
      });
    },
    onSuccess: () => {
      setPotentialReason("");
      setFeedback({
        type: "ok",
        text: isDeptManagerOrDirector
          ? `Đã gán trực tiếp mức tiềm năng Nhóm ${proposedLevel} và lưu lịch sử.`
          : "Đã gửi đề xuất phân loại tiềm năng A/B/C tới Trưởng phòng.",
      });
      void queryClient.invalidateQueries({ queryKey: ["buyers"] });
    },
    onError: (err) =>
      setFeedback({
        type: "err",
        text:
          err instanceof ApiClientError
            ? err.message
            : "Gửi đề xuất tiềm năng thất bại.",
      }),
  });

  const requiresDemandEvidence =
    proposedLevel === "A" &&
    (buyer.buyer_source === "alibaba" || buyer.buyer_source === "tradesparq");

  function handleDirectStatus(e: FormEvent) {
    e.preventDefault();
    setFeedback(null);
    directStatusMutation.mutate();
  }

  function handleProposal(e: FormEvent) {
    e.preventDefault();
    setFeedback(null);
    statusProposalMutation.mutate();
  }

  function handlePotential(e: FormEvent) {
    e.preventDefault();
    setFeedback(null);
    potentialMutation.mutate();
  }

  return (
    <div className="space-y-5">
      {/* Summary Banner */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <p className="text-xs text-slate-500">{"Trạng thái chính"}</p>
          <p className="text-base font-bold text-slate-900 mt-1">
            {BUYER_STATUS_LABELS[buyer.status]}
          </p>
          <p className="text-xs text-slate-500 mt-1">
            {buyer.requires_next_action
              ? "Bắt buộc duy trì việc chăm sóc tiếp theo"
              : "Được miễn việc chăm sóc bắt buộc"}
          </p>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <p className="text-xs text-slate-500">{"Phân loại đặc biệt"}</p>
          <p className="text-base font-bold text-slate-900 mt-1">
            {buyer.special_classification
              ? SPECIAL_CLASSIFICATION_LABELS[
                  buyer.special_classification as SpecialClassification
                ]
              : "Đang theo đuổi bình thường"}
          </p>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-4 flex items-center justify-between">
          <div>
            <p className="text-xs text-slate-500">{"Mức tiềm năng (A/B/C)"}</p>
            <p className="text-base font-bold text-slate-900 mt-1">
              {buyer.potential_level
                ? `Nhóm ${buyer.potential_level}`
                : "Chưa xếp hạng"}
            </p>
          </div>
          <Award className="h-7 w-7 text-amber-500" />
        </div>
      </div>

      {/* Pending Proposals with Self-Cancel */}
      {((pendingStatusReqsQuery.data?.length ?? 0) > 0 ||
        (pendingPotentialPropsQuery.data?.length ?? 0) > 0) && (
        <div className="bg-amber-50/70 rounded-xl border border-amber-200 p-4 space-y-2 text-xs">
          <p className="font-semibold text-amber-950">Đề xuất đang chờ Trưởng phòng phê duyệt</p>
          {(pendingStatusReqsQuery.data ?? []).map((req) => (
            <div
              key={req.id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-white border border-amber-200/80 px-3 py-2"
            >
              <div>
                <span className="font-semibold text-slate-900">
                  {req.target_status
                    ? BUYER_STATUS_LABELS[req.target_status]
                    : req.target_special_classification
                      ? SPECIAL_CLASSIFICATION_LABELS[req.target_special_classification]
                      : "Khôi phục phân loại đặc biệt"}
                </span>
                <span className="text-slate-500"> · {req.proposal_reason}</span>
              </div>
              {(req.proposed_by_user_id === user?.user_id || isDeptManagerOrDirector) && (
                <button
                  type="button"
                  disabled={cancelStatusReqMutation.isPending}
                  onClick={() => cancelStatusReqMutation.mutate(req.id)}
                  className="rounded border border-red-200 bg-red-50 hover:bg-red-100 text-red-700 px-2.5 py-1 text-[11px] font-medium"
                >
                  Hủy đề xuất
                </button>
              )}
            </div>
          ))}
          {(pendingPotentialPropsQuery.data ?? []).map((prop) => (
            <div
              key={prop.id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-white border border-amber-200/80 px-3 py-2"
            >
              <div>
                <span className="font-semibold text-slate-900">
                  Đề xuất tiềm năng Nhóm {prop.proposed_level}
                </span>
                <span className="text-slate-500"> · {prop.proposal_reason}</span>
              </div>
              {(prop.proposed_by_user_id === user?.user_id || isDeptManagerOrDirector) && (
                <button
                  type="button"
                  disabled={cancelPotentialPropMutation.isPending}
                  onClick={() => cancelPotentialPropMutation.mutate(prop.id)}
                  className="rounded border border-red-200 bg-red-50 hover:bg-red-100 text-red-700 px-2.5 py-1 text-[11px] font-medium"
                >
                  Hủy đề xuất
                </button>
              )}
            </div>
          ))}
        </div>
      )}

      {canEdit && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          {/* Status Forms */}
          <div className="space-y-4">
            {!isSalesReopenBlocked ? (
              <form
                onSubmit={handleDirectStatus}
                className="bg-white rounded-xl border border-slate-200 p-4 space-y-3"
              >
                <h3 className="text-sm font-semibold text-slate-900">
                  {"Cập nhật trạng thái phát triển (4 trạng thái thường)"}
                </h3>
                <select
                  name="buyer_classification_tab_direct_status_1"
                  value={directStatus}
                  onChange={(e) => setDirectStatus(e.target.value as BuyerStatus)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white"
                >
                  {STANDARD_STATUSES.map((st) => (
                    <option key={st} value={st}>
                      {BUYER_STATUS_LABELS[st]}
                    </option>
                  ))}
                </select>
                <input
                  name="buyer_classification_tab_direct_reason_2"
                  required
                  minLength={3}
                  value={directReason}
                  onChange={(e) => setDirectReason(e.target.value)}
                  placeholder={"Lý do cập nhật trạng thái *"}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
                <button
                  type="submit"
                  disabled={directStatusMutation.isPending}
                  className="rounded-lg bg-brand-600 hover:bg-brand-700 text-white px-4 py-2 text-xs font-medium"
                >
                  {"Cập nhật trạng thái"}
                </button>
              </form>
            ) : (
              <div className="bg-amber-50 rounded-xl border border-amber-200 p-4 text-xs text-amber-900 space-y-1">
                <p className="font-semibold">
                  Khách hàng đang ở trạng thái {BUYER_STATUS_LABELS[buyer.status]}
                </p>
                <p>
                  Để khôi phục khách hàng về trạng thái khai thác, vui lòng gửi đề xuất khôi phục ở biểu mẫu bên dưới để Trưởng phòng phê duyệt.
                </p>
              </div>
            )}

            <form
              onSubmit={handleProposal}
              className="bg-white rounded-xl border border-slate-200 p-4 space-y-3"
            >
              <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-1.5">
                <ShieldAlert className="h-4 w-4 text-amber-600" />
                {isDeptManagerOrDirector
                  ? "Cập nhật trực tiếp Tạm ngưng / Ngừng khai thác & Phân loại đặc biệt"
                  : "Đề xuất cần Trưởng phòng phê duyệt"}
              </h3>
              <select
                name="buyer_classification_tab_proposal_target_3"
                value={proposalTarget}
                onChange={(e) => setProposalTarget(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white"
              >
                {isPausedOrStopped && (
                  <option value="restore_status">
                    {"Khôi phục khách hàng từ Tạm ngưng / Ngừng khai thác"}
                  </option>
                )}
                <option value="paused">Tạm ngưng theo đuổi</option>
                <option value="stopped">Ngừng khai thác</option>
                <option value="not_qualified">Không phù hợp</option>
                <option value="inactive_business">Ngừng hoạt động kinh doanh</option>
                {buyer.special_classification && (
                  <option value="restore">
                    {"Khôi phục từ Không phù hợp / Ngừng hoạt động kinh doanh"}
                  </option>
                )}
              </select>
              {proposalTarget === "restore_status" && (
                <select
                  name="buyer_classification_tab_restore_target_status_4"
                  value={restoreTargetStatus}
                  onChange={(e) => setRestoreTargetStatus(e.target.value as BuyerStatus)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white"
                >
                  {STANDARD_STATUSES.map((st) => (
                    <option key={st} value={st}>
                      Khôi phục về: {BUYER_STATUS_LABELS[st]}
                    </option>
                  ))}
                </select>
              )}
              <textarea
                name="buyer_classification_tab_proposal_reason_5"
                required
                minLength={3}
                rows={2}
                value={proposalReason}
                onChange={(e) => setProposalReason(e.target.value)}
                placeholder={"Lý do đề xuất trình Trưởng phòng duyệt *"}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <button
                type="submit"
                disabled={statusProposalMutation.isPending}
                className="rounded-lg bg-amber-600 hover:bg-amber-700 text-white px-4 py-2 text-xs font-medium"
              >
                {isDeptManagerOrDirector ? "Áp dụng ngay" : "Gửi Trưởng phòng duyệt"}
              </button>
            </form>
          </div>

          {/* Potential A/B/C Proposal Form */}
          <form
            onSubmit={handlePotential}
            className="bg-white rounded-xl border border-slate-200 p-4 space-y-3 h-fit"
          >
            <h3 className="text-sm font-semibold text-slate-900">
              {isDeptManagerOrDirector
                ? "Gán / Điều chỉnh trực tiếp mức tiềm năng A / B / C"
                : "Đề xuất phân loại tiềm năng A / B / C"}
            </h3>
            <div className="flex gap-2">
              {(["A", "B", "C"] as PotentialLevel[]).map((lvl) => (
                <button
                  key={lvl}
                  type="button"
                  onClick={() => setProposedLevel(lvl)}
                  className={`flex-1 rounded-lg border py-2 text-sm font-semibold ${
                    proposedLevel === lvl
                      ? "bg-brand-600 text-white border-brand-600"
                      : "bg-slate-50 text-slate-700 border-slate-300"
                  }`}
                >
                  {`Nhóm ${lvl}`}
                </button>
              ))}
            </div>
            <input
              name="buyer_classification_tab_product_fit_6"
              value={productFit}
              onChange={(e) => setProductFit(e.target.value)}
              placeholder={"Độ phù hợp sản phẩm Viet Delta"}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <input
              name="buyer_classification_tab_buying_scale_7"
              value={buyingScale}
              onChange={(e) => setBuyingScale(e.target.value)}
              placeholder={"Khả năng & quy mô mua hàng"}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <input
              name="buyer_classification_tab_dm_access_8"
              value={dmAccess}
              onChange={(e) => setDmAccess(e.target.value)}
              placeholder={"Khả năng tiếp cận người quyết định mua hàng"}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <input
              name="buyer_classification_tab_demand_evidence_9"
              required={requiresDemandEvidence}
              value={demandEvidence}
              onChange={(e) => setDemandEvidence(e.target.value)}
              placeholder={
                requiresDemandEvidence
                  ? "Bằng chứng nhu cầu thực tế (Bắt buộc cho nhóm A từ Alibaba/Tradesparq) *"
                  : "Bằng chứng nhu cầu mua hàng thực tế"
              }
              className={`w-full rounded-lg border px-3 py-2 text-sm ${
                requiresDemandEvidence ? "border-amber-400 bg-amber-50/40" : "border-slate-300"
              }`}
            />
            <textarea
              name="buyer_classification_tab_potential_reason_10"
              required
              minLength={3}
              rows={2}
              value={potentialReason}
              onChange={(e) => setPotentialReason(e.target.value)}
              placeholder={"Lý do đề xuất xếp hạng *"}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <button
              type="submit"
              disabled={potentialMutation.isPending}
              className="w-full rounded-lg bg-slate-900 hover:bg-slate-800 text-white py-2 text-xs font-medium"
            >
              {isDeptManagerOrDirector ? "Cập nhật mức tiềm năng" : "Gửi đề xuất tiềm năng"}
            </button>
          </form>
        </div>
      )}

      {/* Histories */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-2">
          <h3 className="text-xs font-semibold uppercase text-slate-500 flex items-center gap-1.5">
            <History className="h-3.5 w-3.5" />
            {"Lịch sử thay đổi trạng thái & phân loại"}
          </h3>
          {(statusHistoryQuery.data ?? []).length === 0 ? (
            <p className="text-xs text-slate-400">
              {"Chưa có thay đổi trạng thái."}
            </p>
          ) : (
            <ul className="divide-y divide-slate-100 text-xs">
              {(statusHistoryQuery.data ?? []).map((h) => (
                <li key={h.id} className="py-2 space-y-0.5">
                  <div className="flex justify-between">
                    <span className="font-semibold text-slate-800">
                      {h.field_changed === "status"
                        ? "Trạng thái"
                        : "Phân loại đặc biệt"}
                      :{" "}
                      {h.from_value
                        ? (h.field_changed === "status"
                            ? BUYER_STATUS_LABELS[h.from_value as BuyerStatus]
                            : SPECIAL_CLASSIFICATION_LABELS[
                                h.from_value as SpecialClassification
                              ]) ?? h.from_value
                        : "—"}{" "}
                      →{" "}
                      {h.to_value
                        ? (h.field_changed === "status"
                            ? BUYER_STATUS_LABELS[h.to_value as BuyerStatus]
                            : SPECIAL_CLASSIFICATION_LABELS[
                                h.to_value as SpecialClassification
                              ]) ?? h.to_value
                        : "Khôi phục"}
                    </span>
                    <span className="text-slate-400">
                      {new Date(h.acted_at).toLocaleString("vi-VN")}
                    </span>
                  </div>
                  <p className="text-slate-600">{h.reason}</p>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-2">
          <h3 className="text-xs font-semibold uppercase text-slate-500 flex items-center gap-1.5">
            <History className="h-3.5 w-3.5" />
            {"Lịch sử xếp hạng tiềm năng A/B/C"}
          </h3>
          {(potentialHistoryQuery.data ?? []).length === 0 ? (
            <p className="text-xs text-slate-400">
              {"Chưa có lịch sử xếp hạng tiềm năng."}
            </p>
          ) : (
            <ul className="divide-y divide-slate-100 text-xs">
              {(potentialHistoryQuery.data ?? []).map((h) => (
                <li key={h.id} className="py-2 space-y-0.5">
                  <div className="flex justify-between">
                    <span className="font-semibold text-slate-800">
                      {h.from_level
                        ? `Nhóm ${h.from_level}`
                        : "Chưa xếp"}{" "}
                      → {`Nhóm ${h.to_level}`}
                    </span>
                    <span className="text-slate-400">
                      {new Date(h.acted_at).toLocaleString("vi-VN")}
                    </span>
                  </div>
                  <p className="text-slate-600">{h.reason}</p>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}
