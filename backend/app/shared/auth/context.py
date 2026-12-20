from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import UnauthorizedError
from app.core.security import decode_token
from app.shared.enums import (
    DelegationAccessLevel,
    DelegationScopeType,
    DelegationStatus,
    UserRole,
)
from app.shared.models import DelegationGrant, Department, User

bearer_scheme = HTTPBearer(auto_error=False)


def _as_utc(dt: datetime) -> datetime:
    return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)


@dataclass(frozen=True)
class ActiveDelegation:
    grant_id: UUID
    access_level: DelegationAccessLevel
    scope_type: DelegationScopeType
    scope_ids: frozenset[UUID]
    allowed_report_types: frozenset[str]
    expires_at: datetime
    # None means company-wide scope for this specific grant; otherwise exact department UUIDs
    resolved_department_ids: frozenset[UUID] | None = None


@dataclass(frozen=True)
class AccessContext:
    user_id: UUID
    email: str
    full_name: str
    role: UserRole
    department_id: UUID | None
    group_id: UUID | None
    # None means full company visibility; empty frozenset means zero business data visibility.
    allowed_department_ids: frozenset[UUID] | None
    active_delegations: tuple[ActiveDelegation, ...] = field(default_factory=tuple)

    @property
    def primary_delegation_grant_id(self) -> UUID | None:
        if not self.active_delegations:
            return None
        for d in self.active_delegations:
            if d.access_level == DelegationAccessLevel.FULL_DIRECTOR_AUTHORITY:
                return d.grant_id
        return self.active_delegations[0].grant_id

    @property
    def data_scope_label(self) -> str:
        if self.role == UserRole.DIRECTOR:
            return "company"
        if self.role == UserRole.GROUP_MANAGER:
            return "group"
        if self.role == UserRole.DEPT_MANAGER:
            return "department"
        if self.role == UserRole.SALES_REP:
            return "own"
        if self.role == UserRole.IT_ADMIN:
            return "technical_only"
        if self.role == UserRole.DIRECTOR_ASSISTANT:
            return "delegated_scoped" if self.active_delegations else "none"
        return "none"

    def has_director_authority(self, department_id: UUID | None = None) -> bool:
        if self.role == UserRole.DIRECTOR:
            return True
        if department_id is None:
            return any(
                d.access_level == DelegationAccessLevel.FULL_DIRECTOR_AUTHORITY
                and d.scope_type == DelegationScopeType.COMPANY
                for d in self.active_delegations
            )
        return any(
            d.access_level == DelegationAccessLevel.FULL_DIRECTOR_AUTHORITY
            and (
                d.resolved_department_ids is None
                or department_id in d.resolved_department_ids
            )
            for d in self.active_delegations
        )

    def has_any_full_director_delegation(self) -> bool:
        return self.role == UserRole.DIRECTOR or any(
            d.access_level == DelegationAccessLevel.FULL_DIRECTOR_AUTHORITY
            for d in self.active_delegations
        )

    def can_read_department(self, department_id: UUID) -> bool:
        if self.allowed_department_ids is None:
            return True
        return department_id in self.allowed_department_ids

    def can_export_via_delegation(self) -> bool:
        return any(
            d.access_level
            in {
                DelegationAccessLevel.READ_AND_EXPORT,
                DelegationAccessLevel.FULL_DIRECTOR_AUTHORITY,
            }
            for d in self.active_delegations
        )

    def allowed_departments_for_export(self) -> frozenset[UUID] | None:
        """Compute exact department scope from export-capable grants only (prevents cross-grant privilege confusion)."""
        if self.role == UserRole.DIRECTOR:
            return None
        if self.role != UserRole.DIRECTOR_ASSISTANT:
            return self.allowed_department_ids

        export_grants = [
            d
            for d in self.active_delegations
            if d.access_level
            in {
                DelegationAccessLevel.READ_AND_EXPORT,
                DelegationAccessLevel.FULL_DIRECTOR_AUTHORITY,
            }
        ]
        if not export_grants:
            return frozenset()
        allowed: set[UUID] = set()
        for d in export_grants:
            if d.resolved_department_ids is None:
                return None
            allowed.update(d.resolved_department_ids)
        return frozenset(allowed)

    def allowed_departments_for_report(
        self, report_type: str, *, require_export: bool = False
    ) -> tuple[bool, frozenset[UUID] | None]:
        """Return (is_authorized, department_scope_or_none) strictly per matching delegation grant."""
        if self.role == UserRole.DIRECTOR:
            return True, None
        if self.role != UserRole.DIRECTOR_ASSISTANT:
            return True, self.allowed_department_ids

        matching = [
            d
            for d in self.active_delegations
            if ("ALL" in d.allowed_report_types or report_type in d.allowed_report_types)
            and (
                not require_export
                or d.access_level
                in {
                    DelegationAccessLevel.READ_AND_EXPORT,
                    DelegationAccessLevel.FULL_DIRECTOR_AUTHORITY,
                }
            )
        ]
        if not matching:
            return False, frozenset()

        allowed: set[UUID] = set()
        for d in matching:
            if d.resolved_department_ids is None:
                return True, None
            allowed.update(d.resolved_department_ids)
        return True, frozenset(allowed)


def _resolve_active_delegations(
    db: Session, user_id: UUID, now_utc: datetime
) -> tuple[ActiveDelegation, ...]:
    grants = db.scalars(
        select(DelegationGrant).where(
            DelegationGrant.grantee_user_id == user_id,
            DelegationGrant.status == DelegationStatus.ACTIVE,
        )
    ).all()

    active: list[ActiveDelegation] = []
    for grant in grants:
        starts_at = _as_utc(grant.starts_at)
        expires_at = _as_utc(grant.expires_at)
        if starts_at <= now_utc < expires_at:
            scope_type = DelegationScopeType(grant.scope_type)
            parsed_scope_ids = frozenset(UUID(str(sid)) for sid in (grant.scope_ids or []))
            resolved_depts: frozenset[UUID] | None
            if scope_type == DelegationScopeType.COMPANY:
                resolved_depts = None
            elif scope_type == DelegationScopeType.DEPARTMENTS:
                resolved_depts = parsed_scope_ids
            elif scope_type == DelegationScopeType.GROUPS and parsed_scope_ids:
                dept_ids = db.scalars(
                    select(Department.id).where(Department.group_id.in_(parsed_scope_ids))
                ).all()
                resolved_depts = frozenset(dept_ids)
            else:
                resolved_depts = frozenset()

            active.append(
                ActiveDelegation(
                    grant_id=grant.id,
                    access_level=DelegationAccessLevel(grant.access_level),
                    scope_type=scope_type,
                    scope_ids=parsed_scope_ids,
                    allowed_report_types=frozenset(grant.allowed_report_types or []),
                    expires_at=expires_at,
                    resolved_department_ids=resolved_depts,
                )
            )
    return tuple(active)


def _resolve_allowed_departments(
    db: Session,
    user: User,
    role: UserRole,
    active_delegations: tuple[ActiveDelegation, ...],
) -> frozenset[UUID] | None:
    if role == UserRole.DIRECTOR:
        return None

    allowed: set[UUID] = set()
    has_company_scope = False

    if role in {UserRole.SALES_REP, UserRole.DEPT_MANAGER}:
        if user.department_id is not None:
            allowed.add(user.department_id)
    elif role == UserRole.GROUP_MANAGER and user.group_id is not None:
        dept_ids = db.scalars(
            select(Department.id).where(Department.group_id == user.group_id)
        ).all()
        allowed.update(dept_ids)

    for delegation in active_delegations:
        if delegation.resolved_department_ids is None:
            has_company_scope = True
            break
        allowed.update(delegation.resolved_department_ids)

    if has_company_scope:
        return None
    return frozenset(allowed)


def build_access_context(db: Session, user: User) -> AccessContext:
    role = UserRole(user.role)
    now_utc = datetime.now(UTC)
    active_delegations = _resolve_active_delegations(db, user.id, now_utc)
    allowed_department_ids = _resolve_allowed_departments(db, user, role, active_delegations)
    return AccessContext(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=role,
        department_id=user.department_id,
        group_id=user.group_id,
        allowed_department_ids=allowed_department_ids,
        active_delegations=active_delegations,
    )


def get_current_access_context(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> AccessContext:
    if credentials is None or not credentials.credentials:
        raise UnauthorizedError("Thiếu thông tin xác thực Bearer token.")

    payload = decode_token(credentials.credentials, expected_type="access")
    try:
        user_id = UUID(str(payload["sub"]))
        token_version = int(payload["ver"])
    except (KeyError, ValueError, TypeError) as exc:
        raise UnauthorizedError("Nội dung token không hợp lệ.") from exc

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise UnauthorizedError("Tài khoản đã bị khóa hoặc không còn hiệu lực.")
    if user.token_version != token_version:
        raise UnauthorizedError("Phiên đăng nhập đã bị thu hồi. Vui lòng đăng nhập lại.")

    return build_access_context(db, user)
