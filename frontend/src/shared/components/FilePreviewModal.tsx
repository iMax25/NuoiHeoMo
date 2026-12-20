import { useEffect, useState } from "react";
import { Download, ExternalLink, FileText, Loader2 } from "lucide-react";

import { ModalDialog } from "@/shared/components/ui/Dialog";
import { Button } from "@/shared/components/ui/Button";

export interface FilePreviewTarget {
  fileName: string;
  contentType?: string;
  loadBlob: () => Promise<Blob>;
}

interface FilePreviewModalProps {
  target: FilePreviewTarget | null;
  onClose: () => void;
}

function detectPreviewKind(fileName: string, mime?: string): "pdf" | "image" | "other" {
  const lowerMime = (mime ?? "").toLowerCase();
  const lowerName = fileName.toLowerCase();
  if (lowerMime.includes("pdf") || lowerName.endsWith(".pdf")) return "pdf";
  if (
    lowerMime.startsWith("image/") ||
    /\.(png|jpe?g|gif|webp|bmp|svg)$/i.test(lowerName)
  ) {
    return "image";
  }
  return "other";
}

export function FilePreviewModal({ target, onClose }: FilePreviewModalProps) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [objectUrl, setObjectUrl] = useState<string | null>(null);
  const [resolvedMime, setResolvedMime] = useState<string>("");

  useEffect(() => {
    if (!target) {
      setObjectUrl(null);
      setError(null);
      setLoading(false);
      return;
    }

    let active = true;
    let createdUrl: string | null = null;
    setLoading(true);
    setError(null);
    setObjectUrl(null);

    target
      .loadBlob()
      .then((blob) => {
        if (!active) return;
        const mime = blob.type || target.contentType || "";
        const normalizedBlob =
          !blob.type && target.fileName.toLowerCase().endsWith(".pdf")
            ? new Blob([blob], { type: "application/pdf" })
            : blob;
        createdUrl = URL.createObjectURL(normalizedBlob);
        setResolvedMime(mime || normalizedBlob.type);
        setObjectUrl(createdUrl);
        setLoading(false);
      })
      .catch((err) => {
        if (!active) return;
        setError(
          err instanceof Error ? err.message : "Không thể tải tệp đính kèm để xem trước."
        );
        setLoading(false);
      });

    return () => {
      active = false;
      if (createdUrl) {
        URL.revokeObjectURL(createdUrl);
      }
    };
  }, [target]);

  const kind = target ? detectPreviewKind(target.fileName, resolvedMime || target.contentType) : "other";

  function handleDownload() {
    if (!objectUrl || !target) return;
    const a = document.createElement("a");
    a.href = objectUrl;
    a.download = target.fileName;
    a.click();
  }

  return (
    <ModalDialog
      open={Boolean(target)}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
      title={target?.fileName ?? "Xem trước tài liệu"}
      description={
        kind === "pdf"
          ? "Xem trước PDF trực tiếp (có xác thực quyền truy cập)"
          : kind === "image"
            ? "Xem trước hình ảnh đính kèm"
            : "Tài liệu đính kèm"
      }
      contentClassName="w-[95vw] max-w-5xl h-[88vh]"
      headerActions={
        objectUrl ? (
          <div className="flex items-center gap-1.5">
            {kind === "pdf" && (
              <a
                href={objectUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                <ExternalLink className="h-3.5 w-3.5" />
                Mở tab mới
              </a>
            )}
            <Button size="sm" variant="default" onClick={handleDownload}>
              <Download className="h-3.5 w-3.5" />
              Tải về
            </Button>
          </div>
        ) : null
      }
    >
      <div className="flex-1 min-h-0 bg-slate-100/90 flex items-center justify-center overflow-auto">
        {loading ? (
          <div className="flex flex-col items-center gap-2 text-xs text-slate-500 py-12">
            <Loader2 className="h-6 w-6 animate-spin text-brand-600" />
            <span>Đang tải bản xem trước bảo mật...</span>
          </div>
        ) : error ? (
          <div className="max-w-md rounded-xl bg-red-50 border border-red-200 p-5 text-center space-y-2 text-xs text-red-700">
            <p className="font-semibold">Không thể hiển thị bản xem trước</p>
            <p>{error}</p>
          </div>
        ) : objectUrl && kind === "pdf" ? (
          <iframe
            title={target?.fileName ?? "PDF Preview"}
            src={`${objectUrl}#toolbar=1&navpanes=0`}
            className="w-full h-full border-0 bg-white"
          />
        ) : objectUrl && kind === "image" ? (
          <div className="p-4 flex items-center justify-center w-full h-full">
            <img
              src={objectUrl}
              alt={target?.fileName ?? "Attachment"}
              className="max-w-full max-h-full object-contain rounded-lg shadow-md bg-white"
            />
          </div>
        ) : objectUrl ? (
          <div className="max-w-md rounded-2xl bg-white border border-slate-200 p-6 text-center space-y-3 shadow-sm">
            <FileText className="h-10 w-10 text-brand-500 mx-auto" />
            <div className="space-y-1">
              <p className="text-sm font-semibold text-slate-900">{target?.fileName}</p>
              <p className="text-xs text-slate-500">
                Định dạng tệp này không hỗ trợ xem trực tiếp trên trình duyệt. Vui lòng tải về máy để mở.
              </p>
            </div>
            <Button onClick={handleDownload}>
              <Download className="h-4 w-4" />
              Tải tệp về máy
            </Button>
          </div>
        ) : null}
      </div>
    </ModalDialog>
  );
}
