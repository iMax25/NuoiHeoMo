"""Celery async tasks & job status store for heavy Excel Import/Export and PDF Reports (api-conventions.md §5)."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from app.core.async_jobs import DEFAULT_JOB_TTL_MINUTES as _DEFAULT_JOB_TTL_MINUTES
from app.core.async_jobs import artifact_path as _artifact_path
from app.core.async_jobs import (
    cleanup_expired_async_jobs,
    get_async_job_download,
    get_async_job_status,
    register_download_verifier,
)
from app.core.async_jobs import is_sqlite_session as _is_sqlite_session
from app.core.async_jobs import jobs_dir as _jobs_dir
from app.core.async_jobs import meta_path as _meta_path
from app.core.async_jobs import read_meta as _read_meta
from app.core.async_jobs import write_meta as _write_meta
from app.core.celery_app import celery_app
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.exceptions import ForbiddenError
from app.core.schemas import PeriodFilterParams
from app.shared.auth.context import AccessContext, build_access_context
from app.shared.enums import UserRole
from app.shared.models import User


def _verify_buyer_data_download(
    db: Session, meta: dict[str, Any], ctx: AccessContext
) -> None:
    from app.modules.buyer.import_export_service import BuyerImportExportService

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


def _verify_buyer_report_download(
    db: Session, meta: dict[str, Any], ctx: AccessContext
) -> None:
    from app.modules.buyer.analytics_service import BuyerAnalyticsService

    BuyerAnalyticsService._ensure_can_export_reports(db, ctx)
    report_type = str(meta.get("report_type") or "")
    if ctx.role == UserRole.DIRECTOR_ASSISTANT:
        allowed, _ = ctx.allowed_departments_for_report(report_type, require_export=True)
        if not allowed:
            raise ForbiddenError(
                "FORBIDDEN_REPORT_TYPE",
                "Quyết định ủy quyền hiện tại không còn bao gồm quyền xuất nhóm báo cáo này.",
            )


register_download_verifier("buyer_data", _verify_buyer_data_download)
register_download_verifier("report", _verify_buyer_report_download)

__all__ = [
    "_jobs_dir",
    "_meta_path",
    "cleanup_expired_async_jobs",
    "cleanup_expired_async_jobs_task",
    "confirm_import_task",
    "enqueue_buyer_excel_export",
    "enqueue_report_export",
    "export_buyers_excel_task",
    "export_report_task",
    "get_async_job_download",
    "get_async_job_status",
]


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
    filters: dict[str, Any] | None = None,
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
        f = filters or {}
        content, log = BuyerAnalyticsService.export_report(
            db,
            ctx,
            report_type,
            file_format,
            params,
            group_id=UUID(f["group_id"]) if f.get("group_id") else None,
            department_id=UUID(f["department_id"]) if f.get("department_id") else None,
            owner_user_id=UUID(f["owner_user_id"]) if f.get("owner_user_id") else None,
            country_code=f.get("country_code"),
            market_region_id=UUID(f["market_region_id"]) if f.get("market_region_id") else None,
            buyer_source=f.get("buyer_source"),
            buyer_type=f.get("buyer_type"),
            product_group_id=UUID(f["product_group_id"]) if f.get("product_group_id") else None,
            status_filter=f.get("status_filter"),
            potential_level=f.get("potential_level"),
            assignment_status=f.get("assignment_status"),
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
    filters: dict[str, Any] | None = None,
) -> dict[str, str]:
    with SessionLocal() as db:
        _execute_report_export(
            db,
            job_id=job_id,
            actor_user_id=UUID(actor_user_id),
            report_type=report_type,
            file_format=file_format,
            period_payload=period_payload,
            filters=filters,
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
    filters: dict[str, Any] | None = None,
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
                filters,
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
            filters=filters,
        )

    latest = _read_meta(job_id) or meta
    return {
        "job_id": job_id,
        "job_type": job_type,
        "status": latest["status"],
        "created_at": created_at,
    }
