from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import Field

from app.core.schemas import BaseSchema


class SalesGroupCreate(BaseSchema):
    code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=120)
    manager_user_id: UUID | None = None


class SalesGroupUpdate(BaseSchema):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    manager_user_id: UUID | None = None
    is_active: bool | None = None


class SalesGroupOut(BaseSchema):
    id: UUID
    code: str
    name: str
    manager_user_id: UUID | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class DepartmentCreate(BaseSchema):
    group_id: UUID
    code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=120)
    manager_user_id: UUID | None = None


class DepartmentUpdate(BaseSchema):
    group_id: UUID | None = None
    name: str | None = Field(default=None, min_length=2, max_length=120)
    manager_user_id: UUID | None = None
    is_active: bool | None = None


class DepartmentOut(BaseSchema):
    id: UUID
    group_id: UUID
    code: str
    name: str
    manager_user_id: UUID | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class MarketRegionCreate(BaseSchema):
    code: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=2, max_length=120)
    display_order: int = 0


class MarketRegionUpdate(BaseSchema):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    display_order: int | None = None
    is_active: bool | None = None


class MarketRegionOut(BaseSchema):
    id: UUID
    code: str
    name: str
    display_order: int
    is_active: bool


class CountryUpsert(BaseSchema):
    code: str = Field(min_length=2, max_length=2)
    name: str = Field(min_length=2, max_length=120)
    market_region_id: UUID
    is_active: bool = True


class CountryOut(BaseSchema):
    code: str
    name: str
    market_region_id: UUID
    is_active: bool


class ProductGroupCreate(BaseSchema):
    code: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=2, max_length=120)
    display_order: int = 0


class ProductGroupUpdate(BaseSchema):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    display_order: int | None = None
    is_active: bool | None = None


class ProductGroupOut(BaseSchema):
    id: UUID
    code: str
    name: str
    display_order: int
    is_active: bool


class BuyerSourceCreate(BaseSchema):
    code: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=2, max_length=120)
    requires_other_detail: bool = False
    display_order: int = 0


class BuyerSourceUpdate(BaseSchema):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    requires_other_detail: bool | None = None
    display_order: int | None = None
    is_active: bool | None = None


class BuyerSourceOut(BaseSchema):
    code: str
    name: str
    requires_other_detail: bool
    display_order: int
    is_active: bool


class BuyerTypeCreate(BaseSchema):
    code: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=2, max_length=120)
    requires_other_detail: bool = False
    display_order: int = 0


class BuyerTypeUpdate(BaseSchema):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    requires_other_detail: bool | None = None
    display_order: int | None = None
    is_active: bool | None = None


class BuyerTypeOut(BaseSchema):
    code: str
    name: str
    requires_other_detail: bool
    display_order: int
    is_active: bool


class SystemSettingUpdate(BaseSchema):
    value_json: dict[str, Any]
    description: str | None = None
    reason: str = Field(min_length=3, max_length=500)


class SystemSettingOut(BaseSchema):
    key: str
    value_json: dict[str, Any]
    description: str
    updated_by_user_id: UUID | None
    updated_at: datetime


class RoleExportPolicyUpdate(BaseSchema):
    can_export_buyer_excel: bool
    can_export_opportunity_excel: bool | None = None
    can_export_reports: bool
    reason: str = Field(min_length=3, max_length=500)


class RoleExportPolicyOut(BaseSchema):
    role: str
    can_export_buyer_excel: bool
    can_export_opportunity_excel: bool
    can_export_reports: bool
    updated_by_user_id: UUID | None
    updated_at: datetime


# ---------------- Module 2 Shared Master Catalogs ----------------


class ProductCreate(BaseSchema):
    product_group_id: UUID
    code: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=2, max_length=200)
    default_unit: str | None = Field(default=None, max_length=32)
    description: str | None = Field(default=None, max_length=1000)
    display_order: int = 0


class ProductUpdate(BaseSchema):
    product_group_id: UUID | None = None
    name: str | None = Field(default=None, min_length=2, max_length=200)
    default_unit: str | None = Field(default=None, max_length=32)
    description: str | None = Field(default=None, max_length=1000)
    display_order: int | None = None
    is_active: bool | None = None


class ProductOut(BaseSchema):
    id: UUID
    product_group_id: UUID
    code: str
    name: str
    default_unit: str | None
    description: str | None
    display_order: int
    is_active: bool


class ExportCostCategoryCreate(BaseSchema):
    code: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=2, max_length=150)
    display_order: int = 0


class ExportCostCategoryUpdate(BaseSchema):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    display_order: int | None = None
    is_active: bool | None = None


class ExportCostCategoryOut(BaseSchema):
    code: str
    name: str
    display_order: int
    is_active: bool


class ExchangeRateCreate(BaseSchema):
    from_currency: str = Field(min_length=3, max_length=3)
    to_currency: str = Field(default="USD", min_length=3, max_length=3)
    rate: Decimal = Field(gt=Decimal("0"))
    effective_date: date
    source_note: str | None = Field(default=None, max_length=255)


class ExchangeRateOut(BaseSchema):
    id: UUID
    from_currency: str
    to_currency: str
    rate: Decimal
    effective_date: date
    source_note: str | None
    is_active: bool
    created_by_user_id: UUID | None
    created_at: datetime


class CompanyBankAccountCreate(BaseSchema):
    account_code: str = Field(min_length=2, max_length=32)
    bank_name: str = Field(min_length=2, max_length=200)
    account_number: str = Field(min_length=4, max_length=64)
    account_holder: str = Field(min_length=2, max_length=200)
    currency_code: str = Field(default="USD", min_length=3, max_length=3)


class CompanyBankAccountUpdate(BaseSchema):
    bank_name: str | None = Field(default=None, min_length=2, max_length=200)
    account_number: str | None = Field(default=None, min_length=4, max_length=64)
    account_holder: str | None = Field(default=None, min_length=2, max_length=200)
    currency_code: str | None = Field(default=None, min_length=3, max_length=3)
    is_active: bool | None = None


class CompanyBankAccountOut(BaseSchema):
    id: UUID
    account_code: str
    bank_name: str
    account_number: str
    account_holder: str
    currency_code: str
    is_active: bool
