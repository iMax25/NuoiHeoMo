from datetime import UTC, datetime, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.schemas import BaseSchema, PeriodFilterParams
from app.shared.models import AuditLog, Department, SalesGroup, User
from app.shared.seed import seed_all
from tests.conftest import login_headers


class _MoneySample(BaseSchema):
    amount: Decimal
    occurred_at: datetime


def test_decimal_serialized_as_string_and_utc_z() -> None:
    sample = _MoneySample(
        amount=Decimal("12500.5000"),
        occurred_at=datetime(2026, 12, 14, 10, 30, 0, tzinfo=UTC),
    )
    raw_json = sample.model_dump_json()
    assert '"amount":"12500.5000"' in raw_json
    assert '"occurred_at":"2026-12-14T10:30:00Z"' in raw_json


def test_period_filter_resolves_vn_timezone_to_utc() -> None:
    params = PeriodFilterParams(period="today", timezone="Asia/Ho_Chi_Minh")
    # 2026-12-14 02:00 UTC == 2026-12-14 09:00 Asia/Ho_Chi_Minh
    win = params.resolve_utc_window(datetime(2026, 12, 14, 2, 0, tzinfo=UTC))
    assert win.start_utc == datetime(2026, 12, 13, 17, 0, tzinfo=UTC)
    assert win.end_utc == datetime(2026, 12, 14, 17, 0, tzinfo=UTC)
    assert win.prev_start_utc == datetime(2026, 12, 12, 17, 0, tzinfo=UTC)
    assert win.prev_end_utc == datetime(2026, 12, 13, 17, 0, tzinfo=UTC)


def test_seed_is_idempotent_with_14_departments(db_session: Session) -> None:
    seed_all(db_session, include_dev_users=True)
    groups = db_session.scalars(select(SalesGroup)).all()
    depts = db_session.scalars(select(Department)).all()
    assert len(groups) == 2
    assert len(depts) == 14


def test_auth_login_me_and_immediate_revocation_on_lock(
    client: TestClient, db_session: Session
) -> None:
    sales_headers = login_headers(client, "sales1@vietdelta.com.vn")
    me_resp = client.get("/api/v1/auth/me", headers=sales_headers)
    assert me_resp.status_code == 200
    me_data = me_resp.json()
    assert me_data["role"] == "sales_rep"
    assert me_data["data_scope"] == "own"
    assert len(me_data["allowed_department_ids"]) == 1

    # IT locks sales1 -> immediate token invalidation
    it_headers = login_headers(client, "it.admin@vietdelta.com.vn")
    lock_resp = client.post(
        f"/api/v1/users/{me_data['user_id']}/lock",
        json={"reason": "Nhân viên nghỉ việc theo quyết định chính thức"},
        headers=it_headers,
    )
    assert lock_resp.status_code == 200
    assert lock_resp.json()["is_active"] is False

    # Existing Bearer token MUST fail immediately
    revoked_resp = client.get("/api/v1/auth/me", headers=sales_headers)
    assert revoked_resp.status_code == 401

    # Corporate role email sales1@vietdelta.com.vn can now be assigned to a brand-new user_id
    new_user_resp = client.post(
        "/api/v1/users",
        json={
            "email": "sales1@vietdelta.com.vn",
            "full_name": "Nhân viên mới nhận hộp thư sales1",
            "role": "sales_rep",
            "department_id": me_data["department_id"],
            "password": "NewUser@2026",
        },
        headers=it_headers,
    )
    assert new_user_resp.status_code == 201
    assert new_user_resp.json()["id"] != me_data["user_id"]

    # Both old locked user_id and new active user_id coexist cleanly
    all_sales1 = db_session.scalars(
        select(User).where(User.email == "sales1@vietdelta.com.vn")
    ).all()
    assert len(all_sales1) == 2


def test_director_assistant_delegation_full_authority_and_revocation(
    client: TestClient, db_session: Session
) -> None:
    assistant_headers = login_headers(client, "assistant@vietdelta.com.vn")
    director_headers = login_headers(client, "director@vietdelta.com.vn")

    # 1. Default: director_assistant has zero access and cannot update system settings
    me_before = client.get("/api/v1/auth/me", headers=assistant_headers).json()
    assert me_before["data_scope"] == "none"
    assert me_before["has_director_authority"] is False
    assert me_before["allowed_department_ids"] == []

    denied = client.put(
        "/api/v1/admin/settings/reporting.default_currency",
        json={"value_json": {"value": "VND"}, "reason": "Thử thay đổi khi chưa ủy quyền"},
        headers=assistant_headers,
    )
    assert denied.status_code == 403

    # 2. Director issues time-bound full_director_authority grant
    now = datetime.now(UTC)
    grant_resp = client.post(
        "/api/v1/delegation-grants",
        json={
            "grantee_user_id": me_before["user_id"],
            "access_level": "full_director_authority",
            "scope_type": "company",
            "scope_ids": [],
            "allowed_report_types": ["ALL"],
            "purpose": "Ủy quyền điều hành trong thời gian Giám đốc công tác nước ngoài",
            "starts_at": (now - timedelta(minutes=5)).isoformat(),
            "expires_at": (now + timedelta(hours=2)).isoformat(),
        },
        headers=director_headers,
    )
    assert grant_resp.status_code == 201
    grant_id = grant_resp.json()["id"]

    # 3. Assistant now holds full authority and action records delegation_grant_id in audit_logs
    me_after = client.get("/api/v1/auth/me", headers=assistant_headers).json()
    assert me_after["data_scope"] == "delegated_scoped"
    assert me_after["has_director_authority"] is True
    assert me_after["allowed_department_ids"] is None

    allowed = client.put(
        "/api/v1/admin/settings/reporting.default_currency",
        json={"value_json": {"value": "USD"}, "reason": "Xác nhận đồng tiền USD theo ủy quyền"},
        headers=assistant_headers,
    )
    assert allowed.status_code == 200

    audit_entry = db_session.scalar(
        select(AuditLog)
        .where(AuditLog.action == "system_setting.updated")
        .order_by(AuditLog.occurred_at.desc())
    )
    assert audit_entry is not None
    assert str(audit_entry.delegation_grant_id) == grant_id

    # 4. Director revokes grant -> assistant immediately loses authority
    revoke_resp = client.post(
        f"/api/v1/delegation-grants/{grant_id}/revoke",
        json={"reason": "Giám đốc đã kết thúc chuyến công tác"},
        headers=director_headers,
    )
    assert revoke_resp.status_code == 200

    denied_again = client.put(
        "/api/v1/admin/settings/reporting.default_currency",
        json={"value_json": {"value": "EUR"}, "reason": "Thử sửa sau khi thu hồi"},
        headers=assistant_headers,
    )
    assert denied_again.status_code == 403


def test_dynamic_group_and_department_expansion(client: TestClient) -> None:
    director_headers = login_headers(client, "director@vietdelta.com.vn")
    grp_resp = client.post(
        "/api/v1/admin/groups",
        json={"code": "GROUP_C", "name": "Nhóm C — Mở rộng 2027"},
        headers=director_headers,
    )
    assert grp_resp.status_code == 201
    group_id = grp_resp.json()["id"]

    dept_resp = client.post(
        "/api/v1/admin/departments",
        json={"group_id": group_id, "code": "C1", "name": "Phòng Kinh doanh C1"},
        headers=director_headers,
    )
    assert dept_resp.status_code == 201
    assert dept_resp.json()["code"] == "C1"


def test_it_admin_dynamic_master_catalogs_and_buyer_usage(client: TestClient) -> None:
    it_headers = login_headers(client, "it.admin@vietdelta.com.vn")
    sales_headers = login_headers(client, "sales1@vietdelta.com.vn")

    # 1. IT creates custom Market Region + Country
    reg = client.post(
        "/api/v1/admin/market-regions",
        json={"code": "NORDICS", "name": "Nordics", "display_order": 15},
        headers=it_headers,
    )
    assert reg.status_code == 201
    reg_id = reg.json()["id"]
    upd_reg = client.patch(
        f"/api/v1/admin/market-regions/{reg_id}",
        json={"name": "Nordic Countries"},
        headers=it_headers,
    )
    assert upd_reg.status_code == 200
    assert upd_reg.json()["name"] == "Nordic Countries"

    country = client.put(
        "/api/v1/admin/countries",
        json={
            "code": "SE",
            "name": "Thụy Điển",
            "market_region_id": reg_id,
            "is_active": True,
        },
        headers=it_headers,
    )
    assert country.status_code == 200

    # 2. IT creates custom Buyer Source (requires_other_detail=True) & custom Buyer Type & Product Group
    src = client.post(
        "/api/v1/admin/buyer-sources",
        json={
            "code": "linkedin_b2b",
            "name": "LinkedIn B2B",
            "requires_other_detail": True,
            "display_order": 10,
        },
        headers=it_headers,
    )
    assert src.status_code == 201

    btype = client.post(
        "/api/v1/admin/buyer-types",
        json={
            "code": "horeca_chain",
            "name": "Chuỗi HoReCa",
            "requires_other_detail": False,
            "display_order": 10,
        },
        headers=it_headers,
    )
    assert btype.status_code == 201

    pg = client.post(
        "/api/v1/admin/product-groups",
        json={"code": "dried_fruits", "name": "Dried Fruits", "display_order": 5},
        headers=it_headers,
    )
    assert pg.status_code == 201

    # 3. Missing detail on custom requires_other_detail source is rejected
    bad_buyer = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Stockholm HoReCa AB",
            "country_code": "SE",
            "buyer_source": "linkedin_b2b",
            "buyer_type": "horeca_chain",
        },
        headers=sales_headers,
    )
    assert bad_buyer.status_code == 422

    # 4. Providing detail succeeds and resolves dynamic country/region/product group
    ok_buyer = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Stockholm HoReCa AB",
            "country_code": "SE",
            "buyer_source": "linkedin_b2b",
            "buyer_source_other_detail": "Kết nối Giám đốc thu mua qua LinkedIn",
            "buyer_type": "horeca_chain",
            "product_group_ids": [pg.json()["id"]],
        },
        headers=sales_headers,
    )
    assert ok_buyer.status_code == 201
    body = ok_buyer.json()
    assert body["buyer_source"] == "linkedin_b2b"
    assert body["buyer_type"] == "horeca_chain"
    assert body["market_region_name"] == "Nordic Countries"
    assert body["product_interests"][0]["code"] == "dried_fruits"
