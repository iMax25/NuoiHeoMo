"""Idempotent rich demo dataset seeder for Viet Delta Module 1 UAT & Dashboard visualization.

Run inside Docker:
    docker compose exec backend python -m app.shared.seed_demo
"""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.modules.buyer.models import (
    Alert,
    AlertHistory,
    Buyer,
    BuyerActivity,
    BuyerAssignmentHistory,
    BuyerContact,
    BuyerDispute,
    BuyerDisputeEvidence,
    BuyerDuplicateFlag,
    BuyerNextAction,
    BuyerPotentialProposal,
    BuyerProductInterest,
    BuyerStatusRequest,
)
from app.modules.buyer.service import _next_buyer_code
from app.shared.audit import AuditService
from app.shared.enums import BuyerSource, BuyerType, UserRole
from app.shared.models import Country, Department, ProductGroup, SalesGroup, User
from app.shared.seed import seed_all


def _shift_months(now: datetime, months_ago: int, day_offset: int = 0) -> datetime:
    year = now.year
    month = now.month - months_ago
    while month <= 0:
        month += 12
        year -= 1
    day = max(1, min(26, 8 + (day_offset % 18)))
    return datetime(year, month, day, 9, 30, tzinfo=UTC)


def seed_demo_data(db: Session) -> dict[str, int]:
    seed_all(db, include_dev_users=True)

    # Idempotency guard
    existing_marker = db.scalar(
        select(Buyer).where(Buyer.legal_name == "Nordic Frozen Foods GmbH")
    )
    if existing_marker is not None:
        return {"already_seeded": 1}

    groups = {g.code: g for g in db.scalars(select(SalesGroup)).all()}
    depts = {d.code: d for d in db.scalars(select(Department)).all()}
    countries = {c.code: c for c in db.scalars(select(Country)).all()}
    products = {p.code: p for p in db.scalars(select(ProductGroup)).all()}

    dev_pw = hash_password("VietDelta@2026")
    extra_users = [
        ("group.b@vietdelta.com.vn", "Trưởng nhóm B", UserRole.GROUP_MANAGER, None, "GROUP_B"),
        ("sales.a1_2@vietdelta.com.vn", "Nhân viên Kinh doanh A1-02", UserRole.SALES_REP, "A1", "GROUP_A"),
        ("manager.a2@vietdelta.com.vn", "Trưởng phòng A2", UserRole.DEPT_MANAGER, "A2", "GROUP_A"),
        ("sales2@vietdelta.com.vn", "Nhân viên Kinh doanh A2-01", UserRole.SALES_REP, "A2", "GROUP_A"),
        ("manager.a4@vietdelta.com.vn", "Trưởng phòng A4", UserRole.DEPT_MANAGER, "A4", "GROUP_A"),
        ("sales4@vietdelta.com.vn", "Nhân viên Kinh doanh A4-01", UserRole.SALES_REP, "A4", "GROUP_A"),
        ("manager.b1@vietdelta.com.vn", "Trưởng phòng B1", UserRole.DEPT_MANAGER, "B1", "GROUP_B"),
        ("sales.b1@vietdelta.com.vn", "Nhân viên Kinh doanh B1-01", UserRole.SALES_REP, "B1", "GROUP_B"),
        ("manager.b2@vietdelta.com.vn", "Trưởng phòng B2", UserRole.DEPT_MANAGER, "B2", "GROUP_B"),
        ("sales.b2@vietdelta.com.vn", "Nhân viên Kinh doanh B2-01", UserRole.SALES_REP, "B2", "GROUP_B"),
        ("manager.b3@vietdelta.com.vn", "Trưởng phòng B3", UserRole.DEPT_MANAGER, "B3", "GROUP_B"),
        ("sales.b3@vietdelta.com.vn", "Nhân viên Kinh doanh B3-01", UserRole.SALES_REP, "B3", "GROUP_B"),
        ("manager.b4@vietdelta.com.vn", "Trưởng phòng B4", UserRole.DEPT_MANAGER, "B4", "GROUP_B"),
        ("sales.b4@vietdelta.com.vn", "Nhân viên Kinh doanh B4-01", UserRole.SALES_REP, "B4", "GROUP_B"),
    ]
    for email, full_name, role, dept_code, group_code in extra_users:
        exists = db.scalar(select(User).where(User.email == email, User.is_active.is_(True)))
        if exists is None:
            db.add(
                User(
                    email=email,
                    full_name=full_name,
                    role=role.value,
                    department_id=depts[dept_code].id if dept_code else None,
                    group_id=groups[group_code].id if group_code else None,
                    password_hash=dev_pw,
                    is_local_rescue_account=False,
                    is_active=True,
                    token_version=1,
                )
            )
    db.flush()

    users = {
        u.email: u
        for u in db.scalars(select(User).where(User.is_active.is_(True))).all()
    }

    now = datetime.now(UTC)
    today = now.date()

    # Format:
    # (dept_code, owner_email | None, assignment_status, legal_name, trading_name, country_code,
    #  source, buyer_type, status, potential, product_codes, months_ago, substantive, na_delta_days,
    #  contact_name, contact_title, contact_email, whatsapp)
    demo_specs: list[tuple] = [
        # --- Phòng A1 (12 Buyers — rich data for sales1 & manager.a1) ---
        ("A1", "sales1@vietdelta.com.vn", "assigned", "Nordic Frozen Foods GmbH", "Nordic Frozen", "DE", "trade_fair", "importer", "has_opportunity", "A", ["frozen_food", "canned_food"], 5, True, 0, "Lukas Weber", "Head of Procurement", "l.weber@nordicfrozen.de", "+49 170 4412001"),
        ("A1", "sales1@vietdelta.com.vn", "assigned", "Pacific Coconut Trading LLC", "Pacific Coco", "US", "alibaba", "wholesaler", "has_opportunity", "A", ["coconut_products"], 4, True, 0, "Rachel Carter", "Import Director", "rcarter@pacificcoco.com", "+1 415 555 0182"),
        ("A1", "sales1@vietdelta.com.vn", "assigned", "Atlantic Sea Moss Co., Ltd", "Atlantic Moss", "GB", "website", "brand_owner", "developing_relationship", "A", ["sea_moss", "coconut_products"], 3, True, 2, "Oliver Bennett", "Sourcing Manager", "oliver@atlanticmoss.co.uk", "+44 7700 900142"),
        ("A1", "sales1@vietdelta.com.vn", "assigned", "EuroFresh Seafood & Produce BV", "EuroFresh BV", "NL", "tradesparq", "distributor", "developing_relationship", "B", ["frozen_food"], 3, True, -3, "Sander de Vries", "Senior Buyer", "s.devries@eurofresh.nl", "+31 6 51209811"),
        ("A1", "sales1@vietdelta.com.vn", "assigned", "Tokyo Tropical Imports KK", "Tokyo Tropical", "JP", "trade_fair", "importer", "approaching", "B", ["coconut_products", "canned_food"], 2, True, 4, "Kenji Sato", "Purchasing Lead", "k.sato@tokyotropical.jp", "+81 90 1234 5678"),
        ("A1", "sales1@vietdelta.com.vn", "assigned", "Al-Noor Gulf Foodstuff LLC", "Al-Noor Foods", "AE", "alibaba", "distributor", "approaching", "B", ["canned_food", "coconut_products"], 1, False, -2, "Tariq Al-Mansoor", "Buying Manager", "tariq@alnoorfoods.ae", "+971 50 441 9920"),
        ("A1", "sales1@vietdelta.com.vn", "assigned", "Paris Gourmet Conserves SAS", "Paris Gourmet", "FR", "referral", "retail_chain", "newly_recorded", None, ["canned_food", "frozen_food"], 0, False, 3, "Camille Laurent", "Category Manager", "c.laurent@parisgourmet.fr", "+33 6 11223344"),
        ("A1", "sales.a1_2@vietdelta.com.vn", "assigned", "Nordic Frozen Food Germany GmbH", "Nordic Frozen DE", "DE", "alibaba", "importer", "approaching", "B", ["frozen_food"], 1, True, 5, "Lukas Weber", "Procurement", "procurement@nordicfrozen.de", "+49 170 4412099"),
        ("A1", "sales.a1_2@vietdelta.com.vn", "assigned", "Seoul Wellness Ingredients Corp", "Seoul Wellness", "KR", "tradesparq", "manufacturer", "developing_relationship", "A", ["sea_moss"], 2, True, 1, "Min-Ji Park", "R&D Buyer", "mjpark@seoulwellness.kr", "+82 10 8821 3340"),
        ("A1", "sales.a1_2@vietdelta.com.vn", "assigned", "Maple Leaf Organic Foods Inc", "Maple Organic", "CA", "website", "brand_owner", "paused", "C", ["coconut_products", "sea_moss"], 4, False, None, "Liam Tremblay", "Operations Lead", "liam@mapleorganic.ca", "+1 514 555 0198"),
        ("A1", None, "unassigned", "Sydney Pantry Distributors Pty", "Sydney Pantry", "AU", "cold_outreach", "distributor", "newly_recorded", None, ["canned_food"], 0, False, None, "Chloe Martin", "Import Coordinator", "chloe@sydneypantry.com.au", "+61 412 555 201"),
        ("A1", None, "pending_reassignment", "Riyadh Oasis Trading Est.", "Riyadh Oasis", "SA", "alibaba", "wholesaler", "approaching", "C", ["coconut_products"], 2, False, None, "Faisal Al-Harbi", "Trade Manager", "faisal@riyadhoasis.sa", "+966 55 321 7744"),

        # --- Phòng A2 (6 Buyers) ---
        ("A2", "sales2@vietdelta.com.vn", "assigned", "Hanseatic Frozen Imports GmbH", "Hanseatic Frozen", "DE", "trade_fair", "importer", "has_opportunity", "A", ["frozen_food"], 4, True, 1, "Hannah Fischer", "Procurement Lead", "h.fischer@hanseaticfrozen.de", "+49 151 22334455"),
        ("A2", "sales2@vietdelta.com.vn", "assigned", "Singapore Tropical Wholesale Pte", "SG Tropical", "SG", "existing_network", "wholesaler", "developing_relationship", "A", ["coconut_products", "canned_food"], 3, True, 2, "Wei Lin Tan", "Sourcing Director", "weilin@sgtropical.sg", "+65 9123 4567"),
        ("A2", "sales2@vietdelta.com.vn", "assigned", "Rotterdam ColdChain BV", "Rotterdam Cold", "NL", "tradesparq", "distributor", "approaching", "B", ["frozen_food"], 2, True, -4, "Bram Bakker", "Buyer", "bram@rotterdamcold.nl", "+31 6 88776655"),
        ("A2", "sales2@vietdelta.com.vn", "assigned", "Osaka Natural Pantry Co.", "Osaka Natural", "JP", "website", "retail_chain", "newly_recorded", None, ["sea_moss", "coconut_products"], 1, False, 5, "Yuki Nakamura", "Import Buyer", "yuki@osakanatural.jp", "+81 80 3344 5566"),
        ("A2", "sales2@vietdelta.com.vn", "assigned", "London Artisan Foods Ltd", "London Artisan", "GB", "alibaba", "brand_owner", "developing_relationship", "B", ["canned_food"], 0, True, 0, "Emily Clarke", "Product Sourcing", "emily@londonartisan.co.uk", "+44 7700 900881"),
        ("A2", "sales2@vietdelta.com.vn", "assigned", "Bogota Tropics Import SAS", "Bogota Tropics", "CO", "other", "importer", "stopped", "C", ["coconut_products"], 5, False, None, "Carlos Mendoza", "Purchasing", "cmendoza@bogotatropics.co", "+57 310 555 8812"),

        # --- Phòng A3 (6 Buyers — includes cross-dept duplicate with A1: Pacific Coconut Trading LLC) ---
        ("A3", "sales3@vietdelta.com.vn", "assigned", "Pacific Coconut Trading LLC", "Pacific Coco US", "US", "tradesparq", "wholesaler", "developing_relationship", "A", ["coconut_products"], 3, True, 1, "David Kim", "Supply Chain Lead", "dkim@pacificcoco.com", "+1 415 555 0199"),
        ("A3", "sales3@vietdelta.com.vn", "assigned", "California Wellness Botanicals Inc", "CalWellness", "US", "trade_fair", "brand_owner", "has_opportunity", "A", ["sea_moss", "coconut_products"], 4, True, 2, "Sophia Nguyen", "VP Sourcing", "sophia@calwellness.com", "+1 310 555 0144"),
        ("A3", "sales3@vietdelta.com.vn", "assigned", "Lyon Marche Surgele SAS", "Lyon Surgele", "FR", "alibaba", "distributor", "approaching", "B", ["frozen_food"], 2, True, -1, "Antoine Moreau", "Buyer", "amoreau@lyonsurgele.fr", "+33 6 44556677"),
        ("A3", "sales3@vietdelta.com.vn", "assigned", "Busan Marine & Frozen Ltd", "Busan Marine", "KR", "referral", "importer", "developing_relationship", "B", ["frozen_food", "sea_moss"], 1, True, 3, "Jae-Hoon Lee", "Import Manager", "jhlee@busanmarines.kr", "+82 10 5544 2211"),
        ("A3", "sales3@vietdelta.com.vn", "assigned", "Melbourne Healthy Choice Pty", "Melb Healthy", "AU", "website", "retail_chain", "newly_recorded", None, ["sea_moss"], 0, False, 4, "Jack Wilson", "Buyer", "jack@melbhealthy.com.au", "+61 422 119 882"),
        ("A3", "sales3@vietdelta.com.vn", "assigned", "Dubai Desert Fresh Trading", "Desert Fresh", "AE", "cold_outreach", "wholesaler", "paused", "C", ["canned_food"], 3, False, None, "Omar Al-Farsi", "Procurement", "omar@desertfresh.ae", "+971 55 889 1122"),

        # --- Phòng A4 (4 Buyers) ---
        ("A4", "sales4@vietdelta.com.vn", "assigned", "Berlin Organic Market GmbH", "Berlin Organic", "DE", "trade_fair", "retail_chain", "has_opportunity", "A", ["coconut_products", "sea_moss"], 2, True, 2, "Mia Schneider", "Lead Buyer", "mia@berlinorganic.de", "+49 176 99887766"),
        ("A4", "sales4@vietdelta.com.vn", "assigned", "Toronto Frozen Depot Corp", "Toronto Frozen", "CA", "alibaba", "distributor", "approaching", "B", ["frozen_food"], 1, True, -2, "Noah Patel", "Import Manager", "noah@torontofrozen.ca", "+1 416 555 0177"),
        ("A4", "sales4@vietdelta.com.vn", "assigned", "Jeddah Fine Foods Co.", "Jeddah Fine", "SA", "tradesparq", "importer", "developing_relationship", "B", ["canned_food"], 0, True, 3, "Khalid Al-Qahtani", "Buyer", "khalid@jeddahfine.sa", "+966 50 778 9900"),
        ("A4", "sales4@vietdelta.com.vn", "assigned", "Amsterdam Eco Goods BV", "AMS Eco", "NL", "website", "brand_owner", "newly_recorded", None, ["sea_moss"], 0, False, 5, "Emma Visser", "Founder", "emma@amseco.nl", "+31 6 33221100"),

        # --- Phòng B1 (7 Buyers — includes cross-group duplicate with A1: Nordic Frozen Foods GmbH) ---
        ("B1", "sales.b1@vietdelta.com.vn", "assigned", "Nordic Frozen Foods GmbH", "Nordic Frozen EU", "DE", "alibaba", "importer", "developing_relationship", "A", ["frozen_food"], 3, True, 1, "Stefan Becker", "Category Buyer", "s.becker@nordicfrozen.de", "+49 170 4412555"),
        ("B1", "sales.b1@vietdelta.com.vn", "assigned", "New York Tropical Distributors", "NY Tropical", "US", "trade_fair", "distributor", "has_opportunity", "A", ["coconut_products", "canned_food"], 5, True, 0, "Michael Brooks", "Purchasing VP", "mbrooks@nytropical.com", "+1 212 555 0133"),
        ("B1", "sales.b1@vietdelta.com.vn", "assigned", "Manchester Cold Foods UK", "Manchester Cold", "GB", "tradesparq", "wholesaler", "developing_relationship", "B", ["frozen_food"], 4, True, 2, "Charlotte Hughes", "Buyer", "chughes@manchestercold.co.uk", "+44 7700 900321"),
        ("B1", "sales.b1@vietdelta.com.vn", "assigned", "Kobe Foodservice Imports KK", "Kobe Foodservice", "JP", "existing_network", "importer", "has_opportunity", "A", ["frozen_food", "canned_food"], 2, True, 3, "Haruto Takahashi", "Director", "haruto@kobefood.jp", "+81 90 8877 1122"),
        ("B1", "sales.b1@vietdelta.com.vn", "assigned", "Abu Dhabi Golden Spice LLC", "Golden Spice", "AE", "alibaba", "wholesaler", "approaching", "B", ["coconut_products"], 1, False, -3, "Hassan Al-Suwaidi", "Import Officer", "hassan@goldenspice.ae", "+971 50 772 6611"),
        ("B1", "sales.b1@vietdelta.com.vn", "assigned", "Singapore Seaweed & Moss Pte", "SG SeaMoss", "SG", "website", "brand_owner", "newly_recorded", None, ["sea_moss"], 0, False, 2, "Mei Ling Lim", "Sourcing", "meiling@sgseamoss.sg", "+65 9876 5432"),
        ("B1", "sales.b1@vietdelta.com.vn", "assigned", "Marseille Conserves SA", "Marseille Conserves", "FR", "cold_outreach", "importer", "stopped", "C", ["canned_food"], 4, False, None, "Lucie Bernard", "Buyer", "lbernard@marseilleconserves.fr", "+33 6 99881122"),

        # --- Phòng B2 (5 Buyers) ---
        ("B2", "sales.b2@vietdelta.com.vn", "assigned", "Chicago Fresh & Frozen LLC", "Chicago Frozen", "US", "tradesparq", "distributor", "has_opportunity", "A", ["frozen_food"], 3, True, 1, "Daniel Foster", "Senior Buyer", "dfoster@chicagofrozen.com", "+1 312 555 0166"),
        ("B2", "sales.b2@vietdelta.com.vn", "assigned", "Brisbane Coconut Co. Pty", "Brisbane Coco", "AU", "trade_fair", "brand_owner", "developing_relationship", "A", ["coconut_products"], 2, True, 2, "Olivia Taylor", "Procurement", "olivia@brisbanecoco.com.au", "+61 411 223 344"),
        ("B2", "sales.b2@vietdelta.com.vn", "assigned", "Incheon Global Mart Corp", "Incheon Mart", "KR", "alibaba", "retail_chain", "approaching", "B", ["canned_food", "frozen_food"], 1, True, -1, "Seo-Yeon Kim", "Import Lead", "sykim@incheonmart.kr", "+82 10 2233 9988"),
        ("B2", "sales.b2@vietdelta.com.vn", "assigned", "Vancouver Coastal Imports", "Vancouver Coastal", "CA", "referral", "importer", "newly_recorded", "B", ["sea_moss"], 0, False, 4, "Ethan Roy", "Buyer", "ethan@vancouvercoastal.ca", "+1 604 555 0121"),
        ("B2", None, "unassigned", "Doha Gourmet Trading WLL", "Doha Gourmet", "AE", "website", "wholesaler", "newly_recorded", None, ["canned_food"], 0, False, None, "Yousef Al-Thani", "Sourcing", "yousef@dohagourmet.qa", "+974 5511 2233"),

        # --- Phòng B3 (4 Buyers) ---
        ("B3", "sales.b3@vietdelta.com.vn", "assigned", "Munich Fine Produce GmbH", "Munich Produce", "DE", "trade_fair", "importer", "has_opportunity", "A", ["frozen_food", "coconut_products"], 2, True, 2, "Jonas Wagner", "Head Buyer", "jwagner@munichproduce.de", "+49 172 33445566"),
        ("B3", "sales.b3@vietdelta.com.vn", "assigned", "Miami Caribbean Foods Inc", "Miami Caribbean", "US", "alibaba", "wholesaler", "developing_relationship", "B", ["sea_moss", "canned_food"], 1, True, 3, "Mateo Silva", "Import Manager", "msilva@miamicaribbean.com", "+1 305 555 0155"),
        ("B3", "sales.b3@vietdelta.com.vn", "assigned", "Utrecht Green Pantry BV", "Utrecht Pantry", "NL", "website", "brand_owner", "approaching", "B", ["coconut_products"], 0, True, -2, "Lotte Janssen", "Buyer", "lotte@utrechtpantry.nl", "+31 6 77441122"),
        ("B3", "sales.b3@vietdelta.com.vn", "assigned", "Medellin Food Brokers SAS", "Medellin Brokers", "CO", "other", "distributor", "paused", "C", ["canned_food"], 3, False, None, "Valentina Ruiz", "Trade Lead", "vruiz@medellinbrokers.co", "+57 320 441 2299"),

        # --- Phòng B4 (3 Buyers) ---
        ("B4", "sales.b4@vietdelta.com.vn", "assigned", "Osaka Wellness Imports KK", "Osaka Wellness", "JP", "trade_fair", "brand_owner", "developing_relationship", "A", ["sea_moss", "coconut_products"], 1, True, 2, "Aoi Kobayashi", "Sourcing Manager", "aoi@osakawellness.jp", "+81 90 6655 4433"),
        ("B4", "sales.b4@vietdelta.com.vn", "assigned", "Birmingham Halal Foods Ltd", "Bham Halal", "GB", "alibaba", "wholesaler", "approaching", "B", ["canned_food", "frozen_food"], 0, True, 4, "Zain Ahmed", "Buyer", "zain@bhamhalal.co.uk", "+44 7700 900654"),
        ("B4", "sales.b4@vietdelta.com.vn", "assigned", "Dammam Cold Storage Trading", "Dammam Cold", "SA", "tradesparq", "distributor", "newly_recorded", None, ["frozen_food"], 0, False, 5, "Salman Al-Dosari", "Procurement", "salman@dammamcold.sa", "+966 54 112 3344"),
    ]

    created_buyers: dict[tuple[str, str], Buyer] = {}
    activity_map: dict[UUID, BuyerActivity] = {}
    default_actor_by_dept = {
        "A1": users["manager.a1@vietdelta.com.vn"],
        "A2": users["manager.a2@vietdelta.com.vn"],
        "A3": users["manager.a3@vietdelta.com.vn"],
        "A4": users["manager.a4@vietdelta.com.vn"],
        "B1": users["manager.b1@vietdelta.com.vn"],
        "B2": users["manager.b2@vietdelta.com.vn"],
        "B3": users["manager.b3@vietdelta.com.vn"],
        "B4": users["manager.b4@vietdelta.com.vn"],
    }

    for idx, spec in enumerate(demo_specs):
        (
            dept_code,
            owner_email,
            assign_status,
            legal_name,
            trading_name,
            country_code,
            source,
            buyer_type,
            status,
            potential,
            prod_codes,
            months_ago,
            is_substantive,
            na_delta,
            contact_name,
            contact_title,
            contact_email,
            whatsapp,
        ) = spec

        dept = depts[dept_code]
        country = countries[country_code]
        owner_user = users[owner_email] if owner_email else None
        creator = owner_user or default_actor_by_dept[dept_code]
        created_ts = _shift_months(now, months_ago, idx)
        domain = contact_email.split("@")[1]
        buyer_code = _next_buyer_code(db)

        last_inter_at = min(now - timedelta(hours=3), created_ts + timedelta(days=5)) if (is_substantive or status != "newly_recorded") else None
        last_sub_at = min(now - timedelta(hours=2), created_ts + timedelta(days=9)) if is_substantive else None
        na_due = (today + timedelta(days=na_delta)) if na_delta is not None else None

        source_norm = {
            "trade_fair": BuyerSource.TRADE_FAIR_EXHIBITION.value,
            "website": BuyerSource.IMPORTER_WEBSITE.value,
            "referral": BuyerSource.REFERRAL_RELATIONSHIP.value,
            "cold_outreach": BuyerSource.GOOGLE_SEARCH.value,
            "existing_network": BuyerSource.COMPANY_IMPORTER_LIST.value,
        }.get(source, source)
        type_norm = {
            "brand_owner": BuyerType.TRADING_COMPANY.value,
            "retail_chain": BuyerType.RETAILER.value,
        }.get(buyer_type, buyer_type)

        buyer = Buyer(
            buyer_code=buyer_code,
            department_id=dept.id,
            legal_name=legal_name,
            trading_name=trading_name,
            display_name=legal_name,
            country_code=country.code,
            market_region_id=country.market_region_id,
            website=f"https://www.{domain}",
            normalized_domain=domain,
            buyer_source=BuyerSource(source_norm).value,
            buyer_source_other_detail="Giới thiệu qua đối tác logistics" if source_norm == "other" else None,
            buyer_type=BuyerType(type_norm).value if type_norm else None,
            status=status,
            potential_level=potential,
            assignment_status=assign_status,
            owner_user_id=owner_user.id if owner_user else None,
            last_interaction_at=last_inter_at,
            last_substantive_interaction_at=last_sub_at,
            next_action_due_date=na_due,
            created_at=created_ts,
            created_by_user_id=creator.id,
            updated_at=last_sub_at or last_inter_at or created_ts,
            updated_by_user_id=creator.id,
        )
        db.add(buyer)
        db.flush()
        created_buyers[(dept_code, legal_name)] = buyer

        # Product interests
        for pcode in prod_codes:
            if pcode in products:
                db.add(
                    BuyerProductInterest(
                        buyer_id=buyer.id,
                        product_group_id=products[pcode].id,
                        created_by_user_id=creator.id,
                        created_at=created_ts,
                    )
                )

        # Primary contact
        contact = BuyerContact(
            buyer_id=buyer.id,
            department_id=dept.id,
            contact_name=contact_name,
            job_title=contact_title,
            email=contact_email,
            email_normalized=contact_email.lower(),
            whatsapp=whatsapp,
            is_primary=True,
            is_active=True,
            created_by_user_id=creator.id,
            updated_by_user_id=creator.id,
            created_at=created_ts,
            updated_at=created_ts,
        )
        db.add(contact)
        db.flush()

        # Assignment history
        db.add(
            BuyerAssignmentHistory(
                buyer_id=buyer.id,
                department_id=dept.id,
                previous_owner_user_id=None,
                new_owner_user_id=owner_user.id if owner_user else None,
                previous_assignment_status=None,
                new_assignment_status=assign_status,
                event_type="initial_create" if owner_user else "pending_assignment",
                reason="Khởi tạo hồ sơ Buyer dữ liệu mẫu Viet Delta",
                acted_by_user_id=creator.id,
                acted_at=created_ts,
            )
        )

        # Activities
        if last_inter_at is not None:
            act_ord = BuyerActivity(
                buyer_id=buyer.id,
                department_id=dept.id,
                contact_id=contact.id,
                activity_scope="buyer_level",
                interaction_type="email",
                interaction_quality="ordinary",
                quality_proposed_by_user_id=creator.id,
                occurred_at=last_inter_at - timedelta(days=2),
                summary=f"Gửi hồ sơ năng lực Viet Delta & bảng catalog sản phẩm ({', '.join(prod_codes)}).",
                source="outlook_sync" if idx % 2 == 0 else "manual",
                email_direction="outbound" if idx % 2 == 0 else None,
                email_sender=creator.email if idx % 2 == 0 else None,
                email_recipients=[contact_email] if idx % 2 == 0 else None,
                email_subject=f"Viet Delta Export Catalog — {trading_name}" if idx % 2 == 0 else None,
                created_by_user_id=creator.id,
                created_at=last_inter_at - timedelta(days=2),
            )
            db.add(act_ord)

        if is_substantive and last_sub_at is not None:
            act_sub = BuyerActivity(
                buyer_id=buyer.id,
                department_id=dept.id,
                contact_id=contact.id,
                activity_scope="buyer_level",
                interaction_type="whatsapp" if idx % 3 == 0 else "email",
                interaction_quality="substantive",
                quality_proposed_by_user_id=creator.id,
                occurred_at=last_sub_at,
                summary=f"Khách phản hồi xác nhận nhu cầu nhập 2 container 40ft và yêu cầu báo giá FOB/CIF chi tiết cho {trading_name}.",
                source="manual" if idx % 3 == 0 else "outlook_sync",
                email_direction="inbound" if idx % 3 != 0 else None,
                email_sender=contact_email if idx % 3 != 0 else None,
                email_recipients=[creator.email] if idx % 3 != 0 else None,
                email_subject=f"Re: RFQ 2x40ft — {trading_name}" if idx % 3 != 0 else None,
                created_by_user_id=creator.id,
                created_at=last_sub_at,
            )
            db.add(act_sub)
            db.flush()
            activity_map[buyer.id] = act_sub

        # Next Action
        if na_due is not None and owner_user is not None:
            db.add(
                BuyerNextAction(
                    buyer_id=buyer.id,
                    department_id=dept.id,
                    assigned_user_id=owner_user.id,
                    action_description=(
                        f"Gửi báo giá CIF & mẫu kiểm nghiệm cho {trading_name}"
                        if is_substantive
                        else f"Follow-up WhatsApp/Email xác nhận nhu cầu nhập hàng của {trading_name}"
                    ),
                    due_date=na_due,
                    status="pending",
                    created_by_user_id=owner_user.id,
                    created_at=created_ts,
                )
            )

    db.flush()

    # --- Governance Demo Scenarios ---
    sales1 = users["sales1@vietdelta.com.vn"]
    mgr_a1 = users["manager.a1@vietdelta.com.vn"]
    group_a = users["group.a@vietdelta.com.vn"]
    director = users["director@vietdelta.com.vn"]

    # 1. Pending Status Request & Potential Proposal in A1 (for ApprovalsQueuePage)
    b_alnoor = created_buyers[("A1", "Al-Noor Gulf Foodstuff LLC")]
    b_paris = created_buyers[("A1", "Paris Gourmet Conserves SAS")]
    b_euro = created_buyers[("A1", "EuroFresh Seafood & Produce BV")]

    db.add(
        BuyerStatusRequest(
            buyer_id=b_alnoor.id,
            department_id=depts["A1"].id,
            request_kind="status_change",
            target_status="paused",
            proposal_reason="Khách đang chờ hoàn tất giấy phép nhập khẩu mới tại UAE, hẹn liên hệ lại quý sau.",
            proposed_by_user_id=sales1.id,
            decision_status="pending",
        )
    )
    db.add(
        BuyerPotentialProposal(
            buyer_id=b_paris.id,
            department_id=depts["A1"].id,
            proposed_level="A",
            criteria_product_fit="Phù hợp 100% nhóm Canned Food & Frozen Food tiêu chuẩn EU",
            criteria_buying_scale="Chuỗi 45 cửa hàng tại Pháp, dự kiến 3 container/quý",
            criteria_decision_maker_access="Làm việc trực tiếp với Category Manager",
            criteria_real_demand_evidence="Đã nhận email hỏi tiêu chuẩn BRC/HACCP và báo giá mẫu",
            proposal_reason="Đề xuất nâng hạng Tiềm năng A sau phản hồi tích cực qua email.",
            proposed_by_user_id=sales1.id,
            decision_status="pending",
        )
    )
    db.add(
        BuyerPotentialProposal(
            buyer_id=b_euro.id,
            department_id=depts["A1"].id,
            proposed_level="A",
            criteria_product_fit="Nhóm Frozen Food chủ lực của Viet Delta",
            criteria_buying_scale="Nhà phân phối lớn tại Rotterdam",
            proposal_reason="Khách phản hồi RFQ 2x40ft, đề xuất nâng từ B lên A.",
            proposed_by_user_id=sales1.id,
            decision_status="pending",
        )
    )

    # 2. Intra-department duplicate flag in A1 (Nordic Frozen Foods GmbH vs Nordic Frozen Food Germany GmbH)
    b_nordic_a1 = created_buyers[("A1", "Nordic Frozen Foods GmbH")]
    b_nordic_a1_dup = created_buyers[("A1", "Nordic Frozen Food Germany GmbH")]
    pair_intra = sorted([b_nordic_a1.id, b_nordic_a1_dup.id], key=str)
    db.add(
        BuyerDuplicateFlag(
            scope="intra_department",
            match_level="definite",
            buyer_a_id=pair_intra[0],
            buyer_b_id=pair_intra[1],
            department_a_id=depts["A1"].id,
            department_b_id=depts["A1"].id,
            group_id=groups["GROUP_A"].id,
            match_signals={
                "domain_match": "nordicfrozen.de",
                "name_similarity": "0.86",
                "contact_match": "Lukas Weber",
            },
            status="open",
        )
    )

    # 3. Cross-department same-group duplicate (A1 vs A3: Pacific Coconut Trading LLC)
    b_pac_a1 = created_buyers[("A1", "Pacific Coconut Trading LLC")]
    b_pac_a3 = created_buyers[("A3", "Pacific Coconut Trading LLC")]
    pair_group = sorted([b_pac_a1.id, b_pac_a3.id], key=str)
    db.add(
        BuyerDuplicateFlag(
            scope="cross_department_same_group",
            match_level="definite",
            buyer_a_id=pair_group[0],
            buyer_b_id=pair_group[1],
            department_a_id=depts["A1"].id,
            department_b_id=depts["A3"].id,
            group_id=groups["GROUP_A"].id,
            match_signals={
                "domain_match": "pacificcoco.com",
                "legal_name_exact": "Pacific Coconut Trading LLC",
            },
            status="monitoring",
        )
    )

    # 4. Cross-group duplicate + Open Dispute (A1 vs B1: Nordic Frozen Foods GmbH)
    b_nordic_b1 = created_buyers[("B1", "Nordic Frozen Foods GmbH")]
    pair_cross_group = sorted([b_nordic_a1.id, b_nordic_b1.id], key=str)
    db.add(
        BuyerDuplicateFlag(
            scope="cross_group",
            match_level="definite",
            buyer_a_id=pair_cross_group[0],
            buyer_b_id=pair_cross_group[1],
            department_a_id=depts["A1"].id,
            department_b_id=depts["B1"].id,
            group_id=None,
            match_signals={
                "domain_match": "nordicfrozen.de",
                "legal_name_exact": "Nordic Frozen Foods GmbH",
            },
            status="disputed",
        )
    )

    dispute = BuyerDispute(
        dispute_code="DSP-2026-0001",
        scope="cross_group",
        group_id=None,
        supervisor_role="director",
        buyer_ids=[str(b_nordic_a1.id), str(b_nordic_b1.id)],
        department_ids=[str(depts["A1"].id), str(depts["B1"].id)],
        status="under_review",
        created_by_user_id=director.id,
    )
    db.add(dispute)
    db.flush()

    db.add(
        BuyerDisputeEvidence(
            dispute_id=dispute.id,
            buyer_id=b_nordic_a1.id,
            department_id=depts["A1"].id,
            evidence_type="rfq",
            activity_id=activity_map.get(b_nordic_a1.id).id if b_nordic_a1.id in activity_map else None,
            description="Phòng A1 đã gặp trực tiếp Head of Procurement tại hội chợ Đức, nhận RFQ 2x40ft và đã gửi báo giá FOB kèm mẫu thử.",
            submitted_by_user_id=mgr_a1.id,
        )
    )
    db.add(
        BuyerDisputeEvidence(
            dispute_id=dispute.id,
            buyer_id=b_nordic_b1.id,
            department_id=depts["B1"].id,
            evidence_type="email_reply",
            activity_id=activity_map.get(b_nordic_b1.id).id if b_nordic_b1.id in activity_map else None,
            description="Phòng B1 nhận phản hồi email hỏi giá sơ bộ qua Alibaba từ Category Buyer.",
            submitted_by_user_id=users["manager.b1@vietdelta.com.vn"].id,
        )
    )

    # 5. Governance Alerts across 4 escalation levels
    alert_specs = [
        (
            "next_action_overdue",
            f"demo:overdue:{b_euro.id}",
            depts["A1"].id,
            groups["GROUP_A"].id,
            b_euro.id,
            "Next Action quá hạn 3 ngày — EuroFresh BV",
            "Công việc gửi báo giá CIF cho EuroFresh BV đã quá hạn 3 ngày, cần xử lý hoặc dời lịch kèm lý do.",
            "sales_rep",
            sales1.id,
            "new",
            0,
        ),
        (
            "duplicate_intra_dept",
            f"demo:dup_intra:{b_nordic_a1.id}",
            depts["A1"].id,
            groups["GROUP_A"].id,
            b_nordic_a1.id,
            "Phát hiện Buyer trùng rõ ràng trong phòng A1",
            "Hồ sơ Nordic Frozen Foods GmbH và Nordic Frozen Food Germany GmbH trùng tên miền nordicfrozen.de.",
            "dept_manager",
            mgr_a1.id,
            "accepted",
            1,
        ),
        (
            "duplicate_cross_dept",
            f"demo:dup_group:{b_pac_a1.id}",
            None,
            groups["GROUP_A"].id,
            b_pac_a1.id,
            "Giám sát trùng liên phòng Nhóm A — Pacific Coconut Trading LLC",
            "Phòng A1 và Phòng A3 đang cùng khai thác Pacific Coconut Trading LLC (chỉ giám sát, không tự động can thiệp).",
            "group_manager",
            group_a.id,
            "in_progress",
            1,
        ),
        (
            "duplicate_cross_dept",
            f"demo:dispute:{dispute.id}",
            None,
            None,
            b_nordic_a1.id,
            "Tranh chấp liên nhóm DSP-2026-0001 cần Giám đốc phân xử",
            "Phòng A1 (Nhóm A) và Phòng B1 (Nhóm B) cùng khai thác Nordic Frozen Foods GmbH; đã nộp đủ bằng chứng thực tế.",
            "director",
            director.id,
            "new",
            2,
        ),
    ]
    for (
        a_type,
        dedup_key,
        d_id,
        g_id,
        b_id,
        a_title,
        a_msg,
        level,
        assignee_id,
        a_status,
        esc_count,
    ) in alert_specs:
        alert = Alert(
            alert_type=a_type,
            dedup_key=dedup_key,
            department_id=d_id,
            group_id=g_id,
            buyer_id=b_id,
            title=a_title,
            message=a_msg,
            current_level=level,
            assigned_to_user_id=assignee_id,
            status=a_status,
            escalation_count=esc_count,
            due_at=now + timedelta(days=2),
        )
        db.add(alert)
        db.flush()
        db.add(
            AlertHistory(
                alert_id=alert.id,
                event_type="created",
                from_status=None,
                to_status=a_status,
                from_level=None,
                to_level=level,
                assigned_to_user_id=assignee_id,
                note="Khởi tạo cảnh báo từ dữ liệu demo Viet Delta",
            )
        )

    AuditService.record(
        db,
        actor_user_id=users["it.admin@vietdelta.com.vn"].id,
        actor_role="it_admin",
        module_name="01-buyer",
        entity_type="system",
        action="system.seed_demo_data",
        after_data={"buyers_created": len(created_buyers), "disputes_created": 1, "alerts_created": len(alert_specs)},
    )

    db.commit()
    return {
        "buyers_created": len(created_buyers),
        "disputes_created": 1,
        "alerts_created": len(alert_specs),
    }


if __name__ == "__main__":
    with SessionLocal() as session:
        summary = seed_demo_data(session)
    print(f"Demo seed completed: {summary}")
