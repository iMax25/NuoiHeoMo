import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { SlidersHorizontal } from "lucide-react";

import {
  fetchDepartmentThresholds,
  upsertDepartmentThreshold,
} from "@/modules/02-opportunity/api";
import { ApiClientError, apiFetch } from "@/shared/api/client";
import { useAuth } from "@/shared/auth/AuthContext";
import type { Department } from "@/shared/types/api";

interface Props {
  onNotify: (banner: { type: "ok" | "err"; text: string }) => void;
}

export function DepartmentAlertThresholdsManager({ onNotify }: Props) {
  const { user } = useAuth();
  const queryClient = useQueryClient();

  const isDeptManager = user?.role === "dept_manager";
  const isDirectorOrAuthority = Boolean(
    user && (user.role === "director" || user.has_director_authority)
  );
  const canEdit = isDeptManager || isDirectorOrAuthority;

  const deptsQuery = useQuery({
    queryKey: ["catalogs", "departments"],
    queryFn: () => apiFetch<Department[]>("/catalogs/departments"),
    enabled: !isDeptManager,
  });

  const visibleDepartments = (deptsQuery.data ?? []).filter((d) => {
    if (!d.is_active) return false;
    if (isDirectorOrAuthority) return true;
    if (user?.allowed_department_ids) {
      return user.allowed_department_ids.includes(d.id);
    }
    if (user?.group_id) {
      return d.group_id === user.group_id;
    }
    return false;
  });

  const [selectedDeptId, setSelectedDeptId] = useState<string>(user?.department_id ?? "");
  const [thresholdDraft, setThresholdDraft] = useState<Record<string, string>>({});
  const [thresholdReason, setThresholdReason] = useState<Record<string, string>>({});

  useEffect(() => {
    if (isDeptManager && user?.department_id) {
      setSelectedDeptId(user.department_id);
      return;
    }
    if (!selectedDeptId && visibleDepartments.length > 0) {
      setSelectedDeptId(visibleDepartments[0].id);
    }
  }, [isDeptManager, user?.department_id, selectedDeptId, visibleDepartments]);

  const effectiveDeptId = isDeptManager
    ? (user?.department_id ?? undefined)
    : (selectedDeptId || visibleDepartments[0]?.id || undefined);

  const thresholdsQuery = useQuery({
    queryKey: ["department-alert-thresholds", effectiveDeptId ?? "self"],
    queryFn: () => fetchDepartmentThresholds(effectiveDeptId),
    enabled: Boolean(effectiveDeptId || isDeptManager),
  });

  const saveMut = useMutation({
    mutationFn: (p: { key: string; value: string; reason: string }) =>
      upsertDepartmentThreshold(
        {
          setting_key: p.key,
          value: p.value,
          reason: p.reason.trim() || "Điều chỉnh ngưỡng cảnh báo cấp phòng trong biên độ Giám đốc",
        },
        isDeptManager ? undefined : effectiveDeptId
      ),
    onSuccess: () => {
      onNotify({
        type: "ok",
        text: "Đã lưu ngưỡng cảnh báo cấp phòng và ghi nhật ký hệ thống.",
      });
      void queryClient.invalidateQueries({ queryKey: ["department-alert-thresholds"] });
    },
    onError: (e) =>
      onNotify({
        type: "err",
        text: e instanceof ApiClientError ? e.message : "Lưu ngưỡng cảnh báo thất bại.",
      }),
  });

  const selectedDept = visibleDepartments.find((d) => d.id === effectiveDeptId);

  return (
    <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div className="flex items-start gap-2.5">
          <SlidersHorizontal className="h-4 w-4 text-brand-600 mt-0.5 shrink-0" />
          <div>
            <h2 className="text-sm font-semibold text-slate-900">
              Tùy chỉnh ngưỡng cảnh báo Cơ hội theo Phòng kinh doanh
            </h2>
            <p className="text-xs text-slate-500 mt-0.5">
              {isDeptManager
                ? `Phạm vi: Phòng ${user?.department_code ?? "—"} — Trưởng phòng được tùy chỉnh nhưng không được vượt ngoài giới hạn Min–Max do Giám đốc ban hành.`
                : isDirectorOrAuthority
                  ? "Chọn phòng kinh doanh để xem hoặc điều chỉnh ngưỡng cảnh báo áp dụng riêng cho phòng (trong giới hạn Min–Max hệ thống)."
                  : "Chế độ giám sát: Trưởng nhóm xem ngưỡng cảnh báo đang áp dụng tại từng phòng thuộc nhóm."}
            </p>
          </div>
        </div>

        {!isDeptManager && visibleDepartments.length > 0 && (
          <div className="flex items-center gap-2 shrink-0">
            <label htmlFor="dept-threshold-select" className="text-xs font-medium text-slate-600">
              Chọn phòng:
            </label>
            <select
              id="dept-threshold-select"
              value={effectiveDeptId ?? ""}
              onChange={(e) => {
                setSelectedDeptId(e.target.value);
                setThresholdDraft({});
                setThresholdReason({});
              }}
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-800"
            >
              {visibleDepartments.map((d) => (
                <option key={d.id} value={d.id}>
                  Phòng {d.code} — {d.name}
                </option>
              ))}
            </select>
          </div>
        )}
      </div>

      {!isDeptManager && selectedDept && (
        <div className="rounded-lg bg-slate-50 border border-slate-200 px-3 py-2 text-xs text-slate-700">
          Đang hiển thị cấu hình ngưỡng cảnh báo cho{" "}
          <strong>
            Phòng {selectedDept.code} — {selectedDept.name}
          </strong>
          .
        </div>
      )}

      {thresholdsQuery.isLoading ? (
        <p className="py-8 text-center text-xs text-slate-500">
          Đang tải cấu hình ngưỡng cảnh báo cấp phòng...
        </p>
      ) : (thresholdsQuery.data ?? []).length === 0 ? (
        <p className="py-8 text-center text-xs text-slate-400">
          Chưa có tham số ngưỡng cảnh báo nào trong phạm vi này.
        </p>
      ) : (
        <div className="overflow-x-auto rounded-lg border border-slate-200">
          <table className="w-full text-xs text-left">
            <thead className="crm-thead">
              <tr>
                <th className="px-3 py-2">Tham số cảnh báo</th>
                <th className="px-3 py-2 text-center whitespace-nowrap">Mặc định</th>
                <th className="px-3 py-2 text-center whitespace-nowrap">Giới hạn Min – Max</th>
                <th className="px-3 py-2 text-center whitespace-nowrap">Đang áp dụng</th>
                {canEdit && <th className="px-3 py-2">Điều chỉnh & Lý do</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(thresholdsQuery.data ?? []).map((t) => (
                <tr key={t.setting_key} className="hover:bg-slate-50">
                  <td className="px-3 py-2.5">
                    <p className="font-mono font-semibold text-slate-800">{t.setting_key}</p>
                    <p className="text-[11px] text-slate-500">{t.description}</p>
                  </td>
                  <td className="px-3 py-2.5 text-center font-mono">
                    {String(t.default_value ?? "—")}
                  </td>
                  <td className="px-3 py-2.5 text-center font-mono text-amber-800 whitespace-nowrap">
                    {String(t.min_value ?? "—")} – {String(t.max_value ?? "—")}
                  </td>
                  <td className="px-3 py-2.5 text-center font-mono font-bold text-brand-700">
                    {String(t.effective_value ?? "—")}
                    {t.department_value !== null && t.department_value !== undefined && (
                      <span className="block text-[10px] font-normal text-emerald-700">
                        (Riêng phòng)
                      </span>
                    )}
                  </td>
                  {canEdit && (
                    <td className="px-3 py-2.5">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <input
                          name="department_alert_thresholds_manager_threshold_draft_1"
                          value={thresholdDraft[t.setting_key] ?? String(t.effective_value ?? "")}
                          onChange={(e) =>
                            setThresholdDraft((prev) => ({
                              ...prev,
                              [t.setting_key]: e.target.value,
                            }))
                          }
                          className="w-20 rounded border border-slate-300 px-2 py-1 text-xs font-mono"
                        />
                        <input
                          name="department_alert_thresholds_manager_threshold_reason_2"
                          value={thresholdReason[t.setting_key] ?? ""}
                          onChange={(e) =>
                            setThresholdReason((prev) => ({
                              ...prev,
                              [t.setting_key]: e.target.value,
                            }))
                          }
                          placeholder="Lý do điều chỉnh..."
                          className="flex-1 min-w-[150px] rounded border border-slate-300 px-2 py-1 text-xs"
                        />
                        <button
                          type="button"
                          disabled={saveMut.isPending}
                          onClick={() =>
                            saveMut.mutate({
                              key: t.setting_key,
                              value:
                                thresholdDraft[t.setting_key] ?? String(t.effective_value ?? ""),
                              reason: thresholdReason[t.setting_key] ?? "",
                            })
                          }
                          className="rounded-lg bg-brand-600 hover:bg-brand-700 disabled:opacity-60 text-white px-3 py-1 text-[11px] font-medium"
                        >
                          Lưu
                        </button>
                      </div>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
