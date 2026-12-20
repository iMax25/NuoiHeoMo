from datetime import datetime
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import ForbiddenError, ValidationAppError
from app.core.schemas import BaseSchema
from app.shared.attachments.service import AttachmentService, read_attachment_bytes_limited
from app.shared.auth.context import AccessContext, get_current_access_context
from app.shared.enums import UserRole

attachments_router = APIRouter(prefix="/attachments", tags=["Shared Attachments"])


class AttachmentOut(BaseSchema):
    id: UUID
    module_name: str
    entity_type: str
    entity_id: UUID
    department_id: UUID
    file_name: str
    content_type: str
    file_size_bytes: int
    sha256_checksum: str
    uploaded_by_user_id: UUID
    uploaded_at: datetime


@attachments_router.post("", response_model=AttachmentOut, status_code=status.HTTP_201_CREATED)
async def upload_attachment(
    module_name: str = Form(...),
    entity_type: str = Form(...),
    entity_id: UUID = Form(...),
    department_id: UUID | None = Form(default=None),
    file: UploadFile = File(...),
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> AttachmentOut:
    if ctx.role == UserRole.IT_ADMIN:
        raise ForbiddenError("FORBIDDEN_IT_ATTACHMENT", "Bộ phận IT không tải lên tài liệu kinh doanh.")
    resolved_dept = department_id or ctx.department_id
    if resolved_dept is None:
        raise ValidationAppError("DEPARTMENT_REQUIRED", "Bắt buộc xác định phòng kinh doanh cho tài liệu đính kèm.")
    if ctx.role in {UserRole.SALES_REP, UserRole.DEPT_MANAGER}:
        resolved_dept = ctx.department_id  # Server-enforced department binding
        assert resolved_dept is not None
    data = await read_attachment_bytes_limited(file)
    row = AttachmentService.store_bytes(
        db,
        ctx,
        module_name=module_name,
        entity_type=entity_type,
        entity_id=entity_id,
        department_id=resolved_dept,
        file_name=file.filename or "attachment.bin",
        content_type=file.content_type,
        data=data,
    )
    return AttachmentOut.model_validate(row)


@attachments_router.get("", response_model=list[AttachmentOut])
def list_attachments(
    module_name: str = Query(...),
    entity_type: str = Query(...),
    entity_id: UUID = Query(...),
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[AttachmentOut]:
    rows = AttachmentService.list_for_entity(
        db,
        ctx,
        module_name=module_name,
        entity_type=entity_type,
        entity_id=entity_id,
    )
    return [AttachmentOut.model_validate(r) for r in rows]


@attachments_router.get("/{attachment_id}/download")
def download_attachment(
    attachment_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> Response:
    row, content = AttachmentService.get_for_download(db, attachment_id, ctx)
    safe_disposition = quote(row.file_name)
    return Response(
        content=content,
        media_type=row.content_type,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{safe_disposition}",
            "X-Content-Type-Options": "nosniff",
        },
    )
