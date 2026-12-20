import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Save, Target } from "lucide-react";

import { ApiClientError, apiFetch } from "@/shared/api/client";
import { formatNumberVi } from "@/shared/utils/format";

interface KpiUserTargetRow {
  user_id: string;
  full_name: string;
  role: string;
  department_id: string | null;
  department_code: string | null;
  target_profit_usd: string | null;
}

interface KpiDeptTargetRow {
  department_id: string;
  department_code: string;
  department_name: string;
  group_id: string;
  explicit_target_usd: string | null;
  effective_target_usd: string | null;
}

interface KpiGroupTargetRow {
  group_id: string;
  group_code: string;
  group_name: string;
  explicit_target_usd: string | null;
  effective_target_usd: string | null;
}

interface KpiTargetsResponse {
  period: string;
  currency_code: string;
  company: string | null;
  user_rows: KpiUserTargetRow[];
  department_rows: KpiDeptTargetRow[];
  group_rows: KpiGroupTargetRow[];
}

function getCurrentMonthPeriod(): string {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  return `${y}-${m}`;
}

export function KpiTargetsManager({
  onNotify,
}: {
  onNotify: (msg: { type: "ok" | "err"; text: string }) => void;
}) {
  const queryClient = useQueryClient();
  const [period, setPeriod] = useState<string>(getCurrentMonthPeriod);
  const [userInputs, setUserInputs] = useState<Record<string, string>>({});
  const [deptInputs, setDeptInputs] = useState<Record<string, string>>({});
  const [groupInputs, setGroupInputs] = useState<Record<string, string>>({});
  const [reason, setReason] = useState("");

  const kpiQuery = useQuery({
    queryKey: ["admin", "kpi-targets", period],
    queryFn: () =>
      apiFetch<KpiTargetsResponse>(`/admin/kpi-targets?period=${encodeURIComponent(period)}`),
  });

  useEffect(() => {
    const d = kpiQuery.data;
    if (!d) return;
    const uMap: Record<string, string> = {};
    for (const u of d.user_rows) {
      uMap[u.user_id] = u.target_profit_usd ?? "";
    }
    const depMap: Record<string, string> = {};
    for (const dep of d.department_rows) {
      depMap[dep.department_id] = dep.explicit_target_usd ?? "";
    }
    const grpMap: Record<string, string> = {};
    for (const g of d.group_rows) {
      grpMap[g.group_id] = g.explicit_target_usd ?? "";
    }
    setUserInputs(uMap);
    setDeptInputs(depMap);
    setGroupInputs(grpMap);
  }, [kpiQuery.data]);

  const saveMut = useMutation({
    mutationFn: () => {
      const cleanMap = (src: Record<string, string>) => {
        const out: Record<string, string> = {};
        for (const [k, v] of Object.entries(src)) {
          const trimmed = v.trim();
          if (trimmed) out[k] = trimmed;
        }
        return out;
      };
      return apiFetch<KpiTargetsResponse>("/admin/kpi-targets", {
        method: "PUT",
        body: JSON.stringify({
          period,
          sales_reps: cleanMap(userInputs),
          departments: cleanMap(deptInputs),
          groups: cleanMap(groupInputs),
          reason: reason.trim() || `Cập nhật chỉ tiêu KPI lợi nhuận (USD) kỳ ${period}`,
        }),
      });
    },
    onSuccess: () => {
      setReason("");
      onNotify({
        type: "ok",
        text: `Đã lưu chỉ tiêu KPI lợi nhuận 3 tầng (USD) cho kỳ ${period} và ghi nhật ký.`,
      });
      void queryClient.invalidateQueries({ queryKey: ["admin", "kpi-targets"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard", "unified"] });
    },
    onError: (err) =>
      onNotify({
        type: "err",
        text: err instanceof ApiClientError ? err.message : "Lưu chỉ tiêu KPI thất bại.",
      }),
  });

  const data = kpiQuery.data;

  return (
    <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-1.5">
            <Target className="h-4 w-4 text-brand-600" />
            Chỉ tiêu KPI Lợi nhuận 3 tầng (USD) — Nhân viên → Phòng → Văn phòng
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Để trống chỉ tiêu cấp Phòng hoặc Văn phòng để hệ thống tự động cộng dồn từ cấp dưới lên. Chỉ Giám đốc (hoặc Trợ lý được ủy quyền toàn quyền) được phép thiết lập.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <label htmlFor="kpi-period-input" className="text-xs font-medium text-slate-600">
            Kỳ tháng:
          </label>
          <input
            id="kpi-period-input"
            type="month"
            value={period}
            onChange={(e) => setPeriod(e.target.value || getCurrentMonthPeriod())}
            className="rounded-lg border border-slate-300 px-2.5 py-1 text-xs bg-white"
          />
        </div>
      </div>

      {kpiQuery.isLoading ? (
        <p className="text-xs text-slate-500 py-4">Đang tải chỉ tiêu KPI...</p>
      ) : kpiQuery.isError ? (
        <p className="text-xs text-red-600 py-2">
          {kpiQuery.error instanceof ApiClientError
            ? kpiQuery.error.message
            : "Không thể tải chỉ tiêu KPI."}
        </p>
      ) : data ? (
        <div className="space-y-4 text-xs">
          {/* Tier 3: Office / Group Roll-up Summary */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <div className="rounded-xl bg-brand-50/70 border border-brand-200/80 p-3">
              <p className="text-[11px] font-medium text-brand-800">
                Tổng chỉ tiêu Toàn công ty ({data.period})
              </p>
              <p className="text-lg font-bold text-brand-900 tabular-nums mt-0.5">
                {data.company
                  ? `${formatNumberVi(data.company)} USD`
                  : "Chưa thiết lập"}
              </p>
            </div>
            {data.group_rows.map((g) => (
              <div key={g.group_id} className="rounded-xl bg-slate-50 border border-slate-200 p-3 space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-slate-800">{g.group_name}</span>
                  <span className="text-[11px] font-semibold text-emerald-700 tabular-nums">
                    Hiệu lực: {g.effective_target_usd ? `${formatNumberVi(g.effective_target_usd)} USD` : "—"}
                  </span>
                </div>
                <input
                  type="text"
                  inputMode="decimal"
                  value={groupInputs[g.group_id] ?? ""}
                  onChange={(e) =>
                    setGroupInputs((prev) => ({ ...prev, [g.group_id]: e.target.value }))
                  }
                  placeholder="Ghi đè chỉ tiêu Văn phòng (USD) — để trống để tự cộng dồn"
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs tabular-nums"
                />
              </div>
            ))}
          </div>

          {/* Tier 2 & Tier 1 Side-by-side */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div className="rounded-xl border border-slate-200 overflow-hidden">
              <div className="px-3 py-2 bg-slate-50 border-b border-slate-200 font-semibold text-slate-800">
                Tầng 1 — Chỉ tiêu Nhân viên Kinh doanh (USD)
              </div>
              <div className="max-h-64 overflow-y-auto">
                <table className="w-full text-xs text-left">
                  <thead className="sticky top-0 crm-thead">
                    <tr>
                      <th className="px-3 py-1.5">Nhân viên</th>
                      <th className="px-3 py-1.5">Phòng</th>
                      <th className="px-3 py-1.5 text-right">Chỉ tiêu (USD)</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {data.user_rows.map((u) => (
                      <tr key={u.user_id}>
                        <td className="px-3 py-1.5 font-medium text-slate-800">{u.full_name}</td>
                        <td className="px-3 py-1.5 font-mono text-slate-500">
                          {u.department_code ?? "—"}
                        </td>
                        <td className="px-3 py-1.5 text-right">
                          <input
                            type="text"
                            inputMode="decimal"
                            value={userInputs[u.user_id] ?? ""}
                            onChange={(e) =>
                              setUserInputs((prev) => ({
                                ...prev,
                                [u.user_id]: e.target.value,
                              }))
                            }
                            placeholder="VD: 15000"
                            className="w-28 text-right rounded border border-slate-300 px-2 py-1 text-xs tabular-nums"
                          />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 overflow-hidden">
              <div className="px-3 py-2 bg-slate-50 border-b border-slate-200 font-semibold text-slate-800">
                Tầng 2 — Chỉ tiêu Phòng kinh doanh (USD)
              </div>
              <div className="max-h-64 overflow-y-auto">
                <table className="w-full text-xs text-left">
                  <thead className="sticky top-0 crm-thead">
                    <tr>
                      <th className="px-3 py-1.5">Phòng</th>
                      <th className="px-3 py-1.5 text-right">Hiệu lực (USD)</th>
                      <th className="px-3 py-1.5 text-right">Ghi đè riêng (USD)</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {data.department_rows.map((d) => (
                      <tr key={d.department_id}>
                        <td className="px-3 py-1.5 font-medium text-slate-800">
                          <span className="font-mono text-brand-700 mr-1">{d.department_code}</span>
                          {d.department_name}
                        </td>
                        <td className="px-3 py-1.5 text-right tabular-nums text-emerald-700 font-semibold">
                          {d.effective_target_usd ? formatNumberVi(d.effective_target_usd) : "—"}
                        </td>
                        <td className="px-3 py-1.5 text-right">
                          <input
                            type="text"
                            inputMode="decimal"
                            value={deptInputs[d.department_id] ?? ""}
                            onChange={(e) =>
                              setDeptInputs((prev) => ({
                                ...prev,
                                [d.department_id]: e.target.value,
                              }))
                            }
                            placeholder="Tự cộng dồn"
                            className="w-28 text-right rounded border border-slate-300 px-2 py-1 text-xs tabular-nums"
                          />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-slate-100">
            <input
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Lý do ban hành / điều chỉnh chỉ tiêu KPI (ghi vào nhật ký hệ thống)..."
              className="flex-1 min-w-[240px] rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
            />
            <button
              type="button"
              disabled={saveMut.isPending}
              onClick={() => saveMut.mutate()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 hover:bg-brand-700 disabled:opacity-60 text-white px-4 py-1.5 text-xs font-semibold"
            >
              <Save className="h-3.5 w-3.5" />
              {saveMut.isPending ? "Đang lưu..." : `Lưu chỉ tiêu kỳ ${period}`}
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
