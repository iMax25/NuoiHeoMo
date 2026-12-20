from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import ForbiddenError
from app.shared.auth.context import AccessContext, get_current_access_context
from app.shared.auth.schemas import (
    ActiveDelegationOut,
    CurrentUserOut,
    DelegationGrantCreateRequest,
    DelegationGrantOut,
    DelegationGrantRevokeRequest,
    DelegationGrantUpdateRequest,
    EntraAuthorizeRequest,
    EntraAuthorizeResponse,
    EntraCallbackRequest,
    LocalLoginRequest,
    RefreshTokenRequest,
    TokenResponse,
    UserCreateRequest,
    UserHrEventResponse,
    UserLockRequest,
    UserOut,
    UserTransferDepartmentRequest,
)
from app.shared.auth.service import AuthService, DelegationService
from app.shared.enums import UserRole
from app.shared.models import Department, RoleExportPolicy, SalesGroup, User

auth_router = APIRouter(prefix="/auth", tags=["Authentication"])
users_router = APIRouter(prefix="/users", tags=["Users"])
delegation_router = APIRouter(prefix="/delegation-grants", tags=["Delegation Grants"])


@auth_router.post("/local/login", response_model=TokenResponse)
def local_login(
    payload: LocalLoginRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    return AuthService.login_local(db, payload)


@auth_router.get("/entra/config")
def entra_config() -> dict[str, object]:
    settings = get_settings()
    if not settings.is_dev_or_test:
        return {
            "mode": "oidc",
            "configured": settings.entra_oidc_configured,
            "allow_local_auth": settings.allow_local_auth,
            "tenant_id_configured": bool(settings.entra_tenant_id),
            "client_id": settings.entra_client_id or None,
            "redirect_uri": settings.entra_redirect_uri,
        }
    return {
        "mode": settings.entra_auth_mode,
        "configured": settings.entra_oidc_configured,
        "allow_local_auth": settings.allow_local_auth,
        "tenant_id_configured": bool(settings.entra_tenant_id),
        "client_id": settings.entra_client_id or None,
        "redirect_uri": settings.entra_redirect_uri,
    }


@auth_router.post("/entra/authorize", response_model=EntraAuthorizeResponse)
def entra_authorize(
    payload: EntraAuthorizeRequest | None = None,
) -> EntraAuthorizeResponse:
    return AuthService.initiate_entra_authorize(
        login_hint=str(payload.login_hint) if (payload and payload.login_hint) else None
    )


@auth_router.post("/entra/callback", response_model=TokenResponse)
def entra_callback(
    payload: EntraCallbackRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    return AuthService.login_entra_callback(db, payload)


@auth_router.post("/refresh", response_model=TokenResponse)
def refresh_tokens(
    payload: RefreshTokenRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    return AuthService.refresh_tokens(db, payload.refresh_token)


@auth_router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> None:
    AuthService.logout_all_sessions(db, ctx)


@auth_router.get("/me", response_model=CurrentUserOut)
def get_me(
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> CurrentUserOut:
    dept = db.get(Department, ctx.department_id) if ctx.department_id else None
    grp = db.get(SalesGroup, ctx.group_id) if ctx.group_id else None

    if ctx.role == UserRole.DIRECTOR:
        can_export_excel = True
        can_export_opp_excel = True
        can_export_reports = True
    elif ctx.role == UserRole.IT_ADMIN:
        can_export_excel = False
        can_export_opp_excel = False
        can_export_reports = False
    elif ctx.role == UserRole.DIRECTOR_ASSISTANT:
        can_export_excel = ctx.can_export_via_delegation()
        can_export_opp_excel = ctx.can_export_via_delegation()
        can_export_reports = ctx.can_export_via_delegation()
    else:
        policy = db.get(RoleExportPolicy, ctx.role.value)
        can_export_excel = bool(policy and policy.can_export_buyer_excel)
        can_export_opp_excel = bool(policy and policy.can_export_opportunity_excel)
        can_export_reports = bool(policy and policy.can_export_reports)

    return CurrentUserOut(
        user_id=ctx.user_id,
        email=ctx.email,
        full_name=ctx.full_name,
        role=ctx.role,
        department_id=ctx.department_id,
        department_code=dept.code if dept else None,
        department_name=dept.name if dept else None,
        group_id=ctx.group_id,
        group_code=grp.code if grp else None,
        group_name=grp.name if grp else None,
        data_scope=ctx.data_scope_label,
        has_director_authority=ctx.has_director_authority(),
        can_export_buyer_excel=can_export_excel,
        can_export_opportunity_excel=can_export_opp_excel,
        can_export_reports=can_export_reports,
        allowed_department_ids=(
            None if ctx.allowed_department_ids is None else sorted(ctx.allowed_department_ids)
        ),
        active_delegations=[
            ActiveDelegationOut(
                grant_id=d.grant_id,
                access_level=d.access_level,
                scope_type=d.scope_type,
                scope_ids=sorted(d.scope_ids),
                allowed_report_types=sorted(d.allowed_report_types),
                expires_at=d.expires_at,
            )
            for d in ctx.active_delegations
        ],
    )


@users_router.get("", response_model=list[UserOut])
def list_users(
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[UserOut]:
    if not (ctx.role in {UserRole.DIRECTOR, UserRole.IT_ADMIN} or ctx.has_director_authority()):
        raise ForbiddenError(
            code="FORBIDDEN_USER_LIST",
            message="Chỉ Giám đốc hoặc IT được xem danh sách toàn bộ tài khoản.",
        )
    users = db.scalars(select(User).order_by(User.created_at.desc())).all()
    return [UserOut.model_validate(u) for u in users]


@users_router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreateRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> UserOut:
    user = AuthService.create_user(db, ctx, payload)
    return UserOut.model_validate(user)


@users_router.post("/{user_id}/lock", response_model=UserOut)
def lock_user(
    user_id: UUID,
    payload: UserLockRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> UserOut:
    user = AuthService.lock_user_account(db, ctx, user_id, payload)
    return UserOut.model_validate(user)


@users_router.post("/{user_id}/offboard", response_model=UserHrEventResponse)
def offboard_user(
    user_id: UUID,
    payload: UserLockRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> UserHrEventResponse:
    user, old_dept_id, affected = AuthService.offboard_user(db, ctx, user_id, payload)
    return UserHrEventResponse(
        user=UserOut.model_validate(user),
        event_type="employee_offboarded",
        old_department_id=old_dept_id,
        affected_buyers_pending_reassignment=affected,
    )


@users_router.post("/{user_id}/transfer-department", response_model=UserHrEventResponse)
def transfer_user_department(
    user_id: UUID,
    payload: UserTransferDepartmentRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> UserHrEventResponse:
    user, old_dept_id, affected = AuthService.transfer_user_department(db, ctx, user_id, payload)
    return UserHrEventResponse(
        user=UserOut.model_validate(user),
        event_type="employee_transferred",
        old_department_id=old_dept_id,
        affected_buyers_pending_reassignment=affected,
    )


@delegation_router.get("", response_model=list[DelegationGrantOut])
def list_delegation_grants(
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[DelegationGrantOut]:
    grants = DelegationService.list_grants(db, ctx)
    return [DelegationGrantOut.model_validate(g) for g in grants]


@delegation_router.post("", response_model=DelegationGrantOut, status_code=status.HTTP_201_CREATED)
def create_delegation_grant(
    payload: DelegationGrantCreateRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> DelegationGrantOut:
    grant = DelegationService.create_grant(db, ctx, payload)
    return DelegationGrantOut.model_validate(grant)


@delegation_router.patch("/{grant_id}", response_model=DelegationGrantOut)
def update_delegation_grant(
    grant_id: UUID,
    payload: DelegationGrantUpdateRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> DelegationGrantOut:
    grant = DelegationService.update_grant(db, ctx, grant_id, payload)
    return DelegationGrantOut.model_validate(grant)


@delegation_router.post("/{grant_id}/revoke", response_model=DelegationGrantOut)
def revoke_delegation_grant(
    grant_id: UUID,
    payload: DelegationGrantRevokeRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> DelegationGrantOut:
    grant = DelegationService.revoke_grant(db, ctx, grant_id, payload)
    return DelegationGrantOut.model_validate(grant)
