from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import Select, func, or_, select, text
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationAppError,
)
from app.core.schemas import PaginatedResponse, PaginationMeta
from app.core.timezone import business_today
from app.modules.buyer.master_service import (
    BuyerMasterService,
    _clean_opt,
)
from app.modules.buyer.master_service import derive_display_name as _derive_display_name
from app.modules.buyer.master_service import extract_normalized_domain as _extract_normalized_domain
from app.modules.buyer.master_service import strip_vietnamese_accents as _strip_vietnamese_accents
from app.modules.buyer.models import (
    Buyer,
    BuyerAssignmentHistory,
    BuyerCodeAlias,
    BuyerCodeSequence,
    BuyerContact,
    BuyerMaster,
    BuyerMasterCodeAlias,
    BuyerNextAction,
    BuyerPrimaryContactHistory,
    BuyerProductInterest,
)
from app.modules.buyer.schemas import (
    AssigneeOptionOut,
    BuyerAssignRequest,
    BuyerCreateRequest,
    BuyerOut,
    BuyerReassignRequest,
    BuyerRevokePriorityRequest,
    BuyerUpdateRequest,
    ContactCreateRequest,
    ContactOut,
    ContactUpdateRequest,
    PrimaryContactHistoryOut,
    ProductGroupBrief,
    SetPrimaryContactRequest,
)
from app.shared.audit import AuditService
from app.shared.auth.context import AccessContext
from app.shared.enums import UserRole
from app.shared.models import (
    BuyerSourceCatalog,
    BuyerTypeCatalog,
    Country,
    Department,
    MarketRegion,
    ProductGroup,
    SystemSetting,
    User,
)


def _next_buyer_code(db: Session) -> str:
    prefix = "VD-B"
    pad_length = 6
    setting = db.get(SystemSetting, "buyer.code_prefix")
    if setting and isinstance(setting.value_json, dict):
        prefix = str(setting.value_json.get("value", prefix))
        pad_length = int(setting.value_json.get("pad_length", pad_length))

    dialect_name = db.bind.dialect.name if db.bind is not None else ""
    if dialect_name == "postgresql":
        seq_val = int(db.execute(text("SELECT nextval('seq_buyer_code')")).scalar_one())
    else:
        counter = db.get(BuyerCodeSequence, 1)
        if counter is None:
            counter = BuyerCodeSequence(id=1, last_value=1)
            db.add(counter)
            db.flush()
            seq_val = 1
        else:
            counter.last_value += 1
            db.flush()
            seq_val = counter.last_value

    return f"{prefix}{seq_val:0{pad_length}d}"


class BuyerService:
    @staticmethod
    def _ensure_business_read_allowed(ctx: AccessContext) -> None:
        if ctx.role == UserRole.IT_ADMIN:
            raise ForbiddenError(
                code="FORBIDDEN_IT_BUSINESS_ACCESS",
                message="Bộ phận IT chỉ quản trị kỹ thuật, không mặc định truy cập dữ liệu kinh doanh Buyer.",
            )
        if ctx.role == UserRole.DIRECTOR_ASSISTANT and not ctx.active_delegations:
            raise ForbiddenError(
                code="FORBIDDEN_NO_ACTIVE_DELEGATION",
                message="Trợ lý Giám đốc cần quyết định ủy quyền đang hiệu lực từ Giám đốc để truy cập dữ liệu Buyer.",
            )

    @classmethod
    def _apply_visibility_scope(
        cls, stmt: Select[tuple[Buyer]], ctx: AccessContext
    ) -> Select[tuple[Buyer]]:
        """Enforces logical department partitioning and role visibility strictly in SQL."""
        cls._ensure_business_read_allowed(ctx)
        stmt = stmt.where(Buyer.is_merged.is_(False))

        if ctx.role == UserRole.SALES_REP:
            if ctx.department_id is None:
                return stmt.where(text("1 = 0"))
            return stmt.where(
                Buyer.department_id == ctx.department_id,
                Buyer.owner_user_id == ctx.user_id,
            )

        if ctx.role == UserRole.DEPT_MANAGER:
            if ctx.department_id is None:
                return stmt.where(text("1 = 0"))
            return stmt.where(Buyer.department_id == ctx.department_id)

        if ctx.allowed_department_ids is None:
            # Director or company-wide delegated assistant
            return stmt

        if not ctx.allowed_department_ids:
            return stmt.where(text("1 = 0"))

        return stmt.where(Buyer.department_id.in_(ctx.allowed_department_ids))

    @classmethod
    def _get_scoped_buyer_or_404(
        cls, db: Session, buyer_id: UUID, ctx: AccessContext
    ) -> Buyer:
        stmt = (
            select(Buyer)
            .options(
                selectinload(Buyer.contacts),
                selectinload(Buyer.product_interests),
            )
            .where(Buyer.id == buyer_id)
        )
        stmt = cls._apply_visibility_scope(stmt, ctx)
        buyer = db.scalar(stmt)
        if buyer is None:
            # Anti-leakage: identical 404 for nonexistent or out-of-department buyer
            raise NotFoundError("BUYER_NOT_FOUND", "Không tìm thấy hồ sơ Buyer trong phạm vi quyền.")
        return buyer

    @staticmethod
    def _ensure_can_mutate_buyer(buyer: Buyer, ctx: AccessContext) -> None:
        if ctx.role == UserRole.IT_ADMIN:
            raise ForbiddenError(
                code="FORBIDDEN_IT_BUSINESS_ACTION",
                message="Bộ phận IT không có quyền chỉnh sửa nghiệp vụ hồ sơ Buyer.",
            )
        if ctx.role == UserRole.GROUP_MANAGER:
            raise ForbiddenError(
                code="FORBIDDEN_GROUP_MANAGER_MUTATION",
                message="Trưởng nhóm không thể tự chăm sóc hay chỉnh sửa hồ sơ Buyer; chỉ giám sát toàn nhóm và tạo Buyer chuyển giao cho Trưởng phòng cùng nhóm.",
            )
        if ctx.role == UserRole.DIRECTOR_ASSISTANT and not ctx.has_director_authority(buyer.department_id):
            raise ForbiddenError(
                code="FORBIDDEN_READ_ONLY_DELEGATION",
                message="Quyền ủy quyền hiện tại không cho phép chỉnh sửa hồ sơ Buyer thuộc phòng này.",
            )
        if ctx.role == UserRole.SALES_REP:
            if buyer.department_id != ctx.department_id or buyer.owner_user_id != ctx.user_id:
                raise ForbiddenError("FORBIDDEN_BUYER_EDIT", "Bạn chỉ được sửa Buyer do mình phụ trách.")
        elif ctx.role == UserRole.DEPT_MANAGER:
            if buyer.department_id != ctx.department_id:
                raise ForbiddenError("FORBIDDEN_CROSS_DEPARTMENT_ACCESS", "Không thể sửa Buyer của phòng khác.")

    @staticmethod
    def _to_buyer_out(
        db: Session,
        buyer: Buyer,
        *,
        ctx: AccessContext | None = None,
        dept_map: dict[UUID, Department] | None = None,
        country_map: dict[str, Country] | None = None,
        region_map: dict[UUID, MarketRegion] | None = None,
        user_map: dict[UUID, User] | None = None,
        pg_map: dict[UUID, ProductGroup] | None = None,
        master_map: dict[UUID, BuyerMaster] | None = None,
        master_dept_count_map: dict[UUID, int] | None = None,
    ) -> BuyerOut:
        dept = dept_map.get(buyer.department_id) if dept_map else db.get(Department, buyer.department_id)
        country = country_map.get(buyer.country_code) if country_map else db.get(Country, buyer.country_code)
        region = region_map.get(buyer.market_region_id) if region_map else db.get(MarketRegion, buyer.market_region_id)
        show_master = ctx is not None and BuyerMasterService.can_observe_master(ctx)
        master = None
        if show_master:
            master = (
                master_map.get(buyer.buyer_master_id)
                if master_map is not None
                else db.get(BuyerMaster, buyer.buyer_master_id)
            )
        owner = None
        if buyer.owner_user_id is not None:
            owner = user_map.get(buyer.owner_user_id) if user_map else db.get(User, buyer.owner_user_id)

        interests: list[ProductGroupBrief] = []
        for link in buyer.product_interests:
            pg = pg_map.get(link.product_group_id) if pg_map else db.get(ProductGroup, link.product_group_id)
            if pg is not None:
                interests.append(ProductGroupBrief(id=pg.id, code=pg.code, name=pg.name))

        primary_contact: ContactOut | None = None
        for c in buyer.contacts:
            if c.is_primary and c.is_active:
                primary_contact = ContactOut.model_validate(c)
                break

        requires_next_action = (
            buyer.status not in {"paused", "stopped"} and buyer.special_classification is None
        )
        today_biz = business_today()
        has_overdue_next_action = (
            requires_next_action
            and buyer.next_action_due_date is not None
            and buyer.next_action_due_date < today_biz
        )

        return BuyerOut(
            id=buyer.id,
            buyer_master_id=buyer.buyer_master_id if show_master else None,
            master_buyer_code=(master.master_buyer_code if (show_master and master) else None),
            master_verification_status=(
                master.verification_status if (show_master and master) else None
            ),  # type: ignore[arg-type]
            master_version=(master.version if (show_master and master) else None),
            buyer_code=buyer.buyer_code,
            department_id=buyer.department_id,
            department_code=dept.code if dept else None,
            department_name=dept.name if dept else None,
            legal_name=buyer.legal_name,
            trading_name=buyer.trading_name,
            abbreviated_name=buyer.abbreviated_name,
            display_name=buyer.display_name,
            country_code=buyer.country_code,
            country_name=country.name if country else None,
            market_region_id=buyer.market_region_id,
            market_region_name=region.name if region else None,
            city_state_province=buyer.city_state_province,
            detailed_address=buyer.detailed_address,
            website=buyer.website,
            normalized_domain=buyer.normalized_domain,
            buyer_source=buyer.buyer_source,
            buyer_source_other_detail=buyer.buyer_source_other_detail,
            buyer_type=buyer.buyer_type,
            buyer_type_other_detail=buyer.buyer_type_other_detail,
            status=buyer.status,  # type: ignore[arg-type]
            special_classification=buyer.special_classification,  # type: ignore[arg-type]
            potential_level=buyer.potential_level,  # type: ignore[arg-type]
            assignment_status=buyer.assignment_status,  # type: ignore[arg-type]
            owner_user_id=buyer.owner_user_id,
            owner_full_name=owner.full_name if owner else None,
            product_interests=interests,
            primary_contact=primary_contact,
            last_interaction_at=buyer.last_interaction_at,
            last_substantive_interaction_at=buyer.last_substantive_interaction_at,
            next_action_due_date=buyer.next_action_due_date,
            requires_next_action=requires_next_action,
            has_overdue_next_action=has_overdue_next_action,
            created_at=buyer.created_at,
            created_by_user_id=buyer.created_by_user_id,
            updated_at=buyer.updated_at,
            updated_by_user_id=buyer.updated_by_user_id,
        )

    @classmethod
    def _resolve_create_department_and_owner(
        cls, db: Session, ctx: AccessContext, payload: BuyerCreateRequest
    ) -> tuple[UUID, UUID | None, str]:
        if ctx.role == UserRole.IT_ADMIN:
            raise ForbiddenError(
                code="FORBIDDEN_IT_CREATE_BUYER",
                message="Bộ phận IT không được tạo hồ sơ Buyer nghiệp vụ.",
            )
        if ctx.role == UserRole.DIRECTOR_ASSISTANT and not ctx.has_director_authority(payload.department_id):
            raise ForbiddenError(
                code="FORBIDDEN_DELEGATION_CREATE_BUYER",
                message="Quyền ủy quyền hiện tại không cho phép tạo Buyer mới cho phòng này.",
            )

        if ctx.role == UserRole.SALES_REP:
            if ctx.department_id is None:
                raise ForbiddenError("NO_DEPARTMENT", "Tài khoản nhân viên chưa gắn phòng kinh doanh.")
            if payload.department_id is not None and payload.department_id != ctx.department_id:
                raise ForbiddenError(
                    "FORBIDDEN_CROSS_DEPARTMENT_CREATE",
                    "Nhân viên chỉ được tạo Buyer trong phòng kinh doanh của mình.",
                )
            if payload.owner_user_id is not None and payload.owner_user_id != ctx.user_id:
                raise ForbiddenError(
                    "FORBIDDEN_ASSIGN_OTHER_USER",
                    "Nhân viên không được tự ý phân công Buyer cho nhân viên khác.",
                )
            if payload.leave_unassigned:
                raise ForbiddenError(
                    "FORBIDDEN_UNASSIGNED_CREATE",
                    "Buyer do nhân viên tạo mặc định gắn cho chính nhân viên tạo.",
                )
            return ctx.department_id, ctx.user_id, "assigned"

        if ctx.role == UserRole.DEPT_MANAGER:
            if ctx.department_id is None:
                raise ForbiddenError("NO_DEPARTMENT", "Tài khoản Trưởng phòng chưa gắn phòng kinh doanh.")
            if payload.department_id is not None and payload.department_id != ctx.department_id:
                raise ForbiddenError(
                    "FORBIDDEN_CROSS_DEPARTMENT_CREATE",
                    "Trưởng phòng chỉ được tạo Buyer thuộc phòng của mình.",
                )
            if payload.leave_unassigned:
                return ctx.department_id, None, "unassigned"
            owner_id = payload.owner_user_id or ctx.user_id
            owner = db.get(User, owner_id)
            if owner is None or not owner.is_active or owner.department_id != ctx.department_id:
                raise ValidationAppError(
                    "INVALID_DEPARTMENT_OWNER",
                    "Người phụ trách phải là nhân sự đang hoạt động trong cùng phòng kinh doanh.",
                )
            return ctx.department_id, owner.id, "assigned"

        if ctx.role == UserRole.GROUP_MANAGER:
            if payload.department_id is None:
                raise ValidationAppError(
                    "DEPARTMENT_REQUIRED",
                    "Trưởng nhóm tạo Buyer bắt buộc chọn phòng kinh doanh thuộc nhóm mình.",
                )
            if not ctx.can_read_department(payload.department_id):
                raise ForbiddenError(
                    "FORBIDDEN_CROSS_GROUP_CREATE",
                    "Trưởng nhóm chỉ được tạo Buyer cho các phòng thuộc nhóm mình.",
                )
            if payload.leave_unassigned:
                raise ForbiddenError(
                    "FORBIDDEN_GROUP_MANAGER_UNASSIGNED",
                    "Trưởng nhóm tạo Buyer bắt buộc chuyển giao trực tiếp cho Trưởng phòng thuộc nhóm.",
                )
            if payload.owner_user_id == ctx.user_id:
                raise ForbiddenError(
                    "FORBIDDEN_GROUP_MANAGER_SELF_ASSIGN",
                    "Trưởng nhóm không thể tự chăm sóc Buyer; chỉ được chuyển giao cho Trưởng phòng cùng nhóm.",
                )
            if payload.owner_user_id is None:
                dept = db.get(Department, payload.department_id)
                owner = (
                    db.get(User, dept.manager_user_id)
                    if dept and dept.manager_user_id
                    else None
                )
                if (
                    owner is None
                    or not owner.is_active
                    or owner.department_id != payload.department_id
                    or owner.role != UserRole.DEPT_MANAGER.value
                ):
                    owner = db.scalar(
                        select(User)
                        .where(
                            User.is_active.is_(True),
                            User.department_id == payload.department_id,
                            User.role == UserRole.DEPT_MANAGER.value,
                        )
                        .order_by(User.created_at.asc())
                    )
                if owner is None:
                    raise ValidationAppError(
                        "DEPT_MANAGER_NOT_FOUND",
                        "Phòng kinh doanh được chọn chưa có Trưởng phòng đang hoạt động để tiếp nhận Buyer.",
                    )
                return payload.department_id, owner.id, "assigned"

            owner = db.get(User, payload.owner_user_id)
            if (
                owner is None
                or not owner.is_active
                or owner.department_id != payload.department_id
                or owner.role != UserRole.DEPT_MANAGER.value
            ):
                raise ForbiddenError(
                    "FORBIDDEN_GROUP_MANAGER_DIRECT_SALES_ASSIGN",
                    "Trưởng nhóm không thể tự chăm sóc hoặc phân công trực tiếp nhân viên; chỉ được chuyển giao Buyer cho Trưởng phòng cùng nhóm.",
                )
            return payload.department_id, owner.id, "assigned"

        # Director or full-authority Director Assistant
        if payload.department_id is None:
            raise ValidationAppError(
                "DEPARTMENT_REQUIRED",
                "Bắt buộc chọn phòng kinh doanh quản lý hồ sơ Buyer.",
            )
        dept = db.get(Department, payload.department_id)
        if dept is None or not dept.is_active:
            raise NotFoundError("DEPARTMENT_NOT_FOUND", "Phòng kinh doanh không tồn tại hoặc đã ngừng hoạt động.")
        if payload.leave_unassigned:
            return dept.id, None, "unassigned"
        if payload.owner_user_id is None:
            return dept.id, None, "unassigned"
        owner = db.get(User, payload.owner_user_id)
        if owner is None or not owner.is_active:
            raise ValidationAppError("INVALID_OWNER", "Người phụ trách không tồn tại hoặc đã khóa.")
        if owner.role == UserRole.GROUP_MANAGER.value:
            raise ForbiddenError(
                "FORBIDDEN_GROUP_MANAGER_OWNER",
                "Trưởng nhóm không trực tiếp chăm sóc Buyer; vui lòng giao cho Trưởng phòng hoặc nhân viên thuộc phòng.",
            )
        if owner.department_id != dept.id and owner.role != UserRole.DIRECTOR.value:
            raise ValidationAppError(
                "INVALID_DEPARTMENT_OWNER",
                "Người phụ trách phải thuộc phòng kinh doanh được chọn.",
            )
        return dept.id, owner.id, "assigned"

    @classmethod
    def create_buyer(
        cls, db: Session, ctx: AccessContext, payload: BuyerCreateRequest
    ) -> BuyerOut:
        department_id, owner_user_id, assignment_status = cls._resolve_create_department_and_owner(
            db, ctx, payload
        )

        # Validate product_group_ids upfront
        unique_pg_ids = list(dict.fromkeys(payload.product_group_ids))
        if unique_pg_ids:
            valid_pgs = set(
                db.scalars(
                    select(ProductGroup.id).where(
                        ProductGroup.id.in_(unique_pg_ids),
                        ProductGroup.is_active.is_(True),
                    )
                ).all()
            )
            missing = [str(pid) for pid in unique_pg_ids if pid not in valid_pgs]
            if missing:
                raise ValidationAppError(
                    "INVALID_PRODUCT_GROUP",
                    "Nhóm sản phẩm không hợp lệ.",
                    {"missing_ids": missing},
                )

        src_code = payload.buyer_source.strip().lower()
        src_row = db.get(BuyerSourceCatalog, src_code)
        if src_row is None or not src_row.is_active:
            raise ValidationAppError(
                "INVALID_BUYER_SOURCE",
                f"Nguồn Buyer '{src_code}' không hợp lệ hoặc đã ngừng kích hoạt.",
            )
        src_other = _clean_opt(payload.buyer_source_other_detail)
        if src_row.requires_other_detail and not src_other:
            raise ValidationAppError(
                "BUYER_SOURCE_OTHER_REQUIRED",
                f"Khi chọn Buyer Source là '{src_row.name}', bắt buộc ghi rõ nguồn.",
            )

        now = datetime.now(UTC)
        initial_contact_emails: set[str] = set()
        if payload.initial_contact is not None and payload.initial_contact.email:
            initial_contact_emails.add(str(payload.initial_contact.email).strip().lower())

        from app.modules.buyer.duplicate_dispute_service import DuplicateDisputeService

        # Plan A (Hidden Back-Office Master Data):
        # Departments ALWAYS create Buyers with their own company fields; Master resolution is 100% silent.
        country_code = payload.country_code.strip().upper()
        country = db.get(Country, country_code)
        if country is None or not country.is_active:
            raise ValidationAppError(
                "INVALID_COUNTRY",
                f"Mã quốc gia '{country_code}' không tồn tại hoặc không hoạt động.",
            )

        legal_name = _clean_opt(payload.legal_name)
        trading_name = _clean_opt(payload.trading_name)
        abbreviated_name = _clean_opt(payload.abbreviated_name)
        display_name = _derive_display_name(legal_name, trading_name, abbreviated_name)
        city_val = _clean_opt(payload.city_state_province)
        address_val = _clean_opt(payload.detailed_address)

        btype_code: str | None = None
        btype_other: str | None = None
        if payload.buyer_type is not None and payload.buyer_type.strip():
            btype_code = payload.buyer_type.strip().lower()
            btype_row = db.get(BuyerTypeCatalog, btype_code)
            if btype_row is None or not btype_row.is_active:
                raise ValidationAppError(
                    "INVALID_BUYER_TYPE",
                    f"Loại Buyer '{btype_code}' không hợp lệ hoặc đã ngừng kích hoạt.",
                )
            btype_other = _clean_opt(payload.buyer_type_other_detail)
            if btype_row.requires_other_detail and not btype_other:
                raise ValidationAppError(
                    "BUYER_TYPE_OTHER_REQUIRED",
                    f"Khi chọn Buyer Type là '{btype_row.name}', bắt buộc ghi chú chi tiết.",
                )
            if not btype_row.requires_other_detail:
                btype_other = None

        website = _clean_opt(payload.website)
        norm_domain = _extract_normalized_domain(website)

        # 1. Hard-block definite intra-department duplicates first (anti-leakage preserved)
        DuplicateDisputeService.assert_no_intra_department_definite_duplicate(
            db,
            ctx=ctx,
            department_id=department_id,
            country_code=country.code,
            names=[legal_name, trading_name, abbreviated_name, display_name],
            normalized_domain=norm_domain,
            contact_emails_normalized=initial_contact_emails,
        )

        # 2. Silently resolve existing Tier 1 Master OR create new Master in back-office
        master = BuyerMasterService.resolve_or_create_master_silently(
            db,
            ctx,
            legal_name=legal_name,
            trading_name=trading_name,
            abbreviated_name=abbreviated_name,
            country=country,
            city_state_province=city_val,
            detailed_address=address_val,
            website=website,
            buyer_type=btype_code,
            buyer_type_other_detail=btype_other,
            now=now,
        )
        # Re-check intra-department uniqueness on resolved master_id (e.g., legal_name matched another dept's Master alias)
        DuplicateDisputeService.assert_no_intra_department_definite_duplicate(
            db,
            ctx=ctx,
            department_id=department_id,
            buyer_master_id=master.id,
            contact_emails_normalized=initial_contact_emails,
        )

        buyer_code = _next_buyer_code(db)

        # Plan A: Keep department-entered company fields intact on Tier 2 `buyers` (independent per dept!)
        buyer = Buyer(
            buyer_master_id=master.id,
            buyer_code=buyer_code,
            department_id=department_id,
            legal_name=legal_name,
            trading_name=trading_name,
            abbreviated_name=abbreviated_name,
            display_name=display_name,
            country_code=country.code,
            market_region_id=country.market_region_id,
            city_state_province=city_val,
            detailed_address=address_val,
            website=website,
            normalized_domain=norm_domain,
            buyer_source=src_row.code,
            buyer_source_other_detail=src_other if src_row.requires_other_detail else None,
            buyer_type=btype_code,
            buyer_type_other_detail=btype_other,
            status="newly_recorded",
            potential_level=None,  # Never auto-rank Alibaba/Tradesparq as A
            assignment_status=assignment_status,
            owner_user_id=owner_user_id,
            created_at=now,
            created_by_user_id=ctx.user_id,
            updated_at=now,
            updated_by_user_id=ctx.user_id,
        )
        db.add(buyer)
        db.flush()

        for pg_id in unique_pg_ids:
            db.add(
                BuyerProductInterest(
                    buyer_id=buyer.id,
                    product_group_id=pg_id,
                    created_at=now,
                    created_by_user_id=ctx.user_id,
                )
            )

        db.add(
            BuyerAssignmentHistory(
                buyer_id=buyer.id,
                department_id=department_id,
                previous_owner_user_id=None,
                new_owner_user_id=owner_user_id,
                previous_assignment_status=None,
                new_assignment_status=assignment_status,
                event_type="initial_create",
                reason="Khởi tạo hồ sơ Buyer mới",
                acted_by_user_id=ctx.user_id,
                acted_at=now,
            )
        )

        if payload.initial_contact is not None:
            ic = payload.initial_contact
            email_val = str(ic.email).strip() if ic.email else None
            contact = BuyerContact(
                buyer_id=buyer.id,
                department_id=department_id,
                contact_name=ic.contact_name.strip(),
                job_title=_clean_opt(ic.job_title),
                email=email_val,
                email_normalized=email_val.lower() if email_val else None,
                phone=_clean_opt(ic.phone),
                whatsapp=_clean_opt(ic.whatsapp),
                is_primary=True,
                is_active=True,
                created_at=now,
                created_by_user_id=ctx.user_id,
                updated_at=now,
                updated_by_user_id=ctx.user_id,
            )
            db.add(contact)
            db.flush()
            db.add(
                BuyerPrimaryContactHistory(
                    buyer_id=buyer.id,
                    previous_contact_id=None,
                    new_contact_id=contact.id,
                    changed_by_user_id=ctx.user_id,
                    changed_at=now,
                    reason="Khởi tạo người liên hệ chính khi tạo khách hàng",
                )
            )

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=department_id,
            module_name="01-buyer",
            entity_type="buyer",
            entity_id=buyer.id,
            action="buyer.created",
            after_data={
                "buyer_code": buyer.buyer_code,
                "buyer_master_id": str(master.id),
                "master_buyer_code": master.master_buyer_code,
                "display_name": buyer.display_name,
                "country_code": buyer.country_code,
                "buyer_source": buyer.buyer_source,
                "department_id": str(department_id),
                "owner_user_id": str(owner_user_id) if owner_user_id else None,
                "assignment_status": assignment_status,
            },
        )
        # Non-blocking duplicate detection (intra-dept warning + cross-dept monitoring only)
        DuplicateDisputeService.scan_for_buyer(db, buyer)
        db.commit()
        return cls.get_buyer(db, buyer.id, ctx)

    @classmethod
    def get_buyer(cls, db: Session, buyer_id: UUID, ctx: AccessContext) -> BuyerOut:
        buyer = cls._get_scoped_buyer_or_404(db, buyer_id, ctx)
        return cls._to_buyer_out(db, buyer, ctx=ctx)

    @classmethod
    def list_buyers(
        cls,
        db: Session,
        ctx: AccessContext,
        *,
        q: str | None = None,
        country_code: str | None = None,
        market_region_id: UUID | None = None,
        product_group_id: UUID | None = None,
        buyer_type: str | None = None,
        buyer_source: str | None = None,
        status_filter: str | None = None,
        potential_level: str | None = None,
        assignment_status: str | None = None,
        owner_user_id: UUID | None = None,
        department_id: UUID | None = None,
        overdue_only: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResponse[BuyerOut]:
        stmt = select(Buyer).options(
            selectinload(Buyer.contacts),
            selectinload(Buyer.product_interests),
        )
        stmt = cls._apply_visibility_scope(stmt, ctx)

        if department_id is not None:
            if not ctx.can_read_department(department_id):
                # Enforce department boundary cleanly — never return rows from unauthorized dept
                return PaginatedResponse[BuyerOut](
                    items=[],
                    pagination=PaginationMeta.build(page=page, page_size=page_size, total_items=0),
                )
            stmt = stmt.where(Buyer.department_id == department_id)

        if country_code:
            stmt = stmt.where(Buyer.country_code == country_code.strip().upper())
        if market_region_id:
            stmt = stmt.where(Buyer.market_region_id == market_region_id)
        if buyer_type:
            stmt = stmt.where(Buyer.buyer_type == buyer_type)
        if buyer_source:
            stmt = stmt.where(Buyer.buyer_source == buyer_source)
        if status_filter:
            stmt = stmt.where(Buyer.status == status_filter)
        if potential_level:
            stmt = stmt.where(Buyer.potential_level == potential_level)
        if assignment_status:
            stmt = stmt.where(Buyer.assignment_status == assignment_status)
        if owner_user_id:
            stmt = stmt.where(Buyer.owner_user_id == owner_user_id)
        if product_group_id:
            stmt = stmt.where(
                Buyer.id.in_(
                    select(BuyerProductInterest.buyer_id).where(
                        BuyerProductInterest.product_group_id == product_group_id
                    )
                )
            )
        if overdue_only:
            today_biz = business_today()
            stmt = stmt.where(
                Buyer.status.notin_(["paused", "stopped"]),
                Buyer.special_classification.is_(None),
                Buyer.next_action_due_date.is_not(None),
                Buyer.next_action_due_date < today_biz,
            )

        search_q = _clean_opt(q)
        used_fuzzy_fallback = False
        fuzzy_rank_expr = None
        if search_q:
            # L-02: Cap length & escape LIKE wildcards (%, _, \) so literal searches don't over-match
            bounded_q = search_q[:200].lower()
            is_pg = db.bind is not None and db.bind.dialect.name == "postgresql"
            if is_pg:
                norm_q = _strip_vietnamese_accents(bounded_q).lower()
                escaped_norm_q = (
                    norm_q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                )
                norm_pattern = f"%{escaped_norm_q}%"
                escaped_q = (
                    bounded_q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                )
                pattern = f"%{escaped_q}%"

                def _pg_norm(expr):
                    return func.replace(func.unaccent(func.lower(expr)), "đ", "d")

                exact_conditions = [
                    _pg_norm(func.coalesce(Buyer.legal_name, "")).like(norm_pattern, escape="\\"),
                    _pg_norm(func.coalesce(Buyer.trading_name, "")).like(norm_pattern, escape="\\"),
                    _pg_norm(func.coalesce(Buyer.abbreviated_name, "")).like(norm_pattern, escape="\\"),
                    _pg_norm(Buyer.display_name).like(norm_pattern, escape="\\"),
                    func.lower(Buyer.buyer_code).like(pattern, escape="\\"),
                    func.lower(func.coalesce(Buyer.website, "")).like(pattern, escape="\\"),
                ]
                contact_cond = or_(
                    _pg_norm(BuyerContact.contact_name).like(norm_pattern, escape="\\"),
                    func.lower(func.coalesce(BuyerContact.email, "")).like(pattern, escape="\\"),
                    func.lower(func.coalesce(BuyerContact.phone, "")).like(pattern, escape="\\"),
                )
            else:
                norm_q = bounded_q
                escaped_q = (
                    bounded_q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                )
                pattern = f"%{escaped_q}%"
                exact_conditions = [
                    func.lower(func.coalesce(Buyer.legal_name, "")).like(pattern, escape="\\"),
                    func.lower(func.coalesce(Buyer.trading_name, "")).like(pattern, escape="\\"),
                    func.lower(func.coalesce(Buyer.abbreviated_name, "")).like(pattern, escape="\\"),
                    func.lower(Buyer.display_name).like(pattern, escape="\\"),
                    func.lower(Buyer.buyer_code).like(pattern, escape="\\"),
                    func.lower(func.coalesce(Buyer.website, "")).like(pattern, escape="\\"),
                ]
                contact_cond = or_(
                    func.lower(BuyerContact.contact_name).like(pattern, escape="\\"),
                    func.lower(func.coalesce(BuyerContact.email, "")).like(pattern, escape="\\"),
                    func.lower(func.coalesce(BuyerContact.phone, "")).like(pattern, escape="\\"),
                )

            # Pre-resolve auxiliary code & contact matches once to avoid O(N^2) PG SubPlans inside OR(...)
            matched_alias_buyer_ids = list(
                db.scalars(
                    select(BuyerCodeAlias.buyer_id).where(
                        func.lower(BuyerCodeAlias.legacy_buyer_code).like(pattern, escape="\\")
                    )
                ).all()
            )
            contact_stmt = select(BuyerContact.buyer_id).where(
                BuyerContact.is_active.is_(True),
                contact_cond,
            )
            if ctx.allowed_department_ids is not None:
                if not ctx.allowed_department_ids:
                    matched_contact_buyer_ids: list[UUID] = []
                else:
                    contact_stmt = contact_stmt.where(
                        BuyerContact.department_id.in_(list(ctx.allowed_department_ids))
                    )
                    matched_contact_buyer_ids = list(db.scalars(contact_stmt).all())
            else:
                matched_contact_buyer_ids = list(db.scalars(contact_stmt).all())

            all_matched_buyer_ids = list(
                {*matched_alias_buyer_ids, *matched_contact_buyer_ids}
            )
            if all_matched_buyer_ids:
                exact_conditions.append(Buyer.id.in_(all_matched_buyer_ids))

            if BuyerMasterService.can_observe_master(ctx):
                matched_master_ids = list(
                    db.scalars(
                        select(BuyerMaster.id).where(
                            func.lower(BuyerMaster.master_buyer_code).like(pattern, escape="\\")
                        )
                    ).all()
                )
                matched_master_alias_ids = list(
                    db.scalars(
                        select(BuyerMasterCodeAlias.master_id).where(
                            func.lower(BuyerMasterCodeAlias.legacy_master_buyer_code).like(
                                pattern, escape="\\"
                            )
                        )
                    ).all()
                )
                all_matched_master_ids = list(
                    {*matched_master_ids, *matched_master_alias_ids}
                )
                if all_matched_master_ids:
                    exact_conditions.append(Buyer.buyer_master_id.in_(all_matched_master_ids))
            exact_stmt = stmt.where(or_(*exact_conditions))
            exact_total = db.scalar(select(func.count()).select_from(exact_stmt.subquery())) or 0

            # QA NEW-02 & BUG-13: Only fall back to PostgreSQL pg_trgm fuzzy search when exact/substring
            # match returns 0 rows (prevents word_similarity from matching all 250 rows on shared words like "Partner").
            if exact_total == 0 and len(norm_q) >= 3 and is_pg:
                combined_name = func.replace(
                    func.unaccent(
                        func.lower(
                            func.coalesce(Buyer.legal_name, "")
                            + " "
                            + func.coalesce(Buyer.trading_name, "")
                            + " "
                            + func.coalesce(Buyer.abbreviated_name, "")
                        )
                    ),
                    "đ",
                    "d",
                )
                legal_norm = func.replace(
                    func.unaccent(func.lower(func.coalesce(Buyer.legal_name, ""))), "đ", "d"
                )
                trading_norm = func.replace(
                    func.unaccent(func.lower(func.coalesce(Buyer.trading_name, ""))), "đ", "d"
                )
                fuzzy_conditions = [
                    func.strict_word_similarity(norm_q, combined_name) >= 0.45,
                    func.word_similarity(norm_q, combined_name) >= 0.5,
                    func.similarity(legal_norm, norm_q) >= 0.35,
                    func.similarity(trading_norm, norm_q) >= 0.35,
                ]
                stmt = stmt.where(or_(*fuzzy_conditions))
                total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
                used_fuzzy_fallback = True
                fuzzy_rank_expr = func.greatest(
                    func.strict_word_similarity(norm_q, combined_name),
                    func.word_similarity(norm_q, combined_name),
                    func.similarity(legal_norm, norm_q),
                    func.similarity(trading_norm, norm_q),
                )
            else:
                stmt = exact_stmt
                total = exact_total
        else:
            count_stmt = select(func.count()).select_from(stmt.subquery())
            total = db.scalar(count_stmt) or 0

        if used_fuzzy_fallback and fuzzy_rank_expr is not None:
            ordered_stmt = stmt.order_by(
                fuzzy_rank_expr.desc(), Buyer.updated_at.desc(), Buyer.created_at.desc()
            )
        else:
            ordered_stmt = stmt.order_by(Buyer.updated_at.desc(), Buyer.created_at.desc())

        rows = list(
            db.scalars(
                ordered_stmt.offset((page - 1) * page_size).limit(page_size)
            ).all()
        )

        # Batch preload lookup maps to avoid N+1 queries
        dept_map = {d.id: d for d in db.scalars(select(Department)).all()}
        country_map = {c.code: c for c in db.scalars(select(Country)).all()}
        region_map = {r.id: r for r in db.scalars(select(MarketRegion)).all()}
        pg_map = {p.id: p for p in db.scalars(select(ProductGroup)).all()}
        owner_ids = {b.owner_user_id for b in rows if b.owner_user_id is not None}
        user_map = (
            {u.id: u for u in db.scalars(select(User).where(User.id.in_(owner_ids))).all()}
            if owner_ids
            else {}
        )
        show_master = BuyerMasterService.can_observe_master(ctx)
        master_ids = list({b.buyer_master_id for b in rows}) if show_master else []
        master_map = (
            {
                m.id: m
                for m in db.scalars(
                    select(BuyerMaster).where(BuyerMaster.id.in_(master_ids))
                ).all()
            }
            if master_ids
            else {}
        )

        items = [
            cls._to_buyer_out(
                db,
                b,
                ctx=ctx,
                dept_map=dept_map,
                country_map=country_map,
                region_map=region_map,
                user_map=user_map,
                pg_map=pg_map,
                master_map=master_map,
            )
            for b in rows
        ]
        return PaginatedResponse[BuyerOut](
            items=items,
            pagination=PaginationMeta.build(page=page, page_size=page_size, total_items=total),
        )

    @classmethod
    def update_buyer(
        cls, db: Session, buyer_id: UUID, ctx: AccessContext, payload: BuyerUpdateRequest
    ) -> BuyerOut:
        buyer = cls._get_scoped_buyer_or_404(db, buyer_id, ctx)
        cls._ensure_can_mutate_buyer(buyer, ctx)

        if payload.expected_updated_at is not None and buyer.updated_at is not None:
            exp_utc = (
                payload.expected_updated_at.astimezone(UTC)
                if payload.expected_updated_at.tzinfo
                else payload.expected_updated_at.replace(tzinfo=UTC)
            )
            cur_utc = (
                buyer.updated_at.astimezone(UTC)
                if buyer.updated_at.tzinfo
                else buyer.updated_at.replace(tzinfo=UTC)
            )
            if abs((cur_utc - exp_utc).total_seconds()) >= 0.001:
                raise ConflictError(
                    code="CONCURRENT_MODIFICATION",
                    message="Hồ sơ Buyer đã được người khác cập nhật trước đó. Vui lòng tải lại dữ liệu mới nhất trước khi lưu.",
                )

        before = {
            "legal_name": buyer.legal_name,
            "trading_name": buyer.trading_name,
            "abbreviated_name": buyer.abbreviated_name,
            "country_code": buyer.country_code,
            "buyer_source": buyer.buyer_source,
            "buyer_type": buyer.buyer_type,
            "website": buyer.website,
        }

        fields_set = payload.model_fields_set

        # Plan A: Departments freely edit all fields on their own Tier 2 `buyers` row
        # (no MASTER_DIRECT_EDIT_LOCKED; only intra-department definite duplicates are blocked).
        new_legal = (
            _clean_opt(payload.legal_name) if "legal_name" in fields_set else buyer.legal_name
        )
        new_trading = (
            _clean_opt(payload.trading_name) if "trading_name" in fields_set else buyer.trading_name
        )
        new_abbr = (
            _clean_opt(payload.abbreviated_name)
            if "abbreviated_name" in fields_set
            else buyer.abbreviated_name
        )
        new_display = _derive_display_name(new_legal, new_trading, new_abbr)

        new_cc = buyer.country_code
        new_region_id = buyer.market_region_id
        if "country_code" in fields_set and payload.country_code is not None:
            cc = payload.country_code.strip().upper()
            country_obj = db.get(Country, cc)
            if country_obj is None or not country_obj.is_active:
                raise ValidationAppError(
                    "INVALID_COUNTRY",
                    f"Mã quốc gia '{cc}' không tồn tại hoặc không hoạt động.",
                )
            new_cc = country_obj.code
            new_region_id = country_obj.market_region_id

        new_city = (
            _clean_opt(payload.city_state_province)
            if "city_state_province" in fields_set
            else buyer.city_state_province
        )
        new_address = (
            _clean_opt(payload.detailed_address)
            if "detailed_address" in fields_set
            else buyer.detailed_address
        )
        new_website = (
            _clean_opt(payload.website) if "website" in fields_set else buyer.website
        )
        new_domain = _extract_normalized_domain(new_website)

        new_btype = buyer.buyer_type
        if "buyer_type" in fields_set:
            if payload.buyer_type is None or not payload.buyer_type.strip():
                new_btype = None
            else:
                bt_code = payload.buyer_type.strip().lower()
                bt_row = db.get(BuyerTypeCatalog, bt_code)
                if bt_row is None or not bt_row.is_active:
                    raise ValidationAppError(
                        "INVALID_BUYER_TYPE",
                        f"Loại Buyer '{bt_code}' không hợp lệ hoặc đã ngừng kích hoạt.",
                    )
                new_btype = bt_row.code
        new_btype_other = (
            _clean_opt(payload.buyer_type_other_detail)
            if "buyer_type_other_detail" in fields_set
            else buyer.buyer_type_other_detail
        )
        cur_bt_row = db.get(BuyerTypeCatalog, new_btype) if new_btype else None
        bt_requires = cur_bt_row.requires_other_detail if cur_bt_row else (new_btype == "other")
        if bt_requires and not new_btype_other:
            raise ValidationAppError(
                "BUYER_TYPE_OTHER_REQUIRED",
                "Khi chọn Buyer Type yêu cầu ghi rõ, bắt buộc nhập ghi chú chi tiết.",
            )
        if not bt_requires:
            new_btype_other = None

        from app.modules.buyer.duplicate_dispute_service import DuplicateDisputeService

        DuplicateDisputeService.assert_no_intra_department_definite_duplicate(
            db,
            ctx=ctx,
            department_id=buyer.department_id,
            country_code=new_cc,
            names=[new_legal, new_trading, new_abbr, new_display],
            normalized_domain=new_domain,
            exclude_buyer_id=buyer.id,
        )

        buyer.legal_name = new_legal
        buyer.trading_name = new_trading
        buyer.abbreviated_name = new_abbr
        buyer.display_name = new_display
        buyer.country_code = new_cc
        buyer.market_region_id = new_region_id
        buyer.city_state_province = new_city
        buyer.detailed_address = new_address
        buyer.website = new_website
        buyer.normalized_domain = new_domain
        buyer.buyer_type = new_btype
        buyer.buyer_type_other_detail = new_btype_other

        if "buyer_source" in fields_set and payload.buyer_source is not None:
            new_src = payload.buyer_source.strip().lower()
            src_row = db.get(BuyerSourceCatalog, new_src)
            if src_row is None or not src_row.is_active:
                raise ValidationAppError(
                    "INVALID_BUYER_SOURCE",
                    f"Nguồn Buyer '{new_src}' không hợp lệ hoặc đã ngừng kích hoạt.",
                )
            buyer.buyer_source = src_row.code
        if "buyer_source_other_detail" in fields_set:
            buyer.buyer_source_other_detail = _clean_opt(payload.buyer_source_other_detail)
        cur_src_row = db.get(BuyerSourceCatalog, buyer.buyer_source)
        src_requires_detail = cur_src_row.requires_other_detail if cur_src_row else (buyer.buyer_source == "other")
        if src_requires_detail and not buyer.buyer_source_other_detail:
            raise ValidationAppError(
                "BUYER_SOURCE_OTHER_REQUIRED",
                "Khi chọn Buyer Source yêu cầu ghi rõ, bắt buộc nhập chi tiết nguồn.",
            )
        if not src_requires_detail:
            buyer.buyer_source_other_detail = None

        now = datetime.now(UTC)
        # Plan A silent back-office Master maintenance (only updates/relinks if sole-dept & unverified)
        BuyerMasterService.sync_or_relink_master_for_buyer_update(db, buyer, ctx, now=now)
        if "product_group_ids" in fields_set and payload.product_group_ids is not None:
            unique_pg_ids = list(dict.fromkeys(payload.product_group_ids))
            if unique_pg_ids:
                valid_pgs = set(
                    db.scalars(
                        select(ProductGroup.id).where(
                            ProductGroup.id.in_(unique_pg_ids),
                            ProductGroup.is_active.is_(True),
                        )
                    ).all()
                )
                missing = [str(pid) for pid in unique_pg_ids if pid not in valid_pgs]
                if missing:
                    raise ValidationAppError(
                        "INVALID_PRODUCT_GROUP",
                        "Nhóm sản phẩm không hợp lệ.",
                        {"missing_ids": missing},
                    )
            buyer.product_interests.clear()
            db.flush()
            for pg_id in unique_pg_ids:
                buyer.product_interests.append(
                    BuyerProductInterest(
                        buyer_id=buyer.id,
                        product_group_id=pg_id,
                        created_at=now,
                        created_by_user_id=ctx.user_id,
                    )
                )

        buyer.updated_by_user_id = ctx.user_id
        buyer.updated_at = now

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=buyer.department_id,
            module_name="01-buyer",
            entity_type="buyer",
            entity_id=buyer.id,
            action="buyer.updated",
            before_data=before,
            after_data={
                "legal_name": buyer.legal_name,
                "trading_name": buyer.trading_name,
                "abbreviated_name": buyer.abbreviated_name,
                "country_code": buyer.country_code,
                "buyer_source": buyer.buyer_source,
                "buyer_type": buyer.buyer_type,
                "website": buyer.website,
            },
        )
        from app.modules.buyer.duplicate_dispute_service import DuplicateDisputeService

        # Non-blocking duplicate detection (intra-dept warning + cross-dept monitoring only)
        DuplicateDisputeService.scan_for_buyer(db, buyer)
        db.commit()
        return cls.get_buyer(db, buyer.id, ctx)

    # ---------------- Contacts & Primary Contact History ----------------

    @classmethod
    def list_contacts(
        cls, db: Session, buyer_id: UUID, ctx: AccessContext
    ) -> list[ContactOut]:
        buyer = cls._get_scoped_buyer_or_404(db, buyer_id, ctx)
        return [ContactOut.model_validate(c) for c in buyer.contacts]

    @classmethod
    def add_contact(
        cls, db: Session, buyer_id: UUID, ctx: AccessContext, payload: ContactCreateRequest
    ) -> ContactOut:
        buyer = cls._get_scoped_buyer_or_404(db, buyer_id, ctx)
        cls._ensure_can_mutate_buyer(buyer, ctx)

        email_val = str(payload.email).strip() if payload.email else None
        email_norm = email_val.lower() if email_val else None
        if email_norm:
            if any(
                c.is_active and c.email_normalized == email_norm for c in buyer.contacts
            ):
                raise ConflictError(
                    code="DUPLICATE_CONTACT_EMAIL_IN_BUYER",
                    message="Đã tồn tại người liên hệ đang hoạt động sử dụng địa chỉ Email này trên cùng một hồ sơ Buyer.",
                )
            from app.modules.buyer.duplicate_dispute_service import DuplicateDisputeService

            DuplicateDisputeService.assert_no_intra_department_definite_duplicate(
                db,
                ctx=ctx,
                department_id=buyer.department_id,
                contact_emails_normalized={email_norm},
                exclude_buyer_id=buyer.id,
            )

        now = datetime.now(UTC)
        current_primary = next((c for c in buyer.contacts if c.is_primary and c.is_active), None)
        should_be_primary = payload.is_primary or current_primary is None

        if should_be_primary and current_primary is not None:
            current_primary.is_primary = False
            current_primary.updated_by_user_id = ctx.user_id
            current_primary.updated_at = now
            db.flush()

        contact = BuyerContact(
            buyer_id=buyer.id,
            department_id=buyer.department_id,
            contact_name=payload.contact_name.strip(),
            job_title=_clean_opt(payload.job_title),
            email=email_val,
            email_normalized=email_norm,
            phone=_clean_opt(payload.phone),
            whatsapp=_clean_opt(payload.whatsapp),
            is_primary=should_be_primary,
            is_active=True,
            created_at=now,
            created_by_user_id=ctx.user_id,
            updated_at=now,
            updated_by_user_id=ctx.user_id,
        )
        db.add(contact)
        db.flush()

        if should_be_primary:
            db.add(
                BuyerPrimaryContactHistory(
                    buyer_id=buyer.id,
                    previous_contact_id=current_primary.id if current_primary else None,
                    new_contact_id=contact.id,
                    changed_by_user_id=ctx.user_id,
                    changed_at=now,
                    reason=_clean_opt(payload.reason) or "Thiết lập Primary Contact mới",
                )
            )

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=buyer.department_id,
            module_name="01-buyer",
            entity_type="buyer_contact",
            entity_id=contact.id,
            action="buyer_contact.created",
            after_data={
                "buyer_id": str(buyer.id),
                "contact_name": contact.contact_name,
                "email": contact.email,
                "is_primary": contact.is_primary,
            },
        )
        # BUG-09: Trigger duplicate scan when a contact with email is added
        if contact.email_normalized:
            from app.modules.buyer.duplicate_dispute_service import DuplicateDisputeService

            DuplicateDisputeService.scan_for_buyer(db, buyer)
        db.commit()
        db.refresh(contact)
        return ContactOut.model_validate(contact)

    @classmethod
    def update_contact(
        cls,
        db: Session,
        buyer_id: UUID,
        contact_id: UUID,
        ctx: AccessContext,
        payload: ContactUpdateRequest,
    ) -> ContactOut:
        buyer = cls._get_scoped_buyer_or_404(db, buyer_id, ctx)
        cls._ensure_can_mutate_buyer(buyer, ctx)
        contact = next((c for c in buyer.contacts if c.id == contact_id), None)
        if contact is None:
            raise NotFoundError("CONTACT_NOT_FOUND", "Không tìm thấy Contact thuộc Buyer này.")

        before = {
            "contact_name": contact.contact_name,
            "job_title": contact.job_title,
            "email": contact.email,
            "phone": contact.phone,
            "whatsapp": contact.whatsapp,
            "is_primary": contact.is_primary,
            "is_active": contact.is_active,
        }
        prev_email_norm = contact.email_normalized
        fields_set = payload.model_fields_set
        if "contact_name" in fields_set and payload.contact_name is not None:
            contact.contact_name = payload.contact_name.strip()
        if "job_title" in fields_set:
            contact.job_title = _clean_opt(payload.job_title)
        if "email" in fields_set:
            email_val = str(payload.email).strip() if payload.email else None
            contact.email = email_val
            contact.email_normalized = email_val.lower() if email_val else None
        if "phone" in fields_set:
            contact.phone = _clean_opt(payload.phone)
        if "whatsapp" in fields_set:
            contact.whatsapp = _clean_opt(payload.whatsapp)
        now = datetime.now(UTC)
        was_primary = contact.is_primary
        if "is_active" in fields_set and payload.is_active is not None:
            contact.is_active = payload.is_active
            if not contact.is_active and contact.is_primary:
                contact.is_primary = False

        if contact.is_active and not any((contact.email, contact.phone, contact.whatsapp)):
            raise ValidationAppError(
                code="CONTACT_CHANNEL_REQUIRED",
                message="Mỗi người liên hệ đang hoạt động bắt buộc giữ tối thiểu một kênh liên hệ (Email, Phone hoặc WhatsApp).",
            )

        if contact.is_active and contact.email_normalized:
            if any(
                c.id != contact.id
                and c.is_active
                and c.email_normalized == contact.email_normalized
                for c in buyer.contacts
            ):
                raise ConflictError(
                    code="DUPLICATE_CONTACT_EMAIL_IN_BUYER",
                    message="Đã tồn tại người liên hệ đang hoạt động khác sử dụng địa chỉ Email này trên cùng một hồ sơ Buyer.",
                )
            from app.modules.buyer.duplicate_dispute_service import DuplicateDisputeService

            DuplicateDisputeService.assert_no_intra_department_definite_duplicate(
                db,
                ctx=ctx,
                department_id=buyer.department_id,
                contact_emails_normalized={contact.email_normalized},
                exclude_buyer_id=buyer.id,
            )

        contact.updated_by_user_id = ctx.user_id
        contact.updated_at = now

        # BUG-19.4: Record Primary Contact history whenever an active Primary Contact is deactivated
        if was_primary and not contact.is_primary:
            db.add(
                BuyerPrimaryContactHistory(
                    buyer_id=buyer.id,
                    previous_contact_id=contact.id,
                    new_contact_id=None,
                    changed_by_user_id=ctx.user_id,
                    changed_at=now,
                    reason="Ngừng hoạt động người liên hệ chính",
                )
            )

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=buyer.department_id,
            module_name="01-buyer",
            entity_type="buyer_contact",
            entity_id=contact.id,
            action="buyer_contact.updated",
            before_data=before,
            after_data={
                "contact_name": contact.contact_name,
                "job_title": contact.job_title,
                "email": contact.email,
                "phone": contact.phone,
                "whatsapp": contact.whatsapp,
                "is_primary": contact.is_primary,
                "is_active": contact.is_active,
            },
        )
        # BUG-09: Flush updated email before re-scanning duplicates (SessionLocal uses autoflush=False)
        if contact.is_active and contact.email_normalized and contact.email_normalized != prev_email_norm:
            db.flush()
            from app.modules.buyer.duplicate_dispute_service import DuplicateDisputeService

            DuplicateDisputeService.scan_for_buyer(db, buyer)
        db.commit()
        db.refresh(contact)
        return ContactOut.model_validate(contact)

    @classmethod
    def set_primary_contact(
        cls,
        db: Session,
        buyer_id: UUID,
        contact_id: UUID,
        ctx: AccessContext,
        payload: SetPrimaryContactRequest,
    ) -> ContactOut:
        buyer = cls._get_scoped_buyer_or_404(db, buyer_id, ctx)
        cls._ensure_can_mutate_buyer(buyer, ctx)

        target = next((c for c in buyer.contacts if c.id == contact_id), None)
        if target is None or not target.is_active:
            raise NotFoundError("CONTACT_NOT_FOUND", "Contact không tồn tại hoặc đã ngừng hoạt động.")

        current_primary = next((c for c in buyer.contacts if c.is_primary and c.is_active), None)
        if current_primary and current_primary.id == target.id:
            return ContactOut.model_validate(target)

        now = datetime.now(UTC)
        prev_id = current_primary.id if current_primary else None
        if current_primary is not None:
            # Rule VI: keep old contact intact, never delete
            current_primary.is_primary = False
            current_primary.updated_by_user_id = ctx.user_id
            current_primary.updated_at = now
            db.flush()

        target.is_primary = True
        target.updated_by_user_id = ctx.user_id
        target.updated_at = now

        db.add(
            BuyerPrimaryContactHistory(
                buyer_id=buyer.id,
                previous_contact_id=prev_id,
                new_contact_id=target.id,
                changed_by_user_id=ctx.user_id,
                changed_at=now,
                reason=_clean_opt(payload.reason),
            )
        )
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=buyer.department_id,
            module_name="01-buyer",
            entity_type="buyer_contact",
            entity_id=target.id,
            action="buyer_contact.primary_changed",
            before_data={"previous_primary_contact_id": str(prev_id) if prev_id else None},
            after_data={"new_primary_contact_id": str(target.id)},
            reason=_clean_opt(payload.reason),
        )
        db.commit()
        db.refresh(target)
        return ContactOut.model_validate(target)

    @classmethod
    def list_primary_contact_history(
        cls, db: Session, buyer_id: UUID, ctx: AccessContext
    ) -> list[BuyerPrimaryContactHistory]:
        buyer = cls._get_scoped_buyer_or_404(db, buyer_id, ctx)
        return list(
            db.scalars(
                select(BuyerPrimaryContactHistory)
                .where(BuyerPrimaryContactHistory.buyer_id == buyer.id)
                .order_by(BuyerPrimaryContactHistory.changed_at.desc())
            ).all()
        )

    @classmethod
    def list_primary_contact_history_out(
        cls, db: Session, buyer_id: UUID, ctx: AccessContext
    ) -> list[PrimaryContactHistoryOut]:
        rows = cls.list_primary_contact_history(db, buyer_id, ctx)
        if not rows:
            return []
        contact_ids = {
            cid
            for r in rows
            for cid in (r.previous_contact_id, r.new_contact_id)
            if cid is not None
        }
        user_ids = {r.changed_by_user_id for r in rows}
        contact_map = (
            {
                c.id: c.contact_name
                for c in db.scalars(
                    select(BuyerContact).where(BuyerContact.id.in_(contact_ids))
                ).all()
            }
            if contact_ids
            else {}
        )
        user_map = (
            {
                u.id: u.full_name
                for u in db.scalars(select(User).where(User.id.in_(user_ids))).all()
            }
            if user_ids
            else {}
        )
        return [
            PrimaryContactHistoryOut(
                id=r.id,
                buyer_id=r.buyer_id,
                previous_contact_id=r.previous_contact_id,
                previous_contact_name=(
                    contact_map.get(r.previous_contact_id)
                    if r.previous_contact_id is not None
                    else None
                ),
                new_contact_id=r.new_contact_id,
                new_contact_name=(
                    contact_map.get(r.new_contact_id)
                    if r.new_contact_id is not None
                    else None
                ),
                changed_by_user_id=r.changed_by_user_id,
                changed_by_user_name=user_map.get(r.changed_by_user_id),
                changed_at=r.changed_at,
                reason=r.reason,
            )
            for r in rows
        ]

    # ---------------- Assignment, Reassignment & Priority Revocation ----------------

    @staticmethod
    def _require_dept_manager_of_buyer(buyer: Buyer, ctx: AccessContext) -> None:
        if ctx.role == UserRole.GROUP_MANAGER:
            raise ForbiddenError(
                code="FORBIDDEN_GROUP_MANAGER_REASSIGN",
                message="Trưởng nhóm không được tự ý chuyển Buyer giữa các phòng hoặc phân công lại nhân viên thuộc phòng.",
            )
        if ctx.role == UserRole.SALES_REP:
            raise ForbiddenError(
                code="FORBIDDEN_SALES_SELF_ASSIGN",
                message="Nhân viên kinh doanh không có quyền tự nhận hoặc điều chuyển Buyer.",
            )
        if ctx.role == UserRole.IT_ADMIN:
            raise ForbiddenError(
                code="FORBIDDEN_IT_OWNERSHIP_ACTION",
                message="Bộ phận IT không có quyền quyết định phân công hay sở hữu Buyer.",
            )
        if ctx.role != UserRole.DEPT_MANAGER or buyer.department_id != ctx.department_id:
            raise ForbiddenError(
                code="FORBIDDEN_DEPT_MANAGER_ONLY",
                message="Chỉ Trưởng phòng quản lý phòng này được phân công, điều chuyển hoặc thu hồi quyền ưu tiên Buyer trong phòng.",
            )

    @staticmethod
    def _validate_same_department_assignee(
        db: Session, buyer: Buyer, target_user_id: UUID
    ) -> User:
        user = db.get(User, target_user_id)
        if user is None or not user.is_active:
            raise ValidationAppError("INVALID_ASSIGNEE", "Nhân sự nhận phân công không tồn tại hoặc đã khóa.")
        if user.department_id != buyer.department_id:
            raise ForbiddenError(
                code="FORBIDDEN_CROSS_DEPARTMENT_TRANSFER",
                message="Không được phép phân công hoặc chuyển Buyer sang nhân sự thuộc phòng kinh doanh khác.",
            )
        if user.role not in {UserRole.SALES_REP.value, UserRole.DEPT_MANAGER.value}:
            raise ValidationAppError(
                "INVALID_ASSIGNEE_ROLE",
                "Chỉ có thể phân công cho Nhân viên kinh doanh hoặc Trưởng phòng thuộc cùng phòng.",
            )
        return user

    @classmethod
    def assign_buyer(
        cls, db: Session, buyer_id: UUID, ctx: AccessContext, payload: BuyerAssignRequest
    ) -> BuyerOut:
        buyer = cls._get_scoped_buyer_or_404(db, buyer_id, ctx)
        cls._require_dept_manager_of_buyer(buyer, ctx)
        if buyer.assignment_status == "assigned" and buyer.owner_user_id is not None:
            raise ConflictError(
                "BUYER_ALREADY_ASSIGNED",
                "Buyer đã có người phụ trách. Hãy dùng chức năng Điều chuyển (reassign).",
            )
        target_user = cls._validate_same_department_assignee(db, buyer, payload.owner_user_id)

        now = datetime.now(UTC)
        prev_owner = buyer.owner_user_id
        prev_status = buyer.assignment_status
        buyer.owner_user_id = target_user.id
        buyer.assignment_status = "assigned"
        buyer.updated_by_user_id = ctx.user_id
        buyer.updated_at = now
        for pending_na in db.scalars(
            select(BuyerNextAction).where(
                BuyerNextAction.buyer_id == buyer.id,
                BuyerNextAction.status == "pending",
            )
        ).all():
            pending_na.assigned_user_id = target_user.id
            pending_na.updated_at = now

        db.add(
            BuyerAssignmentHistory(
                buyer_id=buyer.id,
                department_id=buyer.department_id,
                previous_owner_user_id=prev_owner,
                new_owner_user_id=target_user.id,
                previous_assignment_status=prev_status,
                new_assignment_status="assigned",
                event_type="assign",
                reason=_clean_opt(payload.reason) or "Trưởng phòng phân công phụ trách",
                acted_by_user_id=ctx.user_id,
                acted_at=now,
            )
        )
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            department_id=buyer.department_id,
            module_name="01-buyer",
            entity_type="buyer",
            entity_id=buyer.id,
            action="buyer.assigned",
            before_data={"owner_user_id": str(prev_owner) if prev_owner else None, "assignment_status": prev_status},
            after_data={"owner_user_id": str(target_user.id), "assignment_status": "assigned"},
            reason=_clean_opt(payload.reason),
        )
        db.commit()
        return cls.get_buyer(db, buyer.id, ctx)

    @classmethod
    def reassign_buyer(
        cls, db: Session, buyer_id: UUID, ctx: AccessContext, payload: BuyerReassignRequest
    ) -> BuyerOut:
        buyer = cls._get_scoped_buyer_or_404(db, buyer_id, ctx)
        cls._require_dept_manager_of_buyer(buyer, ctx)
        target_user = cls._validate_same_department_assignee(db, buyer, payload.new_owner_user_id)
        if buyer.owner_user_id == target_user.id and buyer.assignment_status == "assigned":
            raise ConflictError("SAME_OWNER", "Buyer hiện đã thuộc nhân sự này phụ trách.")

        now = datetime.now(UTC)
        prev_owner = buyer.owner_user_id
        prev_status = buyer.assignment_status
        buyer.owner_user_id = target_user.id
        buyer.assignment_status = "assigned"
        buyer.updated_by_user_id = ctx.user_id
        buyer.updated_at = now
        for pending_na in db.scalars(
            select(BuyerNextAction).where(
                BuyerNextAction.buyer_id == buyer.id,
                BuyerNextAction.status == "pending",
            )
        ).all():
            pending_na.assigned_user_id = target_user.id
            pending_na.updated_at = now

        db.add(
            BuyerAssignmentHistory(
                buyer_id=buyer.id,
                department_id=buyer.department_id,
                previous_owner_user_id=prev_owner,
                new_owner_user_id=target_user.id,
                previous_assignment_status=prev_status,
                new_assignment_status="assigned",
                event_type="reassign",
                reason=payload.reason.strip(),
                acted_by_user_id=ctx.user_id,
                acted_at=now,
            )
        )
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            department_id=buyer.department_id,
            module_name="01-buyer",
            entity_type="buyer",
            entity_id=buyer.id,
            action="buyer.reassigned",
            before_data={"owner_user_id": str(prev_owner) if prev_owner else None, "assignment_status": prev_status},
            after_data={"owner_user_id": str(target_user.id), "assignment_status": "assigned"},
            reason=payload.reason.strip(),
        )
        db.commit()
        return cls.get_buyer(db, buyer.id, ctx)

    @classmethod
    def revoke_priority(
        cls, db: Session, buyer_id: UUID, ctx: AccessContext, payload: BuyerRevokePriorityRequest
    ) -> BuyerOut:
        buyer = cls._get_scoped_buyer_or_404(db, buyer_id, ctx)
        cls._require_dept_manager_of_buyer(buyer, ctx)

        now = datetime.now(UTC)
        prev_owner = buyer.owner_user_id
        prev_status = buyer.assignment_status

        if payload.new_owner_user_id is not None:
            target_user = cls._validate_same_department_assignee(db, buyer, payload.new_owner_user_id)
            buyer.owner_user_id = target_user.id
            buyer.assignment_status = "assigned"
            next_action_assignee = target_user.id
        else:
            buyer.owner_user_id = None
            buyer.assignment_status = "unassigned"
            next_action_assignee = ctx.user_id

        buyer.updated_by_user_id = ctx.user_id
        buyer.updated_at = now
        for pending_na in db.scalars(
            select(BuyerNextAction).where(
                BuyerNextAction.buyer_id == buyer.id,
                BuyerNextAction.status == "pending",
            )
        ).all():
            pending_na.assigned_user_id = next_action_assignee
            pending_na.updated_at = now

        db.add(
            BuyerAssignmentHistory(
                buyer_id=buyer.id,
                department_id=buyer.department_id,
                previous_owner_user_id=prev_owner,
                new_owner_user_id=buyer.owner_user_id,
                previous_assignment_status=prev_status,
                new_assignment_status=buyer.assignment_status,
                event_type="revoke_priority",
                reason=payload.reason.strip(),
                acted_by_user_id=ctx.user_id,
                acted_at=now,
            )
        )
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            department_id=buyer.department_id,
            module_name="01-buyer",
            entity_type="buyer",
            entity_id=buyer.id,
            action="buyer.priority_revoked",
            before_data={"owner_user_id": str(prev_owner) if prev_owner else None, "assignment_status": prev_status},
            after_data={
                "owner_user_id": str(buyer.owner_user_id) if buyer.owner_user_id else None,
                "assignment_status": buyer.assignment_status,
            },
            reason=payload.reason.strip(),
        )
        db.commit()
        return cls.get_buyer(db, buyer.id, ctx)

    @classmethod
    def list_assignment_history(
        cls, db: Session, buyer_id: UUID, ctx: AccessContext
    ) -> list[BuyerAssignmentHistory]:
        buyer = cls._get_scoped_buyer_or_404(db, buyer_id, ctx)
        return list(
            db.scalars(
                select(BuyerAssignmentHistory)
                .where(BuyerAssignmentHistory.buyer_id == buyer.id)
                .order_by(BuyerAssignmentHistory.acted_at.desc())
            ).all()
        )

    @classmethod
    def list_department_assignees(
        cls,
        db: Session,
        ctx: AccessContext,
        department_id: UUID | None = None,
        *,
        for_filter: bool = False,
    ) -> list[AssigneeOptionOut]:
        cls._ensure_business_read_allowed(ctx)
        if for_filter:
            if ctx.role == UserRole.SALES_REP:
                self_u = db.get(User, ctx.user_id)
                return (
                    [
                        AssigneeOptionOut(
                            user_id=self_u.id,
                            full_name=self_u.full_name,
                            email=self_u.email,
                            role=self_u.role,
                            department_id=self_u.department_id,
                        )
                    ]
                    if self_u
                    else []
                )
            stmt = select(User).where(
                User.is_active.is_(True),
                User.role.in_([UserRole.SALES_REP.value, UserRole.DEPT_MANAGER.value]),
            )
            if department_id is not None:
                if not ctx.can_read_department(department_id):
                    raise ForbiddenError(
                        "FORBIDDEN_CROSS_DEPARTMENT_ACCESS",
                        "Không thể xem nhân sự của phòng kinh doanh ngoài phạm vi quyền.",
                    )
                stmt = stmt.where(User.department_id == department_id)
            elif ctx.allowed_department_ids is not None:
                if not ctx.allowed_department_ids:
                    return []
                stmt = stmt.where(User.department_id.in_(ctx.allowed_department_ids))
            users = db.scalars(stmt.order_by(User.full_name.asc())).all()
            return [
                AssigneeOptionOut(
                    user_id=u.id,
                    full_name=u.full_name,
                    email=u.email,
                    role=u.role,
                    department_id=u.department_id,
                )
                for u in users
            ]

        target_dept_id = department_id or ctx.department_id
        if target_dept_id is None:
            return []
        if not ctx.can_read_department(target_dept_id):
            raise ForbiddenError(
                "FORBIDDEN_CROSS_DEPARTMENT_ACCESS",
                "Không thể xem nhân sự của phòng kinh doanh ngoài phạm vi quyền.",
            )
        stmt = select(User).where(
            User.is_active.is_(True),
            User.department_id == target_dept_id,
            User.role.in_([UserRole.SALES_REP.value, UserRole.DEPT_MANAGER.value]),
        )
        if ctx.role == UserRole.GROUP_MANAGER:
            # Group manager can only assign to Dept Manager of that department
            stmt = stmt.where(User.role == UserRole.DEPT_MANAGER.value)
        users = db.scalars(stmt.order_by(User.full_name.asc())).all()
        return [
            AssigneeOptionOut(
                user_id=u.id,
                full_name=u.full_name,
                email=u.email,
                role=u.role,
                department_id=u.department_id,
            )
            for u in users
        ]
