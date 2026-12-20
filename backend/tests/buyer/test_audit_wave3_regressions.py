from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenError, ValidationAppError
from app.core.timezone import business_today
from app.modules.buyer.integrations.outlook.provider import (
    DeltaSyncResult,
    validate_graph_url,
)
from app.modules.buyer.integrations.outlook.sync_service import OutlookSyncService
from app.modules.buyer.models import Buyer, OutlookSyncState
from app.modules.buyer.public_service import BuyerPublicService
from app.shared.auth.context import AccessContext
from app.shared.enums import UserRole
from app.shared.models import AuditLog, Department, User
from tests.conftest import backdate_buyer_next_action, login_headers


def _make_ctx(user: User, db_session: Session) -> AccessContext:
    role = UserRole(user.role)
    allowed: frozenset[UUID] | None
    if role == UserRole.DIRECTOR:
        allowed = None
    elif role == UserRole.GROUP_MANAGER and user.group_id is not None:
        dept_ids = db_session.scalars(
            select(Department.id).where(Department.group_id == user.group_id)
        ).all()
        allowed = frozenset(dept_ids)
    elif role in {UserRole.DEPT_MANAGER, UserRole.SALES_REP} and user.department_id is not None:
        allowed = frozenset({user.department_id})
    else:
        allowed = frozenset()
    return AccessContext(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=role,
        department_id=user.department_id,
        group_id=user.group_id,
        allowed_department_ids=allowed,
    )


def test_m01_refresh_token_rotation_and_reuse_attack_revokes_all_sessions(
    client: TestClient, db_session: Session
) -> None:
    login_resp = client.post(
        "/api/v1/auth/local/login",
        json={"email": "sales1@vietdelta.com.vn", "password": "VietDelta@2026"},
    )
    assert login_resp.status_code == 200
    tokens_1 = login_resp.json()
    refresh_1 = tokens_1["refresh_token"]

    # 1. Valid first rotation issues a brand-new refresh token & access token
    rot_resp = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_1})
    assert rot_resp.status_code == 200, rot_resp.text
    tokens_2 = rot_resp.json()
    refresh_2 = tokens_2["refresh_token"]
    access_2 = tokens_2["access_token"]
    assert refresh_2 != refresh_1

    me_ok = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access_2}"})
    assert me_ok.status_code == 200

    # 2. Replaying already-rotated refresh_1 triggers reuse detection and revokes ALL sessions
    replay_resp = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_1})
    assert replay_resp.status_code == 401
    assert replay_resp.json()["error"]["code"] == "UNAUTHORIZED"
    assert "tái sử dụng" in replay_resp.json()["error"]["message"].lower()

    # Both access_2 and refresh_2 must now fail because token_version was incremented
    me_revoked = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access_2}"})
    assert me_revoked.status_code == 401

    rot_revoked = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_2})
    assert rot_revoked.status_code == 401

    reuse_audit = db_session.scalar(
        select(AuditLog).where(AuditLog.action == "auth.refresh_token_reuse_detected")
    )
    assert reuse_audit is not None


def test_m01_local_login_rate_limiting_and_failed_login_audit(
    client: TestClient, db_session: Session
) -> None:
    email = "sales1@vietdelta.com.vn"
    for _ in range(10):
        resp = client.post(
            "/api/v1/auth/local/login",
            json={"email": email, "password": "WrongPassword!999"},
        )
        assert resp.status_code == 401

    # 11th attempt must be blocked with 429 even if correct password is supplied
    blocked = client.post(
        "/api/v1/auth/local/login",
        json={"email": email, "password": "VietDelta@2026"},
    )
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"

    failed_audits = db_session.scalars(
        select(AuditLog).where(AuditLog.action == "auth.local_login_failed")
    ).all()
    assert len(failed_audits) >= 10


def test_m02_outlook_graph_ssrf_whitelist_domain_guard_and_error_sanitization(
    db_session: Session,
) -> None:
    valid = "https://graph.microsoft.com/v1.0/users/sales1%40vietdelta.com.vn/mailFolders/inbox/messages/delta"
    assert validate_graph_url(valid) == valid

    for bad_url in (
        "http://graph.microsoft.com/v1.0/users/a/messages",
        "https://evil.example.com/v1.0/users/a/messages",
        "https://graph.microsoft.com/beta/users/a/messages",
        "https://graph.microsoft.com.evil.com/v1.0/users/a",
    ):
        with pytest.raises(ValueError):
            validate_graph_url(bad_url)

    # Disallowed external mailbox domain is rejected
    dept_a1 = db_session.scalar(select(Department).where(Department.code == "A1"))
    assert dept_a1 is not None
    external_user = User(
        email="rogue.rep@gmail.com",
        full_name="Rogue Rep",
        role=UserRole.SALES_REP.value,
        department_id=dept_a1.id,
        group_id=dept_a1.group_id,
        is_active=True,
    )
    db_session.add(external_user)
    db_session.commit()

    class _NoOpProvider:
        provider_name = "noop"

        def fetch_delta(self, **kwargs: object) -> DeltaSyncResult:
            return DeltaSyncResult()

    with pytest.raises(ForbiddenError) as exc_domain:
        OutlookSyncService.sync_mailbox_for_user(db_session, external_user, provider=_NoOpProvider())
    assert exc_domain.value.code == "FORBIDDEN_MAILBOX_DOMAIN"

    # Provider exception must NOT leak secret/token details into OutlookSyncState.last_error
    sales1 = db_session.scalar(select(User).where(User.email == "sales1@vietdelta.com.vn"))
    assert sales1 is not None

    class _FailingProvider:
        provider_name = "failing_graph"

        def fetch_delta(self, **kwargs: object) -> DeltaSyncResult:
            raise RuntimeError("Bearer secret-token-xyz-999 failed against internal host")

    with pytest.raises(RuntimeError):
        OutlookSyncService.sync_mailbox_for_user(db_session, sales1, provider=_FailingProvider())

    state = db_session.get(OutlookSyncState, sales1.id)
    assert state is not None
    assert state.sync_status == "error"
    assert state.last_error is not None
    assert "secret-token-xyz-999" not in state.last_error


def test_m03_public_service_cross_module_mutation_actor_and_contact_guards(
    client: TestClient, db_session: Session
) -> None:
    sales_a1_hdr = login_headers(client, "sales1@vietdelta.com.vn")
    sales_a3_hdr = login_headers(client, "sales3@vietdelta.com.vn")

    b_a1 = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "A1 Cross Module Corp",
            "country_code": "DE",
            "buyer_source": "alibaba",
            "initial_contact": {"contact_name": "Hans A1", "email": "hans@a1corp.de"},
        },
        headers=sales_a1_hdr,
    )
    assert b_a1.status_code == 201
    buyer_a1_id = UUID(b_a1.json()["id"])

    b_a3 = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "A3 Foreign Corp",
            "country_code": "NL",
            "buyer_source": "tradesparq",
            "initial_contact": {"contact_name": "Jan A3", "email": "jan@a3corp.nl"},
        },
        headers=sales_a3_hdr,
    )
    assert b_a3.status_code == 201
    contact_a3_id = UUID(b_a3.json()["primary_contact"]["id"])

    it_user = db_session.scalar(select(User).where(User.email == "it.admin@vietdelta.com.vn"))
    grp_user = db_session.scalar(select(User).where(User.email == "group.a@vietdelta.com.vn"))
    mgr_a3 = db_session.scalar(select(User).where(User.email == "manager.a3@vietdelta.com.vn"))
    sales_a1 = db_session.scalar(select(User).where(User.email == "sales1@vietdelta.com.vn"))
    assert it_user and grp_user and mgr_a3 and sales_a1

    opp_id = uuid4()
    # IT Admin, Group Manager, and other-dept Manager are blocked from mutating A1 Buyer
    for forbidden_user in (it_user, grp_user, mgr_a3):
        ctx = _make_ctx(forbidden_user, db_session)
        with pytest.raises(ForbiddenError):
            BuyerPublicService.on_opportunity_created(
                db_session, buyer_id=buyer_a1_id, opportunity_id=opp_id, actor=ctx
            )
        with pytest.raises(ForbiddenError):
            BuyerPublicService.record_opportunity_activity(
                db_session,
                buyer_id=buyer_a1_id,
                opportunity_id=opp_id,
                interaction_type="email",
                interaction_quality="substantive",
                summary="Unauthorized cross-module log",
                actor=ctx,
            )

    # Owning sales rep is rejected when supplying a Contact belonging to another Buyer
    sales_a1_ctx = _make_ctx(sales_a1, db_session)
    with pytest.raises(ValidationAppError) as exc_contact:
        BuyerPublicService.record_opportunity_activity(
            db_session,
            buyer_id=buyer_a1_id,
            opportunity_id=opp_id,
            interaction_type="email",
            interaction_quality="substantive",
            summary="Mismatched contact test",
            contact_id=contact_a3_id,
            actor=sales_a1_ctx,
        )
    assert exc_contact.value.code == "INVALID_CONTACT"

    # Owning sales rep succeeds with valid Buyer & valid Opportunity
    BuyerPublicService.on_opportunity_created(
        db_session, buyer_id=buyer_a1_id, opportunity_id=opp_id, actor=sales_a1_ctx
    )
    act_id = BuyerPublicService.record_opportunity_activity(
        db_session,
        buyer_id=buyer_a1_id,
        opportunity_id=opp_id,
        interaction_type="email",
        interaction_quality="substantive",
        summary="Legitimate opportunity negotiation reply",
        actor=sales_a1_ctx,
        occurred_at=datetime.now(UTC),
    )
    assert act_id is not None
    refreshed = db_session.get(Buyer, buyer_a1_id)
    assert refreshed is not None
    assert refreshed.status == "has_opportunity"


def test_l02_like_wildcard_escaping_and_overdue_only_buyer_filter(
    client: TestClient, db_session: Session
) -> None:
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")

    r1 = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Alpha Foods 100% Pure GmbH",
            "country_code": "DE",
            "buyer_source": "alibaba",
        },
        headers=sales_a1,
    )
    r2 = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Beta Trading Europe BV",
            "country_code": "NL",
            "buyer_source": "tradesparq",
        },
        headers=sales_a1,
    )
    assert r1.status_code == 201 and r2.status_code == 201
    b1_id = r1.json()["id"]
    b2_id = r2.json()["id"]

    # L-02: Searching literal "%" must ONLY match the Buyer containing "%", NOT all Buyers
    pct_search = client.get("/api/v1/buyers", params={"q": "%"}, headers=sales_a1)
    assert pct_search.status_code == 200
    pct_ids = [item["id"] for item in pct_search.json()["items"]]
    assert pct_ids == [b1_id]

    # Searching literal "_" must NOT act as single-character SQL wildcard
    underscore_search = client.get("/api/v1/buyers", params={"q": "_"}, headers=sales_a1)
    assert underscore_search.status_code == 200
    assert underscore_search.json()["items"] == []

    # Create overdue next action on b1 (via backdate) and future next action on b2
    past_due = business_today() - timedelta(days=2)
    future_due = (business_today() + timedelta(days=5)).isoformat()
    na1 = client.post(
        f"/api/v1/buyers/{b1_id}/next-actions",
        json={"action_description": "Follow up overdue quote", "due_date": business_today().isoformat()},
        headers=sales_a1,
    )
    na2 = client.post(
        f"/api/v1/buyers/{b2_id}/next-actions",
        json={"action_description": "Send future catalog", "due_date": future_due},
        headers=sales_a1,
    )
    assert na1.status_code == 201 and na2.status_code == 201
    backdate_buyer_next_action(db_session, na1.json()["id"], past_due)

    overdue_resp = client.get(
        "/api/v1/buyers", params={"overdue_only": "true"}, headers=sales_a1
    )
    assert overdue_resp.status_code == 200
    overdue_items = overdue_resp.json()["items"]
    assert [item["id"] for item in overdue_items] == [b1_id]
    assert overdue_items[0]["has_overdue_next_action"] is True


def test_m04_migration_0011_and_l01_restore_script_hardening() -> None:
    # QA NEW-04: Resolve backend root via parents[2] so the test works both on host and inside Docker (/app).
    backend_dir = Path(__file__).resolve().parents[2]
    mig_path = backend_dir / "alembic" / "versions" / "20261222_0001_module1_core_and_buyer.py"
    mig_text = mig_path.read_text(encoding="utf-8")
    assert 'revision: str = "20261222_0001"' in mig_text
    assert "down_revision: str | None = None" in mig_text
    assert "CREATE TRIGGER trg_{hist_tbl}_immutable" in mig_text
    assert "CREATE TRIGGER trg_{no_del_tbl}_no_delete" in mig_text
    for protected_tbl in (
        '"audit_logs"',
        '"export_logs"',
        '"buyers"',
        '"buyer_contacts"',
        '"buyer_masters"',
    ):
        assert protected_tbl in mig_text

    restore_path = backend_dir.parent / "infra" / "scripts" / "restore_postgres.ps1"
    if restore_path.is_file():
        restore_script = restore_path.read_text(encoding="utf-8")
        assert "SkipChecksum" in restore_script
        assert "throw " in restore_script
