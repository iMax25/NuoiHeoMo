import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Award, History, ShieldAlert } from "lucide-react";

import {
  createPotentialProposal,
  createStatusRequest,
  fetchPotentialHistory,
  fetchStatusHistory,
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
  const [feedback, setFeedback] = useState<{ type: "ok" | "err"; text: string } | null>(
    null
  );

  const statusHistoryQuery = useQuery({
    queryKey: ["buyers", "status-history", buyer.id],
    queryFn: () => fetchStatusHistory(buyer.id),
  });
  const potentialHistoryQuery = useQuery({
    queryKey: ["buyers", "potential-history", buyer.id],
    queryFn: () => fetchPotentialHistory(buyer.id),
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
    mutationFn: () => {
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
        text: "Đã gửi đề xuất chờ Trưởng phòng phê duyệt.",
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
    mutationFn: () =>
      createPotentialProposal(buyer.id, {
        proposed_level: proposedLevel,
        criteria_product_fit: productFit || null,
        criteria_buying_scale: buyingScale || null,
        criteria_decision_maker_access: dmAccess || null,
        criteria_real_demand_evidence: demandEvidence || null,
        proposal_reason: potentialReason,
      }),
    onSuccess: () => {
      setPotentialReason("");
      setFeedback({
        type: "ok",
        text: "Đã gửi đề xuất phân loại tiềm năng A/B/C tới Trưởng phòng.",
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
      {feedback && (
        <div
          className={`rounded-lg border px-3.5 py-2.5 text-sm ${
            feedback.type === "ok"
              ? "bg-emerald-50 border-emerald-200 text-emerald-800"
              : "bg-red-50 border-red-200 text-red-700"
          }`}
        >
          {feedback.text}
        </div>
      )}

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
                {"Đề xuất cần Trưởng phòng phê duyệt"}
              </h3>
              <select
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
                {"Gửi Trưởng phòng duyệt"}
              </button>
            </form>
          </div>

          {/* Potential A/B/C Proposal Form */}
          <form
            onSubmit={handlePotential}
            className="bg-white rounded-xl border border-slate-200 p-4 space-y-3 h-fit"
          >
            <h3 className="text-sm font-semibold text-slate-900">
              {"Đề xuất phân loại tiềm năng A / B / C"}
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
              value={productFit}
              onChange={(e) => setProductFit(e.target.value)}
              placeholder={"Độ phù hợp sản phẩm Viet Delta"}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <input
              value={buyingScale}
              onChange={(e) => setBuyingScale(e.target.value)}
              placeholder={"Khả năng & quy mô mua hàng"}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <input
              value={dmAccess}
              onChange={(e) => setDmAccess(e.target.value)}
              placeholder={"Khả năng tiếp cận người quyết định mua hàng"}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <input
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
              {"Gửi đề xuất tiềm năng"}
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
