"""Celery async export tasks for Module 2 (02-opportunity) per AGENTS.md & api-conventions.md §5."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from app.core.async_jobs import (
    artifact_path,
    is_sqlite_session,
    read_meta,
    register_download_verifier,
    write_meta,
)
from app.core.celery_app import celery_app
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.exceptions import ForbiddenError, ValidationAppError
from app.core.schemas import PeriodFilterParams
from app.shared.auth.context import AccessContext, build_access_context
from app.shared.enums import UserRole
from app.shared.models import User


def _verify_opportunity_data_download(
    db: Session, meta: dict[str, Any], ctx: AccessContext
) -> None:
    _ = meta
    from app.modules.opportunity.analytics_service import OpportunityAnalyticsService

    OpportunityAnalyticsService.ensure_can_export_opportunity_excel(db, ctx)


def _verify_opportunity_report_download(
    db: Session, meta: dict[str, Any], ctx: AccessContext
) -> None:
    from app.modules.opportunity.analytics_service import OpportunityAnalyticsService

    OpportunityAnalyticsService.ensure_can_export_reports(db, ctx)
    metric_group = str(meta.get("metric_group") or "")
    if ctx.role == UserRole.DIRECTOR_ASSISTANT and metric_group:
        allowed, _ = ctx.allowed_departments_for_report(metric_group, require_export=True)
        if not allowed:
            raise ForbiddenError(
                "FORBIDDEN_REPORT_TYPE",
                "Quyết định ủy quyền hiện tại không còn bao gồm quyền xuất nhóm báo cáo này.",
            )


register_download_verifier("opportunity_data", _verify_opportunity_data_download)
register_download_verifier("opportunity_report", _verify_opportunity_report_download)


def _deserialize_report_filters(raw_filters: dict[str, Any]) -> dict[str, Any]:
    uuid_keys = {"group_id", "department_id", "owner_user_id", "buyer_id", "product_group_id"}
    dec_keys = {
        "estimated_profit_min",
        "estimated_profit_max",
        "actual_order_profit_min",
        "actual_order_profit_max",
    }
    parsed: dict[str, Any] = {}
    for k, v in raw_filters.items():
        if v is None or v == "":
            continue
        if k in uuid_keys:
            parsed[k] = UUID(str(v))
        elif k in dec_keys:
            parsed[k] = Decimal(str(v))
        else:
            parsed[k] = v
    return parsed


def _serialize_report_filters(filters: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in filters.items():
        if v is None:
            continue
        if isinstance(v, UUID):
            out[k] = str(v)
        elif isinstance(v, Decimal):
            out[k] = format(v, "f")
        else:
            out[k] = v
    return out


def _execute_opportunities_excel_export(
    db: Session,
    *,
    job_id: str,
    actor_user_id: UUID,
) -> None:
    from app.modules.opportunity.analytics_service import OpportunityAnalyticsService

    meta = read_meta(job_id) or {"job_id": job_id, "job_type": "opportunity_data_export_excel"}
    meta["status"] = "processing"
    write_meta(job_id, meta)
    try:
        user = db.get(User, actor_user_id)
        if user is None or not user.is_active:
            raise ValueError("Tài khoản tạo tác vụ không còn hoạt động.")
        ctx = build_access_context(db, user)
        xlsx_bytes, log_id, row_count = (
            OpportunityAnalyticsService.export_opportunities_excel_with_count(db, ctx)
        )
        out_path = artifact_path(job_id, "xlsx")
        out_path.write_bytes(xlsx_bytes)
        meta.update(
            {
                "status": "completed",
                "completed_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
                "artifact_path": str(out_path),
                "file_name": "vietdelta-opportunities.xlsx",
                "media_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                "row_count": row_count,
                "export_log_id": str(log_id),
                "error": None,
            }
        )
        write_meta(job_id, meta)
    except Exception as exc:
        meta.update(
            {
                "status": "failed",
                "completed_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
                "error": str(exc)[:500],
            }
        )
        write_meta(job_id, meta)


def _execute_opportunity_report_export(
    db: Session,
    *,
    job_id: str,
    actor_user_id: UUID,
    metric_group: str,
    file_format: str,
    period_payload: dict[str, Any],
    filters_payload: dict[str, Any],
) -> None:
    from app.modules.opportunity.analytics_service import OpportunityAnalyticsService

    fmt = file_format.strip().lower()
    job_type = (
        "opportunity_report_export_excel" if fmt == "xlsx" else "opportunity_report_export_pdf"
    )
    meta = read_meta(job_id) or {"job_id": job_id, "job_type": job_type}
    meta["status"] = "processing"
    write_meta(job_id, meta)
    try:
        user = db.get(User, actor_user_id)
        if user is None or not user.is_active:
            raise ValueError("Tài khoản tạo tác vụ không còn hoạt động.")
        ctx = build_access_context(db, user)
        params = PeriodFilterParams(**period_payload)
        filters = _deserialize_report_filters(filters_payload)
        content, log_id, row_count = OpportunityAnalyticsService.export_report_with_count(
            db, ctx, metric_group, fmt, params, **filters
        )
        out_path = artifact_path(job_id, fmt)
        out_path.write_bytes(content)
        media_type = (
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            if fmt == "xlsx"
            else "application/pdf"
        )
        meta.update(
            {
                "status": "completed",
                "completed_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
                "artifact_path": str(out_path),
                "file_name": f"vietdelta-opp-{metric_group}.{fmt}",
                "media_type": media_type,
                "row_count": row_count,
                "export_log_id": str(log_id),
                "error": None,
            }
        )
        write_meta(job_id, meta)
    except Exception as exc:
        meta.update(
            {
                "status": "failed",
                "completed_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
                "error": str(exc)[:500],
            }
        )
        write_meta(job_id, meta)


@celery_app.task(name="opportunity.export_opportunities_excel_async")
def export_opportunities_excel_task(
    job_id: str,
    actor_user_id: str,
) -> dict[str, str]:
    with SessionLocal() as db:
        _execute_opportunities_excel_export(
            db,
            job_id=job_id,
            actor_user_id=UUID(actor_user_id),
        )
    return {"job_id": job_id}


@celery_app.task(name="opportunity.export_report_async")
def export_opportunity_report_task(
    job_id: str,
    actor_user_id: str,
    metric_group: str,
    file_format: str,
    period_payload: dict[str, Any],
    filters_payload: dict[str, Any],
) -> dict[str, str]:
    with SessionLocal() as db:
        _execute_opportunity_report_export(
            db,
            job_id=job_id,
            actor_user_id=UUID(actor_user_id),
            metric_group=metric_group,
            file_format=file_format,
            period_payload=period_payload,
            filters_payload=filters_payload,
        )
    return {"job_id": job_id}


def enqueue_opportunity_excel_export(
    db: Session,
    ctx: AccessContext,
) -> dict[str, Any]:
    from app.modules.opportunity.analytics_service import OpportunityAnalyticsService

    OpportunityAnalyticsService.ensure_can_export_opportunity_excel(db, ctx)
    job_id = str(uuid4())
    created_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    meta = {
        "job_id": job_id,
        "job_type": "opportunity_data_export_excel",
        "export_kind": "opportunity_data",
        "owner_user_id": str(ctx.user_id),
        "owner_department_id": str(ctx.department_id) if ctx.department_id else None,
        "owner_group_id": str(ctx.group_id) if ctx.group_id else None,
        "status": "queued",
        "created_at": created_at,
    }
    write_meta(job_id, meta)

    settings = get_settings()
    dispatched_to_broker = False
    if settings.app_env.strip().lower() not in {"test", "testing"} and not is_sqlite_session(db):
        try:
            export_opportunities_excel_task.delay(job_id, str(ctx.user_id))
            dispatched_to_broker = True
        except Exception:
            dispatched_to_broker = False

    if not dispatched_to_broker:
        _execute_opportunities_excel_export(
            db,
            job_id=job_id,
            actor_user_id=ctx.user_id,
        )

    latest = read_meta(job_id) or meta
    return {
        "job_id": job_id,
        "job_type": meta["job_type"],
        "status": latest["status"],
        "created_at": created_at,
    }


def enqueue_opportunity_report_export(
    db: Session,
    ctx: AccessContext,
    *,
    metric_group: str,
    file_format: str,
    params: PeriodFilterParams,
    filters: dict[str, Any],
) -> dict[str, Any]:
    from app.modules.opportunity.analytics_service import (
        METRIC_GROUPS,
        OpportunityAnalyticsService,
    )

    OpportunityAnalyticsService.ensure_can_export_reports(db, ctx)
    if metric_group not in METRIC_GROUPS:
        raise ValidationAppError("INVALID_METRIC_GROUP", f"Nhóm chỉ số '{metric_group}' không hợp lệ.")
    fmt = file_format.strip().lower()
    if fmt not in {"xlsx", "pdf"}:
        raise ValidationAppError("INVALID_FORMAT", "Chỉ hỗ trợ xuất định dạng xlsx hoặc pdf.")
    if ctx.role == UserRole.DIRECTOR_ASSISTANT:
        allowed, _ = ctx.allowed_departments_for_report(metric_group, require_export=True)
        if not allowed:
            raise ForbiddenError(
                "FORBIDDEN_REPORT_TYPE",
                f"Quyết định ủy quyền không bao gồm quyền xuất nhóm báo cáo '{metric_group}'.",
            )

    job_id = str(uuid4())
    created_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    job_type = (
        "opportunity_report_export_excel" if fmt == "xlsx" else "opportunity_report_export_pdf"
    )
    meta = {
        "job_id": job_id,
        "job_type": job_type,
        "export_kind": "opportunity_report",
        "metric_group": metric_group,
        "owner_user_id": str(ctx.user_id),
        "owner_department_id": str(ctx.department_id) if ctx.department_id else None,
        "owner_group_id": str(ctx.group_id) if ctx.group_id else None,
        "status": "queued",
        "created_at": created_at,
    }
    write_meta(job_id, meta)

    period_payload = {
        "period": params.period,
        "date_from": params.date_from.isoformat() if params.date_from else None,
        "date_to": params.date_to.isoformat() if params.date_to else None,
        "compare_previous": params.compare_previous,
        "timezone": params.timezone_name,
    }
    serialized_filters = _serialize_report_filters(filters)

    settings = get_settings()
    dispatched_to_broker = False
    if settings.app_env.strip().lower() not in {"test", "testing"} and not is_sqlite_session(db):
        try:
            export_opportunity_report_task.delay(
                job_id,
                str(ctx.user_id),
                metric_group,
                fmt,
                period_payload,
                serialized_filters,
            )
            dispatched_to_broker = True
        except Exception:
            dispatched_to_broker = False

    if not dispatched_to_broker:
        _execute_opportunity_report_export(
            db,
            job_id=job_id,
            actor_user_id=ctx.user_id,
            metric_group=metric_group,
            file_format=fmt,
            period_payload=period_payload,
            filters_payload=serialized_filters,
        )

    latest = read_meta(job_id) or meta
    return {
        "job_id": job_id,
        "job_type": job_type,
        "status": latest["status"],
        "created_at": created_at,
    }
