from datetime import datetime
from uuid import UUID

from pydantic import EmailStr, Field, model_validator

from app.core.schemas import BaseSchema
from app.shared.enums import (
    DelegationAccessLevel,
    DelegationScopeType,
    DelegationStatus,
    UserRole,
)


class LocalLoginRequest(BaseSchema):
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)


class EntraAuthorizeRequest(BaseSchema):
    login_hint: EmailStr | None = None


class EntraAuthorizeResponse(BaseSchema):
    authorization_url: str
    state: str


class EntraCallbackRequest(BaseSchema):
    code: str | None = None
    state: str | None = None
    # Used only when ENTRA_AUTH_MODE=mock in dev/test
    mock_email: EmailStr | None = None
    mock_oid: str | None = None


class RefreshTokenRequest(BaseSchema):
    refresh_token: str = Field(min_length=10)


class TokenResponse(BaseSchema):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in_seconds: int


class ActiveDelegationOut(BaseSchema):
    grant_id: UUID
    access_level: DelegationAccessLevel
    scope_type: DelegationScopeType
    scope_ids: list[UUID]
    allowed_report_types: list[str]
    expires_at: datetime


class CurrentUserOut(BaseSchema):
    user_id: UUID
    email: str
    full_name: str
    role: UserRole
    department_id: UUID | None
    department_code: str | None = None
    department_name: str | None = None
    group_id: UUID | None
    group_code: str | None = None
    group_name: str | None = None
    data_scope: str
    has_director_authority: bool
    can_export_buyer_excel: bool = False
    can_export_opportunity_excel: bool = False
    can_export_reports: bool = False
    allowed_department_ids: list[UUID] | None
    active_delegations: list[ActiveDelegationOut]


class UserCreateRequest(BaseSchema):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=200)
    role: UserRole
    department_id: UUID | None = None
    group_id: UUID | None = None
    microsoft_oid: str | None = None
    password: str | None = Field(default=None, min_length=8, max_length=128)
    is_local_rescue_account: bool = False


class UserOut(BaseSchema):
    id: UUID
    email: str
    full_name: str
    role: UserRole
    department_id: UUID | None
    group_id: UUID | None
    microsoft_oid: str | None
    is_active: bool
    is_local_rescue_account: bool
    mailbox_assigned_at: datetime
    locked_at: datetime | None
    lock_reason: str | None
    created_at: datetime


class UserLockRequest(BaseSchema):
    reason: str = Field(min_length=3, max_length=1000)
    successor_user_id: UUID | None = None
    force_emergency_without_handover: bool = False


class UserTransferDepartmentRequest(BaseSchema):
    new_department_id: UUID
    reason: str = Field(min_length=3, max_length=1000)
    successor_user_id: UUID | None = None
    force_emergency_without_handover: bool = False


class UserHrEventResponse(BaseSchema):
    user: UserOut
    event_type: str
    old_department_id: UUID | None
    affected_buyers_pending_reassignment: int


class DelegationGrantCreateRequest(BaseSchema):
    grantee_user_id: UUID
    access_level: DelegationAccessLevel
    scope_type: DelegationScopeType
    scope_ids: list[UUID] = Field(default_factory=list)
    allowed_report_types: list[str] = Field(default_factory=lambda: ["ALL"])
    purpose: str = Field(min_length=5, max_length=1000)
    starts_at: datetime
    expires_at: datetime

    @model_validator(mode="after")
    def validate_window_and_scope(self) -> "DelegationGrantCreateRequest":
        if self.expires_at <= self.starts_at:
            raise ValueError("expires_at phải lớn hơn starts_at.")
        if self.scope_type != DelegationScopeType.COMPANY and not self.scope_ids:
            raise ValueError("Phạm vi groups hoặc departments bắt buộc có ít nhất một ID.")
        return self


class DelegationGrantRevokeRequest(BaseSchema):
    reason: str = Field(min_length=3, max_length=1000)


class DelegationGrantUpdateRequest(BaseSchema):
    access_level: DelegationAccessLevel | None = None
    scope_type: DelegationScopeType | None = None
    scope_ids: list[UUID] | None = None
    allowed_report_types: list[str] | None = None
    purpose: str | None = Field(default=None, min_length=5, max_length=1000)
    expires_at: datetime | None = None
    reason: str = Field(min_length=3, max_length=1000)


class DelegationGrantOut(BaseSchema):
    id: UUID
    grantee_user_id: UUID
    granted_by_user_id: UUID
    access_level: DelegationAccessLevel
    scope_type: DelegationScopeType
    scope_ids: list[str]
    allowed_report_types: list[str]
    purpose: str
    starts_at: datetime
    expires_at: datetime
    status: DelegationStatus
    revoked_at: datetime | None
    revoked_by_user_id: UUID | None
    revoke_reason: str | None
    created_at: datetime
