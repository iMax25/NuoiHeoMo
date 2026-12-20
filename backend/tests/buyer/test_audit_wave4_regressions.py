"""Wave 4 regression tests covering Round 2 QA & Security audit findings."""

import os
from datetime import UTC, datetime, timedelta
from io import BytesIO
from time import time

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.excel_utils import sanitize_excel_cell
from app.core.exceptions import NotFoundError
from app.core.security import create_refresh_token
from app.core.timezone import business_today
from app.modules.buyer.alerts_service import AlertEscalationService
from app.modules.buyer.models import Alert
from app.modules.buyer.tasks import (
    _jobs_dir,
    _meta_path,
    cleanup_expired_async_jobs,
)
from app.shared.models import Department, User
from tests.conftest import backdate_buyer_next_action, login_headers


def test_sec_new01_new02_new03_async_job_uuid_isolation_it_block_revocation_and_ttl(
    client: TestClient, db_session: Session
) -> None:
    director = login_headers(client, "director@vietdelta.com.vn")
    it_admin = login_headers(client, "it.admin@vietdelta.com.vn")
    assistant = login_headers(client, "assistant@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")

    # SEC NEW-01: Non-UUID / path traversal attempts rejected cleanly
    assert client.get("/api/v1/jobs/not-a-uuid", headers=director).status_code == 422
    assert client.get("/api/v1/jobs/not-a-uuid/download", headers=director).status_code == 422
    with pytest.raises(NotFoundError):
        _meta_path("../../etc/passwd")

    # Manager A1 enqueues export job
    enq = client.post("/api/v1/buyers/export-jobs", json={}, headers=mgr_a1)
    assert enq.status_code == 202
    job_id = enq.json()["job_id"]

    # SEC NEW-02 (1): IT_ADMIN must NEVER view or download business export artifacts
    assert client.get(f"/api/v1/jobs/{job_id}", headers=it_admin).status_code == 404
    assert client.get(f"/api/v1/jobs/{job_id}/download", headers=it_admin).status_code == 404

    # SEC NEW-02 (2): Director Assistant creates export job while delegated, then delegation is revoked -> download MUST fail (403)
    assistant_user = db_session.scalar(
        select(User).where(User.email == "assistant@vietdelta.com.vn")
    )
    assert assistant_user is not None
    grant_resp = client.post(
        "/api/v1/delegation-grants",
        json={
            "grantee_user_id": str(assistant_user.id),
            "access_level": "read_and_export",
            "scope_type": "company",
            "scope_ids": [],
            "allowed_report_types": ["ALL"],
            "purpose": "Xuất báo cáo định kỳ",
            "starts_at": (datetime.now(UTC) - timedelta(minutes=5)).isoformat(),
            "expires_at": (datetime.now(UTC) + timedelta(hours=2)).isoformat(),
        },
        headers=director,
    )
    assert grant_resp.status_code == 201
    grant_id = grant_resp.json()["id"]

    asst_job = client.post(
        "/api/v1/reports/buyer_database/export-jobs",
        json={"file_format": "pdf", "period": "this_month"},
        headers=assistant,
    )
    assert asst_job.status_code == 202
    asst_job_id = asst_job.json()["job_id"]
    assert client.get(f"/api/v1/jobs/{asst_job_id}/download", headers=assistant).status_code == 200

    # Revoke delegation -> download of previously created artifact MUST be rejected
    assert (
        client.post(
            f"/api/v1/delegation-grants/{grant_id}/revoke",
            json={"reason": "Kết thúc nhiệm vụ"},
            headers=director,
        ).status_code
        == 200
    )
    assert client.get(f"/api/v1/jobs/{asst_job_id}/download", headers=assistant).status_code == 403

    # SEC NEW-03: Expired async job files are purged by TTL cleanup
    stale_file = _jobs_dir() / "stale-test-artifact.tmp"
    stale_file.write_text("expired", encoding="utf-8")
    old_ts = time() - 7200
    os.utime(stale_file, (old_ts, old_ts))
    removed = cleanup_expired_async_jobs(max_age_minutes=60)
    assert removed >= 1
    assert not stale_file.exists()


def test_sec_new04_new05_unknown_refresh_jti_rejected_and_auth_no_store_and_spraying(
    client: TestClient, db_session: Session
) -> None:
    sales_user = db_session.scalar(select(User).where(User.email == "sales1@vietdelta.com.vn"))
    assert sales_user is not None

    # Auth responses must set Cache-Control: no-store
    login_resp = client.post(
        "/api/v1/auth/local/login",
        json={"email": "sales1@vietdelta.com.vn", "password": "VietDelta@2026"},
    )
    assert login_resp.status_code == 200
    assert "no-store" in (login_resp.headers.get("cache-control") or "").lower()

    # SEC NEW-04: Refresh token with unregistered/unknown JTI MUST be rejected with 401
    unregistered_refresh = create_refresh_token(
        user_id=sales_user.id,
        token_version=sales_user.token_version,
        auth_provider="local",
    )
    refresh_resp = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": unregistered_refresh},
    )
    assert refresh_resp.status_code == 401

    # SEC NEW-05: Password spraying across 30 distinct emails from 1 IP hits 429
    for idx in range(30):
        r = client.post(
            "/api/v1/auth/local/login",
            json={"email": f"spray{idx}@vietdelta.com.vn", "password": "WrongPassword!"},
        )
        assert r.status_code == 401
    blocked = client.post(
        "/api/v1/auth/local/login",
        json={"email": "spray_final@vietdelta.com.vn", "password": "WrongPassword!"},
    )
    assert blocked.status_code == 429


def test_sec_c02_h05_m03_m05_edge_cases(
    client: TestClient, db_session: Session
) -> None:
    it_admin = login_headers(client, "it.admin@vietdelta.com.vn")
    director = login_headers(client, "director@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")

    assistant_user = db_session.scalar(
        select(User).where(User.email == "assistant@vietdelta.com.vn")
    )
    group_a_user = db_session.scalar(select(User).where(User.email == "group.a@vietdelta.com.vn"))
    dept_a1 = db_session.scalar(select(Department).where(Department.code == "A1"))
    assert assistant_user is not None and group_a_user is not None and dept_a1 is not None

    # IT Admin has full Director-equivalent permissions in Users Admin (can lock director_assistant, cannot self-lock)
    it_user = db_session.scalar(select(User).where(User.email == "it.admin@vietdelta.com.vn"))
    assert it_user is not None
    assert (
        client.post(
            f"/api/v1/users/{it_user.id}/lock",
            json={"reason": "IT không được tự khóa chính mình"},
            headers=it_admin,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/users/{assistant_user.id}/lock",
            json={"reason": "IT khóa tài khoản trợ lý theo yêu cầu quản trị"},
            headers=it_admin,
        ).status_code
        == 200
    )

    # SEC C-02: Cannot department-transfer non-department role (group_manager)
    assert (
        client.post(
            f"/api/v1/users/{group_a_user.id}/transfer-department",
            json={"new_department_id": str(dept_a1.id), "reason": "Sai vai trò"},
            headers=director,
        ).status_code
        == 422
    )

    # SEC H-05: Newline + formula trigger neutralized
    assert sanitize_excel_cell("\n=CMD|' /C calc'!A0").startswith("'")
    assert sanitize_excel_cell("  \t+1+1").startswith("'")

    # SEC M-05: Arbitrary unknown SystemSetting key rejected with 422
    assert (
        client.put(
            "/api/v1/admin/settings/arbitrary.injected.key",
            json={"value_json": {"value": 123}},
            headers=director,
        ).status_code
        == 422
    )

    # SEC M-03: Excel import validates website URL scheme and contact_email format
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(
        [
            "legal_name",
            "country_code",
            "buyer_source",
            "website",
            "contact_name",
            "contact_email",
        ]
    )
    ws.append(
        [
            "Bad Import Corp",
            "DE",
            "alibaba",
            "javascript:alert(1)",
            "Eve",
            "not-an-email-address",
        ]
    )
    buf = BytesIO()
    wb.save(buf)
    imp = client.post(
        "/api/v1/buyer-imports",
        files={
            "file": (
                "bad.xlsx",
                buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        headers=mgr_a1,
    )
    assert imp.status_code == 201
    row = imp.json()["rows"][0]
    assert row["resolution_action"] == "skip"
    joined_errs = " | ".join(row["validation_errors"])
    assert "Website" in joined_errs
    assert "Email" in joined_errs


def test_qa_new06_bug19_4_and_alert_vietnamese_formatting(
    client: TestClient, db_session: Session
) -> None:
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    director = login_headers(client, "director@vietdelta.com.vn")

    b = client.post(
        "/api/v1/buyers",
        json={"legal_name": "Primary History Corp", "country_code": "DE", "buyer_source": "alibaba"},
        headers=sales_a1,
    ).json()
    bid = b["id"]

    # Create primary contact -> 1 history entry
    c_resp = client.post(
        f"/api/v1/buyers/{bid}/contacts",
        json={"contact_name": "Alice Primary", "email": "alice@primary.de", "is_primary": True},
        headers=sales_a1,
    )
    assert c_resp.status_code == 201
    cid = c_resp.json()["id"]
    hist_before = client.get(f"/api/v1/buyers/{bid}/primary-contact-history", headers=sales_a1).json()
    assert len(hist_before) == 1

    # BUG-19.4: Deactivating Primary Contact records history entry with previous_contact_id & new_contact_id=None
    upd = client.patch(
        f"/api/v1/buyers/{bid}/contacts/{cid}",
        json={"is_active": False},
        headers=sales_a1,
    )
    assert upd.status_code == 200
    assert upd.json()["is_primary"] is False
    hist_after = client.get(f"/api/v1/buyers/{bid}/primary-contact-history", headers=sales_a1).json()
    assert len(hist_after) == 2
    assert hist_after[0]["previous_contact_id"] == cid
    assert hist_after[0]["new_contact_id"] is None

    # Create overdue next action for sales1 (backdated in DB)
    past_due_date = business_today() - timedelta(days=2)
    past_due = past_due_date.isoformat()
    na = client.post(
        f"/api/v1/buyers/{bid}/next-actions",
        json={"action_description": "Call overdue buyer", "due_date": business_today().isoformat()},
        headers=sales_a1,
    )
    assert na.status_code == 201
    backdate_buyer_next_action(db_session, na.json()["id"], past_due_date)

    # QA NEW-06: Director querying /next-actions?assigned_to_me=true gets 0 items (matches Personal KPI = 0)
    dir_all = client.get("/api/v1/next-actions", headers=director).json()
    dir_mine = client.get("/api/v1/next-actions?assigned_to_me=true", headers=director).json()
    assert len(dir_all) >= 1
    assert dir_mine == []

    # Alerts use DD/MM/YYYY and Vietnamese match_level
    AlertEscalationService.run_sweep(db_session)
    db_session.commit()
    alerts = list(db_session.scalars(select(Alert)).all())
    overdue_alert = next(a for a in alerts if a.alert_type == "next_action_overdue")
    expected_ddmmyyyy = past_due_date.strftime("%d/%m/%Y")
    assert expected_ddmmyyyy in overdue_alert.message
    assert past_due not in overdue_alert.message


def test_qa_new02_postgresql_fuzzy_typo_fallback_and_exact_precision(
    client: TestClient, db_session: Session
) -> None:
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    r1 = client.post(
        "/api/v1/buyers",
        json={"legal_name": "Nordic Frozen Foods GmbH", "country_code": "DE", "buyer_source": "alibaba"},
        headers=sales_a1,
    )
    r2 = client.post(
        "/api/v1/buyers",
        json={"legal_name": "Nordic Fresh Export BV", "country_code": "NL", "buyer_source": "alibaba"},
        headers=sales_a1,
    )
    assert r1.status_code == 201 and r2.status_code == 201

    # Exact substring query must NOT pull in unrelated rows sharing "Nordic"
    exact = client.get("/api/v1/buyers", params={"q": "Nordic Frozen"}, headers=sales_a1)
    assert exact.status_code == 200
    assert [i["id"] for i in exact.json()["items"]] == [r1.json()["id"]]

    # On PostgreSQL 16, typo query ("Nordik Frozn") falls back to pg_trgm and ranks Nordic Frozen #1
    if db_session.bind is not None and db_session.bind.dialect.name == "postgresql":
        typo = client.get("/api/v1/buyers", params={"q": "Nordik Frozn"}, headers=sales_a1)
        assert typo.status_code == 200
        ids = [i["id"] for i in typo.json()["items"]]
        assert ids and ids[0] == r1.json()["id"]

