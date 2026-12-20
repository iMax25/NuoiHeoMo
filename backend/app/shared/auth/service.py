from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
    ValidationAppError,
)
from app.core.middleware import get_client_ip
from app.core.rate_limit import (
    check_login_rate_limit,
    clear_login_failures,
    consume_refresh_jti,
    record_login_failure,
    register_refresh_jti,
)
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.shared.audit import AuditService
from app.shared.auth.context import AccessContext
from app.shared.auth.schemas import (
    DelegationGrantCreateRequest,
    DelegationGrantRevokeRequest,
    EntraCallbackRequest,
    LocalLoginRequest,
    TokenResponse,
    UserCreateRequest,
    UserLockRequest,
    UserTransferDepartmentRequest,
)
from app.shared.enums import DelegationStatus, UserRole
from app.shared.models import DelegationGrant, Department, SalesGroup, User

_PRIVILEGED_ROLES = frozenset(
    {UserRole.DIRECTOR, UserRole.DIRECTOR_ASSISTANT, UserRole.IT_ADMIN}
)


class AuthService:
    @staticmethod
    def _issue_tokens(user: User, provider: str) -> TokenResponse:
        settings = get_settings()
        access = create_access_token(
            user_id=user.id,
            role=user.role,
            token_version=user.token_version,
            auth_provider=provider,
        )
        refresh = create_refresh_token(
            user_id=user.id,
            token_version=user.token_version,
            auth_provider=provider,
        )
        # Register refresh token JTI for rotation & reuse detection (M-01)
        refresh_payload = decode_token(refresh, expected_type="refresh")
        register_refresh_jti(
            str(refresh_payload.get("jti") or ""),
            ttl_seconds=settings.jwt_refresh_token_expire_days * 86400,
        )
        return TokenResponse(
            access_token=access,
            refresh_token=refresh,
            expires_in_seconds=settings.jwt_access_token_expire_minutes * 60,
        )

    @classmethod
    def login_local(cls, db: Session, payload: LocalLoginRequest) -> TokenResponse:
        settings = get_settings()
        email_norm = payload.email.strip().lower()
        client_ip = get_client_ip() or "local"
        rl_key = f"login:{client_ip}:{email_norm}"
        rl_ip_key = f"login_ip:{client_ip}"
        check_login_rate_limit(rl_key, max_failures=10, window_seconds=60)
        check_login_rate_limit(rl_ip_key, max_failures=30, window_seconds=60)

        user = db.scalar(
            select(User).where(User.email == email_norm, User.is_active.is_(True))
        )
        if user is None or not user.password_hash or not verify_password(payload.password, user.password_hash):
            record_login_failure(rl_key, window_seconds=60)
            record_login_failure(rl_ip_key, window_seconds=60)
            if user is not None:
                AuditService.record(
                    db,
                    actor_user_id=user.id,
                    actor_role=user.role,
                    department_id=user.department_id,
                    module_name="shared-auth",
                    entity_type="user_session",
                    entity_id=user.id,
                    action="auth.local_login_failed",
                    reason="Sai mật khẩu đăng nhập nội bộ",
                )
                db.commit()
            raise UnauthorizedError("Email hoặc mật khẩu không đúng.")

        if not settings.allow_local_auth and not user.is_local_rescue_account:
            raise ForbiddenError(
                code="LOCAL_AUTH_DISABLED",
                message="Hệ thống chỉ cho phép đăng nhập bằng Microsoft 365 (Entra ID).",
            )

        clear_login_failures(rl_key)
        AuditService.record(
            db,
            actor_user_id=user.id,
            actor_role=user.role,
            department_id=user.department_id,
            module_name="shared-auth",
            entity_type="user_session",
            entity_id=user.id,
            action="auth.local_login",
        )
        db.commit()
        return cls._issue_tokens(user, provider="local")

    @classmethod
    def login_entra_callback(cls, db: Session, payload: EntraCallbackRequest) -> TokenResponse:
        settings = get_settings()
        entra_rl_key = f"entra_ip:{get_client_ip() or 'local'}"
        check_login_rate_limit(entra_rl_key, max_failures=30, window_seconds=60)
        if settings.entra_auth_mode == "mock":
            if not settings.is_dev_or_test:
                raise ForbiddenError(
                    code="ENTRA_MOCK_DISABLED",
                    message="Chế độ mock Entra ID bị vô hiệu hóa ngoài môi trường phát triển/kiểm thử.",
                )
            if not payload.mock_email and not payload.mock_oid:
                record_login_failure(entra_rl_key, window_seconds=60)
                raise ValidationAppError(
                    code="MOCK_ENTRA_INPUT_REQUIRED",
                    message="Chế độ mock Entra ID yêu cầu mock_email hoặc mock_oid.",
                )
            stmt = select(User).where(User.is_active.is_(True))
            if payload.mock_oid:
                stmt = stmt.where(User.microsoft_oid == payload.mock_oid)
            elif payload.mock_email:
                stmt = stmt.where(User.email == payload.mock_email.strip().lower())
            user = db.scalar(stmt)
            if user is None:
                record_login_failure(entra_rl_key, window_seconds=60)
                raise UnauthorizedError("Không tìm thấy tài khoản Microsoft 365 đang hoạt động trên CRM.")
        else:
            # Production OIDC token exchange & Microsoft JWKS validation hook
            if not payload.code:
                raise ValidationAppError(
                    code="ENTRA_CODE_REQUIRED",
                    message="Thiếu authorization code từ Microsoft Entra ID.",
                )
            raise ValidationAppError(
                code="ENTRA_OIDC_NOT_CONFIGURED",
                message="Chưa hoàn tất cấu hình Azure App Registration (ENTRA_TENANT_ID/CLIENT_ID/SECRET).",
            )

        AuditService.record(
            db,
            actor_user_id=user.id,
            actor_role=user.role,
            department_id=user.department_id,
            module_name="shared-auth",
            entity_type="user_session",
            entity_id=user.id,
            action="auth.entra_login",
        )
        db.commit()
        return cls._issue_tokens(user, provider="entra_id")

    @classmethod
    def refresh_tokens(cls, db: Session, refresh_token: str) -> TokenResponse:
        settings = get_settings()
        refresh_rl_key = f"refresh_ip:{get_client_ip() or 'local'}"
        check_login_rate_limit(refresh_rl_key, max_failures=30, window_seconds=60)
        try:
            payload = decode_token(refresh_token, expected_type="refresh")
            user_id = UUID(str(payload["sub"]))
            token_version = int(payload["ver"])
            provider = str(payload.get("provider", "local"))
            jti = str(payload.get("jti") or "")
        except (UnauthorizedError, KeyError, ValueError, TypeError) as exc:
            record_login_failure(refresh_rl_key, window_seconds=60)
            raise UnauthorizedError("Refresh token không hợp lệ.") from exc

        user = db.get(User, user_id)
        if user is None or not user.is_active or user.token_version != token_version:
            record_login_failure(refresh_rl_key, window_seconds=60)
            raise UnauthorizedError("Phiên đăng nhập đã bị thu hồi hoặc tài khoản đã khóa.")

        # M-01 & SEC NEW-04: Strict Refresh Token Rotation + Reuse Detection (reject unknown JTIs)
        jti_state = consume_refresh_jti(
            jti, ttl_seconds=settings.jwt_refresh_token_expire_days * 86400
        )
        if jti_state == "reused":
            record_login_failure(refresh_rl_key, window_seconds=60)
            user.token_version += 1
            AuditService.record(
                db,
                actor_user_id=user.id,
                actor_role=user.role,
                department_id=user.department_id,
                module_name="shared-auth",
                entity_type="user_session",
                entity_id=user.id,
                action="auth.refresh_token_reuse_detected",
                reason="Phát hiện tái sử dụng refresh token đã xoay vòng — tự động thu hồi toàn bộ phiên.",
            )
            db.commit()
            raise UnauthorizedError(
                "Phát hiện tái sử dụng phiên cũ không hợp lệ. Toàn bộ phiên đăng nhập đã bị thu hồi."
            )
        if jti_state != "ok":
            record_login_failure(refresh_rl_key, window_seconds=60)
            raise UnauthorizedError(
                "Phiên đăng nhập không hợp lệ hoặc đã hết hạn. Vui lòng đăng nhập lại."
            )

        return cls._issue_tokens(user, provider=provider)

    @classmethod
    def logout_all_sessions(cls, db: Session, ctx: AccessContext) -> None:
        user = db.get(User, ctx.user_id)
        if user is None:
            raise UnauthorizedError()
        user.token_version += 1
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=ctx.department_id,
            module_name="shared-auth",
            entity_type="user_session",
            entity_id=user.id,
            action="auth.logout_all",
        )
        db.commit()

    @classmethod
    def create_user(cls, db: Session, ctx: AccessContext, payload: UserCreateRequest) -> User:
        if not (ctx.role == UserRole.IT_ADMIN or ctx.has_director_authority()):
            raise ForbiddenError(
                code="FORBIDDEN_USER_MANAGEMENT",
                message="Chỉ Bộ phận IT hoặc Giám đốc được tạo tài khoản người dùng.",
            )

        # Only DIRECTOR or IT_ADMIN (never delegated DIRECTOR_ASSISTANT) may create
        # privileged accounts (director / director_assistant / it_admin) or local rescue accounts.
        if payload.role in _PRIVILEGED_ROLES or payload.is_local_rescue_account:
            if ctx.role not in {UserRole.DIRECTOR, UserRole.IT_ADMIN}:
                raise ForbiddenError(
                    code="FORBIDDEN_PRIVILEGED_USER_CREATION",
                    message="Chỉ Giám đốc hoặc Bộ phận IT mới có quyền tạo tài khoản Giám đốc, Trợ lý Giám đốc, Bộ phận IT hoặc bật tài khoản cứu hộ.",
                )

        settings = get_settings()
        if not settings.is_dev_or_test and payload.password and not payload.is_local_rescue_account:
            raise ValidationAppError(
                code="LOCAL_PASSWORD_FORBIDDEN_IN_PROD",
                message="Môi trường vận hành chỉ cho phép đặt mật khẩu nội bộ đối với tài khoản cứu hộ.",
            )

        if payload.role in {UserRole.SALES_REP, UserRole.DEPT_MANAGER} and payload.department_id is None:
            raise ValidationAppError(
                code="DEPARTMENT_REQUIRED",
                message="Nhân viên kinh doanh và Trưởng phòng bắt buộc phải thuộc một phòng kinh doanh.",
            )
        if payload.role == UserRole.GROUP_MANAGER and payload.group_id is None:
            raise ValidationAppError(
                code="GROUP_REQUIRED",
                message="Trưởng nhóm bắt buộc phải được gán vào một Nhóm kinh doanh.",
            )

        email_norm = payload.email.strip().lower()
        existing_active = db.scalar(
            select(User).where(User.email == email_norm, User.is_active.is_(True))
        )
        if existing_active is not None:
            raise ConflictError(
                code="ACTIVE_EMAIL_ALREADY_EXISTS",
                message="Email này đang gắn với một tài khoản hoạt động. Hãy khóa tài khoản cũ trước khi bàn giao email.",
            )

        group_id = payload.group_id
        if payload.department_id is not None:
            dept = db.get(Department, payload.department_id)
            if dept is None:
                raise NotFoundError("DEPARTMENT_NOT_FOUND", "Không tìm thấy phòng kinh doanh.")
            group_id = dept.group_id
        elif group_id is not None:
            grp = db.get(SalesGroup, group_id)
            if grp is None:
                raise NotFoundError("GROUP_NOT_FOUND", "Không tìm thấy nhóm kinh doanh.")

        user = User(
            email=email_norm,
            full_name=payload.full_name.strip(),
            role=payload.role.value,
            department_id=payload.department_id,
            group_id=group_id,
            microsoft_oid=payload.microsoft_oid,
            password_hash=hash_password(payload.password) if payload.password else None,
            is_local_rescue_account=payload.is_local_rescue_account,
            is_active=True,
            token_version=1,
            mailbox_assigned_at=datetime.now(UTC),
        )
        db.add(user)
        db.flush()

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=user.department_id,
            module_name="shared-auth",
            entity_type="user",
            entity_id=user.id,
            action="user.created",
            after_data={
                "email": user.email,
                "full_name": user.full_name,
                "role": user.role,
                "department_id": str(user.department_id) if user.department_id else None,
            },
        )
        db.commit()
        db.refresh(user)
        return user

    @staticmethod
    def _ensure_can_lock_or_offboard_target(
        db: Session, ctx: AccessContext, target_user: User
    ) -> None:
        if target_user.id == ctx.user_id:
            raise ForbiddenError(
                code="FORBIDDEN_SELF_LOCK",
                message="Không được tự khóa hoặc cho nghỉ việc tài khoản đang đăng nhập của chính mình.",
            )
        if target_user.role == UserRole.DIRECTOR.value:
            if ctx.role not in {UserRole.DIRECTOR, UserRole.IT_ADMIN}:
                raise ForbiddenError(
                    code="FORBIDDEN_LOCK_DIRECTOR",
                    message="Trợ lý Giám đốc không có quyền khóa hoặc vô hiệu hóa tài khoản Giám đốc.",
                )
            active_directors = (
                db.scalar(
                    select(func.count()).where(
                        User.role == UserRole.DIRECTOR.value,
                        User.is_active.is_(True),
                    )
                )
                or 0
            )
            if target_user.is_active and active_directors <= 1:
                raise ConflictError(
                    code="LAST_ACTIVE_DIRECTOR",
                    message="Hệ thống phải luôn duy trì ít nhất một tài khoản Giám đốc đang hoạt động.",
                )
        elif target_user.role in {UserRole.DIRECTOR_ASSISTANT.value, UserRole.IT_ADMIN.value}:
            if ctx.role not in {UserRole.DIRECTOR, UserRole.IT_ADMIN}:
                raise ForbiddenError(
                    code="FORBIDDEN_LOCK_PRIVILEGED_USER",
                    message="Chỉ Giám đốc hoặc Bộ phận IT mới có quyền khóa hoặc vô hiệu hóa tài khoản Trợ lý Giám đốc và Bộ phận IT.",
                )

    @classmethod
    def lock_user_account(
        cls, db: Session, ctx: AccessContext, target_user_id: UUID, payload: UserLockRequest
    ) -> User:
        if not (ctx.role == UserRole.IT_ADMIN or ctx.has_director_authority()):
            raise ForbiddenError(
                code="FORBIDDEN_LOCK_ACCOUNT",
                message="Chỉ Bộ phận IT hoặc Giám đốc được khóa tài khoản nhân sự.",
            )
        user = db.get(User, target_user_id)
        if user is None:
            raise NotFoundError("USER_NOT_FOUND", "Không tìm thấy người dùng.")
        cls._ensure_can_lock_or_offboard_target(db, ctx, user)

        before = {"is_active": user.is_active, "token_version": user.token_version}
        user.is_active = False
        user.token_version += 1
        user.locked_at = datetime.now(UTC)
        user.lock_reason = payload.reason.strip()

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=user.department_id,
            module_name="shared-auth",
            entity_type="user",
            entity_id=user.id,
            action="user.locked",
            before_data=before,
            after_data={"is_active": False, "token_version": user.token_version},
            reason=user.lock_reason,
        )
        db.commit()
        db.refresh(user)
        return user

    @classmethod
    def offboard_user(
        cls, db: Session, ctx: AccessContext, target_user_id: UUID, payload: UserLockRequest
    ) -> tuple[User, UUID | None, int]:
        """Rule XVI.3: Lock account, revoke sessions, move owned Buyers to pending_reassignment in old department."""
        if not (ctx.role == UserRole.IT_ADMIN or ctx.has_director_authority()):
            raise ForbiddenError(
                code="FORBIDDEN_OFFBOARD_USER",
                message="Chỉ Bộ phận IT hoặc Giám đốc được thực hiện khóa tài khoản nhân viên nghỉ việc.",
            )
        user = db.get(User, target_user_id)
        if user is None:
            raise NotFoundError("USER_NOT_FOUND", "Không tìm thấy người dùng.")
        cls._ensure_can_lock_or_offboard_target(db, ctx, user)

        from app.modules.buyer.public_service import BuyerPublicService

        old_dept_id = user.department_id
        before = {"is_active": user.is_active, "token_version": user.token_version}
        user.is_active = False
        user.token_version += 1
        user.locked_at = datetime.now(UTC)
        user.lock_reason = payload.reason.strip()

        affected = BuyerPublicService.handle_employee_offboarding_or_transfer(
            db,
            user_id=user.id,
            old_department_id=old_dept_id,
            event_type="employee_offboarded",
            reason=user.lock_reason,
            actor=ctx,
        )

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=old_dept_id,
            module_name="shared-auth",
            entity_type="user",
            entity_id=user.id,
            action="user.offboarded",
            before_data=before,
            after_data={
                "is_active": False,
                "token_version": user.token_version,
                "affected_buyers_pending_reassignment": affected,
            },
            reason=user.lock_reason,
        )
        db.commit()
        db.refresh(user)
        return user, old_dept_id, affected

    @classmethod
    def transfer_user_department(
        cls,
        db: Session,
        ctx: AccessContext,
        target_user_id: UUID,
        payload: UserTransferDepartmentRequest,
    ) -> tuple[User, UUID | None, int]:
        """Rule XVI.3: Transfer employee to new department while keeping Buyers in OLD department as pending_reassignment."""
        if not (ctx.role == UserRole.IT_ADMIN or ctx.has_director_authority()):
            raise ForbiddenError(
                code="FORBIDDEN_TRANSFER_USER",
                message="Chỉ Bộ phận IT hoặc Giám đốc được cập nhật chuyển phòng cho nhân sự.",
            )
        user = db.get(User, target_user_id)
        if user is None or not user.is_active:
            raise NotFoundError("USER_NOT_FOUND", "Không tìm thấy người dùng đang hoạt động.")
        if user.role == UserRole.DIRECTOR.value and ctx.role not in {UserRole.DIRECTOR, UserRole.IT_ADMIN}:
            raise ForbiddenError(
                code="FORBIDDEN_MODIFY_DIRECTOR",
                message="Không có quyền thay đổi phòng ban của tài khoản Giám đốc.",
            )
        if user.role not in {UserRole.SALES_REP.value, UserRole.DEPT_MANAGER.value}:
            raise ValidationAppError(
                code="INVALID_ROLE_FOR_DEPARTMENT_TRANSFER",
                message="Chỉ nhân sự thuộc phòng kinh doanh (Nhân viên kinh doanh, Trưởng phòng) mới áp dụng điều chuyển phòng.",
            )

        new_dept = db.get(Department, payload.new_department_id)
        if new_dept is None or not new_dept.is_active:
            raise NotFoundError("DEPARTMENT_NOT_FOUND", "Phòng kinh doanh mới không tồn tại.")
        if user.department_id == new_dept.id:
            raise ConflictError("SAME_DEPARTMENT", "Nhân sự hiện đã thuộc phòng kinh doanh này.")

        from app.modules.buyer.public_service import BuyerPublicService

        old_dept_id = user.department_id
        before = {
            "department_id": str(old_dept_id) if old_dept_id else None,
            "group_id": str(user.group_id) if user.group_id else None,
            "token_version": user.token_version,
        }
        user.department_id = new_dept.id
        user.group_id = new_dept.group_id
        user.token_version += 1  # Force immediate session refresh with new department scope

        affected = BuyerPublicService.handle_employee_offboarding_or_transfer(
            db,
            user_id=user.id,
            old_department_id=old_dept_id,
            event_type="employee_transferred",
            reason=payload.reason.strip(),
            actor=ctx,
        )

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=old_dept_id,
            module_name="shared-auth",
            entity_type="user",
            entity_id=user.id,
            action="user.transferred_department",
            before_data=before,
            after_data={
                "department_id": str(new_dept.id),
                "group_id": str(new_dept.group_id),
                "token_version": user.token_version,
                "affected_buyers_pending_reassignment": affected,
            },
            reason=payload.reason.strip(),
        )
        db.commit()
        db.refresh(user)
        return user, old_dept_id, affected


class DelegationService:
    @staticmethod
    def _require_director_or_it(ctx: AccessContext) -> None:
        if ctx.role not in {UserRole.DIRECTOR, UserRole.IT_ADMIN}:
            raise ForbiddenError(
                code="FORBIDDEN_DELEGATION_MANAGEMENT",
                message="Chỉ Giám đốc hoặc Bộ phận IT mới có quyền cấp hoặc thu hồi ủy quyền truy cập.",
            )

    @classmethod
    def create_grant(
        cls, db: Session, ctx: AccessContext, payload: DelegationGrantCreateRequest
    ) -> DelegationGrant:
        cls._require_director_or_it(ctx)
        grantee = db.get(User, payload.grantee_user_id)
        if grantee is None or not grantee.is_active:
            raise NotFoundError("GRANTEE_NOT_FOUND", "Không tìm thấy người được ủy quyền đang hoạt động.")

        grant = DelegationGrant(
            grantee_user_id=grantee.id,
            granted_by_user_id=ctx.user_id,
            access_level=payload.access_level.value,
            scope_type=payload.scope_type.value,
            scope_ids=[str(sid) for sid in payload.scope_ids],
            allowed_report_types=payload.allowed_report_types,
            purpose=payload.purpose.strip(),
            starts_at=payload.starts_at,
            expires_at=payload.expires_at,
            status=DelegationStatus.ACTIVE.value,
        )
        db.add(grant)
        db.flush()

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            module_name="shared-auth",
            entity_type="delegation_grant",
            entity_id=grant.id,
            action="delegation.granted",
            after_data={
                "grantee_user_id": str(grant.grantee_user_id),
                "access_level": grant.access_level,
                "scope_type": grant.scope_type,
                "scope_ids": grant.scope_ids,
                "starts_at": grant.starts_at.isoformat(),
                "expires_at": grant.expires_at.isoformat(),
            },
            reason=grant.purpose,
        )
        db.commit()
        db.refresh(grant)
        return grant

    @classmethod
    def revoke_grant(
        cls,
        db: Session,
        ctx: AccessContext,
        grant_id: UUID,
        payload: DelegationGrantRevokeRequest,
    ) -> DelegationGrant:
        cls._require_director_or_it(ctx)
        grant = db.get(DelegationGrant, grant_id)
        if grant is None:
            raise NotFoundError("DELEGATION_NOT_FOUND", "Không tìm thấy quyết định ủy quyền.")
        if grant.status != DelegationStatus.ACTIVE.value:
            raise ConflictError("DELEGATION_NOT_ACTIVE", "Quyết định ủy quyền không ở trạng thái hoạt động.")

        grant.status = DelegationStatus.REVOKED.value
        grant.revoked_at = datetime.now(UTC)
        grant.revoked_by_user_id = ctx.user_id
        grant.revoke_reason = payload.reason.strip()

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            module_name="shared-auth",
            entity_type="delegation_grant",
            entity_id=grant.id,
            action="delegation.revoked",
            before_data={"status": "active"},
            after_data={"status": "revoked"},
            reason=grant.revoke_reason,
        )
        db.commit()
        db.refresh(grant)
        return grant

    @classmethod
    def list_grants(cls, db: Session, ctx: AccessContext) -> list[DelegationGrant]:
        if ctx.role == UserRole.DIRECTOR or ctx.role == UserRole.IT_ADMIN:
            stmt = select(DelegationGrant).order_by(DelegationGrant.created_at.desc())
        else:
            stmt = (
                select(DelegationGrant)
                .where(DelegationGrant.grantee_user_id == ctx.user_id)
                .order_by(DelegationGrant.created_at.desc())
            )
        return list(db.scalars(stmt).all())
