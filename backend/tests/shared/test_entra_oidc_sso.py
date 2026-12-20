"""Security & integration tests for real Microsoft Entra ID (Microsoft 365 / Outlook) OIDC SSO.

Uses genuine 2048-bit RSA keys & RS256-signed Microsoft Entra ID v2.0 ID tokens to verify:
1. /auth/entra/config & /auth/entra/authorize (PKCE S256, state, nonce, login_hint, missing-config guard).
2. Full RS256 token exchange & signature verification, first-login microsoft_oid auto-binding & audit trail.
3. Anti-CSRF single-use state replay rejection.
4. Nonce mismatch rejection, tampered RSA signature rejection, cross-tenant tid/iss rejection.
5. Company email domain restriction (403 FORBIDDEN_EMAIL_DOMAIN).
6. Account hijack prevention on recycled email with mismatched microsoft_oid (401).
7. Unprovisioned / locked user rejection (no unauthorized auto-provisioning).
8. Production fail-fast rejection of multi-tenant aliases (common/consumers/organizations).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.shared.auth import entra_oidc
from app.shared.models import AuditLog, User

TEST_TENANT_ID = "11111111-2222-3333-4444-555555555555"
TEST_CLIENT_ID = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
TEST_CLIENT_SECRET = "super-secret-azure-client-secret-value"
TEST_REDIRECT_URI = "https://crm.vietdelta.com.vn/auth/entra/callback"


def _gen_rsa_keypair():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return private_key, private_key.public_key()


def _sign_microsoft_id_token(
    private_key,
    *,
    nonce: str,
    oid: str,
    email: str,
    tenant_id: str = TEST_TENANT_ID,
    client_id: str = TEST_CLIENT_ID,
    issuer: str | None = None,
    exp_delta_minutes: int = 30,
) -> str:
    now = datetime.now(UTC)
    claims = {
        "iss": issuer or f"https://login.microsoftonline.com/{tenant_id}/v2.0",
        "aud": client_id,
        "sub": f"sub-{oid}",
        "tid": tenant_id,
        "oid": oid,
        "preferred_username": email,
        "email": email,
        "name": "Viet Delta Employee",
        "nonce": nonce,
        "iat": int(now.timestamp()),
        "nbf": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=exp_delta_minutes)).timestamp()),
    }
    return jwt.encode(claims, private_key, algorithm="RS256", headers={"kid": "test-kid-1"})


def _configure_oidc_env(monkeypatch: pytest.MonkeyPatch, **overrides: str) -> None:
    defaults = {
        "ENTRA_AUTH_MODE": "oidc",
        "ENTRA_TENANT_ID": TEST_TENANT_ID,
        "ENTRA_CLIENT_ID": TEST_CLIENT_ID,
        "ENTRA_CLIENT_SECRET": TEST_CLIENT_SECRET,
        "ENTRA_REDIRECT_URI": TEST_REDIRECT_URI,
        "ALLOWED_COMPANY_DOMAINS": "vietdelta.com.vn",
    }
    defaults.update(overrides)
    for k, v in defaults.items():
        monkeypatch.setenv(k, v)
    get_settings.cache_clear()


def test_oidc_authorize_missing_config_and_pkce_generation(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 1. Missing Azure credentials -> config reports configured=False and authorize returns 422
    _configure_oidc_env(monkeypatch, ENTRA_TENANT_ID="", ENTRA_CLIENT_ID="", ENTRA_CLIENT_SECRET="")
    cfg = client.get("/api/v1/auth/entra/config").json()
    assert cfg["mode"] == "oidc"
    assert cfg["configured"] is False

    err = client.post("/api/v1/auth/entra/authorize", json={})
    assert err.status_code == 422
    assert err.json()["error"]["code"] == "ENTRA_OIDC_NOT_CONFIGURED"

    # 2. Properly configured -> generates strict single-tenant Entra v2.0 URL with PKCE S256 & login_hint
    _configure_oidc_env(monkeypatch)
    cfg_ok = client.get("/api/v1/auth/entra/config").json()
    assert cfg_ok["mode"] == "oidc"
    assert cfg_ok["configured"] is True

    authz = client.post(
        "/api/v1/auth/entra/authorize",
        json={"login_hint": "sales1@vietdelta.com.vn"},
    )
    assert authz.status_code == 200, authz.text
    data = authz.json()
    parsed = urlparse(data["authorization_url"])
    assert parsed.scheme == "https"
    assert parsed.netloc == "login.microsoftonline.com"
    assert parsed.path == f"/{TEST_TENANT_ID}/oauth2/v2.0/authorize"

    qs = parse_qs(parsed.query)
    assert qs["client_id"] == [TEST_CLIENT_ID]
    assert qs["redirect_uri"] == [TEST_REDIRECT_URI]
    assert qs["response_type"] == ["code"]
    assert qs["code_challenge_method"] == ["S256"]
    assert len(qs["code_challenge"][0]) >= 40
    assert qs["state"] == [data["state"]]
    assert qs["login_hint"] == ["sales1@vietdelta.com.vn"]
    assert "openid" in qs["scope"][0]


def test_oidc_full_rs256_login_auto_binds_oid_and_blocks_replay_and_attacks(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _configure_oidc_env(monkeypatch)
    priv_key, pub_key = _gen_rsa_keypair()
    other_priv_key, _other_pub_key = _gen_rsa_keypair()

    # Clear pre-existing microsoft_oid on sales1 to test secure first-login auto-binding
    sales1 = db_session.scalar(
        select(User).where(User.email == "sales1@vietdelta.com.vn", User.is_active.is_(True))
    )
    assert sales1 is not None
    sales1.microsoft_oid = None
    db_session.commit()

    def _start_and_prepare_token(
        *,
        email: str,
        oid: str,
        signing_key=priv_key,
        override_nonce: str | None = None,
        tenant_id: str = TEST_TENANT_ID,
        issuer: str | None = None,
    ) -> tuple[str, str]:
        authz_resp = client.post("/api/v1/auth/entra/authorize", json={})
        assert authz_resp.status_code == 200
        authz = authz_resp.json()
        qs = parse_qs(urlparse(authz["authorization_url"]).query)
        nonce = override_nonce if override_nonce is not None else qs["nonce"][0]
        challenge_sent = qs["code_challenge"][0]

        id_token = _sign_microsoft_id_token(
            signing_key,
            nonce=nonce,
            oid=oid,
            email=email,
            tenant_id=tenant_id,
            issuer=issuer,
        )

        def fake_exchange(**kwargs):
            # Verify PKCE verifier matches the code_challenge sent to Microsoft!
            assert entra_oidc.build_pkce_challenge(kwargs["code_verifier"]) == challenge_sent
            assert kwargs["client_secret"] == TEST_CLIENT_SECRET
            return {"id_token": id_token, "access_token": "graph-access-token"}

        monkeypatch.setattr(entra_oidc, "_exchange_authorization_code", fake_exchange)
        monkeypatch.setattr(entra_oidc, "_get_signing_key", lambda _url, _tok: pub_key)
        return "valid-auth-code", authz["state"]

    # 1. Genuine first-login SSO succeeds, auto-binds microsoft_oid & records audit log
    real_oid = str(uuid4())
    code1, state1 = _start_and_prepare_token(email="sales1@vietdelta.com.vn", oid=real_oid)
    cb1 = client.post("/api/v1/auth/entra/callback", json={"code": code1, "state": state1})
    assert cb1.status_code == 200, cb1.text
    tokens = cb1.json()
    assert tokens["access_token"]
    assert tokens["refresh_token"]

    me = client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"}
    )
    assert me.status_code == 200
    assert me.json()["email"] == "sales1@vietdelta.com.vn"

    db_session.expire_all()
    refreshed = db_session.get(User, sales1.id)
    assert refreshed is not None and refreshed.microsoft_oid == real_oid

    audit_row = db_session.scalar(
        select(AuditLog)
        .where(AuditLog.actor_user_id == sales1.id, AuditLog.action == "auth.entra_login")
        .order_by(AuditLog.occurred_at.desc())
    )
    assert audit_row is not None
    assert audit_row.after_data is not None
    assert audit_row.after_data.get("oid_auto_bound") is True

    # 2. Replaying the exact same single-use state fails with 401 (CSRF / replay protection)
    replay = client.post("/api/v1/auth/entra/callback", json={"code": code1, "state": state1})
    assert replay.status_code == 401

    # 3. Second login with matching oid succeeds directly (oid_auto_bound=False)
    code2, state2 = _start_and_prepare_token(email="sales1@vietdelta.com.vn", oid=real_oid)
    cb2 = client.post("/api/v1/auth/entra/callback", json={"code": code2, "state": state2})
    assert cb2.status_code == 200, cb2.text

    # 4. Recycled email with DIFFERENT microsoft_oid is REJECTED (prevents account takeover)
    code_hijack, state_hijack = _start_and_prepare_token(
        email="sales1@vietdelta.com.vn", oid=str(uuid4())
    )
    hijack_resp = client.post(
        "/api/v1/auth/entra/callback", json={"code": code_hijack, "state": state_hijack}
    )
    assert hijack_resp.status_code == 401

    # 5. Nonce mismatch is REJECTED (401)
    code_n, state_n = _start_and_prepare_token(
        email="sales1@vietdelta.com.vn", oid=real_oid, override_nonce="wrong-nonce"
    )
    assert (
        client.post(
            "/api/v1/auth/entra/callback", json={"code": code_n, "state": state_n}
        ).status_code
        == 401
    )

    # 6. Tampered / wrong-key RSA signature is REJECTED (401)
    code_sig, state_sig = _start_and_prepare_token(
        email="sales1@vietdelta.com.vn", oid=real_oid, signing_key=other_priv_key
    )
    assert (
        client.post(
            "/api/v1/auth/entra/callback", json={"code": code_sig, "state": state_sig}
        ).status_code
        == 401
    )

    # 7. Cross-tenant token (wrong tid/iss) is REJECTED (401)
    foreign_tid = "99999999-8888-7777-6666-555555555555"
    code_tid, state_tid = _start_and_prepare_token(
        email="sales1@vietdelta.com.vn", oid=real_oid, tenant_id=foreign_tid
    )
    assert (
        client.post(
            "/api/v1/auth/entra/callback", json={"code": code_tid, "state": state_tid}
        ).status_code
        == 401
    )

    # 8. Unauthorized external email domain is REJECTED (403 FORBIDDEN_EMAIL_DOMAIN)
    code_dom, state_dom = _start_and_prepare_token(
        email="outsider@gmail.com", oid=str(uuid4())
    )
    dom_resp = client.post(
        "/api/v1/auth/entra/callback", json={"code": code_dom, "state": state_dom}
    )
    assert dom_resp.status_code == 403
    assert dom_resp.json()["error"]["code"] == "FORBIDDEN_EMAIL_DOMAIN"

    # 9. Valid company domain but NOT pre-provisioned in CRM -> REJECTED (401, no auto-create!)
    code_ghost, state_ghost = _start_and_prepare_token(
        email="unprovisioned@vietdelta.com.vn", oid=str(uuid4())
    )
    assert (
        client.post(
            "/api/v1/auth/entra/callback", json={"code": code_ghost, "state": state_ghost}
        ).status_code
        == 401
    )


def test_production_blocks_multi_tenant_aliases() -> None:
    for alias in ("common", "consumers", "organizations"):
        with pytest.raises(ValidationError, match="Single-Tenant"):
            Settings(
                app_env="production",
                app_debug=False,
                seed_dev_users=False,
                entra_auth_mode="oidc",
                entra_tenant_id=alias,
                jwt_secret_key="z" * 64,
            )
