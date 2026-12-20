"""Shared infrastructure for Celery async export/import jobs (api-conventions.md §5)."""

import json
import os
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import gettempdir
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.shared.auth.context import AccessContext
from app.shared.enums import UserRole

DEFAULT_JOB_TTL_MINUTES = 60

DownloadAuthorityVerifier = Callable[[Session, dict[str, Any], AccessContext], None]
_download_verifiers: dict[str, DownloadAuthorityVerifier] = {}


def register_download_verifier(
    export_kind: str, verifier: DownloadAuthorityVerifier
) -> None:
    _download_verifiers[export_kind] = verifier


def jobs_dir() -> Path:
    base = Path(
        os.environ.get("ASYNC_JOBS_DIR") or (Path(gettempdir()) / "nuoiheomo_async_jobs")
    )
    base.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(base, 0o700)
    except OSError:
        pass
    return base


def validate_job_id(job_id: str | UUID) -> str:
    try:
        return str(UUID(str(job_id)))
    except (ValueError, TypeError, AttributeError) as exc:
        raise NotFoundError("JOB_NOT_FOUND", "Không tìm thấy tác vụ nền yêu cầu.") from exc


def resolve_contained_path(base: Path, candidate: Path) -> Path:
    base_resolved = base.resolve()
    cand_resolved = candidate.resolve()
    if not cand_resolved.is_relative_to(base_resolved):
        raise NotFoundError("JOB_NOT_FOUND", "Không tìm thấy tác vụ nền yêu cầu.")
    return cand_resolved


def meta_path(job_id: str | UUID) -> Path:
    safe_id = validate_job_id(job_id)
    base = jobs_dir()
    return resolve_contained_path(base, base / f"{safe_id}.json")


def artifact_path(job_id: str | UUID, ext: str) -> Path:
    safe_id = validate_job_id(job_id)
    clean_ext = ext.strip().lower().lstrip(".")
    if clean_ext not in {"xlsx", "pdf"}:
        raise ValueError(f"Unsupported artifact extension: {ext}")
    base = jobs_dir()
    return resolve_contained_path(base, base / f"{safe_id}.{clean_ext}")


def write_meta(job_id: str | UUID, data: dict[str, Any]) -> None:
    """Atomically write job metadata JSON so concurrent polls never observe partial writes."""
    target = meta_path(job_id)
    tmp_path = target.with_name(f".{target.name}.{uuid4().hex}.tmp")
    payload = json.dumps(data, ensure_ascii=False)
    tmp_path.write_text(payload, encoding="utf-8")
    os.replace(tmp_path, target)


def read_meta(job_id: str | UUID) -> dict[str, Any] | None:
    p = meta_path(job_id)
    if not p.is_file():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def is_sqlite_session(db: Session) -> bool:
    try:
        bind = db.get_bind()
    except Exception:
        bind = db.bind
    if bind is None:
        return False
    url = getattr(bind, "url", None) or getattr(getattr(bind, "engine", None), "url", None)
    return "sqlite" in str(url or "").lower()


def can_access_job(meta: dict[str, Any], ctx: AccessContext) -> bool:
    # SEC NEW-02: IT_ADMIN must NEVER access or download business Excel/PDF export artifacts
    if ctx.role == UserRole.IT_ADMIN:
        return False
    if meta.get("owner_user_id") == str(ctx.user_id):
        return True
    if ctx.role == UserRole.DIRECTOR:
        return True
    if ctx.role == UserRole.DIRECTOR_ASSISTANT:
        dept_str = meta.get("department_id") or meta.get("owner_department_id")
        target_dept = UUID(dept_str) if dept_str else None
        return ctx.has_director_authority(target_dept)
    return False


def _ensure_verifiers_loaded(export_kind: str) -> None:
    if export_kind in _download_verifiers:
        return
    if export_kind in {"buyer_data", "report"}:
        import app.modules.buyer.tasks  # noqa: F401
    elif export_kind in {"opportunity_data", "opportunity_report"}:
        import app.modules.opportunity.tasks  # noqa: F401


def ensure_current_download_authority(
    db: Session, meta: dict[str, Any], ctx: AccessContext
) -> None:
    """SEC NEW-02: Re-verify active export permission, delegation scope & department ownership on download."""
    if ctx.role == UserRole.IT_ADMIN:
        raise ForbiddenError(
            "FORBIDDEN_IT_EXPORT",
            "Bộ phận IT không có quyền tải xuống tệp xuất dữ liệu kinh doanh.",
        )

    # Block transferred managers from downloading artifacts generated under their previous department/group
    owner_dept_str = meta.get("owner_department_id")
    owner_group_str = meta.get("owner_group_id")
    if ctx.role == UserRole.DEPT_MANAGER and owner_dept_str:
        if ctx.department_id is None or str(ctx.department_id) != owner_dept_str:
            raise ForbiddenError(
                "FORBIDDEN_CROSS_DEPARTMENT_EXPORT",
                "Phạm vi phòng kinh doanh của bạn đã thay đổi; không thể tải tệp xuất cũ.",
            )
    if ctx.role == UserRole.GROUP_MANAGER and owner_group_str:
        if ctx.group_id is None or str(ctx.group_id) != owner_group_str:
            raise ForbiddenError(
                "FORBIDDEN_CROSS_GROUP_EXPORT",
                "Phạm vi nhóm kinh doanh của bạn đã thay đổi; không thể tải tệp xuất cũ.",
            )

    export_kind = str(meta.get("export_kind") or "")
    job_type = str(meta.get("job_type") or "")
    if not export_kind:
        if job_type == "buyer_data_export_excel":
            export_kind = "buyer_data"
        elif job_type.startswith("report_export_"):
            export_kind = "report"
        elif job_type == "opportunity_data_export_excel":
            export_kind = "opportunity_data"
        elif job_type.startswith("opportunity_report_export_"):
            export_kind = "opportunity_report"

    if export_kind:
        _ensure_verifiers_loaded(export_kind)
        verifier = _download_verifiers.get(export_kind)
        if verifier is not None:
            verifier(db, meta, ctx)


def get_async_job_status(db: Session, job_id: str | UUID, ctx: AccessContext) -> dict[str, Any]:
    _ = db
    meta = read_meta(job_id)
    if meta is None or not can_access_job(meta, ctx):
        raise NotFoundError("JOB_NOT_FOUND", "Không tìm thấy tác vụ nền yêu cầu.")
    return {
        "job_id": meta["job_id"],
        "job_type": meta["job_type"],
        "status": meta["status"],
        "created_at": meta["created_at"],
        "completed_at": meta.get("completed_at"),
        "file_name": meta.get("file_name"),
        "row_count": meta.get("row_count"),
        "export_log_id": meta.get("export_log_id"),
        "error": meta.get("error"),
        "download_url": (
            f"/api/v1/jobs/{meta['job_id']}/download"
            if meta["status"] == "completed" and meta.get("artifact_path")
            else None
        ),
    }


def get_async_job_download(
    db: Session, job_id: str | UUID, ctx: AccessContext
) -> tuple[bytes, str, str]:
    meta = read_meta(job_id)
    if meta is None or not can_access_job(meta, ctx):
        raise NotFoundError("JOB_NOT_FOUND", "Không tìm thấy tác vụ nền yêu cầu.")
    ensure_current_download_authority(db, meta, ctx)
    if meta["status"] != "completed" or not meta.get("artifact_path"):
        raise ConflictError("JOB_NOT_READY", "Tác vụ nền chưa hoàn tất hoặc không có tệp kết quả.")
    art = resolve_contained_path(jobs_dir(), Path(str(meta["artifact_path"])))
    if not art.is_file():
        raise NotFoundError("JOB_ARTIFACT_EXPIRED", "Tệp kết quả đã hết hạn hoặc không còn tồn tại.")
    return art.read_bytes(), str(meta["media_type"]), str(meta["file_name"])


def cleanup_expired_async_jobs(max_age_minutes: int = DEFAULT_JOB_TTL_MINUTES) -> int:
    """SEC NEW-03: Purge expired async export PII artifacts and job metadata files."""
    base = jobs_dir()
    cutoff = datetime.now(UTC) - timedelta(minutes=max(1, max_age_minutes))
    removed = 0
    for item in base.iterdir():
        if not item.is_file():
            continue
        try:
            mtime = datetime.fromtimestamp(item.stat().st_mtime, tz=UTC)
            if mtime < cutoff:
                item.unlink(missing_ok=True)
                removed += 1
        except OSError:
            continue
    return removed
