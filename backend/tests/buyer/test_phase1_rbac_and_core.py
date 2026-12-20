from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.shared.models import Department, ProductGroup, User
from tests.conftest import login_headers


def _get_dept(db: Session, code: str) -> Department:
    dept = db.scalar(select(Department).where(Department.code == code))
    assert dept is not None
    return dept


def test_buyer_creation_validation_code_immutability_and_contacts(
    client: TestClient, db_session: Session
) -> None:
    sales_headers = login_headers(client, "sales1@vietdelta.com.vn")

    # 1. Validation: missing all 3 company name fields -> 422
    bad_name = client.post(
        "/api/v1/buyers",
        json={"country_code": "DE", "buyer_source": "alibaba"},
        headers=sales_headers,
    )
    assert bad_name.status_code == 422

    # 2. Validation: source=other without detail -> 422
    bad_source = client.post(
        "/api/v1/buyers",
        json={"legal_name": "Test GmbH", "country_code": "DE", "buyer_source": "other"},
        headers=sales_headers,
    )
    assert bad_source.status_code == 422

    # 3. Validation: buyer_type=other without detail -> 422
    bad_type = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Test GmbH",
            "country_code": "DE",
            "buyer_source": "alibaba",
            "buyer_type": "other",
        },
        headers=sales_headers,
    )
    assert bad_type.status_code == 422

    # 4. Valid creation with multiple Product Interests & initial Contact
    pgs = db_session.scalars(select(ProductGroup)).all()
    pg_ids = [str(pgs[0].id), str(pgs[1].id)]

    resp = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "ABC Foods GmbH",
            "trading_name": "ABC Fresh",
            "abbreviated_name": "ABC",
            "country_code": "DE",
            "website": "https://www.ABC-Foods.de/en",
            "buyer_source": "alibaba",
            "buyer_type": "importer",
            "product_group_ids": pg_ids,
            "initial_contact": {
                "contact_name": "Hans Mueller",
                "job_title": "Purchasing Manager",
                "email": "Hans.Mueller@abc-foods.de",
                "phone": "+49 40 123456",
                "whatsapp": "+49170123456",
            },
        },
        headers=sales_headers,
    )
    assert resp.status_code == 201, resp.text
    buyer = resp.json()
    assert buyer["buyer_code"] == "VD-B000001"
    assert buyer["market_region_name"] == "Châu Âu"
    assert buyer["normalized_domain"] == "abc-foods.de"
    assert buyer["potential_level"] is None  # Never auto-ranked A for Alibaba
    assert buyer["status"] == "newly_recorded"
    assert len(buyer["product_interests"]) == 2
    assert buyer["primary_contact"]["contact_name"] == "Hans Mueller"
    assert buyer["primary_contact"]["is_primary"] is True

    buyer_id = buyer["id"]

    # 5. Update country DE -> US auto-updates Market/Region to North America; buyer_code stays immutable
    upd = client.patch(
        f"/api/v1/buyers/{buyer_id}",
        json={"country_code": "US", "trading_name": "ABC America"},
        headers=sales_headers,
    )
    assert upd.status_code == 200
    assert upd.json()["buyer_code"] == "VD-B000001"
    assert upd.json()["market_region_name"] == "Bắc Mỹ"
    assert upd.json()["display_name"] == "ABC America"

    # 6. Hard-delete Buyer endpoint MUST NOT exist (405 Method Not Allowed)
    del_resp = client.delete(f"/api/v1/buyers/{buyer_id}", headers=sales_headers)
    assert del_resp.status_code == 405

    # 7. Add second Contact and switch Primary Contact -> old contact preserved + history logged
    c2_resp = client.post(
        f"/api/v1/buyers/{buyer_id}/contacts",
        json={
            "contact_name": "Anna Schmidt",
            "job_title": "Head of Procurement",
            "email": "anna@abc-foods.de",
            "is_primary": False,
        },
        headers=sales_headers,
    )
    assert c2_resp.status_code == 201
    c2_id = c2_resp.json()["id"]

    sw_resp = client.post(
        f"/api/v1/buyers/{buyer_id}/contacts/{c2_id}/set-primary",
        json={"reason": "Anna phụ trách trực tiếp đơn hàng mới"},
        headers=sales_headers,
    )
    assert sw_resp.status_code == 200
    assert sw_resp.json()["is_primary"] is True

    contacts = client.get(f"/api/v1/buyers/{buyer_id}/contacts", headers=sales_headers).json()
    assert len(contacts) == 2
    assert all(c["is_active"] is True for c in contacts)  # Old contact preserved
    assert sum(1 for c in contacts if c["is_primary"]) == 1

    history = client.get(
        f"/api/v1/buyers/{buyer_id}/primary-contact-history", headers=sales_headers
    ).json()
    assert len(history) == 2


def test_cross_department_duplicate_allowed_and_strict_rbac_isolation(
    client: TestClient, db_session: Session
) -> None:
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    sales_a3 = login_headers(client, "sales3@vietdelta.com.vn")
    mgr_a3 = login_headers(client, "manager.a3@vietdelta.com.vn")
    group_a = login_headers(client, "group.a@vietdelta.com.vn")
    director = login_headers(client, "director@vietdelta.com.vn")
    assistant = login_headers(client, "assistant@vietdelta.com.vn")
    it_admin = login_headers(client, "it.admin@vietdelta.com.vn")

    # Dept A1 and Dept A3 freely create independent Buyers on the same company in 1 step (Plan A);
    # backend silently links both to the same hidden Tier 1 Master (visible to Director, hidden from Sales Reps).
    payload = {
        "legal_name": "Nordic Seafood Import GmbH",
        "country_code": "DE",
        "website": "https://nordic-seafood.de",
        "buyer_source": "tradesparq",
    }
    b_a1 = client.post("/api/v1/buyers", json=payload, headers=sales_a1)
    assert b_a1.status_code == 201
    b_a3 = client.post("/api/v1/buyers", json=payload, headers=sales_a3)
    assert b_a3.status_code == 201
    assert b_a1.json()["buyer_master_id"] is None
    assert b_a3.json()["buyer_master_id"] is None
    b_a1_dir = client.get(f"/api/v1/buyers/{b_a1.json()['id']}", headers=director).json()
    b_a3_dir = client.get(f"/api/v1/buyers/{b_a3.json()['id']}", headers=director).json()
    assert b_a1_dir["buyer_master_id"] == b_a3_dir["buyer_master_id"]
    assert b_a1.json()["buyer_code"] != b_a3.json()["buyer_code"]
    assert b_a1.json()["department_code"] == "A1"
    assert b_a3.json()["department_code"] == "A3"

    # Dept A1 manager creates an unassigned Buyer in A1 -> sales_a1 must NOT see it
    b_a1_unassigned = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Unassigned Berlin Buyer",
            "country_code": "DE",
            "buyer_source": "company_importer_list",
            "leave_unassigned": True,
        },
        headers=mgr_a1,
    )
    assert b_a1_unassigned.status_code == 201
    assert b_a1_unassigned.json()["assignment_status"] == "unassigned"

    # Sales A1 sees ONLY their own Buyer (not A3, not A1 unassigned)
    s1_list = client.get("/api/v1/buyers", headers=sales_a1).json()
    assert s1_list["pagination"]["total_items"] == 1
    assert s1_list["items"][0]["id"] == b_a1.json()["id"]

    # Direct access to A3 buyer by Sales A1 or Manager A1 returns 404 (no leakage)
    assert client.get(f"/api/v1/buyers/{b_a3.json()['id']}", headers=sales_a1).status_code == 404
    assert client.get(f"/api/v1/buyers/{b_a3.json()['id']}", headers=mgr_a1).status_code == 404

    # Manager A1 sees both A1 buyers (assigned + unassigned), not A3
    m1_list = client.get("/api/v1/buyers", headers=mgr_a1).json()
    assert m1_list["pagination"]["total_items"] == 2

    # Manager A3 sees only A3 buyer
    m3_list = client.get("/api/v1/buyers", headers=mgr_a3).json()
    assert m3_list["pagination"]["total_items"] == 1

    # Group A manager sees all 3 buyers across A1 and A3
    ga_list = client.get("/api/v1/buyers?q=nordic", headers=group_a).json()
    assert ga_list["pagination"]["total_items"] == 2

    # Director creates a Buyer in Group B (B1) -> Group A must NOT see it, Director sees all 4
    dept_b1 = _get_dept(db_session, "B1")
    b_b1 = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Tokyo Coconut Trading",
            "country_code": "JP",
            "buyer_source": "trade_fair_exhibition",
            "department_id": str(dept_b1.id),
            "leave_unassigned": True,
        },
        headers=director,
    )
    assert b_b1.status_code == 201
    assert client.get("/api/v1/buyers", headers=group_a).json()["pagination"]["total_items"] == 3
    assert client.get("/api/v1/buyers", headers=director).json()["pagination"]["total_items"] == 4

    # IT Admin cannot access or create business Buyer records
    assert client.get("/api/v1/buyers", headers=it_admin).status_code == 403
    assert client.post("/api/v1/buyers", json=payload, headers=it_admin).status_code == 403

    # Director Assistant blocked by default, enabled when Director grants read_only for B1 only
    assert client.get("/api/v1/buyers", headers=assistant).status_code == 403
    asst_user = db_session.scalar(select(User).where(User.email == "assistant@vietdelta.com.vn"))
    assert asst_user is not None

    now = datetime.now(UTC)
    grant = client.post(
        "/api/v1/delegation-grants",
        json={
            "grantee_user_id": str(asst_user.id),
            "access_level": "read_only",
            "scope_type": "departments",
            "scope_ids": [str(dept_b1.id)],
            "allowed_report_types": ["buyer_database"],
            "purpose": "Tổng hợp danh sách Buyer phòng B1 báo cáo Giám đốc",
            "starts_at": (now - timedelta(minutes=1)).isoformat(),
            "expires_at": (now + timedelta(hours=1)).isoformat(),
        },
        headers=director,
    )
    assert grant.status_code == 201

    asst_list = client.get("/api/v1/buyers", headers=assistant).json()
    assert asst_list["pagination"]["total_items"] == 1
    assert asst_list["items"][0]["department_code"] == "B1"
    # Read-only delegation cannot create or mutate Buyers
    assert client.post("/api/v1/buyers", json=payload, headers=assistant).status_code == 403
