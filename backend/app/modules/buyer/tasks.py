"""Celery async tasks & job status store for heavy Excel Import/Export and PDF Reports (api-conventions.md §5)."""

import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import gettempdir
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from app.core.celery_app import celery_app
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.core.schemas import PeriodFilterParams
from app.shared.auth.context import AccessContext, build_access_context
from app.shared.enums import UserRole
from app.shared.models import User

_DEFAULT_JOB_TTL_MINUTES = 60


def _jobs_dir() -> Path:
    base = Path(os.environ.get("ASYNC_JOBS_DIR") or (Path(gettempdir()) / "nuoiheomo_async_jobs"))
    base.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(base, 0o700)
    except OSError:
        pass
    return base


def _validate_job_id(job_id: str | UUID) -> str:
    try:
        return str(UUID(str(job_id)))
    except (ValueError, TypeError, AttributeError) as exc:
        raise NotFoundError("JOB_NOT_FOUND", "Không tìm thấy tác vụ nền yêu cầu.") from exc


def _resolve_contained_path(base: Path, candidate: Path) -> Path:
    base_resolved = base.resolve()
    cand_resolved = candidate.resolve()
    if not cand_resolved.is_relative_to(base_resolved):
        raise NotFoundError("JOB_NOT_FOUND", "Không tìm thấy tác vụ nền yêu cầu.")
    return cand_resolved


def _meta_path(job_id: str | UUID) -> Path:
    safe_id = _validate_job_id(job_id)
    base = _jobs_dir()
    return _resolve_contained_path(base, base / f"{safe_id}.json")


def _artifact_path(job_id: str | UUID, ext: str) -> Path:
    safe_id = _validate_job_id(job_id)
    clean_ext = ext.strip().lower().lstrip(".")
    if clean_ext not in {"xlsx", "pdf"}:
        raise ValueError(f"Unsupported artifact extension: {ext}")
    base = _jobs_dir()
    return _resolve_contained_path(base, base / f"{safe_id}.{clean_ext}")


def _write_meta(job_id: str | UUID, data: dict[str, Any]) -> None:
    _meta_path(job_id).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _read_meta(job_id: str | UUID) -> dict[str, Any] | None:
    p = _meta_path(job_id)
    if not p.is_file():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def _is_sqlite_session(db: Session) -> bool:
    try:
        bind = db.get_bind()
    except Exception:
        bind = db.bind
    if bind is None:
        return False
    url = getattr(bind, "url", None) or getattr(getattr(bind, "engine", None), "url", None)
    return "sqlite" in str(url or "").lower()


def _can_access_job(meta: dict[str, Any], ctx: AccessContext) -> bool:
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


def _ensure_current_download_authority(
    db: Session, meta: dict[str, Any], ctx: AccessContext
) -> None:
    """SEC NEW-02: Re-verify active export permission, delegation scope & department ownership on download."""
    from app.modules.buyer.analytics_service import BuyerAnalyticsService
    from app.modules.buyer.import_export_service import BuyerImportExportService

    if ctx.role == UserRole.IT_ADMIN:
        raise ForbiddenError(
            "FORBIDDEN_IT_EXPORT",
            "Bộ phận IT không có quyền tải xuống tệp xuất dữ liệu kinh doanh.",
        )

    export_kind = meta.get("export_kind")
    job_type = str(meta.get("job_type") or "")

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

    if export_kind == "buyer_data" or job_type == "buyer_data_export_excel":
        BuyerImportExportService._ensure_can_export_buyer_excel(db, ctx)
        dept_str = meta.get("department_id")
        if dept_str:
            req_dept = UUID(dept_str)
            if ctx.role == UserRole.DIRECTOR_ASSISTANT:
                export_scope = ctx.allowed_departments_for_export()
                if export_scope is not None and req_dept not in export_scope:
                    raise ForbiddenError(
                        "FORBIDDEN_DELEGATION_EXPORT",
                        "Quyết định ủy quyền hiện tại không còn cho phép tải dữ liệu phòng này.",
                    )
            elif not ctx.can_read_department(req_dept):
                raise ForbiddenError(
                    "FORBIDDEN_CROSS_DEPARTMENT_EXPORT",
                    "Không có quyền tải dữ liệu phòng kinh doanh ngoài phạm vi.",
                )
    elif export_kind == "report" or job_type.startswith("report_export_"):
        BuyerAnalyticsService._ensure_can_export_reports(db, ctx)
        report_type = str(meta.get("report_type") or "")
        if ctx.role == UserRole.DIRECTOR_ASSISTANT:
            allowed, _ = ctx.allowed_departments_for_report(report_type, require_export=True)
            if not allowed:
                raise ForbiddenError(
                    "FORBIDDEN_REPORT_TYPE",
                    "Quyết định ủy quyền hiện tại không còn bao gồm quyền xuất nhóm báo cáo này.",
                )


def get_async_job_status(db: Session, job_id: str | UUID, ctx: AccessContext) -> dict[str, Any]:
    _ = db
    meta = _read_meta(job_id)
    if meta is None or not _can_access_job(meta, ctx):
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
    meta = _read_meta(job_id)
    if meta is None or not _can_access_job(meta, ctx):
        raise NotFoundError("JOB_NOT_FOUND", "Không tìm thấy tác vụ nền yêu cầu.")
    _ensure_current_download_authority(db, meta, ctx)
    if meta["status"] != "completed" or not meta.get("artifact_path"):
        raise ConflictError("JOB_NOT_READY", "Tác vụ nền chưa hoàn tất hoặc không có tệp kết quả.")
    art = _resolve_contained_path(_jobs_dir(), Path(str(meta["artifact_path"])))
    if not art.is_file():
        raise NotFoundError("JOB_ARTIFACT_EXPIRED", "Tệp kết quả đã hết hạn hoặc không còn tồn tại.")
    return art.read_bytes(), str(meta["media_type"]), str(meta["file_name"])


def cleanup_expired_async_jobs(max_age_minutes: int = _DEFAULT_JOB_TTL_MINUTES) -> int:
    """SEC NEW-03: Purge expired async export PII artifacts and job metadata files."""
    base = _jobs_dir()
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


@celery_app.task(name="buyer.cleanup_expired_async_jobs")
def cleanup_expired_async_jobs_task(max_age_minutes: int = _DEFAULT_JOB_TTL_MINUTES) -> dict[str, int]:
    return {"removed_files": cleanup_expired_async_jobs(max_age_minutes=max_age_minutes)}


def _execute_buyer_excel_export(
    db: Session,
    *,
    job_id: str,
    actor_user_id: UUID,
    country_code: str | None,
    status_filter: str | None,
    department_id: UUID | None,
) -> None:
    from app.modules.buyer.import_export_service import BuyerImportExportService

    meta = _read_meta(job_id) or {"job_id": job_id, "job_type": "buyer_data_export_excel"}
    meta["status"] = "processing"
    _write_meta(job_id, meta)
    try:
        user = db.get(User, actor_user_id)
        if user is None or not user.is_active:
            raise ValueError("Tài khoản tạo tác vụ không còn hoạt động.")
        ctx = build_access_context(db, user)
        xlsx_bytes, log = BuyerImportExportService.export_buyers_excel(
            db,
            ctx,
            country_code=country_code,
            status_filter=status_filter,
            department_id=department_id,
        )
        out_path = _artifact_path(job_id, "xlsx")
        out_path.write_bytes(xlsx_bytes)
        meta.update(
            {
                "status": "completed",
                "completed_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
                "artifact_path": str(out_path),
                "file_name": "vietdelta-buyers.xlsx",
                "media_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                "row_count": log.row_count,
                "export_log_id": str(log.id),
                "error": None,
            }
        )
        _write_meta(job_id, meta)
    except Exception as exc:
        meta.update(
            {
                "status": "failed",
                "completed_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
                "error": str(exc)[:500],
            }
        )
        _write_meta(job_id, meta)


def _execute_report_export(
    db: Session,
    *,
    job_id: str,
    actor_user_id: UUID,
    report_type: str,
    file_format: str,
    period_payload: dict[str, Any],
) -> None:
    from app.modules.buyer.analytics_service import BuyerAnalyticsService

    meta = _read_meta(job_id) or {"job_id": job_id, "job_type": f"report_export_{file_format}"}
    meta["status"] = "processing"
    _write_meta(job_id, meta)
    try:
        user = db.get(User, actor_user_id)
        if user is None or not user.is_active:
            raise ValueError("Tài khoản tạo tác vụ không còn hoạt động.")
        ctx = build_access_context(db, user)
        params = PeriodFilterParams(**period_payload)
        content, log = BuyerAnalyticsService.export_report(
            db, ctx, report_type, file_format, params
        )
        out_path = _artifact_path(job_id, file_format)
        out_path.write_bytes(content)
        media_type = (
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            if file_format == "xlsx"
            else "application/pdf"
        )
        meta.update(
            {
                "status": "completed",
                "completed_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
                "artifact_path": str(out_path),
                "file_name": f"vietdelta-{report_type}.{file_format}",
                "media_type": media_type,
                "row_count": log.row_count,
                "export_log_id": str(log.id),
                "error": None,
            }
        )
        _write_meta(job_id, meta)
    except Exception as exc:
        meta.update(
            {
                "status": "failed",
                "completed_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
                "error": str(exc)[:500],
            }
        )
        _write_meta(job_id, meta)


@celery_app.task(name="buyer.export_buyers_excel_async")
def export_buyers_excel_task(
    job_id: str,
    actor_user_id: str,
    country_code: str | None = None,
    status_filter: str | None = None,
    department_id: str | None = None,
) -> dict[str, str]:
    with SessionLocal() as db:
        _execute_buyer_excel_export(
            db,
            job_id=job_id,
            actor_user_id=UUID(actor_user_id),
            country_code=country_code,
            status_filter=status_filter,
            department_id=UUID(department_id) if department_id else None,
        )
    return {"job_id": job_id}


@celery_app.task(name="buyer.export_report_async")
def export_report_task(
    job_id: str,
    actor_user_id: str,
    report_type: str,
    file_format: str,
    period_payload: dict[str, Any],
) -> dict[str, str]:
    with SessionLocal() as db:
        _execute_report_export(
            db,
            job_id=job_id,
            actor_user_id=UUID(actor_user_id),
            report_type=report_type,
            file_format=file_format,
            period_payload=period_payload,
        )
    return {"job_id": job_id}


@celery_app.task(name="buyer.confirm_import_async")
def confirm_import_task(
    job_id: str,
    import_job_id: str,
    actor_user_id: str,
    confirmation_note: str | None = None,
) -> dict[str, str]:
    from app.modules.buyer.import_export_service import BuyerImportExportService

    meta = _read_meta(job_id) or {"job_id": job_id, "job_type": "buyer_import_commit"}
    meta["status"] = "processing"
    _write_meta(job_id, meta)
    try:
        with SessionLocal() as db:
            user = db.get(User, UUID(actor_user_id))
            if user is None or not user.is_active:
                raise ValueError("Tài khoản xác nhận không còn hoạt động.")
            ctx = build_access_context(db, user)
            res = BuyerImportExportService.confirm_and_commit_import(
                db, UUID(import_job_id), ctx, confirmation_note=confirmation_note
            )
            meta.update(
                {
                    "status": "completed",
                    "completed_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
                    "row_count": res.imported_rows,
                    "error": None,
                }
            )
            _write_meta(job_id, meta)
    except Exception as exc:
        meta.update(
            {
                "status": "failed",
                "completed_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
                "error": str(exc)[:500],
            }
        )
        _write_meta(job_id, meta)
    return {"job_id": job_id}


def enqueue_buyer_excel_export(
    db: Session,
    ctx: AccessContext,
    *,
    country_code: str | None = None,
    status_filter: str | None = None,
    department_id: UUID | None = None,
) -> dict[str, Any]:
    from app.modules.buyer.import_export_service import BuyerImportExportService

    BuyerImportExportService._ensure_can_export_buyer_excel(db, ctx)
    job_id = str(uuid4())
    created_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    meta = {
        "job_id": job_id,
        "job_type": "buyer_data_export_excel",
        "export_kind": "buyer_data",
        "department_id": str(department_id) if department_id else None,
        "owner_user_id": str(ctx.user_id),
        "owner_department_id": str(ctx.department_id) if ctx.department_id else None,
        "owner_group_id": str(ctx.group_id) if ctx.group_id else None,
        "status": "queued",
        "created_at": created_at,
    }
    _write_meta(job_id, meta)

    settings = get_settings()
    dispatched_to_broker = False
    if settings.app_env.strip().lower() not in {"test", "testing"} and not _is_sqlite_session(db):
        try:
            export_buyers_excel_task.delay(
                job_id,
                str(ctx.user_id),
                country_code,
                status_filter,
                str(department_id) if department_id else None,
            )
            dispatched_to_broker = True
        except Exception:
            dispatched_to_broker = False

    if not dispatched_to_broker:
        _execute_buyer_excel_export(
            db,
            job_id=job_id,
            actor_user_id=ctx.user_id,
            country_code=country_code,
            status_filter=status_filter,
            department_id=department_id,
        )

    latest = _read_meta(job_id) or meta
    return {
        "job_id": job_id,
        "job_type": meta["job_type"],
        "status": latest["status"],
        "created_at": created_at,
    }


def enqueue_report_export(
    db: Session,
    ctx: AccessContext,
    *,
    report_type: str,
    file_format: str,
    params: PeriodFilterParams,
) -> dict[str, Any]:
    from app.modules.buyer.analytics_service import BuyerAnalyticsService

    BuyerAnalyticsService._ensure_can_export_reports(db, ctx)
    # Validate report type & delegation before enqueuing
    if ctx.role == UserRole.DIRECTOR_ASSISTANT:
        allowed, _ = ctx.allowed_departments_for_report(report_type, require_export=True)
        if not allowed:
            from app.core.exceptions import ForbiddenError

            raise ForbiddenError(
                "FORBIDDEN_REPORT_TYPE",
                f"Quyết định ủy quyền không bao gồm quyền xuất nhóm báo cáo '{report_type}'.",
            )

    job_id = str(uuid4())
    created_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    job_type = "report_export_excel" if file_format == "xlsx" else "report_export_pdf"
    meta = {
        "job_id": job_id,
        "job_type": job_type,
        "export_kind": "report",
        "report_type": report_type,
        "owner_user_id": str(ctx.user_id),
        "owner_department_id": str(ctx.department_id) if ctx.department_id else None,
        "owner_group_id": str(ctx.group_id) if ctx.group_id else None,
        "status": "queued",
        "created_at": created_at,
    }
    _write_meta(job_id, meta)

    period_payload = {
        "period": params.period,
        "date_from": params.date_from.isoformat() if params.date_from else None,
        "date_to": params.date_to.isoformat() if params.date_to else None,
        "compare_previous": params.compare_previous,
        "timezone": params.timezone_name,
    }
    settings = get_settings()
    dispatched_to_broker = False
    if settings.app_env.strip().lower() not in {"test", "testing"} and not _is_sqlite_session(db):
        try:
            export_report_task.delay(
                job_id,
                str(ctx.user_id),
                report_type,
                file_format,
                period_payload,
            )
            dispatched_to_broker = True
        except Exception:
            dispatched_to_broker = False

    if not dispatched_to_broker:
        _execute_report_export(
            db,
            job_id=job_id,
            actor_user_id=ctx.user_id,
            report_type=report_type,
            file_format=file_format,
            period_payload=period_payload,
        )

    latest = _read_meta(job_id) or meta
    return {
        "job_id": job_id,
        "job_type": job_type,
        "status": latest["status"],
        "created_at": created_at,
    }
