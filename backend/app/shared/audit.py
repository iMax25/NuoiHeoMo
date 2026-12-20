from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import ForbiddenError
from app.core.middleware import get_client_ip, get_request_id, get_user_agent
from app.core.schemas import BaseSchema, PaginatedResponse, PaginationMeta
from app.shared.enums import UserRole
from app.shared.models import AuditLog


class AuditService:
    """Append-only audit service executed within the caller's DB transaction."""

    @staticmethod
    def record(
        db: Session,
        *,
        actor_user_id: UUID,
        actor_role: str,
        module_name: str,
        entity_type: str,
        action: str,
        entity_id: UUID | None = None,
        department_id: UUID | None = None,
        delegation_grant_id: UUID | None = None,
        before_data: dict[str, Any] | None = None,
        after_data: dict[str, Any] | None = None,
        reason: str | None = None,
    ) -> AuditLog:
        entry = AuditLog(
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            delegation_grant_id=delegation_grant_id,
            department_id=department_id,
            module_name=module_name,
            entity_type=entity_type,
            entity_id=entity_id,
            action=action,
            before_data=before_data,
            after_data=after_data,
            reason=reason,
            ip_address=get_client_ip(),
            user_agent=get_user_agent(),
            request_id=get_request_id(),
        )
        db.add(entry)
        return entry


class AuditLogOut(BaseSchema):
    id: UUID
    occurred_at: datetime
    actor_user_id: UUID
    actor_role: str
    delegation_grant_id: UUID | None
    department_id: UUID | None
    module_name: str
    entity_type: str
    entity_id: UUID | None
    action: str
    before_data: dict[str, Any] | None
    after_data: dict[str, Any] | None
    reason: str | None
    ip_address: str | None
    request_id: str | None

    @field_validator("ip_address", mode="before")
    @classmethod
    def _coerce_ip_address(cls, v: Any) -> str | None:
        if v is None:
            return None
        return str(v)


def build_audit_router() -> APIRouter:
    from app.shared.auth.context import AccessContext, get_current_access_context

    audit_router = APIRouter(prefix="/audit-logs", tags=["Audit Logs"])

    @audit_router.get("", response_model=PaginatedResponse[AuditLogOut])
    def query_audit_logs(
        module_name: str | None = Query(default=None),
        entity_type: str | None = Query(default=None),
        action: str | None = Query(default=None),
        actor_user_id: UUID | None = Query(default=None),
        department_id: UUID | None = Query(default=None),
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=20, ge=1, le=100),
        db: Session = Depends(get_db),
        ctx: AccessContext = Depends(get_current_access_context),
    ) -> PaginatedResponse[AuditLogOut]:
        if not (ctx.role in {UserRole.DIRECTOR, UserRole.IT_ADMIN} or ctx.has_director_authority()):
            raise ForbiddenError(
                code="FORBIDDEN_AUDIT_ACCESS",
                message="Chỉ Giám đốc, Trợ lý được ủy quyền toàn quyền hoặc IT mới có quyền tra cứu nhật ký hệ thống.",
            )

        stmt = select(AuditLog)
        technical_audit_modules = {"shared-auth", "shared-catalogs", "system"}
        restricted_it_entity_types = {"delegation_grant", "role_export_policy"}
        if ctx.role == UserRole.IT_ADMIN:
            if module_name and module_name not in technical_audit_modules:
                raise ForbiddenError(
                    code="FORBIDDEN_IT_BUSINESS_AUDIT",
                    message="Bộ phận IT chỉ xem nhật ký kỹ thuật/quản trị hệ thống, không được xem nhật ký dữ liệu kinh doanh.",
                )
            if entity_type and entity_type in restricted_it_entity_types:
                raise ForbiddenError(
                    code="FORBIDDEN_IT_BUSINESS_AUDIT",
                    message="Bộ phận IT không được xem nhật ký ủy quyền hoặc chính sách xuất dữ liệu kinh doanh.",
                )
            stmt = stmt.where(
                AuditLog.module_name.in_(technical_audit_modules),
                AuditLog.entity_type.not_in(restricted_it_entity_types),
            )
        elif ctx.role == UserRole.DIRECTOR_ASSISTANT and ctx.allowed_department_ids is not None:
            if not ctx.allowed_department_ids:
                return PaginatedResponse[AuditLogOut](
                    items=[],
                    pagination=PaginationMeta.build(page=page, page_size=page_size, total_items=0),
                )
            stmt = stmt.where(AuditLog.department_id.in_(ctx.allowed_department_ids))

        if module_name:
            stmt = stmt.where(AuditLog.module_name == module_name)
        if entity_type:
            stmt = stmt.where(AuditLog.entity_type == entity_type)
        if action:
            stmt = stmt.where(AuditLog.action == action)
        if actor_user_id:
            stmt = stmt.where(AuditLog.actor_user_id == actor_user_id)
        if department_id:
            stmt = stmt.where(AuditLog.department_id == department_id)

        total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        rows = db.scalars(
            stmt.order_by(AuditLog.occurred_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()

        items = [AuditLogOut.model_validate(r) for r in rows]

        return PaginatedResponse[AuditLogOut](
            items=items,
            pagination=PaginationMeta.build(page=page, page_size=page_size, total_items=total),
        )

    return audit_router
