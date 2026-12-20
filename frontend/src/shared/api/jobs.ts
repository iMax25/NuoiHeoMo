import { ApiClientError, apiDownloadBlob, apiFetch } from "@/shared/api/client";

export type AsyncJobState =
  | "queued"
  | "processing"
  | "completed"
  | "failed"
  | "expired";

export interface AsyncJobCreated {
  job_id: string;
  job_type: string;
  status: AsyncJobState;
  created_at: string;
}

export interface AsyncJobStatus extends AsyncJobCreated {
  completed_at: string | null;
  file_name: string | null;
  row_count: number | null;
  export_log_id: string | null;
  error: string | null;
  download_url: string | null;
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => window.setTimeout(resolve, ms));
}

export async function runAsyncExportJob(
  enqueuePath: string,
  options: RequestInit = {},
  pollOptions: { initialDelayMs?: number; maxDelayMs?: number; timeoutMs?: number } = {}
): Promise<{ blob: Blob; fileName: string | null; job: AsyncJobStatus }> {
  const initialDelayMs = pollOptions.initialDelayMs ?? 300;
  const maxDelayMs = pollOptions.maxDelayMs ?? 1000;
  const timeoutMs = pollOptions.timeoutMs ?? 120_000;

  const created = await apiFetch<AsyncJobCreated>(enqueuePath, {
    method: "POST",
    ...options,
  });

  const startedAt = Date.now();
  let delayMs = initialDelayMs;
  let latest: AsyncJobStatus;

  while (true) {
    latest = await apiFetch<AsyncJobStatus>(`/jobs/${created.job_id}`, {
      method: "GET",
    });

    if (latest.status === "completed") {
      break;
    }
    if (latest.status === "failed") {
      throw new ApiClientError(
        500,
        "EXPORT_JOB_FAILED",
        latest.error || "Tác vụ xuất dữ liệu nền gặp lỗi."
      );
    }
    if (latest.status === "expired") {
      throw new ApiClientError(
        410,
        "EXPORT_JOB_EXPIRED",
        "Tệp xuất dữ liệu đã hết hạn. Vui lòng thử xuất lại."
      );
    }
    if (Date.now() - startedAt >= timeoutMs) {
      throw new ApiClientError(
        504,
        "EXPORT_JOB_TIMEOUT",
        "Tác vụ xuất dữ liệu mất quá nhiều thời gian. Vui lòng thử lại sau."
      );
    }

    await sleep(delayMs);
    delayMs = Math.min(maxDelayMs, Math.round(delayMs * 1.4));
  }

  const downloadPath = latest.download_url?.startsWith("/api/v1/")
    ? latest.download_url.slice("/api/v1".length)
    : `/jobs/${created.job_id}/download`;

  const blob = await apiDownloadBlob(downloadPath, { method: "GET" });
  return { blob, fileName: latest.file_name, job: latest };
}
