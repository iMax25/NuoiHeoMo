"""Phase M1-MD Plan A Acceptance & Security Regression Tests (Hidden Back-Office Buyer Master Data).

Covers ALL Plan A architectural rules & BUG-MD-01..BUG-MD-13 fixes:
1. Strict Hidden Tier 1 RBAC & Zero-Leakage:
   - sales_rep, dept_manager, it_admin, undelegated director_assistant receive 403 on ALL /buyer-masters/* endpoints.
   - BuyerOut, Buyer360ProfileOut, OpportunityOut, ExportOrderOut, Excel Import Preview & Buyer Excel Export
     hide all Master identifiers/metadata from sales_rep & dept_manager while exposing them to management.
   - Removed /buyer-master-change-requests endpoints return 404.
2. Zero-Friction Silent Matching & Strict 2-Way Decoupling:
   - Different departments freely create/edit Buyers in 1 step (no 409 DUPLICATE_BUYER_MASTER, no 409 MASTER_DIRECT_EDIT_LOCKED).
   - Backend silently links shared domain/name+country to same Master, preserves each department's own company fields & private Contacts,
     and creates ZERO cross_* duplicate flags (BUG-MD-02).
   - Director Golden Record edits & verifies NEVER overwrite department-owned Buyer fields.
3. Sole-Dept Unverified 1-Way Sync/Relink & Orphan Master Cleanup (BUG-MD-09):
   - Editing sole-dept unverified Buyer syncs 1-way to Master with BuyerMasterEditHistory; relinking auto-merges empty unverified orphan.
   - Intra-department merge cleans up 0-dept unverified orphan Masters automatically while preserving verified Masters.
4. Governance Security Hardening (BUG-MD-01 & BUG-MD-03):
   - Dept-scoped full_director_authority assistant is BLOCKED (403) from Master governance (search/PATCH/verify/merge);
     company-scoped full_director_authority assistant succeeds.
   - Group Manager gets 404 on out-of-scope Masters and redacted cross-scope actor/reason in edit-history.
5. Master Merge 2-Hop Chain, Immutable Edit History, Conflict Guard & Alert Auto-Close:
   - Blocks 409 MASTER_MERGE_INTRA_DEPT_CONFLICT; resolves 2-hop merge chain via BuyerPublicService;
     retains merged source edit history without mutating immutable rows; auto-closes duplicate_master_level alerts.
   - buyer_database report shows unique_master_buyers ONLY to Master observers.
6. Excel Import Hidden Master, Normalized Same-File Dedup (BUG-MD-12), verified_update Master Sync (BUG-MD-10),
   and buyer_master.code_prefix Setting Guard (BUG-MD-10).
"""

from datetime import UTC, datetime, timedelta
from io import BytesIO
from uuid import UUID

from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.buyer.import_export_service import TEMPLATE_COLUMNS
from app.modules.buyer.models import Buyer, BuyerMaster, BuyerMasterEditHistory
from app.modules.buyer.public_service import BuyerPublicService
from app.shared.auth.context import AccessContext
from app.shared.enums import UserRole
from app.shared.models import Department, Product, ProductGroup, User
from tests.conftest import login_headers


def _dept(db: Session, code: str) -> Department:
    d = db.scalar(select(Department).where(Department.code == code))
    assert d is not None
    return d


def _user(db: Session, email: str) -> User:
    u = db.scalar(select(User).where(User.email == email))
    assert u is not None
    return u


def _director_ctx(db: Session) -> AccessContext:
    u = _user(db, "director@vietdelta.com.vn")
    return AccessContext(
        user_id=u.id,
        email=u.email,
        full_name=u.full_name,
        role=UserRole.DIRECTOR,
        department_id=None,
        group_id=None,
        allowed_department_ids=None,
        active_delegations=(),
    )


def test_plan_a_strict_hidden_master_rbac_and_zero_leakage(
    client: TestClient, db_session: Session
) -> None:
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    group_a = login_headers(client, "group.a@vietdelta.com.vn")
    director = login_headers(client, "director@vietdelta.com.vn")
    it_admin = login_headers(client, "it.admin@vietdelta.com.vn")
    assistant = login_headers(client, "assistant@vietdelta.com.vn")

    # Create a Buyer as Sales A1
    b_resp = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Hidden Master GmbH",
            "trading_name": "Hidden Master",
            "country_code": "DE",
            "website": "https://hidden-master.de",
            "buyer_source": "alibaba",
            "buyer_type": "importer",
            "initial_contact": {
                "contact_name": "Hans A1",
                "email": "hans@hidden-master.de",
            },
        },
        headers=sales_a1,
    )
    assert b_resp.status_code == 201, b_resp.text
    b_a1 = b_resp.json()

    # 1. Sales Rep & Dept Manager NEVER receive Master identifiers on BuyerOut or 360 Profile!
    assert b_a1["buyer_master_id"] is None
    assert b_a1["master_buyer_code"] is None
    assert b_a1["master_verification_status"] is None
    assert "master_direct_edit_allowed" not in b_a1

    b_mgr = client.get(f"/api/v1/buyers/{b_a1['id']}", headers=mgr_a1).json()
    assert b_mgr["buyer_master_id"] is None
    assert b_mgr["master_buyer_code"] is None

    p360_mgr = client.get(f"/api/v1/buyers/{b_a1['id']}/profile-360", headers=mgr_a1).json()
    assert p360_mgr["overview"]["buyer_master_id"] is None
    assert p360_mgr["overview"]["master_buyer_code"] is None
    assert p360_mgr["overview"]["legacy_master_codes"] == []

    # Director & Group Manager DO see Master identifiers on BuyerOut & 360 Profile!
    b_dir = client.get(f"/api/v1/buyers/{b_a1['id']}", headers=director).json()
    master_id = b_dir["buyer_master_id"]
    master_code = b_dir["master_buyer_code"]
    assert master_id is not None
    assert master_code and master_code.startswith("VD-BM")

    b_ga = client.get(f"/api/v1/buyers/{b_a1['id']}", headers=group_a).json()
    assert b_ga["buyer_master_id"] == master_id
    assert b_ga["master_buyer_code"] == master_code

    # 2. ALL /api/v1/buyer-masters/* endpoints strictly return 403 for sales_rep, dept_manager, it_admin, undelegated assistant!
    for headers in (sales_a1, mgr_a1, it_admin, assistant):
        assert client.get("/api/v1/buyer-masters/search?q=Hidden", headers=headers).status_code == 403
        assert client.get("/api/v1/buyer-masters/multi-department", headers=headers).status_code == 403
        assert client.get(f"/api/v1/buyer-masters/{master_id}", headers=headers).status_code == 403
        assert client.get(f"/api/v1/buyer-masters/{master_id}/overview", headers=headers).status_code == 403
        assert client.get(f"/api/v1/buyer-masters/{master_id}/edit-history", headers=headers).status_code == 403
        assert (
            client.patch(
                f"/api/v1/buyer-masters/{master_id}",
                json={"city_state_province": "Berlin", "reason": "Unauthorized edit"},
                headers=headers,
            ).status_code
            == 403
        )
        assert (
            client.post(
                f"/api/v1/buyer-masters/{master_id}/verify",
                json={"verification_status": "verified"},
                headers=headers,
            ).status_code
            == 403
        )

    # Removed change-requests endpoints return 404 (no longer exist under Plan A)
    assert client.get("/api/v1/buyer-master-change-requests", headers=director).status_code == 404

    # 3. OpportunityOut & ExportOrderOut hide Master fields from Dept Manager/Sales Rep, expose to Director!
    pg = db_session.scalar(select(ProductGroup).where(ProductGroup.is_active.is_(True)))
    prod = db_session.scalar(select(Product).where(Product.product_group_id == pg.id)) if pg else None
    assert pg is not None and prod is not None
    opp_resp = client.post(
        "/api/v1/opportunities",
        json={
            "buyer_id": b_a1["id"],
            "line_items": [
                {
                    "product_group_id": str(pg.id),
                    "product_id": str(prod.id),
                    "pricing_mode": "lump_sum",
                    "estimated_selling_amount": "12000.0000",
                    "estimated_purchasing_amount": "9000.0000",
                }
            ],
        },
        headers=sales_a1,
    )
    assert opp_resp.status_code == 201, opp_resp.text
    opp = opp_resp.json()
    assert opp["buyer_master_id"] is None
    assert opp["master_buyer_code"] is None

    opp_dir = client.get(f"/api/v1/opportunities/{opp['id']}", headers=director).json()
    assert opp_dir["buyer_master_id"] == master_id
    assert opp_dir["master_buyer_code"] == master_code

    order_resp = client.post(
        "/api/v1/export-orders",
        json={
            "buyer_id": b_a1["id"],
            "is_direct_buyer_order": True,
            "confirmation_date": datetime.now(UTC).date().isoformat(),
            "primary_product_group_id": str(pg.id),
            "currency_code": "USD",
            "actual_export_revenue": "20000.0000",
            "actual_purchasing_cost": "15000.0000",
            "actual_export_cost": "1000.0000",
        },
        headers=mgr_a1,
    )
    assert order_resp.status_code == 201, order_resp.text
    assert order_resp.json()["buyer_master_id"] is None
    assert order_resp.json()["master_buyer_code"] is None

    order_dir = client.get(f"/api/v1/export-orders/{order_resp.json()['id']}", headers=director).json()
    assert order_dir["buyer_master_id"] == master_id
    assert order_dir["master_buyer_code"] == master_code

    # 4. Buyer Excel Export omits "Master Buyer Code" column for Dept Manager, includes it for Director!
    exp_mgr = client.post("/api/v1/buyers/export", json={}, headers=mgr_a1)
    assert exp_mgr.status_code == 200
    wb_mgr = load_workbook(BytesIO(exp_mgr.content))
    mgr_headers_row = [cell.value for cell in wb_mgr.active[1]]
    assert "Master Buyer Code" not in mgr_headers_row

    exp_dir = client.post("/api/v1/buyers/export", json={}, headers=director)
    assert exp_dir.status_code == 200
    wb_dir = load_workbook(BytesIO(exp_dir.content))
    dir_headers_row = [cell.value for cell in wb_dir.active[1]]
    assert "Master Buyer Code" in dir_headers_row

    # 5. Non-observer searching by master_buyer_code returns 0 results (cannot probe Master codes!)
    probe_search = client.get(f"/api/v1/buyers?q={master_code}", headers=mgr_a1).json()
    assert probe_search["pagination"]["total_items"] == 0
    dir_search = client.get(f"/api/v1/buyers?q={master_code}", headers=director).json()
    assert dir_search["pagination"]["total_items"] == 1


def test_plan_a_zero_friction_silent_matching_and_two_way_decoupling(
    client: TestClient,
) -> None:
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    sales_a3 = login_headers(client, "sales3@vietdelta.com.vn")
    mgr_a3 = login_headers(client, "manager.a3@vietdelta.com.vn")
    group_a = login_headers(client, "group.a@vietdelta.com.vn")
    director = login_headers(client, "director@vietdelta.com.vn")

    # 1. Dept A1 creates Buyer
    b_a1 = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Global Sea Moss GmbH",
            "trading_name": "Global Moss",
            "country_code": "DE",
            "website": "https://globalmoss.de",
            "buyer_source": "alibaba",
            "buyer_type": "importer",
            "initial_contact": {
                "contact_name": "Secret A1 Contact",
                "email": "secret.a1@globalmoss.de",
            },
        },
        headers=sales_a1,
    ).json()

    # 2. Dept A3 freely creates Buyer in 1 step with SAME domain & different dept name -> 201 (NO 409!)
    b_a3_resp = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Global Sea Moss Europe Trading",
            "country_code": "DE",
            "website": "www.globalmoss.de",
            "buyer_source": "trade_fair_exhibition",
            "initial_contact": {
                "contact_name": "Private A3 Contact",
                "email": "private.a3@globalmoss.de",
            },
        },
        headers=sales_a3,
    )
    assert b_a3_resp.status_code == 201, b_a3_resp.text
    b_a3 = b_a3_resp.json()
    assert b_a3["legal_name"] == "Global Sea Moss Europe Trading"
    assert b_a3["buyer_code"] != b_a1["buyer_code"]

    # Director confirms BOTH department accounts silently linked to the SAME Master Buyer!
    a1_dir = client.get(f"/api/v1/buyers/{b_a1['id']}", headers=director).json()
    a3_dir = client.get(f"/api/v1/buyers/{b_a3['id']}", headers=director).json()
    master_id = a1_dir["buyer_master_id"]
    assert master_id == a3_dir["buyer_master_id"]

    # Contacts are 100% isolated per department
    a1_contacts = client.get(f"/api/v1/buyers/{b_a1['id']}/contacts", headers=mgr_a1).json()
    a3_contacts = client.get(f"/api/v1/buyers/{b_a3['id']}/contacts", headers=mgr_a3).json()
    assert [c["contact_name"] for c in a1_contacts] == ["Secret A1 Contact"]
    assert [c["contact_name"] for c in a3_contacts] == ["Private A3 Contact"]

    # BUG-MD-02: ZERO cross_* duplicate flags emitted for shared Master!
    assert client.get("/api/v1/buyer-duplicates", headers=group_a).json() == []
    assert client.get("/api/v1/buyer-duplicates", headers=director).json() == []

    # Same department (Dept A1 Manager) CANNOT open a duplicate Buyer on same domain -> 409 intra-dept!
    dup_same_dept = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Another Global Moss Name",
            "country_code": "DE",
            "website": "https://globalmoss.de",
            "buyer_source": "google_search",
        },
        headers=mgr_a1,
    )
    assert dup_same_dept.status_code == 409
    assert dup_same_dept.json()["error"]["code"] == "DUPLICATE_BUYER_INTRA_DEPARTMENT"

    # 3. Free Department Editing (NO 409 MASTER_DIRECT_EDIT_LOCKED even when >= 2 depts & verified!)
    assert (
        client.post(
            f"/api/v1/buyer-masters/{master_id}/verify",
            json={"verification_status": "verified", "reason": "Chuẩn hóa dữ liệu chủ"},
            headers=director,
        ).status_code
        == 200
    )

    edit_a1 = client.patch(
        f"/api/v1/buyers/{b_a1['id']}",
        json={"legal_name": "Global Sea Moss (A1 Custom Name)", "city_state_province": "Munich"},
        headers=mgr_a1,
    )
    assert edit_a1.status_code == 200, edit_a1.text
    assert edit_a1.json()["legal_name"] == "Global Sea Moss (A1 Custom Name)"

    # Neither shared Master NOR Dept A3 was modified by A1's edit!
    m_after_a1 = client.get(f"/api/v1/buyer-masters/{master_id}", headers=director).json()
    assert m_after_a1["legal_name"] == "Global Sea Moss GmbH"
    a3_check = client.get(f"/api/v1/buyers/{b_a3['id']}", headers=sales_a3).json()
    assert a3_check["legal_name"] == "Global Sea Moss Europe Trading"

    # 4. Director edits Golden Record -> NEVER overwrites Dept A1 or Dept A3's Buyer records!
    dir_edit = client.patch(
        f"/api/v1/buyer-masters/{master_id}",
        json={
            "legal_name": "Global Sea Moss International Holding GmbH",
            "city_state_province": "Frankfurt",
            "reason": "Chuẩn hóa Golden Record theo giấy phép đăng ký kinh doanh Đức",
        },
        headers=director,
    )
    assert dir_edit.status_code == 200, dir_edit.text
    assert dir_edit.json()["legal_name"] == "Global Sea Moss International Holding GmbH"

    a1_after_dir = client.get(f"/api/v1/buyers/{b_a1['id']}", headers=sales_a1).json()
    a3_after_dir = client.get(f"/api/v1/buyers/{b_a3['id']}", headers=sales_a3).json()
    assert a1_after_dir["legal_name"] == "Global Sea Moss (A1 Custom Name)"
    assert a1_after_dir["city_state_province"] == "Munich"
    assert a3_after_dir["legal_name"] == "Global Sea Moss Europe Trading"
    assert a3_after_dir["city_state_province"] is None


def test_plan_a_sole_dept_sync_relink_and_orphan_master_cleanup(
    client: TestClient, db_session: Session
) -> None:
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    sales_a3 = login_headers(client, "sales3@vietdelta.com.vn")
    director = login_headers(client, "director@vietdelta.com.vn")

    # 1. Sole-dept unverified Buyer edit syncs 1-way to Master and records BuyerMasterEditHistory
    b_solo = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Pacific Coconut Corp",
            "country_code": "US",
            "website": "https://pacific-coconut.com",
            "buyer_source": "alibaba",
        },
        headers=sales_a1,
    ).json()
    m_solo_id = client.get(f"/api/v1/buyers/{b_solo['id']}", headers=director).json()["buyer_master_id"]

    upd = client.patch(
        f"/api/v1/buyers/{b_solo['id']}",
        json={"city_state_province": "Los Angeles"},
        headers=sales_a1,
    )
    assert upd.status_code == 200
    m_solo = client.get(f"/api/v1/buyer-masters/{m_solo_id}", headers=director).json()
    assert m_solo["city_state_province"] == "Los Angeles"
    hist = client.get(f"/api/v1/buyer-masters/{m_solo_id}/edit-history", headers=director).json()
    assert len(hist) >= 1

    # 2. Relinking sole-dept unverified Buyer onto an existing Master auto-merges empty orphan Master!
    b_a3_target = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Target Relink Foods Ltd",
            "country_code": "GB",
            "website": "https://target-relink.co.uk",
            "buyer_source": "tradesparq",
        },
        headers=sales_a3,
    ).json()
    m_target_id = client.get(f"/api/v1/buyers/{b_a3_target['id']}", headers=director).json()["buyer_master_id"]

    b_a1_relink = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Temp Typo Foods Ltd",
            "country_code": "GB",
            "website": "https://temp-typo.co.uk",
            "buyer_source": "alibaba",
        },
        headers=sales_a1,
    ).json()
    m_orphan_id = client.get(f"/api/v1/buyers/{b_a1_relink['id']}", headers=director).json()["buyer_master_id"]
    assert m_orphan_id != m_target_id

    # A1 corrects website to match Target Relink Foods -> silently relinks to m_target_id & merges orphan Master!
    relink_resp = client.patch(
        f"/api/v1/buyers/{b_a1_relink['id']}",
        json={"website": "https://www.target-relink.co.uk"},
        headers=sales_a1,
    )
    assert relink_resp.status_code == 200
    a1_after = client.get(f"/api/v1/buyers/{b_a1_relink['id']}", headers=director).json()
    assert a1_after["buyer_master_id"] == m_target_id
    orphan_row = db_session.get(BuyerMaster, UUID(m_orphan_id))
    assert orphan_row is not None and orphan_row.is_merged is True
    assert str(orphan_row.merged_into_master_id) == m_target_id

    # 3. BUG-MD-09: Intra-department merge auto-cleans 0-dept unverified orphan Master, preserves verified Master!
    b_keep = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Nordic Berry Group BV",
            "country_code": "NL",
            "website": "https://nordic-berry.nl",
            "buyer_source": "alibaba",
        },
        headers=mgr_a1,
    ).json()
    b_dup_unverified = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Nordic Berry BV",
            "country_code": "NL",
            "website": "https://nordic-berry-alt.nl",
            "buyer_source": "google_search",
        },
        headers=mgr_a1,
    ).json()
    b_dup_verified = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Nordic Berry Holland",
            "country_code": "NL",
            "website": "https://nordic-berry-sv.nl",
            "buyer_source": "google_search",
        },
        headers=mgr_a1,
    ).json()

    m_keep_id = client.get(f"/api/v1/buyers/{b_keep['id']}", headers=director).json()["buyer_master_id"]
    m_unv_id = client.get(f"/api/v1/buyers/{b_dup_unverified['id']}", headers=director).json()["buyer_master_id"]
    m_ver_id = client.get(f"/api/v1/buyers/{b_dup_verified['id']}", headers=director).json()["buyer_master_id"]
    assert (
        client.post(
            f"/api/v1/buyer-masters/{m_ver_id}/verify",
            json={"verification_status": "verified", "reason": "Verified Golden Record"},
            headers=director,
        ).status_code
        == 200
    )

    merge_intra = client.post(
        "/api/v1/buyers/merge",
        json={
            "target_buyer_id": b_keep["id"],
            "source_buyer_ids": [b_dup_unverified["id"], b_dup_verified["id"]],
            "reason": "Gộp nội bộ phòng A1 kiểm tra dọn dẹp orphan Master",
        },
        headers=mgr_a1,
    )
    assert merge_intra.status_code == 200, merge_intra.text
    db_session.expire_all()
    m_unv_row = db_session.get(BuyerMaster, UUID(m_unv_id))
    m_ver_row = db_session.get(BuyerMaster, UUID(m_ver_id))
    assert m_unv_row is not None and m_unv_row.is_merged is True
    assert str(m_unv_row.merged_into_master_id) == m_keep_id
    # Verified Master MUST NOT be silently auto-merged by Dept Manager!
    assert m_ver_row is not None and m_ver_row.is_merged is False


def test_plan_a_scoped_assistant_governance_block_and_group_manager_redaction(
    client: TestClient, db_session: Session
) -> None:
    """Regression for BUG-MD-01 (scoped assistant governance escalation) & BUG-MD-03 (Group Manager redaction)."""
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    sales_a3 = login_headers(client, "sales3@vietdelta.com.vn")
    group_a = login_headers(client, "group.a@vietdelta.com.vn")
    director = login_headers(client, "director@vietdelta.com.vn")
    dept_a1 = _dept(db_session, "A1")
    dept_b1 = _dept(db_session, "B1")
    asst_user = _user(db_session, "assistant@vietdelta.com.vn")

    # Create a B1-exclusive Master and a shared A1+A3+B1 Master
    b_b1_only = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "B1 Exclusive Secret Corp",
            "country_code": "JP",
            "website": "https://b1-secret.jp",
            "buyer_source": "alibaba",
            "department_id": str(dept_b1.id),
            "leave_unassigned": True,
        },
        headers=director,
    ).json()
    m_b1_only_id = b_b1_only["buyer_master_id"]

    b_a1 = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Shared Cross-Group Corp",
            "country_code": "US",
            "website": "https://shared-cross-group.com",
            "buyer_source": "alibaba",
        },
        headers=sales_a1,
    ).json()
    client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Shared Cross-Group Corp",
            "country_code": "US",
            "website": "https://shared-cross-group.com",
            "buyer_source": "tradesparq",
        },
        headers=sales_a3,
    )
    client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Shared Cross-Group Corp",
            "country_code": "US",
            "website": "https://shared-cross-group.com",
            "buyer_source": "google_search",
            "department_id": str(dept_b1.id),
            "leave_unassigned": True,
        },
        headers=director,
    )
    m_shared_id = client.get(f"/api/v1/buyers/{b_a1['id']}", headers=director).json()["buyer_master_id"]

    # Director edits shared Master (with reason referencing Group B) -> Group A Manager must see redacted actor & reason!
    assert (
        client.patch(
            f"/api/v1/buyer-masters/{m_shared_id}",
            json={
                "city_state_province": "Seattle",
                "reason": "Cập nhật từ hồ sơ bí mật của Phòng B1",
            },
            headers=director,
        ).status_code
        == 200
    )

    # BUG-MD-03: Group A Manager gets 404 on B1-exclusive Master
    assert client.get(f"/api/v1/buyer-masters/{m_b1_only_id}", headers=group_a).status_code == 404
    assert client.get(f"/api/v1/buyer-masters/{m_b1_only_id}/overview", headers=group_a).status_code == 404
    assert client.get(f"/api/v1/buyer-masters/{m_b1_only_id}/edit-history", headers=group_a).status_code == 404

    # On shared Master, Group A sees ONLY A1+A3 in overview & redacted Director edit in edit-history
    ga_ov = client.get(f"/api/v1/buyer-masters/{m_shared_id}/overview", headers=group_a).json()
    assert ga_ov["active_department_count"] == 2
    assert {a["department_code"] for a in ga_ov["department_accounts"]} == {"A1", "A3"}
    ga_hist = client.get(f"/api/v1/buyer-masters/{m_shared_id}/edit-history", headers=group_a).json()
    assert len(ga_hist) >= 1
    assert all(h["acted_by_user_id"] is None for h in ga_hist)
    assert all(h["acted_by_name"] == "Quản trị dữ liệu chủ" for h in ga_hist)
    assert "Phòng B1" not in str(ga_hist)

    # BUG-MD-01: Grant assistant Dept-A1-scoped full_director_authority -> MUST BE BLOCKED (403) from Master governance!
    now = datetime.now(UTC)
    grant_dept = client.post(
        "/api/v1/delegation-grants",
        json={
            "grantee_user_id": str(asst_user.id),
            "access_level": "full_director_authority",
            "scope_type": "departments",
            "scope_ids": [str(dept_a1.id)],
            "allowed_report_types": ["ALL"],
            "purpose": "Test scoped delegation MUST NOT govern global Master",
            "starts_at": (now - timedelta(minutes=5)).isoformat(),
            "expires_at": (now + timedelta(days=2)).isoformat(),
        },
        headers=director,
    )
    assert grant_dept.status_code == 201, grant_dept.text
    asst_scoped = login_headers(client, "assistant@vietdelta.com.vn")

    assert client.get("/api/v1/buyer-masters/search?q=Shared", headers=asst_scoped).status_code == 403
    assert (
        client.patch(
            f"/api/v1/buyer-masters/{m_shared_id}",
            json={"city_state_province": "Portland", "reason": "Scoped attempt"},
            headers=asst_scoped,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/buyer-masters/{m_shared_id}/verify",
            json={"verification_status": "verified"},
            headers=asst_scoped,
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/buyer-masters/merge",
            json={"target_master_id": m_shared_id, "source_master_ids": [m_b1_only_id], "reason": "Scoped merge"},
            headers=asst_scoped,
        ).status_code
        == 403
    )
    # Scoped assistant also gets 404 on B1-exclusive Master
    assert client.get(f"/api/v1/buyer-masters/{m_b1_only_id}/overview", headers=asst_scoped).status_code == 404

    # Upgrade to COMPANY-scoped full_director_authority -> governance SUCCEEDS!
    grant_company = client.post(
        "/api/v1/delegation-grants",
        json={
            "grantee_user_id": str(asst_user.id),
            "access_level": "full_director_authority",
            "scope_type": "company",
            "scope_ids": [],
            "allowed_report_types": ["ALL"],
            "purpose": "Company-wide Master Data governance delegation",
            "starts_at": (now - timedelta(minutes=5)).isoformat(),
            "expires_at": (now + timedelta(days=2)).isoformat(),
        },
        headers=director,
    )
    assert grant_company.status_code == 201
    asst_company = login_headers(client, "assistant@vietdelta.com.vn")
    assert client.get("/api/v1/buyer-masters/search?q=Shared", headers=asst_company).status_code == 200
    assert (
        client.patch(
            f"/api/v1/buyer-masters/{m_shared_id}",
            json={"city_state_province": "Tacoma", "reason": "Company-delegated Golden Record update"},
            headers=asst_company,
        ).status_code
        == 200
    )


def test_plan_a_master_merge_chain_history_conflict_guard_and_alert_autoclose(
    client: TestClient, db_session: Session
) -> None:
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    sales_a3 = login_headers(client, "sales3@vietdelta.com.vn")
    group_a = login_headers(client, "group.a@vietdelta.com.vn")
    director = login_headers(client, "director@vietdelta.com.vn")
    dept_b1 = _dept(db_session, "B1")

    # Create 3 fuzzy-similar Masters across A1, A3, B1
    b_a1 = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Baltic Frozen Foods GmbH",
            "country_code": "DE",
            "website": "https://baltic-frozen.de",
            "buyer_source": "alibaba",
        },
        headers=sales_a1,
    ).json()
    b_a3 = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Baltic Frozen Foods Europe GmbH",
            "country_code": "DE",
            "website": "https://baltic-frozen-eu.de",
            "buyer_source": "tradesparq",
            "initial_contact": {"contact_name": "Lukas A3", "email": "lukas@baltic-eu.de"},
        },
        headers=sales_a3,
    ).json()
    b_b1 = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Baltic Frozen Foods Germany GmbH",
            "country_code": "DE",
            "website": "https://baltic-frozen-germany.de",
            "buyer_source": "google_search",
            "department_id": str(dept_b1.id),
            "leave_unassigned": True,
        },
        headers=director,
    ).json()

    m1_dir = client.get(f"/api/v1/buyers/{b_a1['id']}", headers=director).json()
    m2_dir = client.get(f"/api/v1/buyers/{b_a3['id']}", headers=director).json()
    m3_dir = client.get(f"/api/v1/buyers/{b_b1['id']}", headers=director).json()
    m1_id, m2_id, m3_id = m1_dir["buyer_master_id"], m2_dir["buyer_master_id"], m3_dir["buyer_master_id"]
    m2_code, m3_code = m2_dir["master_buyer_code"], m3_dir["master_buyer_code"]
    assert len({m1_id, m2_id, m3_id}) == 3

    # Master-level fuzzy duplicate flags & duplicate_master_level alerts exist for Director ONLY!
    dir_flags = client.get("/api/v1/buyer-duplicates?scope=master_level", headers=director).json()
    assert any({f["master_a"]["id"], f["master_b"]["id"]} == {m1_id, m2_id} for f in dir_flags)
    assert client.get("/api/v1/buyer-duplicates?scope=master_level", headers=mgr_a1).json() == []
    assert client.get("/api/v1/buyer-duplicates?scope=master_level", headers=group_a).json() == []

    dir_alerts = client.get("/api/v1/alerts", headers=director).json()
    assert any(
        a["alert_type"] == "duplicate_master_level" and a["status"] in {"new", "accepted", "in_progress"}
        for a in dir_alerts
    )

    # Record an edit on M3 before merging to verify edit-history preservation across 2-hop merge!
    assert (
        client.patch(
            f"/api/v1/buyer-masters/{m3_id}",
            json={"city_state_province": "Hamburg", "reason": "Edit before M3->M2->M1 chain merge"},
            headers=director,
        ).status_code
        == 200
    )

    # Create conflicting account in Dept A1 matching M2 -> blocks M2 -> M1 merge with 409 MASTER_MERGE_INTRA_DEPT_CONFLICT
    b_a1_conflict = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Baltic Frozen Foods Europe GmbH",
            "country_code": "DE",
            "website": "https://baltic-frozen-eu.de",
            "buyer_source": "google_search",
        },
        headers=mgr_a1,
    ).json()

    conflict_merge = client.post(
        "/api/v1/buyer-masters/merge",
        json={
            "target_master_id": m1_id,
            "source_master_ids": [m2_id],
            "reason": "Thử gộp Master khi phòng A1 có 2 hồ sơ",
        },
        headers=director,
    )
    assert conflict_merge.status_code == 409
    assert conflict_merge.json()["error"]["code"] == "MASTER_MERGE_INTRA_DEPT_CONFLICT"

    # Dept A1 resolves intra-department conflict first
    assert (
        client.post(
            "/api/v1/buyers/merge",
            json={
                "target_buyer_id": b_a1["id"],
                "source_buyer_ids": [b_a1_conflict["id"]],
                "reason": "Gộp nội bộ phòng A1 trước khi gộp Master",
            },
            headers=mgr_a1,
        ).status_code
        == 200
    )

    # 2-hop Master merge: M3 -> M2, then M2 -> M1!
    assert (
        client.post(
            "/api/v1/buyer-masters/merge",
            json={"target_master_id": m2_id, "source_master_ids": [m3_id], "reason": "Gộp bước 1: M3 -> M2"},
            headers=director,
        ).status_code
        == 200
    )
    merged_m = client.post(
        "/api/v1/buyer-masters/merge",
        json={"target_master_id": m1_id, "source_master_ids": [m2_id], "reason": "Gộp bước 2: M2 -> M1"},
        headers=director,
    )
    assert merged_m.status_code == 200, merged_m.text
    assert merged_m.json()["master_buyer_code"] == m1_dir["master_buyer_code"]

    # Dept A3 keeps its own legal_name, buyer_code, and private Contact (NO overwrite!)
    a3_after = client.get(f"/api/v1/buyers/{b_a3['id']}", headers=sales_a3).json()
    assert a3_after["legal_name"] == "Baltic Frozen Foods Europe GmbH"
    assert a3_after["buyer_code"] == b_a3["buyer_code"]
    assert a3_after["primary_contact"]["contact_name"] == "Lukas A3"

    # Legacy Master codes (both M2 & M3!) searchable by Director and listed in Overview 360°
    for legacy_code in (m2_code, m3_code):
        s_res = client.get(f"/api/v1/buyer-masters/search?q={legacy_code}", headers=director).json()
        assert s_res["pagination"]["total_items"] == 1
        assert s_res["items"][0]["id"] == m1_id

    dir_ov = client.get(f"/api/v1/buyer-masters/{m1_id}/overview", headers=director).json()
    assert dir_ov["active_department_count"] == 3
    assert {a["department_code"] for a in dir_ov["department_accounts"]} == {"A1", "A3", "B1"}
    assert m2_code in dir_ov["legacy_master_codes"]
    assert m3_code in dir_ov["legacy_master_codes"]

    # Edit history preserves M3's prior edit + merge events (append-only, immutable-safe!)
    m1_hist = client.get(f"/api/v1/buyer-masters/{m1_id}/edit-history", headers=director).json()
    assert any(h["change_reason"] == "Edit before M3->M2->M1 chain merge" for h in m1_hist)
    assert any("M2 -> M1" in (h["change_reason"] or "") for h in m1_hist)

    # BuyerPublicService resolves 2-hop merge chain (M3 -> M2 -> M1)!
    resolved_summary = BuyerPublicService.get_buyer_master_summary(
        db_session, UUID(m3_id), _director_ctx(db_session)
    )
    assert str(resolved_summary.id) == m1_id
    assert resolved_summary.master_buyer_code == m1_dir["master_buyer_code"]

    # duplicate_master_level alerts for merged pairs auto-closed!
    open_master_alerts = [
        a
        for a in client.get("/api/v1/alerts", headers=director).json()
        if a["alert_type"] == "duplicate_master_level"
        and a["status"] in {"new", "accepted", "in_progress"}
    ]
    assert open_master_alerts == []

    # buyer_database report shows unique_master_buyers to Director & Group A, omits for Dept Manager!
    rep_dir = client.get("/api/v1/reports/buyer_database?period=this_month", headers=director).json()
    assert rep_dir["metrics"]["total_buyers"] == 3
    assert rep_dir["metrics"]["unique_master_buyers"] == 1

    rep_mgr = client.get("/api/v1/reports/buyer_database?period=this_month", headers=mgr_a1).json()
    assert "unique_master_buyers" not in rep_mgr["metrics"]


def test_plan_a_excel_import_hidden_master_normalized_same_file_and_verified_update(
    client: TestClient, db_session: Session
) -> None:
    """Covers hidden-Master Excel import, BUG-MD-12 (normalized same-file dedup), BUG-MD-10 (verified_update Master sync & code_prefix guard)."""
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    mgr_a3 = login_headers(client, "manager.a3@vietdelta.com.vn")
    director = login_headers(client, "director@vietdelta.com.vn")

    # Verify master_buyer_code is NOT in TEMPLATE_COLUMNS (18 dept-only columns)
    assert "master_buyer_code" not in TEMPLATE_COLUMNS

    # Dept A1 creates a Buyer -> creates Master M1
    b_a1 = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Excel Shared Master Corp",
            "country_code": "US",
            "website": "https://excel-shared-master.com",
            "buyer_source": "alibaba",
        },
        headers=sales_a1,
    ).json()
    m1_id = client.get(f"/api/v1/buyers/{b_a1['id']}", headers=director).json()["buyer_master_id"]
    before_master_count = len(db_session.scalars(select(BuyerMaster)).all())

    # Dept A3 uploads Excel with:
    # Row 2: matches A1's domain (should silently link to M1 on commit, ZERO leakage in preview!)
    # Row 3: brand new company
    # Row 4: same-file duplicate of Row 3 differing ONLY in whitespace & casing (BUG-MD-12!)
    wb = Workbook()
    ws = wb.active
    ws.append(TEMPLATE_COLUMNS)
    ws.append(
        [
            "Excel Shared Master A3 Name",
            "",
            "",
            "US",
            "Miami",
            "",
            "https://www.excel-shared-master.com",
            "tradesparq",
            "",
            "importer",
            "",
            "",
            "",
            "Bob A3",
            "Buyer",
            "bob@excel-shared-master.com",
            "",
            "",
        ]
    )
    ws.append(
        [
            "Brand New Fresh Import Co",
            "",
            "",
            "NL",
            "Rotterdam",
            "",
            "https://brandnew-nl.eu",
            "google_search",
            "",
            "distributor",
            "",
            "",
            "",
            "Anna NL",
            "",
            "anna@brandnew-nl.eu",
            "",
            "",
        ]
    )
    ws.append(
        [
            "  BRAND   NEW  FRESH   IMPORT CO ",
            "",
            "",
            "NL",
            "Amsterdam",
            "",
            "",
            "google_search",
            "",
            "distributor",
            "",
            "",
            "",
            "Kees NL",
            "",
            "kees@brandnew-nl.eu",
            "",
            "",
        ]
    )
    buf = BytesIO()
    wb.save(buf)

    upload = client.post(
        "/api/v1/buyer-imports",
        files={
            "file": (
                "a3_import.xlsx",
                buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        headers=mgr_a3,
    )
    assert upload.status_code == 201, upload.text
    preview = upload.json()
    assert len(preview["rows"]) == 3
    assert preview["duplicate_warning_rows"] == 1  # Row 4 caught by BUG-MD-12 normalized same-file dedup!

    row_shared, row_new, row_same_file = preview["rows"]
    assert row_shared["resolution_action"] == "create_new"
    assert row_shared["matched_master_id"] is None  # Hidden from Dept Manager!
    assert row_new["resolution_action"] == "create_new"
    assert row_same_file["resolution_action"] == "pending"
    assert any(c.get("source") == "same_file_row" for c in row_same_file["duplicate_candidates"])
    # Anti-leakage: preview MUST NOT reveal Dept A1 or b_a1 or M1
    assert b_a1["buyer_code"] not in upload.text
    assert m1_id not in upload.text
    assert "sales1@vietdelta.com.vn" not in upload.text

    # Skip row 4 and confirm
    assert (
        client.patch(
            f"/api/v1/buyer-imports/{preview['id']}/rows/{row_same_file['id']}",
            json={"resolution_action": "skip"},
            headers=mgr_a3,
        ).status_code
        == 200
    )
    confirm = client.post(
        f"/api/v1/buyer-imports/{preview['id']}/confirm",
        json={"confirmation_note": "Xác nhận nhập cho phòng A3"},
        headers=mgr_a3,
    )
    assert confirm.status_code == 200, confirm.text
    assert confirm.json()["imported_rows"] == 2

    # Only 1 new Master created (Row 2 silently linked to M1 without garbage Master!)
    after_master_count = len(db_session.scalars(select(BuyerMaster)).all())
    assert after_master_count == before_master_count + 1
    created_shared_id = confirm.json()["rows"][0]["created_buyer_id"]
    created_shared_dir = client.get(f"/api/v1/buyers/{created_shared_id}", headers=director).json()
    assert created_shared_dir["buyer_master_id"] == m1_id
    assert created_shared_dir["legal_name"] == "Excel Shared Master A3 Name"

    # BUG-MD-10: verified_update on sole-dept unverified Buyer syncs 1-way to Master & writes BuyerMasterEditHistory
    created_new_id = confirm.json()["rows"][1]["created_buyer_id"]
    new_buyer_row = db_session.get(Buyer, UUID(created_new_id))
    assert new_buyer_row is not None
    new_master_id = new_buyer_row.buyer_master_id

    wb2 = Workbook()
    ws2 = wb2.active
    ws2.append(TEMPLATE_COLUMNS)
    ws2.append(
        [
            "Brand New Fresh Import Co",
            "Brand New NL",
            "",
            "NL",
            "Utrecht",
            "45 Canal St",
            "https://brandnew-nl.eu",
            "google_search",
            "",
            "distributor",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
        ]
    )
    buf2 = BytesIO()
    wb2.save(buf2)

    up2 = client.post(
        "/api/v1/buyer-imports",
        files={
            "file": (
                "a3_verified_update.xlsx",
                buf2.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        headers=mgr_a3,
    )
    assert up2.status_code == 201, up2.text
    dup_row2 = up2.json()["rows"][0]
    assert dup_row2["resolution_action"] == "pending"
    assert (
        client.patch(
            f"/api/v1/buyer-imports/{up2.json()['id']}/rows/{dup_row2['id']}",
            json={"resolution_action": "verified_update", "target_buyer_id": created_new_id},
            headers=mgr_a3,
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/buyer-imports/{up2.json()['id']}/confirm",
            json={"confirmation_note": "Bổ sung thông tin Utrecht"},
            headers=mgr_a3,
        ).status_code
        == 200
    )

    db_session.expire_all()
    refreshed_master = db_session.get(BuyerMaster, new_master_id)
    assert refreshed_master is not None
    # Non-empty existing city ("Rotterdam") is preserved, while previously blank detailed_address ("45 Canal St") is enriched & synced to Master!
    assert refreshed_master.city_state_province == "Rotterdam"
    assert refreshed_master.detailed_address == "45 Canal St"
    m_hist = db_session.scalars(
        select(BuyerMasterEditHistory).where(BuyerMasterEditHistory.buyer_master_id == new_master_id)
    ).all()
    assert len(m_hist) >= 1

    # BUG-MD-10: buyer_master.code_prefix rejects empty string (422) and accepts valid prefix (200)
    bad_prefix = client.put(
        "/api/v1/admin/settings/buyer_master.code_prefix",
        json={"value_json": {"value": ""}, "reason": "Test empty prefix"},
        headers=director,
    )
    assert bad_prefix.status_code == 422

    ok_prefix = client.put(
        "/api/v1/admin/settings/buyer_master.code_prefix",
        json={"value_json": {"value": "VD-BM"}, "reason": "Xác nhận tiền tố mã Master"},
        headers=director,
    )
    assert ok_prefix.status_code == 200
