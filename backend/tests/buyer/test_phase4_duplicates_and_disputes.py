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

    # Create two duplicate Buyers inside Dept A1 with separate Contacts & Activities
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
    b2 = client.post(
        "/api/v1/buyers",
        json={
            "trading_name": "Hamburg Frozen Import",
            "country_code": "DE",
            "website": "www.hamburg-frozen.de",
            "buyer_source": "google_search",
            "initial_contact": {"contact_name": "Maria Braun", "email": "maria@hamburg-frozen.de"},
        },
        headers=mgr_a1,
    ).json()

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

    # Dept A1 Manager sees the definite intra-department duplicate flag
    flags_a1 = client.get("/api/v1/buyer-duplicates", headers=mgr_a1).json()
    assert len(flags_a1) == 1
    assert flags_a1[0]["scope"] == "intra_department"
    assert flags_a1[0]["match_level"] == "definite"

    # Dept A3 creates same Buyer -> Dept A1 Manager MUST NOT be able to merge A3's Buyer!
    b_a3 = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Hamburg Frozen Import GmbH",
            "country_code": "DE",
            "website": "https://hamburg-frozen.de",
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

    # 3 departments across Group A (A1, A3) and Group B (B1) create the same Buyer independently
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

    # Group A Manager sees ONLY the same-group cross-department flag (A1 <-> A3), NOT Group B (B1)
    ga_flags = client.get("/api/v1/buyer-duplicates", headers=group_a).json()
    assert len(ga_flags) == 1
    assert ga_flags[0]["scope"] == "cross_department_same_group"
    assert ga_flags[0]["status"] == "monitoring"

    # Director sees ALL 3 cross-department flags (A1-A3, A1-B1, A3-B1)
    dir_flags = client.get("/api/v1/buyer-duplicates", headers=director).json()
    assert len(dir_flags) == 3

    # 1. Same-group dispute (A1 vs A3) supervised by Group A Manager
    dispute_resp = client.post(
        "/api/v1/buyer-disputes",
        json={"buyer_ids": [b_a1["id"], b_a3["id"]], "opening_note": "Phát sinh tranh chấp A1 vs A3"},
        headers=group_a,
    )
    assert dispute_resp.status_code == 201
    dispute = dispute_resp.json()
    dispute_id = dispute["id"]
    assert dispute["scope"] == "same_group"
    assert dispute["supervisor_role"] == "group_manager"

    # Manager A1 viewing dispute sees A3's Buyer details REDACTED
    m1_view = client.get(f"/api/v1/buyer-disputes/{dispute_id}", headers=mgr_a1).json()
    assert any(p["buyer_code"] == "REDACTED" for p in m1_view["parties"])

    # Cannot resolve WITHOUT concrete evidence for the winning Buyer (Rule III.4)
    no_ev_resolve = client.post(
        f"/api/v1/buyer-disputes/{dispute_id}/resolve",
        json={
            "winning_buyer_id": b_a1["id"],
            "resolution_reason": "Phân bổ thử không có bằng chứng đi kèm",
        },
        headers=group_a,
    )
    assert no_ev_resolve.status_code == 422
    assert no_ev_resolve.json()["error"]["code"] == "DISPUTE_EVIDENCE_REQUIRED_FOR_WINNER"

    # Manager A1 cannot submit evidence on behalf of A3
    assert (
        client.post(
            f"/api/v1/buyer-disputes/{dispute_id}/evidences",
            json={
                "buyer_id": b_a3["id"],
                "evidence_type": "email_reply",
                "description": "Thử nộp thay phòng A3",
            },
            headers=mgr_a1,
        ).status_code
        == 403
    )

    # Manager A1 submits concrete RFQ & order confirmation evidence for A1
    assert (
        client.post(
            f"/api/v1/buyer-disputes/{dispute_id}/evidences",
            json={
                "buyer_id": b_a1["id"],
                "evidence_type": "order_confirmation",
                "description": "Phòng A1 đã đàm phán báo giá và chốt xác nhận đơn hàng thử 20ft FCL ngày 14/12",
            },
            headers=mgr_a1,
        ).status_code
        == 201
    )

    # Group A Manager resolves in favor of A1 -> A3 automatically moves to 'stopped' keeping independent history!
    resolved = client.post(
        f"/api/v1/buyer-disputes/{dispute_id}/resolve",
        json={
            "winning_buyer_id": b_a1["id"],
            "resolution_reason": "Phòng A1 có bằng chứng đàm phán và chốt xác nhận đơn hàng trước theo nguyên tắc mục 3.4.",
        },
        headers=group_a,
    )
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "resolved"

    # Verify A1 remains active, A3 is auto-stopped with status history, and A3 keeps its own independent Contact!
    a1_after = client.get(f"/api/v1/buyers/{b_a1['id']}", headers=mgr_a1).json()
    a3_after = client.get(f"/api/v1/buyers/{b_a3['id']}", headers=mgr_a3).json()
    assert a1_after["status"] == "newly_recorded"
    assert a3_after["status"] == "stopped"
    assert a3_after["primary_contact"]["contact_name"] == "Stefan A3"
    assert a1_after["primary_contact"]["contact_name"] == "Stefan A1"

    a3_status_hist = client.get(f"/api/v1/buyers/{b_a3['id']}/status-history", headers=mgr_a3).json()
    assert len(a3_status_hist) == 1
    assert a3_status_hist[0]["to_value"] == "stopped"
    assert dispute["dispute_code"] in a3_status_hist[0]["reason"]

    # 2. Cross-group dispute (A1 vs B1): Group A Manager forbidden (403); Director handles it
    assert (
        client.post(
            "/api/v1/buyer-disputes",
            json={"buyer_ids": [b_a1["id"], b_b1["id"]]},
            headers=group_a,
        ).status_code
        == 403
    )
    cg_dispute = client.post(
        "/api/v1/buyer-disputes",
        json={"buyer_ids": [b_a1["id"], b_b1["id"]], "opening_note": "Tranh chấp liên nhóm A1 vs B1"},
        headers=director,
    )
    assert cg_dispute.status_code == 201
    assert cg_dispute.json()["scope"] == "cross_group"
    assert cg_dispute.json()["supervisor_role"] == "director"
