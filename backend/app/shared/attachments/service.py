"""Secure shared attachment storage & access control (Decision B5)."""

import hashlib
import os
import re
from datetime import UTC, datetime
from pathlib import Path
from tempfile import gettempdir
from uuid import UUID, uuid4

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenError, NotFoundError, ValidationAppError
from app.shared.audit import AuditService
from app.shared.auth.context import AccessContext
from app.shared.enums import UserRole
from app.shared.models import Attachment

MAX_ATTACHMENT_BYTES = 15 * 1024 * 1024  # 15 MB

ALLOWED_EXTENSIONS: dict[str, set[str]] = {
    ".pdf": {"application/pdf"},
    ".xlsx": {
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/octet-stream",
    },
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/octet-stream",
    },
    ".png": {"image/png"},
    ".jpg": {"image/jpeg"},
    ".jpeg": {"image/jpeg"},
    ".webp": {"image/webp"},
    ".txt": {"text/plain"},
}

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._\-\s\u00C0-\u1EF9]+")


def _attachments_dir() -> Path:
    base = Path(
        os.environ.get("ATTACHMENTS_STORAGE_DIR")
        or (Path(gettempdir()) / "nuoiheomo_attachments")
    )
    base.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(base, 0o700)
    except OSError:
        pass
    return base


def _resolve_contained_path(base: Path, storage_key: str) -> Path:
    if "/" in storage_key or "\\" in storage_key or ".." in storage_key:
        raise NotFoundError("ATTACHMENT_NOT_FOUND", "Không tìm thấy tài liệu đính kèm.")
    base_res = base.resolve()
    cand = (base_res / storage_key).resolve()
    if not cand.is_relative_to(base_res):
        raise NotFoundError("ATTACHMENT_NOT_FOUND", "Không tìm thấy tài liệu đính kèm.")
    return cand


def _sanitize_filename(raw_name: str) -> str:
    base = Path(raw_name or "file.bin").name.strip()
    cleaned = _SAFE_FILENAME_RE.sub("_", base).strip(" .")
    return cleaned[:200] or "attachment.bin"


def _validate_magic_bytes(ext: str, data: bytes) -> None:
    if not data:
        raise ValidationAppError("EMPTY_ATTACHMENT", "Tệp đính kèm không được rỗng.")
    if ext == ".pdf" and not data.startswith(b"%PDF"):
        raise ValidationAppError("INVALID_FILE_CONTENT", "Nội dung tệp không phải định dạng PDF hợp lệ.")
    if ext in {".xlsx", ".docx"} and not data.startswith(b"PK\x03\x04"):
        raise ValidationAppError("INVALID_FILE_CONTENT", "Nội dung tệp Office không hợp lệ.")
    if ext == ".png" and not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValidationAppError("INVALID_FILE_CONTENT", "Nội dung tệp không phải ảnh PNG hợp lệ.")
    if ext in {".jpg", ".jpeg"} and not data.startswith(b"\xff\xd8\xff"):
        raise ValidationAppError("INVALID_FILE_CONTENT", "Nội dung tệp không phải ảnh JPEG hợp lệ.")
    if ext == ".webp" and not (len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"):
        raise ValidationAppError("INVALID_FILE_CONTENT", "Nội dung tệp không phải ảnh WEBP hợp lệ.")


async def read_attachment_bytes_limited(upload: UploadFile) -> bytes:
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await upload.read(256 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > MAX_ATTACHMENT_BYTES:
            raise ValidationAppError(
                "ATTACHMENT_TOO_LARGE",
                f"Dung lượng tệp đính kèm vượt quá giới hạn cho phép ({MAX_ATTACHMENT_BYTES // (1024 * 1024)} MB).",
            )
        chunks.append(chunk)
    return b"".join(chunks)


class AttachmentService:
    @staticmethod
    def _ensure_can_access_department(ctx: AccessContext, department_id: UUID) -> None:
        if ctx.role == UserRole.IT_ADMIN:
            raise ForbiddenError(
                "FORBIDDEN_IT_ATTACHMENT",
                "Bộ phận IT không có quyền truy cập tệp tài liệu kinh doanh.",
            )
        if ctx.role == UserRole.DIRECTOR_ASSISTANT and not ctx.active_delegations:
            raise ForbiddenError(
                "FORBIDDEN_NO_ACTIVE_DELEGATION",
                "Trợ lý Giám đốc cần quyết định ủy quyền đang hiệu lực.",
            )
        if not ctx.can_read_department(department_id):
            raise NotFoundError("ATTACHMENT_NOT_FOUND", "Không tìm thấy tài liệu đính kèm.")

    @classmethod
    def store_bytes(
        cls,
        db: Session,
        ctx: AccessContext,
        *,
        module_name: str,
        entity_type: str,
        entity_id: UUID,
        department_id: UUID,
        file_name: str,
        content_type: str | None,
        data: bytes,
        auto_commit: bool = True,
    ) -> Attachment:
        cls._ensure_can_access_department(ctx, department_id)
        if len(data) == 0:
            raise ValidationAppError("EMPTY_ATTACHMENT", "Tệp đính kèm không được rỗng.")
        if len(data) > MAX_ATTACHMENT_BYTES:
            raise ValidationAppError(
                "ATTACHMENT_TOO_LARGE",
                f"Dung lượng tệp đính kèm vượt quá {MAX_ATTACHMENT_BYTES // (1024 * 1024)} MB.",
            )

        safe_name = _sanitize_filename(file_name)
        ext = Path(safe_name).suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise ValidationAppError(
                "UNSUPPORTED_ATTACHMENT_TYPE",
                "Chỉ hỗ trợ định dạng tệp: PDF, XLSX, DOCX, PNG, JPG, JPEG, WEBP, TXT.",
            )
        _validate_magic_bytes(ext, data)

        norm_ct = (content_type or "").split(";")[0].strip().lower()
        if not norm_ct or norm_ct not in ALLOWED_EXTENSIONS[ext]:
            norm_ct = sorted(ALLOWED_EXTENSIONS[ext])[0]

        checksum = hashlib.sha256(data).hexdigest()
        att_id = uuid4()
        storage_key = f"{att_id}{ext}"
        dest_path = _resolve_contained_path(_attachments_dir(), storage_key)
        dest_path.write_bytes(data)

        row = Attachment(
            id=att_id,
            module_name=module_name.strip(),
            entity_type=entity_type.strip(),
            entity_id=entity_id,
            department_id=department_id,
            file_name=safe_name,
            content_type=norm_ct,
            file_size_bytes=len(data),
            sha256_checksum=checksum,
            storage_key=storage_key,
            uploaded_by_user_id=ctx.user_id,
            uploaded_at=datetime.now(UTC),
            is_active=True,
        )
        db.add(row)
        db.flush()

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=department_id,
            module_name=module_name,
            entity_type="attachment",
            entity_id=row.id,
            action="attachment.uploaded",
            after_data={
                "entity_type": entity_type,
                "entity_id": str(entity_id),
                "file_name": safe_name,
                "file_size_bytes": len(data),
                "sha256_checksum": checksum,
            },
        )
        if auto_commit:
            db.commit()
            db.refresh(row)
        return row

    @classmethod
    def list_for_entity(
        cls,
        db: Session,
        ctx: AccessContext,
        *,
        module_name: str,
        entity_type: str,
        entity_id: UUID,
    ) -> list[Attachment]:
        if ctx.role == UserRole.IT_ADMIN:
            raise ForbiddenError(
                "FORBIDDEN_IT_ATTACHMENT",
                "Bộ phận IT không có quyền xem tệp tài liệu kinh doanh.",
            )
        stmt = select(Attachment).where(
            Attachment.module_name == module_name,
            Attachment.entity_type == entity_type,
            Attachment.entity_id == entity_id,
            Attachment.is_active.is_(True),
        )
        if ctx.allowed_department_ids is not None:
            if not ctx.allowed_department_ids:
                return []
            stmt = stmt.where(Attachment.department_id.in_(ctx.allowed_department_ids))
        return list(db.scalars(stmt.order_by(Attachment.uploaded_at.desc())).all())

    @classmethod
    def get_for_download(
        cls, db: Session, attachment_id: UUID, ctx: AccessContext
    ) -> tuple[Attachment, bytes]:
        row = db.get(Attachment, attachment_id)
        if row is None or not row.is_active:
            raise NotFoundError("ATTACHMENT_NOT_FOUND", "Không tìm thấy tài liệu đính kèm.")
        cls._ensure_can_access_department(ctx, row.department_id)

        # Additional owner check for sales_rep on opportunity/activity attachments if uploaded by another sales rep
        if ctx.role == UserRole.SALES_REP and row.department_id != ctx.department_id:
            raise NotFoundError("ATTACHMENT_NOT_FOUND", "Không tìm thấy tài liệu đính kèm.")

        file_path = _resolve_contained_path(_attachments_dir(), row.storage_key)
        if not file_path.is_file():
            raise NotFoundError("ATTACHMENT_FILE_MISSING", "Tệp đính kèm không còn tồn tại trên hệ thống lưu trữ.")
        return row, file_path.read_bytes()
