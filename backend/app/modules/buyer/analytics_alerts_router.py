from datetime import date
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import Response
from pydantic import Field, ValidationError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import ForbiddenError, ValidationAppError
from app.core.schemas import BaseSchema, PeriodFilterParams, PeriodKind
from app.modules.buyer.alerts_service import AlertEscalationService
from app.modules.buyer.analytics_service import BuyerAnalyticsService
from app.modules.buyer.tasks import enqueue_report_export
from app.shared.auth.context import AccessContext, get_current_access_context
from app.shared.enums import AlertStatus, UserRole

analytics_alerts_router = APIRouter(tags=["Module 01 — Reports & Alerts"])


class AlertStatusUpdateRequest(BaseSchema):
    status: AlertStatus
    resolution_reason: str | None = Field(default=None, max_length=1000)


class ReportExportRequest(BaseSchema):
    file_format: Literal["xlsx", "pdf"] = "xlsx"
    period: PeriodKind = "this_month"
    date_from: date | None = None
    date_to: date | None = None
    compare_previous: bool = True
    timezone: str = "Asia/Ho_Chi_Minh"
    group_id: UUID | None = None
    department_id: UUID | None = None
    owner_user_id: UUID | None = None
    country_code: str | None = None
    market_region_id: UUID | None = None
    buyer_source: str | None = None
    buyer_type: str | None = None
    product_group_id: UUID | None = None
    status: str | None = None
    potential_level: str | None = None
    assignment_status: str | None = None


def _build_period_params(
    *,
    period: PeriodKind,
    date_from: date | None,
    date_to: date | None,
    compare_previous: bool,
    timezone: str,
) -> PeriodFilterParams:
    try:
        return PeriodFilterParams(
            period=period,
            date_from=date_from,
            date_to=date_to,
            compare_previous=compare_previous,
            timezone=timezone,
        )
    except ValidationError as exc:
        first_msg = exc.errors()[0].get("msg", "Tham số lọc thời gian không hợp lệ.")
        clean_msg = first_msg.removeprefix("Value error, ").strip()
        raise ValidationAppError(
            code="INVALID_PERIOD_FILTER",
            message=clean_msg,
            details={"errors": [{"loc": e.get("loc"), "msg": e.get("msg")} for e in exc.errors()]},
        ) from exc


@analytics_alerts_router.get("/reports/{report_type}")
def get_report(
    report_type: str,
    period: PeriodKind = Query(default="this_month"),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    compare_previous: bool = Query(default=True),
    timezone: str = Query(default="Asia/Ho_Chi_Minh"),
    group_id: UUID | None = Query(default=None),
    department_id: UUID | None = Query(default=None),
    owner_user_id: UUID | None = Query(default=None),
    country_code: str | None = Query(default=None),
    market_region_id: UUID | None = Query(default=None),
    buyer_source: str | None = Query(default=None),
    buyer_type: str | None = Query(default=None),
    product_group_id: UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    potential_level: str | None = Query(default=None),
    assignment_status: str | None = Query(default=None),
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    params = _build_period_params(
        period=period,
        date_from=date_from,
        date_to=date_to,
        compare_previous=compare_previous,
        timezone=timezone,
    )
    return BuyerAnalyticsService.generate_report(
        db,
        ctx,
        report_type,
        params,
        group_id=group_id,
        department_id=department_id,
        owner_user_id=owner_user_id,
        country_code=country_code,
        market_region_id=market_region_id,
        buyer_source=buyer_source,
        buyer_type=buyer_type,
        product_group_id=product_group_id,
        status_filter=status_filter,
        potential_level=potential_level,
        assignment_status=assignment_status,
    )


@analytics_alerts_router.post("/reports/{report_type}/export")
def export_report(
    report_type: str,
    payload: ReportExportRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> Response:
    params = _build_period_params(
        period=payload.period,
        date_from=payload.date_from,
        date_to=payload.date_to,
        compare_previous=payload.compare_previous,
        timezone=payload.timezone,
    )
    content, log = BuyerAnalyticsService.export_report(
        db,
        ctx,
        report_type,
        payload.file_format,
        params,
        group_id=payload.group_id,
        department_id=payload.department_id,
        owner_user_id=payload.owner_user_id,
        country_code=payload.country_code,
        market_region_id=payload.market_region_id,
        buyer_source=payload.buyer_source,
        buyer_type=payload.buyer_type,
        product_group_id=payload.product_group_id,
        status_filter=payload.status,
        potential_level=payload.potential_level,
        assignment_status=payload.assignment_status,
    )
    media_type = (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        if payload.file_format == "xlsx"
        else "application/pdf"
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="vietdelta-{report_type}.{payload.file_format}"',
            "X-Export-Log-ID": str(log.id),
            "X-Export-Row-Count": str(log.row_count),
        },
    )


@analytics_alerts_router.post(
    "/reports/{report_type}/export-jobs",
    status_code=status.HTTP_202_ACCEPTED,
)
def enqueue_report_export_job(
    report_type: str,
    payload: ReportExportRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    params = _build_period_params(
        period=payload.period,
        date_from=payload.date_from,
        date_to=payload.date_to,
        compare_previous=payload.compare_previous,
        timezone=payload.timezone,
    )
    return enqueue_report_export(
        db,
        ctx,
        report_type=report_type,
        file_format=payload.file_format,
        params=params,
        filters={
            "group_id": str(payload.group_id) if payload.group_id else None,
            "department_id": str(payload.department_id) if payload.department_id else None,
            "owner_user_id": str(payload.owner_user_id) if payload.owner_user_id else None,
            "country_code": payload.country_code,
            "market_region_id": str(payload.market_region_id) if payload.market_region_id else None,
            "buyer_source": payload.buyer_source,
            "buyer_type": payload.buyer_type,
            "product_group_id": str(payload.product_group_id) if payload.product_group_id else None,
            "status_filter": payload.status,
            "potential_level": payload.potential_level,
            "assignment_status": payload.assignment_status,
        },
    )


@analytics_alerts_router.get("/alerts")
def list_alerts(
    status_filter: str | None = Query(default=None, alias="status"),
    alert_type: str | None = Query(default=None),
    assigned_to_me: bool = Query(default=False),
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return AlertEscalationService.list_alerts(
        db,
        ctx,
        status_filter=status_filter,
        alert_type=alert_type,
        assigned_to_me=assigned_to_me,
    )


@analytics_alerts_router.post("/alerts/sweep")
def run_alert_sweep_now(
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    if not (
        ctx.role in {UserRole.DEPT_MANAGER, UserRole.GROUP_MANAGER, UserRole.DIRECTOR}
        or ctx.has_director_authority()
    ):
        raise ForbiddenError("FORBIDDEN_ALERT_SWEEP", "Không có quyền kích hoạt quét cảnh báo kinh doanh thủ công.")
    return AlertEscalationService.run_sweep(db)


@analytics_alerts_router.patch("/alerts/{alert_id}/status")
def update_alert_status(
    alert_id: UUID,
    payload: AlertStatusUpdateRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return AlertEscalationService.update_alert_status(
        db,
        alert_id,
        ctx,
        new_status=payload.status,
        resolution_reason=payload.resolution_reason,
    )


@analytics_alerts_router.get("/alerts/{alert_id}/history")
def get_alert_history(
    alert_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return AlertEscalationService.get_alert_history(db, alert_id, ctx)
