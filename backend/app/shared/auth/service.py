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
from app.shared.auth.entra_oidc import (
    create_authorization_request,
    exchange_code_and_verify_id_token,
)
from app.shared.auth.schemas import (
    DelegationGrantCreateRequest,
    DelegationGrantRevokeRequest,
    DelegationGrantUpdateRequest,
    EntraAuthorizeResponse,
    EntraCallbackRequest,
    LocalLoginRequest,
    TokenResponse,
    UserCreateRequest,
    UserLockRequest,
    UserTransferDepartmentRequest,
)
from app.shared.enums import DelegationScopeType, DelegationStatus, UserRole
from app.shared.models import DelegationGrant, Department, SalesGroup, User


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
    def initiate_entra_authorize(
        cls, *, login_hint: str | None = None
    ) -> EntraAuthorizeResponse:
        entra_rl_key = f"entra_authz_ip:{get_client_ip() or 'local'}"
        check_login_rate_limit(entra_rl_key, max_failures=30, window_seconds=60)
        authorization_url, state = create_authorization_request(login_hint=login_hint)
        return EntraAuthorizeResponse(
            authorization_url=authorization_url,
            state=state,
        )

    @classmethod
    def login_entra_callback(cls, db: Session, payload: EntraCallbackRequest) -> TokenResponse:
        settings = get_settings()
        entra_rl_key = f"entra_ip:{get_client_ip() or 'local'}"
        check_login_rate_limit(entra_rl_key, max_failures=30, window_seconds=60)
        audit_after: dict[str, object] | None = None

        if settings.entra_auth_mode.strip().lower() == "mock":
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
            if not payload.code or not payload.code.strip():
                record_login_failure(entra_rl_key, window_seconds=60)
                raise ValidationAppError(
                    code="ENTRA_CODE_REQUIRED",
                    message="Thiếu authorization code từ Microsoft Entra ID.",
                )
            if not payload.state or not payload.state.strip():
                record_login_failure(entra_rl_key, window_seconds=60)
                raise ValidationAppError(
                    code="ENTRA_STATE_REQUIRED",
                    message="Thiếu tham số state chống CSRF từ Microsoft Entra ID.",
                )
            try:
                identity = exchange_code_and_verify_id_token(
                    code=payload.code,
                    state=payload.state,
                )
            except Exception:
                record_login_failure(entra_rl_key, window_seconds=60)
                raise

            # Enforce allowed company email domains
            allowed_domains = settings.allowed_company_domain_list
            email_domain = identity.email.rsplit("@", 1)[-1].lower()
            if allowed_domains and email_domain not in allowed_domains:
                record_login_failure(entra_rl_key, window_seconds=60)
                raise ForbiddenError(
                    code="FORBIDDEN_EMAIL_DOMAIN",
                    message=(
                        f"Tên miền email '{email_domain}' không thuộc danh sách tên miền công ty được phép đăng nhập CRM."
                    ),
                )

            # Resolve CRM user by immutable microsoft_oid first; on first SSO login allow binding pre-provisioned email ONLY if microsoft_oid IS NULL
            oid_auto_bound = False
            user = db.scalar(
                select(User).where(
                    User.microsoft_oid == identity.oid,
                    User.is_active.is_(True),
                )
            )
            if user is None:
                by_email = db.scalar(
                    select(User).where(
                        User.email == identity.email,
                        User.is_active.is_(True),
                    )
                )
                if by_email is not None:
                    if by_email.microsoft_oid and by_email.microsoft_oid != identity.oid:
                        record_login_failure(entra_rl_key, window_seconds=60)
                        raise UnauthorizedError(
                            "Định danh Microsoft 365 (OID) không khớp với tài khoản đã liên kết trên CRM. "
                            "Vui lòng liên hệ Bộ phận IT để thực hiện quy trình bàn giao hộp thư."
                        )
                    by_email.microsoft_oid = identity.oid
                    user = by_email
                    oid_auto_bound = True

            if user is None:
                record_login_failure(entra_rl_key, window_seconds=60)
                raise UnauthorizedError(
                    "Tài khoản Microsoft 365 này chưa được cấp quyền truy cập CRM hoặc đã bị khóa. "
                    "Vui lòng liên hệ Bộ phận IT."
                )

            clear_login_failures(entra_rl_key)
            audit_after = {
                "microsoft_oid": identity.oid,
                "email": identity.email,
                "tenant_id": identity.tid,
                "oid_auto_bound": oid_auto_bound,
            }

        AuditService.record(
            db,
            actor_user_id=user.id,
            actor_role=user.role,
            department_id=user.department_id,
            module_name="shared-auth",
            entity_type="user_session",
            entity_id=user.id,
            action="auth.entra_login",
            after_data=audit_after,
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
                message="Chỉ Bộ phận IT, Giám đốc hoặc Trợ lý được Giám đốc ủy quyền toàn quyền mới được tạo tài khoản người dùng.",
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
        if not (ctx.role == UserRole.IT_ADMIN or ctx.has_director_authority()):
            raise ForbiddenError(
                code="FORBIDDEN_LOCK_ACCOUNT",
                message="Chỉ Bộ phận IT, Giám đốc hoặc Trợ lý được Giám đốc ủy quyền toàn quyền mới có quyền khóa tài khoản.",
            )
        if target_user.role == UserRole.DIRECTOR.value:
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

    @staticmethod
    def _handle_manager_handover_if_needed(
        db: Session,
        ctx: AccessContext,
        target_user: User,
        *,
        successor_user_id: UUID | None,
        force_emergency: bool,
        reason: str,
    ) -> int:
        """
        Rule XVI.3 (Dept Manager & Group Manager handover):
        Before locking/offboarding/transferring a Dept Manager or Group Manager, require
        handover to an active successor unless explicitly marked as an emergency offboarding.
        """
        if target_user.role not in {UserRole.DEPT_MANAGER.value, UserRole.GROUP_MANAGER.value}:
            return 0

        from app.modules.buyer.public_service import BuyerPublicService

        if successor_user_id is not None:
            successor = db.get(User, successor_user_id)
            if successor is None or not successor.is_active or successor.id == target_user.id:
                raise ValidationAppError(
                    code="INVALID_HANDOVER_SUCCESSOR",
                    message="Nhân sự kế nhiệm nhận bàn giao không tồn tại, đã bị khóa hoặc trùng tài khoản hiện tại.",
                )
            if target_user.role == UserRole.DEPT_MANAGER.value:
                if (
                    target_user.department_id is not None
                    and successor.department_id != target_user.department_id
                ):
                    raise ValidationAppError(
                        code="INVALID_HANDOVER_SUCCESSOR_DEPT",
                        message="Người nhận bàn giao cho Trưởng phòng phải thuộc cùng phòng kinh doanh.",
                    )
                if target_user.department_id is not None:
                    dept = db.get(Department, target_user.department_id)
                    if dept is not None and dept.manager_user_id in (None, target_user.id):
                        dept.manager_user_id = successor.id
                handed = BuyerPublicService.handover_manager_portfolio(
                    db,
                    from_user_id=target_user.id,
                    to_user_id=successor.id,
                    department_id=target_user.department_id,
                    reason=reason,
                    actor=ctx,
                )
                db.flush()
                return handed
            # Group Manager handover
            if target_user.group_id is not None:
                if successor.role not in {
                    UserRole.GROUP_MANAGER.value,
                    UserRole.DIRECTOR.value,
                }:
                    raise ValidationAppError(
                        code="INVALID_GROUP_HANDOVER_SUCCESSOR",
                        message="Người nhận bàn giao của Trưởng nhóm phải là Trưởng nhóm kế nhiệm hoặc Giám đốc.",
                    )
                grp = db.get(SalesGroup, target_user.group_id)
                if grp is not None and grp.manager_user_id in (None, target_user.id):
                    grp.manager_user_id = successor.id
            return 0

        # No successor provided: check if manager still holds active Buyers or sole leadership
        if not force_emergency:
            owned_count = BuyerPublicService.count_owned_active_buyers(
                db, user_id=target_user.id, department_id=target_user.department_id
            )
            has_sole_leadership = False
            if target_user.role == UserRole.DEPT_MANAGER.value and target_user.department_id is not None:
                other_mgr = db.scalar(
                    select(User.id).where(
                        User.department_id == target_user.department_id,
                        User.role == UserRole.DEPT_MANAGER.value,
                        User.is_active.is_(True),
                        User.id != target_user.id,
                    )
                )
                has_sole_leadership = other_mgr is None
            elif target_user.role == UserRole.GROUP_MANAGER.value and target_user.group_id is not None:
                other_gm = db.scalar(
                    select(User.id).where(
                        User.group_id == target_user.group_id,
                        User.role == UserRole.GROUP_MANAGER.value,
                        User.is_active.is_(True),
                        User.id != target_user.id,
                    )
                )
                has_sole_leadership = other_gm is None
            if owned_count > 0 or has_sole_leadership:
                raise ConflictError(
                    code="MANAGER_HANDOVER_REQUIRED",
                    message=(
                        "Trưởng phòng / Trưởng nhóm nghỉ việc hoặc chuyển vị trí bắt buộc chỉ định người kế nhiệm "
                        "(successor_user_id) để bàn giao toàn bộ Buyer và đầu mối quản lý trước khi khóa tài khoản "
                        "(hoặc xác nhận trường hợp đột xuất force_emergency_without_handover=true)."
                    ),
                )
        return 0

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
        cls._handle_manager_handover_if_needed(
            db,
            ctx,
            user,
            successor_user_id=payload.successor_user_id,
            force_emergency=payload.force_emergency_without_handover,
            reason=payload.reason.strip(),
        )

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
        cls._handle_manager_handover_if_needed(
            db,
            ctx,
            user,
            successor_user_id=payload.successor_user_id,
            force_emergency=payload.force_emergency_without_handover,
            reason=payload.reason.strip(),
        )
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
        cls._handle_manager_handover_if_needed(
            db,
            ctx,
            user,
            successor_user_id=payload.successor_user_id,
            force_emergency=payload.force_emergency_without_handover,
            reason=payload.reason.strip(),
        )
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
    def _require_director_only(ctx: AccessContext) -> None:
        """Only Director (or company-wide full-authority Director Assistant explicitly delegated) may manage delegations. IT_ADMIN is strictly blocked."""
        if ctx.role == UserRole.IT_ADMIN:
            raise ForbiddenError(
                code="FORBIDDEN_IT_DELEGATION_MANAGEMENT",
                message="Bộ phận IT không có quyền cấp, sửa hoặc thu hồi ủy quyền Trợ lý Giám đốc (độc quyền của Giám đốc).",
            )
        if not (ctx.role == UserRole.DIRECTOR or ctx.has_director_authority()):
            raise ForbiddenError(
                code="FORBIDDEN_DELEGATION_MANAGEMENT",
                message="Chỉ Giám đốc mới có thẩm quyền cấp, điều chỉnh hoặc thu hồi quyết định ủy quyền.",
            )

    @classmethod
    def create_grant(
        cls, db: Session, ctx: AccessContext, payload: DelegationGrantCreateRequest
    ) -> DelegationGrant:
        cls._require_director_only(ctx)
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
            delegation_grant_id=ctx.primary_delegation_grant_id,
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
    def update_grant(
        cls,
        db: Session,
        ctx: AccessContext,
        grant_id: UUID,
        payload: DelegationGrantUpdateRequest,
    ) -> DelegationGrant:
        cls._require_director_only(ctx)
        grant = db.get(DelegationGrant, grant_id)
        if grant is None:
            raise NotFoundError("DELEGATION_NOT_FOUND", "Không tìm thấy quyết định ủy quyền.")
        if grant.status != DelegationStatus.ACTIVE.value:
            raise ConflictError("DELEGATION_NOT_ACTIVE", "Chỉ có thể điều chỉnh quyết định ủy quyền đang hoạt động.")

        before = {
            "access_level": grant.access_level,
            "scope_type": grant.scope_type,
            "scope_ids": grant.scope_ids,
            "allowed_report_types": grant.allowed_report_types,
            "purpose": grant.purpose,
            "expires_at": grant.expires_at.isoformat(),
        }
        if payload.access_level is not None:
            grant.access_level = payload.access_level.value
        if payload.scope_type is not None:
            grant.scope_type = payload.scope_type.value
        if payload.scope_ids is not None:
            grant.scope_ids = [str(sid) for sid in payload.scope_ids]
        if grant.scope_type != DelegationScopeType.COMPANY.value and not grant.scope_ids:
            raise ValidationAppError(
                "DELEGATION_SCOPE_IDS_REQUIRED",
                "Phạm vi groups hoặc departments bắt buộc có ít nhất một ID.",
            )
        if payload.allowed_report_types is not None:
            grant.allowed_report_types = payload.allowed_report_types
        if payload.purpose is not None:
            grant.purpose = payload.purpose.strip()
        if payload.expires_at is not None:
            if payload.expires_at <= grant.starts_at:
                raise ValidationAppError(
                    "INVALID_EXPIRES_AT", "expires_at phải lớn hơn starts_at."
                )
            grant.expires_at = payload.expires_at
        grant.updated_at = datetime.now(UTC)

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            module_name="shared-auth",
            entity_type="delegation_grant",
            entity_id=grant.id,
            action="delegation.updated",
            before_data=before,
            after_data={
                "access_level": grant.access_level,
                "scope_type": grant.scope_type,
                "scope_ids": grant.scope_ids,
                "allowed_report_types": grant.allowed_report_types,
                "purpose": grant.purpose,
                "expires_at": grant.expires_at.isoformat(),
            },
            reason=payload.reason.strip(),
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
        cls._require_director_only(ctx)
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
            delegation_grant_id=ctx.primary_delegation_grant_id,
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
        if ctx.role == UserRole.IT_ADMIN:
            raise ForbiddenError(
                code="FORBIDDEN_IT_DELEGATION_MANAGEMENT",
                message="Bộ phận IT không có quyền xem hoặc quản trị quyết định ủy quyền Trợ lý Giám đốc (độc quyền của Giám đốc).",
            )
        if ctx.role == UserRole.DIRECTOR or ctx.has_director_authority():
            stmt = select(DelegationGrant).order_by(DelegationGrant.created_at.desc())
        else:
            stmt = (
                select(DelegationGrant)
                .where(DelegationGrant.grantee_user_id == ctx.user_id)
                .order_by(DelegationGrant.created_at.desc())
            )
        return list(db.scalars(stmt).all())
