import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Download, Eye, FileSpreadsheet, Upload } from "lucide-react";

import {
  confirmBuyerImport,
  downloadBuyerImportErrorsBlob,
  downloadBuyerImportTemplateBlob,
  fetchImportJobPreview,
  fetchImportJobs,
  updateImportRowResolution,
  uploadBuyerImportExcel,
} from "@/modules/01-buyer/api";
import {
  BUYER_SOURCE_LABELS,
  type ImportJobPreview,
  type ImportResolutionAction,
} from "@/modules/01-buyer/types";
import { ApiClientError, apiFetch } from "@/shared/api/client";
import { useAuth } from "@/shared/auth/AuthContext";
import { ConfirmModal, type ConfirmModalConfig } from "@/shared/components/ConfirmModal";
import { PaginationBar, useDefaultPageSize } from "@/shared/components/PaginationBar";
import { TabBar } from "@/shared/components/TabBar";
import { useToast } from "@/shared/components/ToastProvider";
import type { Department } from "@/shared/types/api";

const IMPORT_STATUS_LABELS: Record<string, string> = {
  preview_ready: "Chờ Trưởng phòng xác nhận",
  completed: "Đã nhập hoàn tất",
  failed: "Thất bại",
};

const ROW_ACTION_LABELS: Record<string, string> = {
  pending: "Chờ xác minh",
  create_new: "Tạo khách hàng mới",
  skip: "Bỏ qua",
  verified_update: "Bổ sung hồ sơ trùng",
};

export function BuyerImportPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const pageSize = useDefaultPageSize();

  const [activeTab, setActiveTab] = useState<"history" | "preview">("history");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [selectedDeptId, setSelectedDeptId] = useState(user?.department_id ?? "");
  const [activeJobId, setActiveJobId] = useState<string | null>(null);
  const [previewPage, setPreviewPage] = useState(1);
  const [historyPage, setHistoryPage] = useState(1);
  const [confirmNote, setConfirmNote] = useState("");
  const [confirmCfg, setConfirmCfg] = useState<ConfirmModalConfig | null>(null);
  const [isDraggingFile, setIsDraggingFile] = useState(false);
  const { notify: setBanner } = useToast();

  const isDeptManager = user?.role === "dept_manager";
  const canChooseDept =
    user?.role === "director" || Boolean(user?.has_director_authority);

  const deptsQuery = useQuery({
    queryKey: ["catalogs", "departments"],
    queryFn: () => apiFetch<Department[]>("/catalogs/departments"),
    enabled: canChooseDept,
  });

  const jobsQuery = useQuery({
    queryKey: ["buyers", "import-jobs"],
    queryFn: fetchImportJobs,
  });

  const previewQuery = useQuery({
    queryKey: ["buyers", "import-preview", activeJobId],
    queryFn: () => fetchImportJobPreview(activeJobId!),
    enabled: Boolean(activeJobId),
  });

  const uploadMutation = useMutation({
    mutationFn: () =>
      uploadBuyerImportExcel(selectedFile!, canChooseDept ? selectedDeptId : undefined),
    onSuccess: (preview: ImportJobPreview) => {
      setActiveJobId(preview.id);
      setActiveTab("preview");
      setPreviewPage(1);
      setSelectedFile(null);
      setBanner({
        type: "ok",
        text: `Đã đọc ${preview.total_rows} dòng (${preview.valid_rows} hợp lệ, ${preview.error_rows} lỗi, ${preview.duplicate_warning_rows} cảnh báo trùng trong phòng). Vui lòng xem trước trước khi Trưởng phòng xác nhận nhập chính thức.`,
      });
      void queryClient.invalidateQueries({ queryKey: ["buyers", "import-jobs"] });
    },
    onError: (err) =>
      setBanner({
        type: "err",
        text: err instanceof ApiClientError ? err.message : "Tải tệp bảng tính thất bại.",
      }),
  });

  const resolveRowMutation = useMutation({
    mutationFn: ({
      jobId,
      rowId,
      action,
      targetBuyerId,
    }: {
      jobId: string;
      rowId: string;
      action: Exclude<ImportResolutionAction, "pending">;
      targetBuyerId?: string | null;
    }) => updateImportRowResolution(jobId, rowId, action, targetBuyerId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["buyers", "import-preview", activeJobId] });
    },
    onError: (err) =>
      setBanner({
        type: "err",
        text: err instanceof ApiClientError ? err.message : "Cập nhật xử lý dòng thất bại.",
      }),
  });

  const confirmMutation = useMutation({
    mutationFn: (jobId: string) => confirmBuyerImport(jobId, confirmNote),
    onSuccess: (res) => {
      setConfirmNote("");
      setBanner({
        type: "ok",
        text: `Trưởng phòng đã xác nhận nhập chính thức: ${res.imported_rows} khách hàng được nhập, ${res.skipped_rows} dòng bỏ qua.`,
      });
      void queryClient.invalidateQueries({ queryKey: ["buyers"] });
    },
    onError: (err) =>
      setBanner({
        type: "err",
        text: err instanceof ApiClientError ? err.message : "Xác nhận nhập thất bại.",
      }),
  });

  async function handleDownloadTemplate() {
    try {
      const blob = await downloadBuyerImportTemplateBlob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "vietdelta-buyer-import-template.xlsx";
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setBanner({
        type: "err",
        text: err instanceof ApiClientError ? err.message : "Không thể tải mẫu bảng tính.",
      });
    }
  }

  async function handleDownloadErrors(jobId: string) {
    try {
      const blob = await downloadBuyerImportErrorsBlob(jobId);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `buyer-import-errors-${jobId.slice(0, 8)}.xlsx`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setBanner({
        type: "err",
        text: err instanceof ApiClientError ? err.message : "Không thể xuất danh sách dòng lỗi.",
      });
    }
  }

  function handleUpload(e: FormEvent) {
    e.preventDefault();
    if (!selectedFile) return;
    setBanner(null);
    uploadMutation.mutate();
  }

  const preview = previewQuery.data;
  const jobs = jobsQuery.data ?? [];
  const historyTotalPages = Math.max(1, Math.ceil(jobs.length / pageSize));
  const safeHistoryPage = Math.min(historyPage, historyTotalPages);
  const pagedJobs = jobs.slice((safeHistoryPage - 1) * pageSize, safeHistoryPage * pageSize);

  const previewRows = preview?.rows ?? [];
  const previewTotalPages = Math.max(1, Math.ceil(previewRows.length / pageSize));
  const safePreviewPage = Math.min(previewPage, previewTotalPages);
  const pagedPreviewRows = previewRows.slice(
    (safePreviewPage - 1) * pageSize,
    safePreviewPage * pageSize
  );

  return (
    <div className="space-y-3">
      {/* Compact Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
        <div className="flex flex-wrap items-baseline gap-2">
          <h1 className="text-lg sm:text-xl font-bold text-slate-900 flex items-center gap-2">
            <FileSpreadsheet className="h-5 w-5 text-brand-600" />
            Nhập dữ liệu khách hàng từ bảng tính theo phòng
          </h1>
          <span className="text-xs text-slate-500">
            Kiểm tra hợp lệ, quét trùng trong phòng, xem trước và Trưởng phòng xác nhận (đang dùng mẫu chuẩn tạm trong khi chờ ban hành mẫu Excel chính thức Viet Delta)
          </span>
        </div>
        <button
          type="button"
          onClick={() => void handleDownloadTemplate()}
          className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-700 shrink-0 self-start"
        >
          <Download className="h-3.5 w-3.5" />
          Tải mẫu bảng tính Viet Delta
        </button>
      </div>

      {/* Compact Upload Form */}
      {(isDeptManager || canChooseDept) && (
        <form
          onSubmit={handleUpload}
          className="shrink-0 bg-white rounded-xl border border-slate-200 p-3 flex flex-col sm:flex-row gap-2 items-stretch sm:items-end"
        >
          {canChooseDept && (
            <div className="sm:w-52">
              <label className="block text-[11px] font-medium text-slate-600 mb-1">
                Phòng kinh doanh *
              </label>
              <select
                name="buyer_import_page_selected_dept_id_1"
                required
                value={selectedDeptId}
                onChange={(e) => setSelectedDeptId(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
              >
                <option value="">-- Chọn phòng --</option>
                {(deptsQuery.data ?? []).map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.code} — {d.name}
                  </option>
                ))}
              </select>
            </div>
          )}

          <div className="flex-1">
            <label
              htmlFor="buyer-import-file"
              className="block text-[11px] font-medium text-slate-600 mb-1"
            >
              Tệp bảng tính danh sách khách hàng (.xlsx) *
            </label>
            <label
              htmlFor="buyer-import-file"
              onDragOver={(e) => {
                e.preventDefault();
                setIsDraggingFile(true);
              }}
              onDragLeave={() => setIsDraggingFile(false)}
              onDrop={(e) => {
                e.preventDefault();
                setIsDraggingFile(false);
                const dropped = e.dataTransfer.files?.[0];
                if (dropped) setSelectedFile(dropped);
              }}
              className={`flex items-center justify-between gap-2 w-full rounded-lg border border-dashed px-3 py-1.5 text-xs cursor-pointer transition-colors ${
                isDraggingFile
                  ? "border-brand-500 bg-brand-50 text-brand-800"
                  : "border-slate-300 bg-slate-50/70 hover:bg-slate-50 text-slate-700"
              }`}
            >
              <span className="truncate">
                {selectedFile
                  ? selectedFile.name
                  : "Chọn hoặc kéo thả tệp bảng tính (.xlsx) vào đây"}
              </span>
              <span className="shrink-0 rounded bg-white border border-slate-300 px-2 py-0.5 text-[11px] font-medium text-slate-700">
                Chọn tệp
              </span>
              <input
                id="buyer-import-file"
                type="file"
                accept=".xlsx"
                onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)}
                className="sr-only"
              />
            </label>
          </div>

          <button
            type="submit"
            disabled={!selectedFile || uploadMutation.isPending}
            className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-brand-600 hover:bg-brand-700 disabled:opacity-50 text-white px-3.5 py-1.5 text-xs font-medium shrink-0"
          >
            <Upload className="h-3.5 w-3.5" />
            {uploadMutation.isPending ? "Đang phân tích..." : "Tải lên & Xem trước"}
          </button>
        </form>
      )}

      {/* Tabs: History Table vs Preview Table */}
      <TabBar
        className="shrink-0"
        activeId={activeTab}
        onChange={setActiveTab}
        items={[
          { id: "history", label: "Lịch sử phiên nhập", count: jobs.length },
          {
            id: "preview",
            label: preview ? `Xem trước (${preview.file_name})` : "Xem trước chi tiết",
            disabled: !preview,
          },
        ]}
      />

      {/* Tab 1: Import History Table */}
      {activeTab === "history" && (
        <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="crm-thead">
                <tr>
                  <th className="px-3 text-left">Tên tệp bảng tính</th>
                  <th className="px-3 text-center whitespace-nowrap">Thời điểm tải lên</th>
                  <th className="px-3 text-right whitespace-nowrap">Tổng / Hợp lệ / Lỗi / Trùng</th>
                  <th className="px-3 text-right whitespace-nowrap">Đã nhập</th>
                  <th className="px-3 text-center whitespace-nowrap">Trạng thái</th>
                  <th className="px-3 text-right whitespace-nowrap">Thao tác</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {pagedJobs.length === 0 ? (
                  <tr className="crm-empty-row">
                    <td colSpan={6} className="px-4 py-10 text-center text-sm text-slate-500">
                      Chưa có phiên nhập bảng tính nào.
                    </td>
                  </tr>
                ) : (
                  pagedJobs.map((j) => (
                    <tr key={j.id} className="hover:bg-slate-50">
                      <td className="px-3 py-2 font-semibold text-slate-900 max-w-[240px] truncate">
                        {j.file_name}
                      </td>
                      <td className="px-3 py-2 text-center whitespace-nowrap text-slate-500 tabular-nums">
                        {new Date(j.created_at).toLocaleString("vi-VN")}
                      </td>
                      <td className="px-3 py-2 text-right whitespace-nowrap tabular-nums text-slate-700">
                        {j.total_rows} /{" "}
                        <span className="text-emerald-700 font-medium">{j.valid_rows}</span> /{" "}
                        <span className="text-red-600">{j.error_rows}</span> /{" "}
                        <span className="text-amber-700">{j.duplicate_warning_rows}</span>
                      </td>
                      <td className="px-3 py-2 text-right whitespace-nowrap tabular-nums font-medium text-slate-800">
                        {j.imported_rows}/{j.total_rows}
                      </td>
                      <td className="px-3 py-2 text-center whitespace-nowrap">
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                            j.status === "completed"
                              ? "bg-emerald-100 text-emerald-800"
                              : j.status === "failed"
                                ? "bg-red-100 text-red-700"
                                : "bg-amber-100 text-amber-900"
                          }`}
                        >
                          {IMPORT_STATUS_LABELS[j.status] ?? j.status}
                        </span>
                      </td>
                      <td className="px-3 py-2 whitespace-nowrap text-right">
                        <button
                          type="button"
                          onClick={() => {
                            setActiveJobId(j.id);
                            setPreviewPage(1);
                            setActiveTab("preview");
                          }}
                          className="inline-flex items-center gap-1 rounded border border-brand-200 bg-brand-50 text-brand-700 hover:bg-brand-100 px-2.5 py-1 text-[11px] font-medium"
                        >
                          <Eye className="h-3 w-3" />
                          Xem chi tiết
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
          {jobs.length > 0 && (
            <div className="shrink-0 px-3 pb-2 bg-white">
              <PaginationBar
                page={safeHistoryPage}
                totalPages={historyTotalPages}
                totalItems={jobs.length}
                pageSize={pageSize}
                itemLabel="phiên nhập"
                onPageChange={setHistoryPage}
              />
            </div>
          )}
        </div>
      )}

      {/* Tab 2: Preview Table */}
      {activeTab === "preview" && preview && (
        <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
          <div className="px-3.5 py-2 border-b border-slate-100 flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="text-slate-600">
              Tổng <strong>{preview.total_rows}</strong> dòng · Hợp lệ:{" "}
              <strong className="text-emerald-700">{preview.valid_rows}</strong> · Lỗi:{" "}
              <strong className="text-red-600">{preview.error_rows}</strong> · Trùng trong phòng:{" "}
              <strong className="text-amber-700">{preview.duplicate_warning_rows}</strong> · Trạng thái:{" "}
              <strong>{IMPORT_STATUS_LABELS[preview.status] ?? preview.status}</strong>
            </div>
            {preview.error_rows > 0 && (
              <button
                type="button"
                onClick={() => void handleDownloadErrors(preview.id)}
                className="inline-flex items-center gap-1 rounded-lg border border-red-200 bg-red-50 hover:bg-red-100 text-red-700 px-2.5 py-1 text-[11px] font-medium"
              >
                <Download className="h-3 w-3" />
                Tải file dòng lỗi ({preview.error_rows})
              </button>
            )}
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="crm-thead">
                <tr>
                  <th className="px-3 text-center w-14 whitespace-nowrap">Dòng</th>
                  <th className="px-3 text-left">Tên công ty / Quốc gia</th>
                  <th className="px-3 text-left">Kiểm tra & Trùng trong phòng</th>
                  <th className="px-3 text-left whitespace-nowrap">Hướng xử lý</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {pagedPreviewRows.map((r) => (
                  <tr key={r.id} className="hover:bg-slate-50">
                    <td className="px-3 py-1.5 text-center font-mono tabular-nums text-slate-500">
                      {r.row_number}
                    </td>
                    <td className="px-3 py-1.5">
                      <p className="font-semibold text-slate-800">
                        {r.raw_payload.legal_name ||
                          r.raw_payload.trading_name ||
                          r.raw_payload.abbreviated_name ||
                          "—"}
                      </p>
                      <p className="text-[11px] text-slate-500">
                        {r.raw_payload.country_code} ·{" "}
                        {(r.raw_payload.buyer_source &&
                          BUYER_SOURCE_LABELS[r.raw_payload.buyer_source.trim().toLowerCase()]) ||
                          r.raw_payload.buyer_source ||
                          "—"}
                      </p>
                    </td>
                    <td className="px-3 py-1.5 space-y-0.5">
                      {r.validation_errors.map((err, i) => (
                        <p key={i} className="text-red-600">
                          • {err}
                        </p>
                      ))}
                      {r.duplicate_candidates.map((dup, i) => (
                        <p key={i} className="text-amber-700">
                          ⚠ Nghi trùng: {String(dup.buyer_code ?? `Dòng ${dup.row_number}`)} (
                          {dup.match_level === "definite"
                            ? "Trùng rõ ràng"
                            : dup.match_level === "possible"
                              ? "Có khả năng trùng"
                              : String(dup.match_level)}
                          )
                        </p>
                      ))}
                      {r.validation_errors.length === 0 &&
                        r.duplicate_candidates.length === 0 && (
                          <span className="text-emerald-700">Hợp lệ</span>
                        )}
                    </td>
                    <td className="px-3 py-1.5 whitespace-nowrap">
                      {preview.status === "preview_ready" &&
                      isDeptManager &&
                      r.validation_errors.length === 0 ? (
                        <div className="flex flex-col gap-1">
                          <select
                            name="buyer_import_page_resolution_action_2"
                            value={r.resolution_action}
                            onChange={(e) => {
                              const act = e.target.value as Exclude<
                                ImportResolutionAction,
                                "pending"
                              >;
                              const existingCands = r.duplicate_candidates.filter(
                                (c) => typeof c.buyer_id === "string"
                              );
                              const chosenTarget =
                                r.target_buyer_id ||
                                (existingCands[0] ? String(existingCands[0].buyer_id) : null);
                              resolveRowMutation.mutate({
                                jobId: preview.id,
                                rowId: r.id,
                                action: act,
                                targetBuyerId: act === "verified_update" ? chosenTarget : null,
                              });
                            }}
                            className="rounded border border-slate-300 px-2 py-1 bg-white text-[11px]"
                          >
                            <option value="pending" disabled>
                              Chờ xác minh
                            </option>
                            <option
                              value="create_new"
                              disabled={r.duplicate_candidates.some(
                                (c) => c.match_level === "definite"
                              )}
                            >
                              {r.duplicate_candidates.some((c) => c.match_level === "definite")
                                ? "Tạo mới (bị chặn — trùng rõ ràng)"
                                : "Tạo khách hàng mới"}
                            </option>
                            <option value="skip">Bỏ qua dòng này</option>
                            {r.duplicate_candidates.some((c) => typeof c.buyer_id === "string") && (
                              <option value="verified_update">Xác nhận bổ sung hồ sơ trùng</option>
                            )}
                          </select>
                          {r.resolution_action === "verified_update" &&
                            r.duplicate_candidates.filter((c) => typeof c.buyer_id === "string")
                              .length > 1 && (
                              <select
                                name="buyer_import_page_target_buyer_id_3"
                                aria-label="Chọn hồ sơ trùng để bổ sung"
                                value={r.target_buyer_id ?? ""}
                                onChange={(e) =>
                                  resolveRowMutation.mutate({
                                    jobId: preview.id,
                                    rowId: r.id,
                                    action: "verified_update",
                                    targetBuyerId: e.target.value,
                                  })
                                }
                                className="rounded border border-amber-300 px-2 py-0.5 bg-amber-50 text-[11px]"
                              >
                                {r.duplicate_candidates
                                  .filter((c) => typeof c.buyer_id === "string")
                                  .map((c) => (
                                    <option key={String(c.buyer_id)} value={String(c.buyer_id)}>
                                      Bổ sung vào: {String(c.buyer_code)} — {String(c.display_name ?? "")}
                                    </option>
                                  ))}
                              </select>
                            )}
                        </div>
                      ) : (
                        <span className="font-medium text-slate-700">
                          {ROW_ACTION_LABELS[r.resolution_action] ?? r.resolution_action}
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="shrink-0 px-3 pb-2 bg-white space-y-2">
            <PaginationBar
              page={safePreviewPage}
              totalPages={previewTotalPages}
              totalItems={previewRows.length}
              pageSize={pageSize}
              itemLabel="dòng bảng tính"
              onPageChange={setPreviewPage}
            />
            {preview.status === "preview_ready" && isDeptManager && (
              <div className="flex flex-col sm:flex-row gap-2 pt-2 border-t border-slate-100">
                <input
                  name="buyer_import_page_confirm_note_4"
                  value={confirmNote}
                  onChange={(e) => setConfirmNote(e.target.value)}
                  placeholder="Ghi chú xác nhận dữ liệu phòng của Trưởng phòng..."
                  className="flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                />
                <button
                  type="button"
                  disabled={confirmMutation.isPending}
                  onClick={() => {
                    const pendingCount = preview.rows.filter(
                      (r) => r.resolution_action === "pending"
                    ).length;
                    const createCount = preview.rows.filter(
                      (r) => r.resolution_action === "create_new"
                    ).length;
                    const updateCount = preview.rows.filter(
                      (r) => r.resolution_action === "verified_update"
                    ).length;
                    const skipCount = preview.rows.filter(
                      (r) => r.resolution_action === "skip"
                    ).length;
                    setConfirmCfg({
                      title: "Xác nhận nhập chính thức dữ liệu khách hàng vào CRM",
                      description:
                        "Thao tác này sẽ ghi chính thức danh sách khách hàng hợp lệ vào phòng kinh doanh và lưu nhật ký kiểm toán. Không thể hoàn tác hàng loạt.",
                      variant: "warning",
                      confirmLabel: "Xác nhận nhập chính thức",
                      details: [
                        { label: "Tệp bảng tính", value: preview.file_name },
                        {
                          label: "Tạo mới / Bổ sung / Bỏ qua",
                          value: `${createCount} tạo mới · ${updateCount} bổ sung · ${skipCount} bỏ qua`,
                        },
                        ...(pendingCount > 0
                          ? [
                              {
                                label: "Dòng chưa xác minh trùng",
                                value: `${pendingCount} dòng (cần chọn hướng xử lý trước khi nhập)`,
                              },
                            ]
                          : []),
                        {
                          label: "Ghi chú Trưởng phòng",
                          value: confirmNote.trim() || "Trưởng phòng xác nhận dữ liệu phòng",
                        },
                      ],
                      onConfirm: () => confirmMutation.mutateAsync(preview.id),
                    });
                  }}
                  className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white px-3.5 py-1.5 text-xs font-medium shrink-0"
                >
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  Trưởng phòng xác nhận nhập chính thức
                </button>
              </div>
            )}
          </div>
        </div>
      )}
      <ConfirmModal
        config={confirmCfg}
        isSubmitting={confirmMutation.isPending}
        onClose={() => setConfirmCfg(null)}
      />
    </div>
  );
}
