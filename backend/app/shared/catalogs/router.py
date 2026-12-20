from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import ForbiddenError
from app.shared.auth.context import AccessContext, get_current_access_context
from app.shared.catalogs.schemas import (
    BuyerSourceCreate,
    BuyerSourceOut,
    BuyerSourceUpdate,
    BuyerTypeCreate,
    BuyerTypeOut,
    BuyerTypeUpdate,
    CompanyBankAccountCreate,
    CompanyBankAccountOut,
    CompanyBankAccountUpdate,
    CountryOut,
    CountryUpsert,
    DepartmentCreate,
    DepartmentOut,
    DepartmentUpdate,
    ExchangeRateCreate,
    ExchangeRateOut,
    ExportCostCategoryCreate,
    ExportCostCategoryOut,
    ExportCostCategoryUpdate,
    MarketRegionCreate,
    MarketRegionOut,
    MarketRegionUpdate,
    ProductCreate,
    ProductGroupCreate,
    ProductGroupOut,
    ProductGroupUpdate,
    ProductOut,
    ProductUpdate,
    RoleExportPolicyOut,
    RoleExportPolicyUpdate,
    SalesGroupCreate,
    SalesGroupOut,
    SalesGroupUpdate,
    SystemSettingOut,
    SystemSettingUpdate,
)
from app.shared.catalogs.service import CatalogService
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

catalogs_router = APIRouter(prefix="/catalogs", tags=["Shared Catalogs"])
admin_router = APIRouter(prefix="/admin", tags=["Admin Catalogs & Settings"])


@catalogs_router.get("/groups", response_model=list[SalesGroupOut])
def list_groups(
    _: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[SalesGroupOut]:
    rows = db.scalars(select(SalesGroup).order_by(SalesGroup.code.asc())).all()
    return [SalesGroupOut.model_validate(r) for r in rows]


@catalogs_router.get("/departments", response_model=list[DepartmentOut])
def list_departments(
    _: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[DepartmentOut]:
    rows = db.scalars(select(Department).order_by(Department.code.asc())).all()
    return [DepartmentOut.model_validate(r) for r in rows]


@catalogs_router.get("/market-regions", response_model=list[MarketRegionOut])
def list_market_regions(
    active_only: bool = Query(default=False),
    _: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[MarketRegionOut]:
    stmt = select(MarketRegion)
    if active_only:
        stmt = stmt.where(MarketRegion.is_active.is_(True))
    rows = db.scalars(stmt.order_by(MarketRegion.display_order.asc(), MarketRegion.name.asc())).all()
    return [MarketRegionOut.model_validate(r) for r in rows]


@catalogs_router.get("/countries", response_model=list[CountryOut])
def list_countries(
    active_only: bool = Query(default=False),
    _: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[CountryOut]:
    stmt = select(Country)
    if active_only:
        stmt = stmt.where(Country.is_active.is_(True))
    rows = db.scalars(stmt.order_by(Country.name.asc())).all()
    return [CountryOut.model_validate(r) for r in rows]


@catalogs_router.get("/product-groups", response_model=list[ProductGroupOut])
def list_product_groups(
    active_only: bool = Query(default=False),
    _: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[ProductGroupOut]:
    stmt = select(ProductGroup)
    if active_only:
        stmt = stmt.where(ProductGroup.is_active.is_(True))
    rows = db.scalars(stmt.order_by(ProductGroup.display_order.asc(), ProductGroup.name.asc())).all()
    return [ProductGroupOut.model_validate(r) for r in rows]


@catalogs_router.get("/buyer-sources", response_model=list[BuyerSourceOut])
def list_buyer_sources(
    active_only: bool = Query(default=False),
    _: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[BuyerSourceOut]:
    stmt = select(BuyerSourceCatalog)
    if active_only:
        stmt = stmt.where(BuyerSourceCatalog.is_active.is_(True))
    rows = db.scalars(
        stmt.order_by(BuyerSourceCatalog.display_order.asc(), BuyerSourceCatalog.name.asc())
    ).all()
    return [BuyerSourceOut.model_validate(r) for r in rows]


@catalogs_router.get("/buyer-types", response_model=list[BuyerTypeOut])
def list_buyer_types(
    active_only: bool = Query(default=False),
    _: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[BuyerTypeOut]:
    stmt = select(BuyerTypeCatalog)
    if active_only:
        stmt = stmt.where(BuyerTypeCatalog.is_active.is_(True))
    rows = db.scalars(
        stmt.order_by(BuyerTypeCatalog.display_order.asc(), BuyerTypeCatalog.name.asc())
    ).all()
    return [BuyerTypeOut.model_validate(r) for r in rows]


@catalogs_router.get("/ui-config")
def get_ui_config(
    _: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    setting = db.get(SystemSetting, "ui.default_page_size")
    page_size = 20
    if setting and isinstance(setting.value_json, dict):
        try:
            page_size = int(setting.value_json.get("value", 20))
        except (TypeError, ValueError):
            page_size = 20
    page_size = max(5, min(100, page_size))
    return {"default_page_size": page_size}


@catalogs_router.get("/products", response_model=list[ProductOut])
def list_products(
    product_group_id: UUID | None = Query(default=None),
    active_only: bool = Query(default=False),
    _: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[ProductOut]:
    stmt = select(Product)
    if product_group_id is not None:
        stmt = stmt.where(Product.product_group_id == product_group_id)
    if active_only:
        stmt = stmt.where(Product.is_active.is_(True))
    rows = db.scalars(stmt.order_by(Product.display_order.asc(), Product.name.asc())).all()
    return [ProductOut.model_validate(r) for r in rows]


@catalogs_router.get("/export-cost-categories", response_model=list[ExportCostCategoryOut])
def list_export_cost_categories(
    active_only: bool = Query(default=False),
    _: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[ExportCostCategoryOut]:
    stmt = select(ExportCostCategory)
    if active_only:
        stmt = stmt.where(ExportCostCategory.is_active.is_(True))
    rows = db.scalars(
        stmt.order_by(ExportCostCategory.display_order.asc(), ExportCostCategory.name.asc())
    ).all()
    return [ExportCostCategoryOut.model_validate(r) for r in rows]


@catalogs_router.get("/exchange-rates", response_model=list[ExchangeRateOut])
def list_exchange_rates(
    from_currency: str | None = Query(default=None),
    active_only: bool = Query(default=True),
    _: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[ExchangeRateOut]:
    stmt = select(ExchangeRate)
    if from_currency:
        stmt = stmt.where(ExchangeRate.from_currency == from_currency.strip().upper())
    if active_only:
        stmt = stmt.where(ExchangeRate.is_active.is_(True))
    rows = db.scalars(
        stmt.order_by(ExchangeRate.from_currency.asc(), ExchangeRate.effective_date.desc())
    ).all()
    return [ExchangeRateOut.model_validate(r) for r in rows]


@catalogs_router.get("/company-bank-accounts", response_model=list[CompanyBankAccountOut])
def list_company_bank_accounts(
    active_only: bool = Query(default=True),
    _: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[CompanyBankAccountOut]:
    stmt = select(CompanyBankAccount)
    if active_only:
        stmt = stmt.where(CompanyBankAccount.is_active.is_(True))
    rows = db.scalars(stmt.order_by(CompanyBankAccount.account_code.asc())).all()
    return [CompanyBankAccountOut.model_validate(r) for r in rows]


@admin_router.post("/groups", response_model=SalesGroupOut, status_code=status.HTTP_201_CREATED)
def create_group(
    payload: SalesGroupCreate,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> SalesGroupOut:
    return SalesGroupOut.model_validate(CatalogService.create_group(db, ctx, payload))


@admin_router.patch("/groups/{group_id}", response_model=SalesGroupOut)
def update_group(
    group_id: UUID,
    payload: SalesGroupUpdate,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> SalesGroupOut:
    return SalesGroupOut.model_validate(CatalogService.update_group(db, ctx, group_id, payload))


@admin_router.post("/departments", response_model=DepartmentOut, status_code=status.HTTP_201_CREATED)
def create_department(
    payload: DepartmentCreate,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> DepartmentOut:
    return DepartmentOut.model_validate(CatalogService.create_department(db, ctx, payload))


@admin_router.patch("/departments/{dept_id}", response_model=DepartmentOut)
def update_department(
    dept_id: UUID,
    payload: DepartmentUpdate,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> DepartmentOut:
    return DepartmentOut.model_validate(CatalogService.update_department(db, ctx, dept_id, payload))


@admin_router.post("/market-regions", response_model=MarketRegionOut, status_code=status.HTTP_201_CREATED)
def create_market_region(
    payload: MarketRegionCreate,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> MarketRegionOut:
    return MarketRegionOut.model_validate(CatalogService.create_market_region(db, ctx, payload))


@admin_router.patch("/market-regions/{region_id}", response_model=MarketRegionOut)
def update_market_region(
    region_id: UUID,
    payload: MarketRegionUpdate,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> MarketRegionOut:
    return MarketRegionOut.model_validate(
        CatalogService.update_market_region(db, ctx, region_id, payload)
    )


@admin_router.put("/countries", response_model=CountryOut)
def upsert_country(
    payload: CountryUpsert,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> CountryOut:
    return CountryOut.model_validate(CatalogService.upsert_country(db, ctx, payload))


@admin_router.post("/product-groups", response_model=ProductGroupOut, status_code=status.HTTP_201_CREATED)
def create_product_group(
    payload: ProductGroupCreate,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> ProductGroupOut:
    return ProductGroupOut.model_validate(CatalogService.create_product_group(db, ctx, payload))


@admin_router.patch("/product-groups/{pg_id}", response_model=ProductGroupOut)
def update_product_group(
    pg_id: UUID,
    payload: ProductGroupUpdate,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> ProductGroupOut:
    return ProductGroupOut.model_validate(CatalogService.update_product_group(db, ctx, pg_id, payload))


@admin_router.post("/buyer-sources", response_model=BuyerSourceOut, status_code=status.HTTP_201_CREATED)
def create_buyer_source(
    payload: BuyerSourceCreate,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> BuyerSourceOut:
    return BuyerSourceOut.model_validate(CatalogService.create_buyer_source(db, ctx, payload))


@admin_router.patch("/buyer-sources/{code}", response_model=BuyerSourceOut)
def update_buyer_source(
    code: str,
    payload: BuyerSourceUpdate,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> BuyerSourceOut:
    return BuyerSourceOut.model_validate(CatalogService.update_buyer_source(db, ctx, code, payload))


@admin_router.post("/buyer-types", response_model=BuyerTypeOut, status_code=status.HTTP_201_CREATED)
def create_buyer_type(
    payload: BuyerTypeCreate,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> BuyerTypeOut:
    return BuyerTypeOut.model_validate(CatalogService.create_buyer_type(db, ctx, payload))


@admin_router.patch("/buyer-types/{code}", response_model=BuyerTypeOut)
def update_buyer_type(
    code: str,
    payload: BuyerTypeUpdate,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> BuyerTypeOut:
    return BuyerTypeOut.model_validate(CatalogService.update_buyer_type(db, ctx, code, payload))


@admin_router.get("/settings", response_model=list[SystemSettingOut])
def list_settings(
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[SystemSettingOut]:
    if not (ctx.role in {UserRole.DIRECTOR, UserRole.IT_ADMIN} or ctx.has_director_authority()):
        raise ForbiddenError(
            code="FORBIDDEN_ADMIN_SETTINGS_READ",
            message="Chỉ Giám đốc, Trợ lý được ủy quyền toàn quyền hoặc Bộ phận IT mới có quyền xem cấu hình hệ thống.",
        )
    rows = db.scalars(select(SystemSetting).order_by(SystemSetting.key.asc())).all()
    return [SystemSettingOut.model_validate(r) for r in rows]


@admin_router.put("/settings/{key}", response_model=SystemSettingOut)
def update_setting(
    key: str,
    payload: SystemSettingUpdate,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> SystemSettingOut:
    return SystemSettingOut.model_validate(CatalogService.update_setting(db, ctx, key, payload))


@admin_router.get("/export-policies", response_model=list[RoleExportPolicyOut])
def list_export_policies(
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[RoleExportPolicyOut]:
    if not (ctx.role == UserRole.DIRECTOR or ctx.has_director_authority()):
        raise ForbiddenError(
            code="FORBIDDEN_ADMIN_EXPORT_POLICIES_READ",
            message="Chỉ Giám đốc (hoặc Trợ lý được ủy quyền toàn quyền) mới có quyền xem chính sách xuất dữ liệu kinh doanh.",
        )
    rows = db.scalars(select(RoleExportPolicy).order_by(RoleExportPolicy.role.asc())).all()
    return [RoleExportPolicyOut.model_validate(r) for r in rows]


@admin_router.put("/export-policies/{role_name}", response_model=RoleExportPolicyOut)
def update_export_policy(
    role_name: str,
    payload: RoleExportPolicyUpdate,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> RoleExportPolicyOut:
    return RoleExportPolicyOut.model_validate(
        CatalogService.update_export_policy(db, ctx, role_name, payload)
    )


@admin_router.post("/products", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
def create_product(
    payload: ProductCreate,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> ProductOut:
    return ProductOut.model_validate(CatalogService.create_product(db, ctx, payload))


@admin_router.patch("/products/{product_id}", response_model=ProductOut)
def update_product(
    product_id: UUID,
    payload: ProductUpdate,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> ProductOut:
    return ProductOut.model_validate(CatalogService.update_product(db, ctx, product_id, payload))


@admin_router.post(
    "/export-cost-categories",
    response_model=ExportCostCategoryOut,
    status_code=status.HTTP_201_CREATED,
)
def create_export_cost_category(
    payload: ExportCostCategoryCreate,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> ExportCostCategoryOut:
    return ExportCostCategoryOut.model_validate(
        CatalogService.create_export_cost_category(db, ctx, payload)
    )


@admin_router.patch("/export-cost-categories/{code}", response_model=ExportCostCategoryOut)
def update_export_cost_category(
    code: str,
    payload: ExportCostCategoryUpdate,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> ExportCostCategoryOut:
    return ExportCostCategoryOut.model_validate(
        CatalogService.update_export_cost_category(db, ctx, code, payload)
    )


@admin_router.post(
    "/exchange-rates",
    response_model=ExchangeRateOut,
    status_code=status.HTTP_201_CREATED,
)
def create_exchange_rate(
    payload: ExchangeRateCreate,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> ExchangeRateOut:
    return ExchangeRateOut.model_validate(CatalogService.create_exchange_rate(db, ctx, payload))


@admin_router.post(
    "/company-bank-accounts",
    response_model=CompanyBankAccountOut,
    status_code=status.HTTP_201_CREATED,
)
def create_company_bank_account(
    payload: CompanyBankAccountCreate,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> CompanyBankAccountOut:
    return CompanyBankAccountOut.model_validate(
        CatalogService.create_company_bank_account(db, ctx, payload)
    )


@admin_router.patch("/company-bank-accounts/{account_id}", response_model=CompanyBankAccountOut)
def update_company_bank_account(
    account_id: UUID,
    payload: CompanyBankAccountUpdate,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> CompanyBankAccountOut:
    return CompanyBankAccountOut.model_validate(
        CatalogService.update_company_bank_account(db, ctx, account_id, payload)
    )


@admin_router.get("/kpi-targets")
def get_kpi_targets(
    period: str | None = Query(default=None),
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    from app.shared.kpi import KpiTargetService

    return KpiTargetService.get_targets_payload(db, ctx, period=period)


@admin_router.put("/kpi-targets")
def upsert_kpi_targets(
    payload: dict[str, object],
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    from app.core.exceptions import ValidationAppError
    from app.shared.kpi import KpiTargetService, current_kpi_period

    period = str(payload.get("period") or current_kpi_period())
    sales_reps = payload.get("sales_reps") or {}
    departments = payload.get("departments") or {}
    groups = payload.get("groups") or {}
    company = payload.get("company")
    reason = str(payload.get("reason") or "").strip()
    if len(reason) < 3:
        raise ValidationAppError("REASON_REQUIRED", "Bắt buộc nhập lý do cập nhật chỉ tiêu KPI (tối thiểu 3 ký tự).")
    if not isinstance(sales_reps, dict) or not isinstance(departments, dict) or not isinstance(groups, dict):
        raise ValidationAppError("INVALID_KPI_PAYLOAD", "Cấu trúc chỉ tiêu KPI không hợp lệ.")
    return KpiTargetService.upsert_period_targets(
        db,
        ctx,
        period=period,
        sales_reps={str(k): str(v) for k, v in sales_reps.items()},
        departments={str(k): str(v) for k, v in departments.items()},
        groups={str(k): str(v) for k, v in groups.items()},
        company=str(company) if company is not None else None,
        reason=reason,
    )
