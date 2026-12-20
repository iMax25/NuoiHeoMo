from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from fastapi.responses import Response
from pydantic import Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.excel_utils import read_upload_bytes_limited
from app.core.schemas import BaseSchema
from app.modules.buyer.import_export_service import BuyerImportExportService
from app.modules.buyer.models import BuyerImportJob, BuyerImportRow
from app.modules.buyer.profile360_service import Buyer360ProfileOut, Buyer360Service
from app.modules.buyer.tasks import (
    enqueue_buyer_excel_export,
    get_async_job_download,
    get_async_job_status,
)
from app.shared.auth.context import AccessContext, get_current_access_context

import_export_router = APIRouter(tags=["Module 01 — Buyer 360°, Excel Import & Export"])


class ImportRowOut(BaseSchema):
    id: UUID
    row_number: int
    raw_payload: dict[str, Any]
    normalized_payload: dict[str, Any] | None
    validation_errors: list[str]
    matched_master_id: UUID | None = None
    duplicate_candidates: list[dict[str, Any]]
    resolution_action: str
    target_buyer_id: UUID | None
    created_buyer_id: UUID | None


class ImportJobSummaryOut(BaseSchema):
    id: UUID
    department_id: UUID
    uploaded_by_user_id: UUID
    file_name: str
    status: str
    total_rows: int
    valid_rows: int
    error_rows: int
    duplicate_warning_rows: int
    imported_rows: int
    skipped_rows: int
    confirmed_by_dept_mgr_id: UUID | None
    confirmed_at: datetime | None
    confirmation_note: str | None
    created_at: datetime
    completed_at: datetime | None


class ImportJobPreviewOut(ImportJobSummaryOut):
    rows: list[ImportRowOut]


class ImportRowResolutionRequest(BaseSchema):
    resolution_action: Literal[
        "create_new",
        "skip",
        "verified_update",
    ]
    target_buyer_id: UUID | None = None


class ImportConfirmRequest(BaseSchema):
    confirmation_note: str | None = Field(default=None, max_length=1000)


class BuyerExportRequest(BaseSchema):
    country_code: str | None = None
    status: str | None = None
    department_id: UUID | None = None


def _to_import_row_out(row: BuyerImportRow, ctx: AccessContext) -> ImportRowOut:
    from app.modules.buyer.master_service import BuyerMasterService

    out = ImportRowOut.model_validate(row)
    if not BuyerMasterService.can_observe_master(ctx):
        out.matched_master_id = None
    return out


def _to_preview_out(job: BuyerImportJob, ctx: AccessContext) -> ImportJobPreviewOut:
    return ImportJobPreviewOut(
        id=job.id,
        department_id=job.department_id,
        uploaded_by_user_id=job.uploaded_by_user_id,
        file_name=job.file_name,
        status=job.status,
        total_rows=job.total_rows,
        valid_rows=job.valid_rows,
        error_rows=job.error_rows,
        duplicate_warning_rows=job.duplicate_warning_rows,
        imported_rows=job.imported_rows,
        skipped_rows=job.skipped_rows,
        confirmed_by_dept_mgr_id=job.confirmed_by_dept_mgr_id,
        confirmed_at=job.confirmed_at,
        confirmation_note=job.confirmation_note,
        created_at=job.created_at,
        completed_at=job.completed_at,
        rows=[_to_import_row_out(r, ctx) for r in job.rows],
    )


@import_export_router.get("/buyers/{buyer_id}/profile-360", response_model=Buyer360ProfileOut)
def get_buyer_profile_360(
    buyer_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> Buyer360ProfileOut:
    return Buyer360Service.get_profile_360(db, buyer_id, ctx)


@import_export_router.post("/buyers/export")
def export_buyers_excel(
    payload: BuyerExportRequest | None = None,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> Response:
    req = payload or BuyerExportRequest()
    xlsx_bytes, log = BuyerImportExportService.export_buyers_excel(
        db,
        ctx,
        country_code=req.country_code,
        status_filter=req.status,
        department_id=req.department_id,
    )
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": 'attachment; filename="vietdelta-buyers.xlsx"',
            "X-Export-Log-ID": str(log.id),
            "X-Export-Row-Count": str(log.row_count),
        },
    )


@import_export_router.post("/buyers/export-jobs", status_code=status.HTTP_202_ACCEPTED)
def enqueue_buyers_excel_export_job(
    payload: BuyerExportRequest | None = None,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    req = payload or BuyerExportRequest()
    return enqueue_buyer_excel_export(
        db,
        ctx,
        country_code=req.country_code,
        status_filter=req.status,
        department_id=req.department_id,
    )


@import_export_router.get("/jobs/{job_id}")
def get_background_job_status(
    job_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return get_async_job_status(db, job_id, ctx)


@import_export_router.get("/jobs/{job_id}/download")
def download_background_job_artifact(
    job_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> Response:
    content, media_type, file_name = get_async_job_download(db, job_id, ctx)
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{file_name}"'},
    )


@import_export_router.get("/buyer-imports/template")
def download_buyer_import_template(
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> Response:
    content = BuyerImportExportService.generate_import_template(db, ctx=ctx)
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": 'attachment; filename="vietdelta-buyer-import-template.xlsx"'
        },
    )


@import_export_router.get("/buyer-imports", response_model=list[ImportJobSummaryOut])
def list_buyer_import_jobs(
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[ImportJobSummaryOut]:
    jobs = BuyerImportExportService.list_import_jobs(db, ctx)
    return [ImportJobSummaryOut.model_validate(j) for j in jobs]


@import_export_router.post(
    "/buyer-imports",
    response_model=ImportJobPreviewOut,
    status_code=status.HTTP_201_CREATED,
)
async def upload_buyer_import_excel(
    file: UploadFile = File(...),
    department_id: UUID | None = Form(default=None),
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> ImportJobPreviewOut:
    raw_bytes = await read_upload_bytes_limited(file)
    job = BuyerImportExportService.upload_and_preview_import(
        db,
        ctx,
        file_name=file.filename or "buyers.xlsx",
        file_bytes=raw_bytes,
        department_id=department_id,
    )
    return _to_preview_out(job, ctx)


@import_export_router.get("/buyer-imports/{job_id}/preview", response_model=ImportJobPreviewOut)
def get_buyer_import_preview(
    job_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> ImportJobPreviewOut:
    job = BuyerImportExportService.get_import_job(db, job_id, ctx)
    return _to_preview_out(job, ctx)


@import_export_router.get("/buyer-imports/{job_id}/errors-export")
def download_buyer_import_error_rows(
    job_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> Response:
    content = BuyerImportExportService.export_import_error_rows_excel(db, job_id, ctx)
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="vietdelta-import-errors-{job_id}.xlsx"'
        },
    )


@import_export_router.patch(
    "/buyer-imports/{job_id}/rows/{row_id}",
    response_model=ImportRowOut,
)
def update_import_row_resolution(
    job_id: UUID,
    row_id: UUID,
    payload: ImportRowResolutionRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> ImportRowOut:
    row: BuyerImportRow = BuyerImportExportService.update_import_row_resolution(
        db,
        job_id,
        row_id,
        ctx,
        resolution_action=payload.resolution_action,
        target_buyer_id=payload.target_buyer_id,
    )
    return _to_import_row_out(row, ctx)


@import_export_router.post(
    "/buyer-imports/{job_id}/confirm",
    response_model=ImportJobPreviewOut,
)
def confirm_buyer_import(
    job_id: UUID,
    payload: ImportConfirmRequest | None = None,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> ImportJobPreviewOut:
    req = payload or ImportConfirmRequest()
    job = BuyerImportExportService.confirm_and_commit_import(
        db,
        job_id,
        ctx,
        confirmation_note=req.confirmation_note,
    )
    return _to_preview_out(job, ctx)


@import_export_router.get("/export-logs")
def list_export_logs(
    limit: int = Query(default=50, ge=1, le=200),
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    from sqlalchemy import select

    from app.core.exceptions import ForbiddenError
    from app.modules.buyer.models import ExportLog
    from app.shared.enums import UserRole

    if not (ctx.role == UserRole.DIRECTOR or ctx.has_director_authority()):
        raise ForbiddenError(
            "FORBIDDEN_EXPORT_LOGS",
            "Chỉ Giám đốc (hoặc Trợ lý được ủy quyền toàn quyền) mới được xem nhật ký xuất dữ liệu kinh doanh.",
        )
    rows = db.scalars(
        select(ExportLog).order_by(ExportLog.exported_at.desc()).limit(limit)
    ).all()
    return [
        {
            "id": str(r.id),
            "exported_by_user_id": str(r.exported_by_user_id),
            "delegation_grant_id": str(r.delegation_grant_id) if r.delegation_grant_id else None,
            "export_kind": r.export_kind,
            "report_type": r.report_type,
            "file_format": r.file_format,
            "row_count": r.row_count,
            "scope_summary": r.scope_summary,
            "exported_at": r.exported_at.isoformat(),
        }
        for r in rows
    ]
