from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationAppError
from app.core.timezone import business_today
from app.shared.audit import AuditService
from app.shared.auth.context import AccessContext
from app.shared.catalogs.schemas import (
    BuyerSourceCreate,
    BuyerSourceUpdate,
    BuyerTypeCreate,
    BuyerTypeUpdate,
    CompanyBankAccountCreate,
    CompanyBankAccountUpdate,
    CountryUpsert,
    DepartmentCreate,
    DepartmentUpdate,
    ExchangeRateCreate,
    ExportCostCategoryCreate,
    ExportCostCategoryUpdate,
    MarketRegionCreate,
    MarketRegionUpdate,
    ProductCreate,
    ProductGroupCreate,
    ProductGroupUpdate,
    ProductUpdate,
    RoleExportPolicyUpdate,
    SalesGroupCreate,
    SalesGroupUpdate,
    SystemSettingUpdate,
)
from app.shared.enums import UserRole
from app.shared.models import (
    BuyerSourceCatalog,
    BuyerTypeCatalog,
    CompanyBankAccount,
    Country,
    Department,
    ExchangeRate,
    ExportCostCategory,
    MarketRegion,
    Product,
    ProductGroup,
    RoleExportPolicy,
    SalesGroup,
    SystemSetting,
)


class CatalogService:
    @staticmethod
    def _require_admin_policy_authority(ctx: AccessContext) -> None:
        if not (ctx.has_director_authority() or ctx.role == UserRole.IT_ADMIN):
            raise ForbiddenError(
                code="FORBIDDEN_CATALOG_MANAGEMENT",
                message="Chỉ Giám đốc, Trợ lý được ủy quyền toàn quyền hoặc Bộ phận IT mới được thao tác quản trị hệ thống.",
            )

    @classmethod
    def create_group(cls, db: Session, ctx: AccessContext, payload: SalesGroupCreate) -> SalesGroup:
        cls._require_admin_policy_authority(ctx)
        code = payload.code.strip().upper()
        if db.scalar(select(SalesGroup).where(SalesGroup.code == code)):
            raise ConflictError("GROUP_CODE_EXISTS", f"Mã nhóm '{code}' đã tồn tại.")

        group = SalesGroup(
            code=code,
            name=payload.name.strip(),
            manager_user_id=payload.manager_user_id,
            is_active=True,
        )
        db.add(group)
        db.flush()
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            module_name="shared-catalogs",
            entity_type="sales_group",
            entity_id=group.id,
            action="sales_group.created",
            after_data={"code": group.code, "name": group.name},
        )
        db.commit()
        db.refresh(group)
        return group

    @classmethod
    def update_group(
        cls, db: Session, ctx: AccessContext, group_id: UUID, payload: SalesGroupUpdate
    ) -> SalesGroup:
        cls._require_admin_policy_authority(ctx)
        group = db.get(SalesGroup, group_id)
        if group is None:
            raise NotFoundError("GROUP_NOT_FOUND", "Không tìm thấy nhóm kinh doanh.")
        before = {"name": group.name, "is_active": group.is_active}
        if payload.name is not None:
            group.name = payload.name.strip()
        if payload.manager_user_id is not None:
            group.manager_user_id = payload.manager_user_id
        if payload.is_active is not None:
            group.is_active = payload.is_active

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            module_name="shared-catalogs",
            entity_type="sales_group",
            entity_id=group.id,
            action="sales_group.updated",
            before_data=before,
            after_data={"name": group.name, "is_active": group.is_active},
        )
        db.commit()
        db.refresh(group)
        return group

    @classmethod
    def create_department(
        cls, db: Session, ctx: AccessContext, payload: DepartmentCreate
    ) -> Department:
        cls._require_admin_policy_authority(ctx)
        if db.get(SalesGroup, payload.group_id) is None:
            raise NotFoundError("GROUP_NOT_FOUND", "Nhóm kinh doanh không tồn tại.")
        code = payload.code.strip().upper()
        if db.scalar(select(Department).where(Department.code == code)):
            raise ConflictError("DEPARTMENT_CODE_EXISTS", f"Mã phòng '{code}' đã tồn tại.")

        dept = Department(
            group_id=payload.group_id,
            code=code,
            name=payload.name.strip(),
            manager_user_id=payload.manager_user_id,
            is_active=True,
        )
        db.add(dept)
        db.flush()
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=dept.id,
            module_name="shared-catalogs",
            entity_type="department",
            entity_id=dept.id,
            action="department.created",
            after_data={"code": dept.code, "name": dept.name, "group_id": str(dept.group_id)},
        )
        db.commit()
        db.refresh(dept)
        return dept

    @classmethod
    def update_department(
        cls, db: Session, ctx: AccessContext, dept_id: UUID, payload: DepartmentUpdate
    ) -> Department:
        cls._require_admin_policy_authority(ctx)
        dept = db.get(Department, dept_id)
        if dept is None:
            raise NotFoundError("DEPARTMENT_NOT_FOUND", "Không tìm thấy phòng kinh doanh.")
        before = {
            "group_id": str(dept.group_id),
            "name": dept.name,
            "is_active": dept.is_active,
        }
        if payload.group_id is not None:
            if db.get(SalesGroup, payload.group_id) is None:
                raise NotFoundError("GROUP_NOT_FOUND", "Nhóm kinh doanh mới không tồn tại.")
            dept.group_id = payload.group_id
        if payload.name is not None:
            dept.name = payload.name.strip()
        if payload.manager_user_id is not None:
            dept.manager_user_id = payload.manager_user_id
        if payload.is_active is not None:
            dept.is_active = payload.is_active

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=dept.id,
            module_name="shared-catalogs",
            entity_type="department",
            entity_id=dept.id,
            action="department.updated",
            before_data=before,
            after_data={
                "group_id": str(dept.group_id),
                "name": dept.name,
                "is_active": dept.is_active,
            },
        )
        db.commit()
        db.refresh(dept)
        return dept

    @classmethod
    def create_market_region(
        cls, db: Session, ctx: AccessContext, payload: MarketRegionCreate
    ) -> MarketRegion:
        cls._require_admin_policy_authority(ctx)
        code = payload.code.strip().upper()
        if db.scalar(select(MarketRegion).where(MarketRegion.code == code)):
            raise ConflictError("REGION_CODE_EXISTS", f"Mã khu vực '{code}' đã tồn tại.")
        region = MarketRegion(
            code=code,
            name=payload.name.strip(),
            display_order=payload.display_order,
            is_active=True,
        )
        db.add(region)
        db.flush()
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            module_name="shared-catalogs",
            entity_type="market_region",
            entity_id=region.id,
            action="market_region.created",
            after_data={"code": region.code, "name": region.name},
        )
        db.commit()
        db.refresh(region)
        return region

    @classmethod
    def update_market_region(
        cls, db: Session, ctx: AccessContext, region_id: UUID, payload: MarketRegionUpdate
    ) -> MarketRegion:
        cls._require_admin_policy_authority(ctx)
        region = db.get(MarketRegion, region_id)
        if region is None:
            raise NotFoundError("REGION_NOT_FOUND", "Không tìm thấy khu vực thị trường.")
        before = {
            "name": region.name,
            "display_order": region.display_order,
            "is_active": region.is_active,
        }
        if payload.name is not None:
            region.name = payload.name.strip()
        if payload.display_order is not None:
            region.display_order = payload.display_order
        if payload.is_active is not None:
            region.is_active = payload.is_active
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            module_name="shared-catalogs",
            entity_type="market_region",
            entity_id=region.id,
            action="market_region.updated",
            before_data=before,
            after_data={
                "name": region.name,
                "display_order": region.display_order,
                "is_active": region.is_active,
            },
        )
        db.commit()
        db.refresh(region)
        return region

    @classmethod
    def upsert_country(cls, db: Session, ctx: AccessContext, payload: CountryUpsert) -> Country:
        cls._require_admin_policy_authority(ctx)
        if db.get(MarketRegion, payload.market_region_id) is None:
            raise NotFoundError("REGION_NOT_FOUND", "Không tìm thấy khu vực thị trường.")
        code = payload.code.strip().upper()
        country = db.get(Country, code)
        before = (
            {
                "name": country.name,
                "market_region_id": str(country.market_region_id),
                "is_active": country.is_active,
            }
            if country
            else None
        )
        if country is None:
            country = Country(
                code=code,
                name=payload.name.strip(),
                market_region_id=payload.market_region_id,
                is_active=payload.is_active,
            )
            db.add(country)
            action = "country.created"
        else:
            country.name = payload.name.strip()
            country.market_region_id = payload.market_region_id
            country.is_active = payload.is_active
            action = "country.updated"

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            module_name="shared-catalogs",
            entity_type="country",
            action=action,
            before_data=before,
            after_data={
                "code": code,
                "name": country.name,
                "market_region_id": str(country.market_region_id),
                "is_active": country.is_active,
            },
        )
        db.commit()
        db.refresh(country)
        return country

    @classmethod
    def create_product_group(
        cls, db: Session, ctx: AccessContext, payload: ProductGroupCreate
    ) -> ProductGroup:
        cls._require_admin_policy_authority(ctx)
        code = payload.code.strip().lower()
        if db.scalar(select(ProductGroup).where(ProductGroup.code == code)):
            raise ConflictError("PRODUCT_GROUP_EXISTS", f"Nhóm sản phẩm '{code}' đã tồn tại.")
        pg = ProductGroup(
            code=code,
            name=payload.name.strip(),
            display_order=payload.display_order,
            is_active=True,
        )
        db.add(pg)
        db.flush()
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            module_name="shared-catalogs",
            entity_type="product_group",
            entity_id=pg.id,
            action="product_group.created",
            after_data={"code": pg.code, "name": pg.name},
        )
        db.commit()
        db.refresh(pg)
        return pg

    @classmethod
    def update_product_group(
        cls, db: Session, ctx: AccessContext, pg_id: UUID, payload: ProductGroupUpdate
    ) -> ProductGroup:
        cls._require_admin_policy_authority(ctx)
        pg = db.get(ProductGroup, pg_id)
        if pg is None:
            raise NotFoundError("PRODUCT_GROUP_NOT_FOUND", "Không tìm thấy nhóm sản phẩm.")
        before = {"name": pg.name, "display_order": pg.display_order, "is_active": pg.is_active}
        if payload.name is not None:
            pg.name = payload.name.strip()
        if payload.display_order is not None:
            pg.display_order = payload.display_order
        if payload.is_active is not None:
            pg.is_active = payload.is_active
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            module_name="shared-catalogs",
            entity_type="product_group",
            entity_id=pg.id,
            action="product_group.updated",
            before_data=before,
            after_data={"name": pg.name, "display_order": pg.display_order, "is_active": pg.is_active},
        )
        db.commit()
        db.refresh(pg)
        return pg

    @classmethod
    def create_buyer_source(
        cls, db: Session, ctx: AccessContext, payload: BuyerSourceCreate
    ) -> BuyerSourceCatalog:
        cls._require_admin_policy_authority(ctx)
        code = payload.code.strip().lower().replace(" ", "_")
        if db.get(BuyerSourceCatalog, code) is not None:
            raise ConflictError("BUYER_SOURCE_EXISTS", f"Mã nguồn Buyer '{code}' đã tồn tại.")
        item = BuyerSourceCatalog(
            code=code,
            name=payload.name.strip(),
            requires_other_detail=payload.requires_other_detail,
            display_order=payload.display_order,
            is_active=True,
        )
        db.add(item)
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            module_name="shared-catalogs",
            entity_type="buyer_source",
            action="buyer_source.created",
            after_data={
                "code": item.code,
                "name": item.name,
                "requires_other_detail": item.requires_other_detail,
            },
        )
        db.commit()
        db.refresh(item)
        return item

    @classmethod
    def update_buyer_source(
        cls, db: Session, ctx: AccessContext, code: str, payload: BuyerSourceUpdate
    ) -> BuyerSourceCatalog:
        cls._require_admin_policy_authority(ctx)
        norm_code = code.strip().lower()
        item = db.get(BuyerSourceCatalog, norm_code)
        if item is None:
            raise NotFoundError("BUYER_SOURCE_NOT_FOUND", f"Không tìm thấy nguồn Buyer '{norm_code}'.")
        before = {
            "name": item.name,
            "requires_other_detail": item.requires_other_detail,
            "display_order": item.display_order,
            "is_active": item.is_active,
        }
        if payload.name is not None:
            item.name = payload.name.strip()
        if payload.requires_other_detail is not None:
            item.requires_other_detail = payload.requires_other_detail
        if payload.display_order is not None:
            item.display_order = payload.display_order
        if payload.is_active is not None:
            item.is_active = payload.is_active
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            module_name="shared-catalogs",
            entity_type="buyer_source",
            action="buyer_source.updated",
            before_data={"code": norm_code, **before},
            after_data={
                "code": norm_code,
                "name": item.name,
                "requires_other_detail": item.requires_other_detail,
                "display_order": item.display_order,
                "is_active": item.is_active,
            },
        )
        db.commit()
        db.refresh(item)
        return item

    @classmethod
    def create_buyer_type(
        cls, db: Session, ctx: AccessContext, payload: BuyerTypeCreate
    ) -> BuyerTypeCatalog:
        cls._require_admin_policy_authority(ctx)
        code = payload.code.strip().lower().replace(" ", "_")
        if db.get(BuyerTypeCatalog, code) is not None:
            raise ConflictError("BUYER_TYPE_EXISTS", f"Mã loại Buyer '{code}' đã tồn tại.")
        item = BuyerTypeCatalog(
            code=code,
            name=payload.name.strip(),
            requires_other_detail=payload.requires_other_detail,
            display_order=payload.display_order,
            is_active=True,
        )
        db.add(item)
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            module_name="shared-catalogs",
            entity_type="buyer_type",
            action="buyer_type.created",
            after_data={
                "code": item.code,
                "name": item.name,
                "requires_other_detail": item.requires_other_detail,
            },
        )
        db.commit()
        db.refresh(item)
        return item

    @classmethod
    def update_buyer_type(
        cls, db: Session, ctx: AccessContext, code: str, payload: BuyerTypeUpdate
    ) -> BuyerTypeCatalog:
        cls._require_admin_policy_authority(ctx)
        norm_code = code.strip().lower()
        item = db.get(BuyerTypeCatalog, norm_code)
        if item is None:
            raise NotFoundError("BUYER_TYPE_NOT_FOUND", f"Không tìm thấy loại Buyer '{norm_code}'.")
        before = {
            "name": item.name,
            "requires_other_detail": item.requires_other_detail,
            "display_order": item.display_order,
            "is_active": item.is_active,
        }
        if payload.name is not None:
            item.name = payload.name.strip()
        if payload.requires_other_detail is not None:
            item.requires_other_detail = payload.requires_other_detail
        if payload.display_order is not None:
            item.display_order = payload.display_order
        if payload.is_active is not None:
            item.is_active = payload.is_active
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            module_name="shared-catalogs",
            entity_type="buyer_type",
            action="buyer_type.updated",
            before_data={"code": norm_code, **before},
            after_data={
                "code": norm_code,
                "name": item.name,
                "requires_other_detail": item.requires_other_detail,
                "display_order": item.display_order,
                "is_active": item.is_active,
            },
        )
        db.commit()
        db.refresh(item)
        return item

    _INT_SETTING_BOUNDS: dict[str, tuple[int, int]] = {
        "ui.default_page_size": (5, 100),
        "alert.next_action_remind_before_days": (0, 30),
        "alert.next_action_escalate_dept_mgr_days": (1, 90),
        "alert.dept_mgr_escalate_group_mgr_days": (1, 90),
        "alert.group_mgr_escalate_director_days": (1, 90),
        "alert.unattended_buyer_days": (1, 180),
        "alert.priority_risk_no_substantive_days": (1, 365),
        "alert.churn_risk_no_order_days": (1, 1825),
        "outlook.sync_interval_minutes": (1, 1440),
    }

    _ALLOWED_SETTING_KEYS: frozenset[str] = frozenset(
        set(_INT_SETTING_BOUNDS.keys())
        | {
            "duplicate.fuzzy_name_threshold",
            "reporting.default_currency",
            "buyer.code_prefix",
            "buyer_master.code_prefix",
            "opportunity.code_prefix",
            "export_order.code_prefix",
            "quotation.dept_mgr_min_margin_pct",
            "quotation.dept_mgr_max_value_usd",
            "fx.dept_mgr_max_deviation_pct",
            "opp.alert.no_substantive_activity_days",
            "opp.alert.stage_stalled_days",
            "opp.alert.profit_drop_pct",
            "opp.alert.profit_drop_usd",
            "opp.alert.pending_approval_days",
        }
    )

    _DIRECTOR_ONLY_SETTING_KEYS: frozenset[str] = frozenset(
        {
            "kpi.profit_targets_usd",
            "quotation.dept_mgr_min_margin_pct",
            "quotation.dept_mgr_max_value_usd",
            "fx.dept_mgr_max_deviation_pct",
        }
    )

    @classmethod
    def update_setting(
        cls, db: Session, ctx: AccessContext, key: str, payload: SystemSettingUpdate
    ) -> SystemSetting:
        cls._require_admin_policy_authority(ctx)
        if key in cls._DIRECTOR_ONLY_SETTING_KEYS and ctx.role == UserRole.IT_ADMIN:
            raise ForbiddenError(
                "FORBIDDEN_IT_BUSINESS_POLICY",
                "Bộ phận IT không có quyền chỉnh sửa chỉ tiêu KPI hoặc hạn mức phê duyệt kinh doanh.",
            )
        existing_setting = db.get(SystemSetting, key)
        if key not in cls._ALLOWED_SETTING_KEYS and existing_setting is None:
            raise ValidationAppError(
                "INVALID_SETTING_KEY",
                f"Khóa cấu hình '{key}' không thuộc danh sách tham số hệ thống được phép.",
            )
        raw_val = payload.value_json.get("value")
        if key in cls._INT_SETTING_BOUNDS:
            min_v, max_v = cls._INT_SETTING_BOUNDS[key]
            if isinstance(raw_val, bool):
                raise ValidationAppError(
                    "INVALID_SETTING_VALUE",
                    f"Giá trị '{key}' phải là số nguyên từ {min_v} đến {max_v}.",
                )
            try:
                int_val = int(raw_val)
            except (TypeError, ValueError) as exc:
                raise ValidationAppError(
                    "INVALID_SETTING_VALUE",
                    f"Giá trị '{key}' phải là số nguyên từ {min_v} đến {max_v}.",
                ) from exc
            if int_val < min_v or int_val > max_v:
                raise ValidationAppError(
                    "INVALID_SETTING_VALUE",
                    f"Giá trị '{key}' phải nằm trong khoảng từ {min_v} đến {max_v}.",
                )
            payload.value_json = {**payload.value_json, "value": int_val}
        elif key == "duplicate.fuzzy_name_threshold":
            if isinstance(raw_val, bool):
                raise ValidationAppError(
                    "INVALID_SETTING_VALUE",
                    "Giá trị duplicate.fuzzy_name_threshold phải nằm trong khoảng 0.3 đến 1.0.",
                )
            try:
                f_val = float(raw_val)
            except (TypeError, ValueError) as exc:
                raise ValidationAppError(
                    "INVALID_SETTING_VALUE",
                    "Giá trị duplicate.fuzzy_name_threshold phải là số hợp lệ từ 0.3 đến 1.0.",
                ) from exc
            if not (0.3 <= f_val <= 1.0):
                raise ValidationAppError(
                    "INVALID_SETTING_VALUE",
                    "Giá trị duplicate.fuzzy_name_threshold phải nằm trong khoảng 0.3 đến 1.0.",
                )
            payload.value_json = {**payload.value_json, "value": f_val}
        elif key == "reporting.default_currency":
            if not isinstance(raw_val, str) or len(raw_val.strip()) != 3 or not raw_val.strip().isalpha():
                raise ValidationAppError(
                    "INVALID_SETTING_VALUE",
                    "Mã đồng tiền mặc định phải là mã ISO 4217 gồm 3 chữ cái (VD: USD, VND, EUR).",
                )
            payload.value_json = {**payload.value_json, "value": raw_val.strip().upper()}
        elif key in {"buyer.code_prefix", "buyer_master.code_prefix"}:
            if not isinstance(raw_val, str) or not (2 <= len(raw_val.strip()) <= 10):
                raise ValidationAppError(
                    "INVALID_SETTING_VALUE",
                    "Tiền tố mã tự sinh phải là chuỗi có từ 2 đến 10 ký tự.",
                )
            payload.value_json = {**payload.value_json, "value": raw_val.strip().upper()}
        setting = db.get(SystemSetting, key)
        before = setting.value_json if setting else None
        if setting is None:
            setting = SystemSetting(
                key=key,
                value_json=payload.value_json,
                description=payload.description or "",
                updated_by_user_id=ctx.user_id,
            )
            db.add(setting)
        else:
            setting.value_json = payload.value_json
            if payload.description is not None:
                setting.description = payload.description
            setting.updated_by_user_id = ctx.user_id

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            module_name="shared-catalogs",
            entity_type="system_setting",
            action="system_setting.updated",
            before_data={"key": key, "value": before},
            after_data={"key": key, "value": payload.value_json},
            reason=payload.reason,
        )
        db.commit()
        db.refresh(setting)
        return setting

    @classmethod
    def update_export_policy(
        cls, db: Session, ctx: AccessContext, role_name: str, payload: RoleExportPolicyUpdate
    ) -> RoleExportPolicy:
        if not (ctx.role == UserRole.DIRECTOR or ctx.has_director_authority()):
            raise ForbiddenError(
                code="FORBIDDEN_IT_EXPORT_POLICY",
                message="Chỉ Giám đốc (hoặc Trợ lý được ủy quyền toàn quyền) mới có quyền cấu hình chính sách xuất dữ liệu kinh doanh.",
            )
        policy = db.get(RoleExportPolicy, role_name)
        if policy is None:
            raise NotFoundError("EXPORT_POLICY_NOT_FOUND", f"Không tìm thấy chính sách xuất cho vai trò '{role_name}'.")
        before = {
            "can_export_buyer_excel": policy.can_export_buyer_excel,
            "can_export_opportunity_excel": policy.can_export_opportunity_excel,
            "can_export_reports": policy.can_export_reports,
        }
        policy.can_export_buyer_excel = payload.can_export_buyer_excel
        if payload.can_export_opportunity_excel is not None:
            policy.can_export_opportunity_excel = payload.can_export_opportunity_excel
        policy.can_export_reports = payload.can_export_reports
        policy.updated_by_user_id = ctx.user_id

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            module_name="shared-catalogs",
            entity_type="role_export_policy",
            action="export_policy.updated",
            before_data={"role": role_name, **before},
            after_data={
                "role": role_name,
                "can_export_buyer_excel": policy.can_export_buyer_excel,
                "can_export_opportunity_excel": policy.can_export_opportunity_excel,
                "can_export_reports": policy.can_export_reports,
            },
            reason=payload.reason,
        )
        db.commit()
        db.refresh(policy)
        return policy

    # ---------------- Module 2 Shared Master Catalogs & FX Service ----------------

    @classmethod
    def create_product(cls, db: Session, ctx: AccessContext, payload: ProductCreate) -> Product:
        cls._require_admin_policy_authority(ctx)
        if db.get(ProductGroup, payload.product_group_id) is None:
            raise NotFoundError("PRODUCT_GROUP_NOT_FOUND", "Không tìm thấy nhóm sản phẩm.")
        code = payload.code.strip().lower().replace(" ", "_")
        if db.scalar(select(Product).where(Product.code == code)):
            raise ConflictError("PRODUCT_CODE_EXISTS", f"Mã sản phẩm '{code}' đã tồn tại.")
        item = Product(
            product_group_id=payload.product_group_id,
            code=code,
            name=payload.name.strip(),
            default_unit=payload.default_unit.strip().upper() if payload.default_unit else None,
            description=payload.description.strip() if payload.description else None,
            display_order=payload.display_order,
            is_active=True,
        )
        db.add(item)
        db.flush()
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            module_name="shared-catalogs",
            entity_type="product",
            entity_id=item.id,
            action="product.created",
            after_data={
                "code": item.code,
                "name": item.name,
                "product_group_id": str(item.product_group_id),
            },
        )
        db.commit()
        db.refresh(item)
        return item

    @classmethod
    def update_product(
        cls, db: Session, ctx: AccessContext, product_id: UUID, payload: ProductUpdate
    ) -> Product:
        cls._require_admin_policy_authority(ctx)
        item = db.get(Product, product_id)
        if item is None:
            raise NotFoundError("PRODUCT_NOT_FOUND", "Không tìm thấy sản phẩm.")
        before = {
            "product_group_id": str(item.product_group_id),
            "name": item.name,
            "default_unit": item.default_unit,
            "is_active": item.is_active,
        }
        if payload.product_group_id is not None:
            if db.get(ProductGroup, payload.product_group_id) is None:
                raise NotFoundError("PRODUCT_GROUP_NOT_FOUND", "Không tìm thấy nhóm sản phẩm.")
            item.product_group_id = payload.product_group_id
        if payload.name is not None:
            item.name = payload.name.strip()
        if payload.default_unit is not None:
            item.default_unit = payload.default_unit.strip().upper() or None
        if payload.description is not None:
            item.description = payload.description.strip() or None
        if payload.display_order is not None:
            item.display_order = payload.display_order
        if payload.is_active is not None:
            item.is_active = payload.is_active
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            module_name="shared-catalogs",
            entity_type="product",
            entity_id=item.id,
            action="product.updated",
            before_data=before,
            after_data={
                "product_group_id": str(item.product_group_id),
                "name": item.name,
                "default_unit": item.default_unit,
                "is_active": item.is_active,
            },
        )
        db.commit()
        db.refresh(item)
        return item

    @classmethod
    def create_export_cost_category(
        cls, db: Session, ctx: AccessContext, payload: ExportCostCategoryCreate
    ) -> ExportCostCategory:
        cls._require_admin_policy_authority(ctx)
        code = payload.code.strip().lower().replace(" ", "_")
        if db.get(ExportCostCategory, code) is not None:
            raise ConflictError("EXPORT_COST_CATEGORY_EXISTS", f"Danh mục chi phí '{code}' đã tồn tại.")
        item = ExportCostCategory(
            code=code,
            name=payload.name.strip(),
            display_order=payload.display_order,
            is_active=True,
        )
        db.add(item)
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            module_name="shared-catalogs",
            entity_type="export_cost_category",
            action="export_cost_category.created",
            after_data={"code": item.code, "name": item.name},
        )
        db.commit()
        db.refresh(item)
        return item

    @classmethod
    def update_export_cost_category(
        cls, db: Session, ctx: AccessContext, code: str, payload: ExportCostCategoryUpdate
    ) -> ExportCostCategory:
        cls._require_admin_policy_authority(ctx)
        norm = code.strip().lower()
        item = db.get(ExportCostCategory, norm)
        if item is None:
            raise NotFoundError("EXPORT_COST_CATEGORY_NOT_FOUND", "Không tìm thấy danh mục chi phí xuất khẩu.")
        before = {"name": item.name, "display_order": item.display_order, "is_active": item.is_active}
        if payload.name is not None:
            item.name = payload.name.strip()
        if payload.display_order is not None:
            item.display_order = payload.display_order
        if payload.is_active is not None:
            item.is_active = payload.is_active
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            module_name="shared-catalogs",
            entity_type="export_cost_category",
            action="export_cost_category.updated",
            before_data={"code": norm, **before},
            after_data={"code": norm, "name": item.name, "display_order": item.display_order, "is_active": item.is_active},
        )
        db.commit()
        db.refresh(item)
        return item

    @classmethod
    def create_exchange_rate(
        cls, db: Session, ctx: AccessContext, payload: ExchangeRateCreate
    ) -> ExchangeRate:
        # Section 30: Only company management (Director / IT per Director approval) updates system exchange rates
        cls._require_admin_policy_authority(ctx)
        from_ccy = payload.from_currency.strip().upper()
        to_ccy = payload.to_currency.strip().upper()
        if not from_ccy.isalpha() or not to_ccy.isalpha():
            raise ValidationAppError("INVALID_CURRENCY", "Mã tiền tệ phải theo chuẩn ISO 4217 gồm 3 chữ cái.")

        # Supersede any existing active rate for the exact same (from, to, effective_date)
        existing = db.scalar(
            select(ExchangeRate).where(
                ExchangeRate.from_currency == from_ccy,
                ExchangeRate.to_currency == to_ccy,
                ExchangeRate.effective_date == payload.effective_date,
                ExchangeRate.is_active.is_(True),
            )
        )
        if existing is not None:
            existing.is_active = False
            db.flush()

        rate_row = ExchangeRate(
            from_currency=from_ccy,
            to_currency=to_ccy,
            rate=payload.rate,
            effective_date=payload.effective_date,
            source_note=payload.source_note.strip() if payload.source_note else None,
            is_active=True,
            created_by_user_id=ctx.user_id,
        )
        db.add(rate_row)
        db.flush()
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            module_name="shared-catalogs",
            entity_type="exchange_rate",
            entity_id=rate_row.id,
            action="exchange_rate.created",
            after_data={
                "from_currency": from_ccy,
                "to_currency": to_ccy,
                "rate": format(payload.rate, "f"),
                "effective_date": payload.effective_date.isoformat(),
            },
        )
        db.commit()
        db.refresh(rate_row)
        return rate_row

    @staticmethod
    def get_latest_exchange_rate(
        db: Session,
        from_currency: str,
        to_currency: str = "USD",
        on_date: date | None = None,
    ) -> tuple[Decimal, date]:
        src = from_currency.strip().upper()
        dst = to_currency.strip().upper()
        ref_date = on_date or business_today()
        if src == dst:
            return Decimal("1.000000"), ref_date
        stmt = (
            select(ExchangeRate)
            .where(
                ExchangeRate.from_currency == src,
                ExchangeRate.to_currency == dst,
                ExchangeRate.is_active.is_(True),
                ExchangeRate.effective_date <= ref_date,
            )
            .order_by(ExchangeRate.effective_date.desc(), ExchangeRate.created_at.desc())
        )
        row = db.scalar(stmt)
        if row is None:
            # Fallback to latest active rate regardless of effective_date if dated slightly ahead
            row = db.scalar(
                select(ExchangeRate)
                .where(
                    ExchangeRate.from_currency == src,
                    ExchangeRate.to_currency == dst,
                    ExchangeRate.is_active.is_(True),
                )
                .order_by(ExchangeRate.effective_date.desc(), ExchangeRate.created_at.desc())
            )
        if row is None:
            raise ValidationAppError(
                "EXCHANGE_RATE_NOT_FOUND",
                f"Chưa cấu hình tỷ giá hệ thống từ {src} sang {dst}. Vui lòng liên hệ Giám đốc/Quản trị.",
            )
        return Decimal(str(row.rate)), row.effective_date

    @classmethod
    def create_company_bank_account(
        cls, db: Session, ctx: AccessContext, payload: CompanyBankAccountCreate
    ) -> CompanyBankAccount:
        cls._require_admin_policy_authority(ctx)
        code = payload.account_code.strip().upper()
        if db.scalar(select(CompanyBankAccount).where(CompanyBankAccount.account_code == code)):
            raise ConflictError("BANK_ACCOUNT_CODE_EXISTS", f"Mã tài khoản '{code}' đã tồn tại.")
        acc = CompanyBankAccount(
            account_code=code,
            bank_name=payload.bank_name.strip(),
            account_number=payload.account_number.strip(),
            account_holder=payload.account_holder.strip(),
            currency_code=payload.currency_code.strip().upper(),
            is_active=True,
        )
        db.add(acc)
        db.flush()
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            module_name="shared-catalogs",
            entity_type="company_bank_account",
            entity_id=acc.id,
            action="company_bank_account.created",
            after_data={
                "account_code": acc.account_code,
                "bank_name": acc.bank_name,
                "currency_code": acc.currency_code,
            },
        )
        db.commit()
        db.refresh(acc)
        return acc

    @classmethod
    def update_company_bank_account(
        cls,
        db: Session,
        ctx: AccessContext,
        account_id: UUID,
        payload: CompanyBankAccountUpdate,
    ) -> CompanyBankAccount:
        cls._require_admin_policy_authority(ctx)
        acc = db.get(CompanyBankAccount, account_id)
        if acc is None:
            raise NotFoundError("BANK_ACCOUNT_NOT_FOUND", "Không tìm thấy tài khoản ngân hàng công ty.")
        before = {
            "bank_name": acc.bank_name,
            "account_number": acc.account_number,
            "currency_code": acc.currency_code,
            "is_active": acc.is_active,
        }
        if payload.bank_name is not None:
            acc.bank_name = payload.bank_name.strip()
        if payload.account_number is not None:
            acc.account_number = payload.account_number.strip()
        if payload.account_holder is not None:
            acc.account_holder = payload.account_holder.strip()
        if payload.currency_code is not None:
            acc.currency_code = payload.currency_code.strip().upper()
        if payload.is_active is not None:
            acc.is_active = payload.is_active
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            module_name="shared-catalogs",
            entity_type="company_bank_account",
            entity_id=acc.id,
            action="company_bank_account.updated",
            before_data=before,
            after_data={
                "bank_name": acc.bank_name,
                "account_number": acc.account_number,
                "currency_code": acc.currency_code,
                "is_active": acc.is_active,
            },
        )
        db.commit()
        db.refresh(acc)
        return acc
