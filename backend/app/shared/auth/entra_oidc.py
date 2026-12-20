"""Production Microsoft Entra ID (Microsoft 365 / Outlook) OIDC SSO Provider.

Implements Authorization Code Flow + PKCE (S256) + single-use Redis `state` (anti-CSRF)
+ `nonce` (anti-replay) + Microsoft Entra ID v2.0 JWKS RS256 ID-token signature verification.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
from dataclasses import dataclass
from urllib.parse import urlencode
from uuid import UUID

import httpx
import jwt
from jwt import PyJWKClient

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError, UnauthorizedError, ValidationAppError
from app.core.rate_limit import consume_oidc_state, store_oidc_state

_SAFE_TENANT_RE = re.compile(r"^[A-Za-z0-9.\-]{2,128}$")
_MULTI_TENANT_ALIASES = frozenset({"common", "consumers", "organizations"})
_OIDC_STATE_TTL_SECONDS = 600
_OIDC_SCOPES = "openid profile email"
_HTTP_TIMEOUT_SECONDS = 10.0

# Cached PyJWKClient instances keyed by JWKS URL (auto-refreshes every 1 hour)
_jwk_clients: dict[str, PyJWKClient] = {}


@dataclass(frozen=True)
class EntraVerifiedIdentity:
    oid: str
    email: str
    name: str | None
    tid: str | None


def _is_uuid(value: str) -> bool:
    try:
        UUID(value)
        return True
    except (ValueError, TypeError):
        return False


def _validate_oidc_settings(settings: Settings) -> tuple[str, str, str, str]:
    missing: list[str] = []
    tenant_id = settings.entra_tenant_id.strip()
    client_id = settings.entra_client_id.strip()
    client_secret = settings.entra_client_secret.strip()
    redirect_uri = settings.entra_redirect_uri.strip()

    if not tenant_id:
        missing.append("ENTRA_TENANT_ID")
    if not client_id:
        missing.append("ENTRA_CLIENT_ID")
    if not client_secret:
        missing.append("ENTRA_CLIENT_SECRET")
    if not redirect_uri:
        missing.append("ENTRA_REDIRECT_URI")

    if missing:
        raise ValidationAppError(
            code="ENTRA_OIDC_NOT_CONFIGURED",
            message=(
                "Chưa hoàn tất cấu hình đăng nhập Microsoft 365 (Azure App Registration). "
                f"Thiếu biến môi trường: {', '.join(missing)}."
            ),
            details={"missing_settings": missing},
        )

    if not _SAFE_TENANT_RE.match(tenant_id):
        raise ValidationAppError(
            code="INVALID_ENTRA_TENANT_ID",
            message="Giá trị ENTRA_TENANT_ID không hợp lệ.",
        )

    if not settings.is_dev_or_test and tenant_id.lower() in _MULTI_TENANT_ALIASES:
        raise ValidationAppError(
            code="INVALID_ENTRA_TENANT_ID",
            message="Môi trường production yêu cầu ENTRA_TENANT_ID đơn tenant của công ty.",
        )

    if not (
        redirect_uri.startswith("https://")
        or (
            settings.is_dev_or_test
            and (
                redirect_uri.startswith("http://localhost:")
                or redirect_uri.startswith("http://127.0.0.1:")
            )
        )
    ):
        raise ValidationAppError(
            code="INVALID_ENTRA_REDIRECT_URI",
            message="ENTRA_REDIRECT_URI phải sử dụng HTTPS (chỉ cho phép http://localhost ở môi trường phát triển).",
        )

    return tenant_id, client_id, client_secret, redirect_uri


def build_pkce_challenge(code_verifier: str) -> str:
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def create_authorization_request(
    *, login_hint: str | None = None
) -> tuple[str, str]:
    """Generate Entra ID v2.0 authorize URL with PKCE S256, CSRF state & OIDC nonce."""
    settings = get_settings()
    if settings.entra_auth_mode.strip().lower() != "oidc":
        raise ValidationAppError(
            code="ENTRA_OIDC_MODE_DISABLED",
            message="Hệ thống đang ở chế độ mock SSO (ENTRA_AUTH_MODE != oidc).",
        )
    tenant_id, client_id, _secret, redirect_uri = _validate_oidc_settings(settings)

    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    code_verifier = secrets.token_urlsafe(64)
    code_challenge = build_pkce_challenge(code_verifier)

    state_payload = json.dumps(
        {
            "nonce": nonce,
            "code_verifier": code_verifier,
            "redirect_uri": redirect_uri,
        }
    )
    stored = store_oidc_state(
        state, state_payload, ttl_seconds=_OIDC_STATE_TTL_SECONDS
    )
    if not stored:
        raise AppError(
            code="OIDC_STATE_STORE_UNAVAILABLE",
            message="Không thể khởi tạo phiên xác thực Microsoft 365 (Redis không khả dụng). Vui lòng thử lại sau.",
            status_code=503,
        )

    params: dict[str, str] = {
        "client_id": client_id,
        "response_type": "code",
        "redirect_uri": redirect_uri,
        "response_mode": "query",
        "scope": _OIDC_SCOPES,
        "state": state,
        "nonce": nonce,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "prompt": "select_account",
    }
    if login_hint and login_hint.strip():
        params["login_hint"] = login_hint.strip().lower()

    auth_url = f"https://login.microsoftonline.com/{tenant_id}/oauth2/v2.0/authorize?{urlencode(params)}"
    return auth_url, state


def _exchange_authorization_code(
    *,
    tenant_id: str,
    client_id: str,
    client_secret: str,
    redirect_uri: str,
    code: str,
    code_verifier: str,
) -> dict[str, object]:
    token_url = f"https://login.microsoftonline.com/{tenant_id}/oauth2/v2.0/token"
    form_data = {
        "client_id": client_id,
        "client_secret": client_secret,
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri,
        "code_verifier": code_verifier,
        "scope": _OIDC_SCOPES,
    }
    try:
        with httpx.Client(timeout=_HTTP_TIMEOUT_SECONDS) as client:
            resp = client.post(
                token_url,
                data=form_data,
                headers={"Accept": "application/json"},
            )
    except httpx.HTTPError as exc:
        raise AppError(
            code="ENTRA_TOKEN_ENDPOINT_UNREACHABLE",
            message="Không thể kết nối tới máy chủ xác thực Microsoft 365. Vui lòng thử lại.",
            status_code=502,
        ) from exc

    try:
        body = resp.json()
    except ValueError as exc:
        raise UnauthorizedError("Phản hồi xác thực từ Microsoft 365 không hợp lệ.") from exc

    if resp.status_code != 200 or not isinstance(body, dict) or not body.get("id_token"):
        err_code = str(body.get("error") or "token_exchange_failed") if isinstance(body, dict) else "token_exchange_failed"
        raise UnauthorizedError(
            f"Xác thực Microsoft 365 thất bại hoặc mã đăng nhập đã hết hạn ({err_code}). Vui lòng đăng nhập lại."
        )
    return body


def _get_signing_key(jwks_url: str, id_token: str) -> object:
    client = _jwk_clients.get(jwks_url)
    if client is None:
        client = PyJWKClient(jwks_url, cache_jwk_set=True, lifespan=3600)
        _jwk_clients[jwks_url] = client
    signing_key = client.get_signing_key_from_jwt(id_token)
    return signing_key.key


def _verify_id_token(
    *,
    id_token: str,
    tenant_id: str,
    client_id: str,
    expected_nonce: str,
) -> EntraVerifiedIdentity:
    jwks_url = f"https://login.microsoftonline.com/{tenant_id}/discovery/v2.0/keys"
    try:
        public_key = _get_signing_key(jwks_url, id_token)
        claims = jwt.decode(
            id_token,
            public_key,  # type: ignore[arg-type]
            algorithms=["RS256"],
            audience=client_id,
            leeway=60,
            options={
                "require": ["exp", "iat", "iss", "aud", "sub"],
                "verify_signature": True,
                "verify_exp": True,
                "verify_nbf": True,
                "verify_iat": True,
                "verify_aud": True,
                "verify_iss": False,  # Validated strictly below against tenant_id / tid
            },
        )
    except Exception as exc:
        raise UnauthorizedError(
            "Chữ ký hoặc phiên định danh Microsoft 365 (ID Token) không hợp lệ."
        ) from exc

    # 1. Strict issuer & tenant binding (prevents cross-tenant token confusion)
    iss = str(claims.get("iss") or "").strip().rstrip("/")
    tid = str(claims.get("tid") or "").strip().lower()
    if _is_uuid(tenant_id):
        expected_tid = tenant_id.lower()
        expected_iss = f"https://login.microsoftonline.com/{expected_tid}/v2.0"
        if tid != expected_tid or iss.lower() != expected_iss:
            raise UnauthorizedError(
                "Tài khoản Microsoft 365 không thuộc tổ chức (tenant) được cấp phép."
            )
    else:
        if not _is_uuid(tid):
            raise UnauthorizedError("Thiếu định danh tenant hợp lệ trong ID Token Microsoft 365.")
        expected_iss = f"https://login.microsoftonline.com/{tid}/v2.0"
        if iss.lower() != expected_iss:
            raise UnauthorizedError("Issuer của ID Token Microsoft 365 không hợp lệ.")

    # 2. Constant-time nonce verification (prevents replay attacks)
    token_nonce = str(claims.get("nonce") or "")
    if not token_nonce or not hmac.compare_digest(token_nonce, expected_nonce):
        raise UnauthorizedError("Nonce xác thực Microsoft 365 không khớp. Vui lòng đăng nhập lại.")

    # 3. Extract immutable Object ID (oid) & email
    oid = str(claims.get("oid") or "").strip()
    if not oid:
        raise UnauthorizedError("ID Token Microsoft 365 thiếu mã định danh người dùng (oid).")

    email_raw = (
        claims.get("preferred_username")
        or claims.get("email")
        or claims.get("upn")
        or ""
    )
    email = str(email_raw).strip().lower()
    if not email or "@" not in email:
        raise UnauthorizedError("Không đọc được địa chỉ email hợp lệ từ tài khoản Microsoft 365.")

    name = str(claims.get("name") or "").strip() or None
    return EntraVerifiedIdentity(oid=oid, email=email, name=name, tid=tid or None)


def exchange_code_and_verify_id_token(*, code: str, state: str) -> EntraVerifiedIdentity:
    """Validate single-use CSRF state, exchange authorization code with PKCE, and verify Microsoft ID token."""
    settings = get_settings()
    tenant_id, client_id, client_secret, redirect_uri = _validate_oidc_settings(settings)

    raw_state = consume_oidc_state(state.strip())
    if raw_state is None:
        raise UnauthorizedError(
            "Phiên đăng nhập Microsoft 365 đã hết hạn hoặc không hợp lệ (state mismatch). Vui lòng thử lại."
        )
    try:
        state_data = json.loads(raw_state)
        expected_nonce = str(state_data["nonce"])
        code_verifier = str(state_data["code_verifier"])
        stored_redirect_uri = str(state_data["redirect_uri"])
    except (ValueError, KeyError, TypeError) as exc:
        raise UnauthorizedError("Dữ liệu phiên đăng nhập Microsoft 365 không hợp lệ.") from exc

    if stored_redirect_uri != redirect_uri:
        raise UnauthorizedError("Redirect URI không khớp với phiên đăng nhập đã khởi tạo.")

    token_body = _exchange_authorization_code(
        tenant_id=tenant_id,
        client_id=client_id,
        client_secret=client_secret,
        redirect_uri=redirect_uri,
        code=code.strip(),
        code_verifier=code_verifier,
    )
    id_token = str(token_body["id_token"])
    return _verify_id_token(
        id_token=id_token,
        tenant_id=tenant_id,
        client_id=client_id,
        expected_nonce=expected_nonce,
    )
