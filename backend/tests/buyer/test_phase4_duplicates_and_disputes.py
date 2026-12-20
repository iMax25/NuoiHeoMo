from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.shared.models import Department
from tests.conftest import login_headers


def _get_dept(db: Session, code: str) -> Department:
    dept = db.scalar(select(Department).where(Department.code == code))
    assert dept is not None
    return dept


def test_intra_department_duplicate_detection_and_merge_preserves_history(
    client: TestClient,
) -> None:
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    sales_a3 = login_headers(client, "sales3@vietdelta.com.vn")
    group_a = login_headers(client, "group.a@vietdelta.com.vn")

    # 1. Create Buyer b1 inside Dept A1
    b1 = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Hamburg Frozen Import GmbH",
            "country_code": "DE",
            "website": "https://hamburg-frozen.de",
            "buyer_source": "alibaba",
            "initial_contact": {"contact_name": "Peter Klein", "email": "peter@hamburg-frozen.de"},
        },
        headers=sales_a1,
    ).json()

    # 2. Definite intra-department duplicate (same domain or exact normalized name + country) MUST be blocked (409)
    dup_definite = client.post(
        "/api/v1/buyers",
        json={
            "trading_name": "Hamburg Frozen Import",
            "country_code": "DE",
            "website": "www.hamburg-frozen.de",
            "buyer_source": "google_search",
            "initial_contact": {"contact_name": "Maria Braun", "email": "maria@hamburg-frozen.de"},
        },
        headers=mgr_a1,
    )
    assert dup_definite.status_code == 409
    assert dup_definite.json()["error"]["code"] == "DUPLICATE_BUYER_INTRA_DEPARTMENT"

    # 3. Possible intra-department duplicate (fuzzy similar name + same country, distinct domain/email) is allowed with warning flag
    b2_resp = client.post(
        "/api/v1/buyers",
        json={
            "trading_name": "Hamburg Frozen Imports Europe",
            "country_code": "DE",
            "website": "https://hf-imports-eu.de",
            "buyer_source": "google_search",
            "initial_contact": {"contact_name": "Maria Braun", "email": "maria@hf-imports-eu.de"},
        },
        headers=mgr_a1,
    )
    assert b2_resp.status_code == 201, b2_resp.text
    b2 = b2_resp.json()

    # Log an activity on b2 before merge so we verify zero data loss
    assert (
        client.post(
            f"/api/v1/buyers/{b2['id']}/activities",
            json={
                "interaction_type": "whatsapp",
                "interaction_quality": "substantive",
                "summary": "Maria xác nhận nhu cầu 1 cont Frozen Food",
            },
            headers=mgr_a1,
        ).status_code
        == 201
    )

    # Sales rep cannot view duplicate flags or merge
    assert client.get("/api/v1/buyer-duplicates", headers=sales_a1).status_code == 403
    assert (
        client.post(
            "/api/v1/buyers/merge",
            json={"target_buyer_id": b1["id"], "source_buyer_ids": [b2["id"]], "reason": "Thử gộp"},
            headers=sales_a1,
        ).status_code
        == 403
    )

    # Group manager cannot merge intra-department Buyers
    assert (
        client.post(
            "/api/v1/buyers/merge",
            json={"target_buyer_id": b1["id"], "source_buyer_ids": [b2["id"]], "reason": "GM thử gộp"},
            headers=group_a,
        ).status_code
        == 403
    )

    # Dept A1 Manager sees the possible intra-department duplicate flag
    flags_a1 = client.get("/api/v1/buyer-duplicates", headers=mgr_a1).json()
    assert len(flags_a1) == 1
    assert flags_a1[0]["scope"] == "intra_department"
    assert flags_a1[0]["match_level"] == "possible"

    # Dept A3 creates Buyer for same company (silently linked to same Master) -> Dept A1 Manager MUST NOT be able to merge A3's Buyer!
    b_a3 = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": b1["legal_name"],
            "country_code": b1["country_code"],
            "website": b1["website"],
            "buyer_source": "tradesparq",
        },
        headers=sales_a3,
    ).json()
    assert (
        client.post(
            "/api/v1/buyers/merge",
            json={"target_buyer_id": b1["id"], "source_buyer_ids": [b_a3["id"]], "reason": "Thử gộp liên phòng"},
            headers=mgr_a1,
        ).status_code
        == 403
    )

    # Dept A1 Manager merges b2 -> b1 cleanly
    merged = client.post(
        "/api/v1/buyers/merge",
        json={
            "target_buyer_id": b1["id"],
            "source_buyer_ids": [b2["id"]],
            "reason": "Trưởng phòng A1 xác minh trùng domain và hợp nhất vào hồ sơ chính",
        },
        headers=mgr_a1,
    )
    assert merged.status_code == 200, merged.text
    assert merged.json()["buyer_code"] == b1["buyer_code"]

    # Both Contacts preserved (only 1 Primary Contact active) and Activity preserved!
    contacts = client.get(f"/api/v1/buyers/{b1['id']}/contacts", headers=mgr_a1).json()
    assert len(contacts) == 2
    assert sum(1 for c in contacts if c["is_primary"]) == 1

    acts = client.get(f"/api/v1/buyers/{b1['id']}/activities", headers=mgr_a1).json()
    assert len(acts) == 1
    assert "Maria" in acts[0]["summary"]

    # Legacy buyer_code of b2 is preserved and searchable to find canonical b1!
    search_legacy = client.get(f"/api/v1/buyers?q={b2['buyer_code']}", headers=mgr_a1).json()
    assert search_legacy["pagination"]["total_items"] == 1
    assert search_legacy["items"][0]["id"] == b1["id"]


def test_cross_department_monitoring_and_evidence_based_dispute_resolution(
    client: TestClient, db_session: Session
) -> None:
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    sales_a3 = login_headers(client, "sales3@vietdelta.com.vn")
    mgr_a3 = login_headers(client, "manager.a3@vietdelta.com.vn")
    group_a = login_headers(client, "group.a@vietdelta.com.vn")
    director = login_headers(client, "director@vietdelta.com.vn")

    dept_b1 = _get_dept(db_session, "B1")

    # 3 departments across Group A (A1, A3) and Group B (B1) exploit the same Master Buyer independently
    b_a1 = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Euro Coconut Trade GmbH",
            "country_code": "DE",
            "website": "https://eurococonut.de",
            "buyer_source": "alibaba",
            "initial_contact": {"contact_name": "Stefan A1", "email": "stefan@eurococonut.de"},
        },
        headers=sales_a1,
    ).json()
    # Dept A3 & Dept B1 freely create independent Buyers on same company -> silently link to same hidden Master (Plan A)
    b_a3 = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Euro Coconut Trade GmbH",
            "country_code": "DE",
            "website": "https://eurococonut.de",
            "buyer_source": "tradesparq",
            "initial_contact": {"contact_name": "Stefan A3", "email": "info@eurococonut.de"},
        },
        headers=sales_a3,
    ).json()
    b_b1 = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Euro Coconut Trade GmbH",
            "country_code": "DE",
            "website": "https://eurococonut.de",
            "buyer_source": "google_search",
            "department_id": str(dept_b1.id),
            "leave_unassigned": True,
        },
        headers=director,
    ).json()

    # Dept managers see ZERO cross-department duplicate flags (strict isolation!)
    assert client.get("/api/v1/buyer-duplicates", headers=mgr_a1).json() == []
    assert client.get("/api/v1/buyer-duplicates", headers=mgr_a3).json() == []

    # Plan A (BUG-MD-02): Multi-department overlap is observed cleanly via /buyer-masters/multi-department
    # (NO noisy cross_* duplicate flags on /buyer-duplicates!)
    assert client.get("/api/v1/buyer-duplicates", headers=group_a).json() == []
    assert client.get("/api/v1/buyer-duplicates", headers=director).json() == []

    ga_multi = client.get("/api/v1/buyer-masters/multi-department", headers=group_a).json()
    assert ga_multi["pagination"]["total_items"] == 1
    assert ga_multi["items"][0]["active_department_count"] == 2
    assert {a["department_code"] for a in ga_multi["items"][0]["department_accounts"]} == {"A1", "A3"}

    dir_multi = client.get("/api/v1/buyer-masters/multi-department", headers=director).json()
    assert dir_multi["pagination"]["total_items"] == 1
    assert dir_multi["items"][0]["active_department_count"] == 3
    assert {a["department_code"] for a in dir_multi["items"][0]["department_accounts"]} == {"A1", "A3", "B1"}

    # SA-14 / SA-24: No CRM dispute workflow — /api/v1/buyer-disputes endpoints are removed (404)
    assert (
        client.post(
            "/api/v1/buyer-disputes",
            json={"buyer_ids": [b_a1["id"], b_a3["id"]], "opening_note": "Phát sinh tranh chấp A1 vs A3"},
            headers=group_a,
        ).status_code
        == 404
    )
    assert client.get("/api/v1/buyer-disputes", headers=director).status_code == 404

    # Both departments keep operating independently with their own Contacts and Buyer Codes
    a1_after = client.get(f"/api/v1/buyers/{b_a1['id']}", headers=mgr_a1).json()
    a3_after = client.get(f"/api/v1/buyers/{b_a3['id']}", headers=mgr_a3).json()
    assert a1_after["status"] == "newly_recorded"
    assert a3_after["status"] == "newly_recorded"
    assert a3_after["primary_contact"]["contact_name"] == "Stefan A3"
    assert a1_after["primary_contact"]["contact_name"] == "Stefan A1"
    assert a1_after["buyer_code"] != a3_after["buyer_code"]
    assert b_b1["buyer_code"] not in {a1_after["buyer_code"], a3_after["buyer_code"]}
