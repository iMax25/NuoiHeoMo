"""Idempotent seed script for shared organization, catalogs, settings, policies, and dev accounts."""

from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.security import hash_password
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
    User,
)

DEFAULT_GROUPS = [
    ("GROUP_A", "Nhóm A"),
    ("GROUP_B", "Nhóm B"),
]

DEFAULT_DEPARTMENTS = [
    ("GROUP_A", f"A{i}", f"Phòng Kinh doanh A{i}") for i in range(1, 8)
] + [
    ("GROUP_B", f"B{i}", f"Phòng Kinh doanh B{i}") for i in range(1, 8)
]

DEFAULT_MARKET_REGIONS = [
    ("NORTH_AMERICA", "Bắc Mỹ", 1),
    ("EUROPE", "Châu Âu", 2),
    ("MIDDLE_EAST", "Trung Đông", 3),
    ("ASIA_PACIFIC", "Châu Á – Thái Bình Dương", 4),
    ("AFRICA", "Châu Phi", 5),
    ("LATIN_AMERICA", "Mỹ La-tinh", 6),
    ("OCEANIA", "Châu Đại Dương", 7),
]

DEFAULT_COUNTRIES = [
    ("US", "Hoa Kỳ", "NORTH_AMERICA"),
    ("CA", "Canada", "NORTH_AMERICA"),
    ("MX", "Mexico", "NORTH_AMERICA"),
    ("DE", "Đức", "EUROPE"),
    ("GB", "Vương quốc Anh", "EUROPE"),
    ("FR", "Pháp", "EUROPE"),
    ("NL", "Hà Lan", "EUROPE"),
    ("ES", "Tây Ban Nha", "EUROPE"),
    ("IT", "Ý", "EUROPE"),
    ("PL", "Ba Lan", "EUROPE"),
    ("BE", "Bỉ", "EUROPE"),
    ("AE", "UAE", "MIDDLE_EAST"),
    ("SA", "Ả Rập Xê Út", "MIDDLE_EAST"),
    ("QA", "Qatar", "MIDDLE_EAST"),
    ("KW", "Kuwait", "MIDDLE_EAST"),
    ("IL", "Israel", "MIDDLE_EAST"),
    ("JP", "Nhật Bản", "ASIA_PACIFIC"),
    ("KR", "Hàn Quốc", "ASIA_PACIFIC"),
    ("CN", "Trung Quốc", "ASIA_PACIFIC"),
    ("TW", "Đài Loan", "ASIA_PACIFIC"),
    ("SG", "Singapore", "ASIA_PACIFIC"),
    ("MY", "Malaysia", "ASIA_PACIFIC"),
    ("TH", "Thái Lan", "ASIA_PACIFIC"),
    ("IN", "Ấn Độ", "ASIA_PACIFIC"),
    ("VN", "Việt Nam", "ASIA_PACIFIC"),
    ("AU", "Úc", "OCEANIA"),
    ("NZ", "New Zealand", "OCEANIA"),
    ("ZA", "Nam Phi", "AFRICA"),
    ("EG", "Ai Cập", "AFRICA"),
    ("MA", "Ma-rốc", "AFRICA"),
    ("BR", "Brazil", "LATIN_AMERICA"),
    ("CL", "Chile", "LATIN_AMERICA"),
    ("CO", "Colombia", "LATIN_AMERICA"),
]

DEFAULT_PRODUCT_GROUPS = [
    ("frozen_food", "Thực phẩm đông lạnh", 1),
    ("coconut_products", "Sản phẩm từ dừa", 2),
    ("sea_moss", "Rong biển / Tảo biển", 3),
    ("canned_food", "Thực phẩm đóng hộp", 4),
]

DEFAULT_PRODUCTS = [
    ("frozen_food", "frozen_mango", "Xoài đông lạnh (Frozen Mango)", "MT", 1),
    ("frozen_food", "frozen_pineapple", "Dứa đông lạnh (Frozen Pineapple)", "MT", 2),
    ("frozen_food", "frozen_passion_fruit", "Chanh dây đông lạnh (Frozen Passion Fruit)", "MT", 3),
    ("coconut_products", "desiccated_coconut", "Cơm dừa nạo sấy (Desiccated Coconut)", "MT", 1),
    ("coconut_products", "coconut_milk", "Nước cốt dừa (Coconut Milk)", "CARTON", 2),
    ("coconut_products", "coconut_water", "Nước dừa tự nhiên (Coconut Water)", "CARTON", 3),
    ("sea_moss", "dried_sea_moss", "Rong sụn khô (Dried Sea Moss)", "KG", 1),
    ("sea_moss", "sea_moss_gel", "Rong biển chế biến (Processed Sea Moss)", "CARTON", 2),
    ("canned_food", "canned_pineapple", "Dứa đóng hộp (Canned Pineapple)", "CARTON", 1),
    ("canned_food", "canned_lychee", "Vải đóng hộp (Canned Lychee)", "CARTON", 2),
]

DEFAULT_EXPORT_COST_CATEGORIES = [
    ("inland_transportation", "Vận tải nội địa (Inland Transportation)", 1),
    ("customs_documentation", "Hải quan & Chứng từ (Customs & Documentation)", 2),
    ("inspection_certification", "Giám định & Chứng nhận (Inspection & Certification)", 3),
    ("phytosanitary_health_cert", "Kiểm dịch thực vật / Y tế (Phytosanitary / Health Cert)", 4),
    ("co_cost", "Chi phí C/O (C/O Cost)", 5),
    ("forwarding_handling", "Giao nhận & Xếp dỡ (Forwarding & Handling)", 6),
    ("bank_charges", "Phí ngân hàng (Bank Charges)", 7),
    ("other_export_costs", "Chi phí xuất khẩu khác (Other Export Costs)", 99),
]

DEFAULT_EXCHANGE_RATES = [
    ("USD", "USD", Decimal("1.000000"), date(2026, 1, 1), "Đồng tiền báo cáo chuẩn"),
    ("VND", "USD", Decimal("0.000039"), date(2026, 1, 1), "Tỷ giá tham chiếu Viet Delta (1 USD ≈ 25,641 VND)"),
    ("EUR", "USD", Decimal("1.080000"), date(2026, 1, 1), "Tỷ giá tham chiếu EUR/USD"),
    ("GBP", "USD", Decimal("1.270000"), date(2026, 1, 1), "Tỷ giá tham chiếu GBP/USD"),
    ("JPY", "USD", Decimal("0.006500"), date(2026, 1, 1), "Tỷ giá tham chiếu JPY/USD"),
    ("CNY", "USD", Decimal("0.138000"), date(2026, 1, 1), "Tỷ giá tham chiếu CNY/USD"),
]

DEFAULT_COMPANY_BANK_ACCOUNTS = [
    (
        "VD-VCB-USD",
        "Vietcombank - CN TP.HCM",
        "0071370001234",
        "VIET DELTA INDUSTRIAL CO., LTD.",
        "USD",
    ),
    (
        "VD-BIDV-EUR",
        "BIDV - CN TP.HCM",
        "13010000987654",
        "VIET DELTA INDUSTRIAL CO., LTD.",
        "EUR",
    ),
]

DEFAULT_BUYER_SOURCES = [
    ("alibaba", "Sàn Alibaba", False, 1),
    ("tradesparq", "Dữ liệu Tradesparq", False, 2),
    ("google_search", "Tìm kiếm trực tuyến", False, 3),
    ("importer_website", "Trang web nhà nhập khẩu", False, 4),
    ("company_importer_list", "Danh sách nhà nhập khẩu công ty", False, 5),
    ("referral_relationship", "Giới thiệu / Quan hệ", False, 6),
    ("trade_fair_exhibition", "Hội chợ / Triển lãm", False, 7),
    ("other", "Nguồn khác (ghi rõ)", True, 99),
]

DEFAULT_BUYER_TYPES = [
    ("importer", "Nhà nhập khẩu", False, 1),
    ("distributor", "Nhà phân phối", False, 2),
    ("wholesaler", "Đơn vị bán buôn", False, 3),
    ("manufacturer", "Nhà sản xuất", False, 4),
    ("trading_company", "Công ty thương mại", False, 5),
    ("agent_broker", "Đại lý / Môi giới", False, 6),
    ("retailer", "Đơn vị bán lẻ", False, 7),
    ("other", "Loại khác (ghi rõ)", True, 99),
]

DEFAULT_SYSTEM_SETTINGS = [
    ("reporting.default_currency", {"value": "USD"}, "Đồng tiền hiển thị mặc định cho lợi nhuận và báo cáo"),
    ("buyer_master.code_prefix", {"value": "VD-BM", "pad_length": 6}, "Tiền tố và độ dài đệm mã Buyer Master toàn công ty tự sinh"),
    ("buyer.code_prefix", {"value": "VD-B", "pad_length": 6}, "Tiền tố và độ dài đệm mã Buyer phòng tự sinh"),
    ("alert.next_action_remind_before_days", {"value": 1}, "Nhắc nhân viên trước ngày đến hạn Next Action (ngày)"),
    ("alert.next_action_escalate_dept_mgr_days", {"value": 2}, "Quá hạn Next Action chuyển cảnh báo lên Trưởng phòng (ngày)"),
    ("alert.dept_mgr_escalate_group_mgr_days", {"value": 5}, "Trưởng phòng chưa xử lý cảnh báo chuyển lên Trưởng nhóm (ngày)"),
    ("alert.group_mgr_escalate_director_days", {"value": 7}, "Trưởng nhóm chưa xử lý cảnh báo chuyển lên Giám đốc (ngày)"),
    ("alert.unattended_buyer_days", {"value": 7}, "Số ngày Buyer mới chưa có tương tác chăm sóc"),
    ("alert.priority_risk_no_substantive_days", {"value": 30}, "Số ngày không có tương tác thực chất cảnh báo nguy cơ mất quyền ưu tiên"),
    ("alert.churn_risk_no_order_days", {"value": 180}, "Số ngày chưa phát sinh đơn mới cảnh báo nguy cơ mất giao dịch"),
    ("duplicate.fuzzy_name_threshold", {"value": "0.75"}, "Ngưỡng tương đồng tên công ty pg_trgm cho cảnh báo có khả năng trùng"),
    ("outlook.sync_interval_minutes", {"value": 10}, "Chu kỳ Celery đồng bộ email Microsoft 365 Outlook (phút — áp dụng ở giai đoạn triển khai sau)"),
    ("ui.default_page_size", {"value": 20}, "Số bản ghi hiển thị mặc định trên mỗi trang danh sách bảng (5-100)"),
    ("kpi.profit_targets_usd", {"periods": {}}, "Chỉ tiêu KPI lợi nhuận 3 tầng theo kỳ bằng USD (Nhân viên -> Phòng -> Văn phòng -> Công ty)"),
    # Module 2 & Export Order Core Settings
    ("opportunity.code_prefix", {"value": "VD-OP", "pad_length": 6}, "Tiền tố và độ dài đệm mã Opportunity tự sinh"),
    ("export_order.code_prefix", {"value": "VD-OR", "pad_length": 6}, "Tiền tố và độ dài đệm mã Export Order tự sinh"),
    ("quotation.dept_mgr_min_margin_pct", {"value": "5.00"}, "Biên lợi nhuận tối thiểu (%) thuộc thẩm quyền duyệt báo giá của Trưởng phòng"),
    ("quotation.dept_mgr_max_value_usd", {"value": "200000.0000"}, "Giá trị báo giá tối đa (USD) thuộc thẩm quyền duyệt của Trưởng phòng"),
    ("fx.dept_mgr_max_deviation_pct", {"value": "3.00"}, "Biên độ lệch tỷ giá riêng tối đa (%) thuộc thẩm quyền duyệt của Trưởng phòng"),
    ("opp.alert.no_substantive_activity_days", {"value": 14, "min": 5, "max": 45}, "Số ngày Opportunity không có hoạt động thực chất (Trưởng phòng tùy chỉnh trong min-max)"),
    ("opp.alert.stage_stalled_days", {"value": 21, "min": 7, "max": 90}, "Số ngày Opportunity đình trệ tại 1 giai đoạn Pipeline"),
    ("opp.alert.profit_drop_pct", {"value": "15.00", "min": "5.00", "max": "50.00"}, "Tỷ lệ (%) sụt giảm Estimated Profit kích hoạt cảnh báo"),
    ("opp.alert.profit_drop_usd", {"value": "1000.0000", "min": "100.0000", "max": "50000.0000"}, "Mức giảm tuyệt đối (USD) Estimated Profit kích hoạt cảnh báo"),
    ("opp.alert.pending_approval_days", {"value": 3, "min": 1, "max": 14}, "Số ngày yêu cầu phê duyệt Won/Lost/On Hold/Báo giá chờ xử lý quá hạn"),
]

DEFAULT_EXPORT_POLICIES = [
    (UserRole.DIRECTOR.value, True, True, True),
    (UserRole.GROUP_MANAGER.value, True, True, True),
    (UserRole.DEPT_MANAGER.value, True, True, True),
    (UserRole.SALES_REP.value, False, False, False),
    (UserRole.DIRECTOR_ASSISTANT.value, False, False, False),  # Governed dynamically by delegation_grants
    (UserRole.IT_ADMIN.value, False, False, False),
]


def seed_all(db: Session, *, include_dev_users: bool | None = None) -> None:
    settings = get_settings()
    should_seed_users = settings.seed_dev_users if include_dev_users is None else include_dev_users

    # 1. Sales Groups
    group_map: dict[str, SalesGroup] = {}
    for code, name in DEFAULT_GROUPS:
        group = db.scalar(select(SalesGroup).where(SalesGroup.code == code))
        if group is None:
            group = SalesGroup(code=code, name=name, is_active=True)
            db.add(group)
            db.flush()
        group_map[code] = group

    # 2. 14 Departments (A1-A7, B1-B7)
    dept_map: dict[str, Department] = {}
    for group_code, dept_code, dept_name in DEFAULT_DEPARTMENTS:
        dept = db.scalar(select(Department).where(Department.code == dept_code))
        if dept is None:
            dept = Department(
                group_id=group_map[group_code].id,
                code=dept_code,
                name=dept_name,
                is_active=True,
            )
            db.add(dept)
            db.flush()
        dept_map[dept_code] = dept

    # 3. Market Regions
    region_map: dict[str, MarketRegion] = {}
    for code, name, order in DEFAULT_MARKET_REGIONS:
        region = db.scalar(select(MarketRegion).where(MarketRegion.code == code))
        if region is None:
            region = MarketRegion(code=code, name=name, display_order=order, is_active=True)
            db.add(region)
            db.flush()
        region_map[code] = region

    # 4. Countries -> Market Regions
    for code, name, region_code in DEFAULT_COUNTRIES:
        country = db.get(Country, code)
        if country is None:
            db.add(
                Country(
                    code=code,
                    name=name,
                    market_region_id=region_map[region_code].id,
                    is_active=True,
                )
            )

    # 5. Product Groups & Products
    pg_map: dict[str, ProductGroup] = {}
    for code, name, order in DEFAULT_PRODUCT_GROUPS:
        pg = db.scalar(select(ProductGroup).where(ProductGroup.code == code))
        if pg is None:
            pg = ProductGroup(code=code, name=name, display_order=order, is_active=True)
            db.add(pg)
            db.flush()
        pg_map[code] = pg

    for pg_code, prod_code, prod_name, default_unit, order in DEFAULT_PRODUCTS:
        if db.scalar(select(Product).where(Product.code == prod_code)) is None:
            db.add(
                Product(
                    product_group_id=pg_map[pg_code].id,
                    code=prod_code,
                    name=prod_name,
                    default_unit=default_unit,
                    display_order=order,
                    is_active=True,
                )
            )

    # 5a. Export Cost Categories, Exchange Rates & Reference Bank Accounts (Module 2)
    for code, name, order in DEFAULT_EXPORT_COST_CATEGORIES:
        if db.get(ExportCostCategory, code) is None:
            db.add(ExportCostCategory(code=code, name=name, display_order=order, is_active=True))

    for from_ccy, to_ccy, rate_val, eff_date, note in DEFAULT_EXCHANGE_RATES:
        exists_fx = db.scalar(
            select(ExchangeRate).where(
                ExchangeRate.from_currency == from_ccy,
                ExchangeRate.to_currency == to_ccy,
                ExchangeRate.effective_date == eff_date,
                ExchangeRate.is_active.is_(True),
            )
        )
        if exists_fx is None:
            db.add(
                ExchangeRate(
                    from_currency=from_ccy,
                    to_currency=to_ccy,
                    rate=rate_val,
                    effective_date=eff_date,
                    source_note=note,
                    is_active=True,
                )
            )

    for acc_code, bank_name, acc_num, acc_holder, ccy in DEFAULT_COMPANY_BANK_ACCOUNTS:
        if db.scalar(select(CompanyBankAccount).where(CompanyBankAccount.account_code == acc_code)) is None:
            db.add(
                CompanyBankAccount(
                    account_code=acc_code,
                    bank_name=bank_name,
                    account_number=acc_num,
                    account_holder=acc_holder,
                    currency_code=ccy,
                    is_active=True,
                )
            )

    # 5b. Buyer Sources Master Catalog
    for code, name, req_other, order in DEFAULT_BUYER_SOURCES:
        if db.get(BuyerSourceCatalog, code) is None:
            db.add(
                BuyerSourceCatalog(
                    code=code,
                    name=name,
                    requires_other_detail=req_other,
                    display_order=order,
                    is_active=True,
                )
            )

    # 5c. Buyer Types Master Catalog
    for code, name, req_other, order in DEFAULT_BUYER_TYPES:
        if db.get(BuyerTypeCatalog, code) is None:
            db.add(
                BuyerTypeCatalog(
                    code=code,
                    name=name,
                    requires_other_detail=req_other,
                    display_order=order,
                    is_active=True,
                )
            )

    # 6. System Settings
    for key, value_json, description in DEFAULT_SYSTEM_SETTINGS:
        if db.get(SystemSetting, key) is None:
            db.add(SystemSetting(key=key, value_json=value_json, description=description))

    # 7. Role Export Policies
    for role_name, buyer_excel, opp_excel, reports in DEFAULT_EXPORT_POLICIES:
        policy = db.get(RoleExportPolicy, role_name)
        if policy is None:
            db.add(
                RoleExportPolicy(
                    role=role_name,
                    can_export_buyer_excel=buyer_excel,
                    can_export_opportunity_excel=opp_excel,
                    can_export_reports=reports,
                )
            )

    # 8. Dev / Rescue Seed Users
    if should_seed_users:
        dev_password_hash = hash_password("VietDelta@2026")
        dev_users = [
            ("it.admin@vietdelta.com.vn", "IT System Admin", UserRole.IT_ADMIN, None, None, True),
            ("director@vietdelta.com.vn", "Giám đốc Viet Delta", UserRole.DIRECTOR, None, None, False),
            ("assistant@vietdelta.com.vn", "Trợ lý Giám đốc", UserRole.DIRECTOR_ASSISTANT, None, None, False),
            ("group.a@vietdelta.com.vn", "Trưởng nhóm A", UserRole.GROUP_MANAGER, None, group_map["GROUP_A"].id, False),
            ("manager.a1@vietdelta.com.vn", "Trưởng phòng A1", UserRole.DEPT_MANAGER, dept_map["A1"].id, group_map["GROUP_A"].id, False),
            ("sales1@vietdelta.com.vn", "Nhân viên Kinh doanh A1-01", UserRole.SALES_REP, dept_map["A1"].id, group_map["GROUP_A"].id, False),
            ("manager.a3@vietdelta.com.vn", "Trưởng phòng A3", UserRole.DEPT_MANAGER, dept_map["A3"].id, group_map["GROUP_A"].id, False),
            ("sales3@vietdelta.com.vn", "Nhân viên Kinh doanh A3-01", UserRole.SALES_REP, dept_map["A3"].id, group_map["GROUP_A"].id, False),
        ]
        for email, full_name, role, dept_id, group_id, is_rescue in dev_users:
            exists = db.scalar(select(User).where(User.email == email, User.is_active.is_(True)))
            if exists is None:
                db.add(
                    User(
                        email=email,
                        full_name=full_name,
                        role=role.value,
                        department_id=dept_id,
                        group_id=group_id,
                        password_hash=dev_password_hash,
                        is_local_rescue_account=is_rescue,
                        is_active=True,
                        token_version=1,
                    )
                )

    db.commit()


if __name__ == "__main__":
    with SessionLocal() as session:
        seed_all(session)
    print("Seed completed successfully.")
