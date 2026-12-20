from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.shared.models import Department, User
from tests.conftest import login_headers


def _get_dept(db: Session, code: str) -> Department:
    dept = db.scalar(select(Department).where(Department.code == code))
    assert dept is not None
    return dept


def test_assignment_reassignment_revoke_and_group_manager_boundaries(
    client: TestClient, db_session: Session
) -> None:
    it_headers = login_headers(client, "it.admin@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    group_a = login_headers(client, "group.a@vietdelta.com.vn")

    dept_a1 = _get_dept(db_session, "A1")
    sales1_user = db_session.scalar(select(User).where(User.email == "sales1@vietdelta.com.vn"))
    mgr_a1_user = db_session.scalar(select(User).where(User.email == "manager.a1@vietdelta.com.vn"))
    sales3_user = db_session.scalar(select(User).where(User.email == "sales3@vietdelta.com.vn"))
    assert sales1_user and mgr_a1_user and sales3_user

    # Create a second salesperson in Dept A1
    sales1b_resp = client.post(
        "/api/v1/users",
        json={
            "email": "sales1b@vietdelta.com.vn",
            "full_name": "Nhân viên Kinh doanh A1-02",
            "role": "sales_rep",
            "department_id": str(dept_a1.id),
            "password": "VietDelta@2026",
        },
        headers=it_headers,
    )
    assert sales1b_resp.status_code == 201
    sales1b_id = sales1b_resp.json()["id"]

    # 1. Group Manager creates Buyer: forbidden to directly assign to a department's sales_rep
    bad_gm_create = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "GM Direct Sales Attempt",
            "country_code": "US",
            "buyer_source": "google_search",
            "department_id": str(dept_a1.id),
            "owner_user_id": str(sales1_user.id),
        },
        headers=group_a,
    )
    assert bad_gm_create.status_code == 403

    # Group Manager CAN create and assign to Dept Manager of A1 (or leave unassigned)
    ok_gm_create = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "GM Delegated To A1",
            "country_code": "US",
            "buyer_source": "google_search",
            "department_id": str(dept_a1.id),
            "owner_user_id": str(mgr_a1_user.id),
        },
        headers=group_a,
    )
    assert ok_gm_create.status_code == 201

    # 2. Dept Manager creates unassigned Buyer in A1
    unassigned = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "A1 Pool Buyer",
            "country_code": "GB",
            "buyer_source": "importer_website",
            "leave_unassigned": True,
        },
        headers=mgr_a1,
    ).json()
    buyer_id = unassigned["id"]

    # Sales rep CANNOT self-assign (gets 404 because unassigned buyer isn't visible, or 403)
    assert (
        client.post(
            f"/api/v1/buyers/{buyer_id}/assign",
            json={"owner_user_id": str(sales1_user.id)},
            headers=sales_a1,
        ).status_code
        in {403, 404}
    )

    # Group Manager CANNOT reassign inside a department (Rule IV.3 & XXIV.3)
    assert (
        client.post(
            f"/api/v1/buyers/{buyer_id}/assign",
            json={"owner_user_id": str(sales1_user.id)},
            headers=group_a,
        ).status_code
        == 403
    )

    # Dept Manager assigns to sales1
    assigned = client.post(
        f"/api/v1/buyers/{buyer_id}/assign",
        json={"owner_user_id": str(sales1_user.id), "reason": "Phân công theo khu vực UK"},
        headers=mgr_a1,
    )
    assert assigned.status_code == 200
    assert assigned.json()["owner_user_id"] == str(sales1_user.id)

    # Dept Manager CANNOT reassign to sales3 (different department A3!)
    cross_dept = client.post(
        f"/api/v1/buyers/{buyer_id}/reassign",
        json={"new_owner_user_id": str(sales3_user.id), "reason": "Thử chuyển sang phòng A3"},
        headers=mgr_a1,
    )
    assert cross_dept.status_code == 403

    # Dept Manager reassigns within A1 to sales1b
    reassigned = client.post(
        f"/api/v1/buyers/{buyer_id}/reassign",
        json={"new_owner_user_id": sales1b_id, "reason": "Cân bằng tải chăm sóc khách hàng"},
        headers=mgr_a1,
    )
    assert reassigned.status_code == 200
    assert reassigned.json()["owner_user_id"] == sales1b_id

    # Dept Manager revokes priority back to unassigned
    revoked = client.post(
        f"/api/v1/buyers/{buyer_id}/revoke-priority",
        json={"reason": "Chậm tương tác thực chất quá hạn"},
        headers=mgr_a1,
    )
    assert revoked.status_code == 200
    assert revoked.json()["assignment_status"] == "unassigned"
    assert revoked.json()["owner_user_id"] is None

    # Full assignment history recorded
    history = client.get(f"/api/v1/buyers/{buyer_id}/assignment-history", headers=mgr_a1).json()
    assert len(history) == 4  # initial_create, assign, reassign, revoke_priority


def test_employee_offboarding_and_department_transfer_preserve_buyers_in_old_dept(
    client: TestClient, db_session: Session
) -> None:
    it_headers = login_headers(client, "it.admin@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    sales1_headers = login_headers(client, "sales1@vietdelta.com.vn")

    dept_a1 = _get_dept(db_session, "A1")
    dept_a3 = _get_dept(db_session, "A3")
    sales1_user = db_session.scalar(select(User).where(User.email == "sales1@vietdelta.com.vn"))
    assert sales1_user is not None

    # 1. Sales1 creates a Buyer with a Contact in Dept A1
    buyer_resp = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Continuity Test Buyer GmbH",
            "country_code": "DE",
            "buyer_source": "referral_relationship",
            "initial_contact": {
                "contact_name": "Klaus Weber",
                "email": "klaus@continuity.de",
            },
        },
        headers=sales1_headers,
    )
    assert buyer_resp.status_code == 201
    buyer_id = buyer_resp.json()["id"]

    # 2. IT offboards sales1 -> immediate session revocation + Buyer becomes pending_reassignment in A1
    offboard = client.post(
        f"/api/v1/users/{sales1_user.id}/offboard",
        json={"reason": "Nhân viên nghỉ việc theo quyết định HR-2026-01"},
        headers=it_headers,
    )
    assert offboard.status_code == 200
    assert offboard.json()["affected_buyers_pending_reassignment"] == 1

    # Former employee loses access immediately
    assert client.get(f"/api/v1/buyers/{buyer_id}", headers=sales1_headers).status_code == 401

    # Dept A1 Manager sees the Buyer still in A1 as pending_reassignment with Contact intact
    pending = client.get(f"/api/v1/buyers/{buyer_id}", headers=mgr_a1).json()
    assert pending["department_id"] == str(dept_a1.id)
    assert pending["assignment_status"] == "pending_reassignment"
    assert pending["owner_user_id"] is None
    assert pending["primary_contact"]["contact_name"] == "Klaus Weber"

    # 3. New employee receives recycled mailbox sales1@vietdelta.com.vn (brand-new user_id)
    new_rep = client.post(
        "/api/v1/users",
        json={
            "email": "sales1@vietdelta.com.vn",
            "full_name": "Nhân viên kế nhiệm A1",
            "role": "sales_rep",
            "department_id": str(dept_a1.id),
            "password": "NewRep@2026",
        },
        headers=it_headers,
    ).json()
    assert new_rep["id"] != str(sales1_user.id)

    # Dept A1 Manager assigns the Buyer to the new employee -> new rep sees full Contact & history
    assign_resp = client.post(
        f"/api/v1/buyers/{buyer_id}/assign",
        json={"owner_user_id": new_rep["id"], "reason": "Bàn giao khách hàng từ nhân sự nghỉ việc"},
        headers=mgr_a1,
    )
    assert assign_resp.status_code == 200

    new_rep_headers = login_headers(client, "sales1@vietdelta.com.vn", "NewRep@2026")
    inherited = client.get(f"/api/v1/buyers/{buyer_id}", headers=new_rep_headers)
    assert inherited.status_code == 200
    assert inherited.json()["primary_contact"]["email"] == "klaus@continuity.de"

    # 4. Now transfer new_rep from A1 to A3 -> Buyer MUST stay in A1 as pending_reassignment!
    transfer = client.post(
        f"/api/v1/users/{new_rep['id']}/transfer-department",
        json={
            "new_department_id": str(dept_a3.id),
            "reason": "Điều chuyển nhân sự sang phòng A3",
        },
        headers=it_headers,
    )
    assert transfer.status_code == 200
    assert transfer.json()["affected_buyers_pending_reassignment"] == 1

    # Old token invalidated immediately
    assert client.get(f"/api/v1/buyers/{buyer_id}", headers=new_rep_headers).status_code == 401

    # Even after re-logging in under Dept A3, the transferred rep CANNOT access old A1 Buyer!
    relogged_a3_headers = login_headers(client, "sales1@vietdelta.com.vn", "NewRep@2026")
    assert client.get(f"/api/v1/buyers/{buyer_id}", headers=relogged_a3_headers).status_code == 404

    # Buyer remains in Dept A1 waiting for A1 Manager to reassign
    still_in_a1 = client.get(f"/api/v1/buyers/{buyer_id}", headers=mgr_a1).json()
    assert still_in_a1["department_id"] == str(dept_a1.id)
    assert still_in_a1["assignment_status"] == "pending_reassignment"
