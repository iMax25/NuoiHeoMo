"""Auth rate limiting & refresh-token JTI rotation store (Redis-backed with in-memory fallback)."""

from collections import deque
from threading import Lock
from time import monotonic, sleep
from typing import Literal

from app.core.config import get_settings
from app.core.exceptions import AppError

_lock = Lock()
# In-memory fallback stores (used in unit tests or when Redis is unavailable)
_failure_windows: dict[str, deque[float]] = {}
# jti -> (status: "active" | "used", expires_at_monotonic)
_refresh_jtis: dict[str, tuple[str, float]] = {}
# scope_key -> (status_payload: "in_progress" | "done:<id>", expires_at_monotonic)
_idempotency_keys: dict[str, tuple[str, float]] = {}
# oidc state -> (json_payload, expires_at_monotonic)
_oidc_states: dict[str, tuple[str, float]] = {}

_redis_client = None
_redis_retry_after = 0.0
_REDIS_RETRY_COOLDOWN_SECONDS = 15.0


def _invalidate_redis_client() -> None:
    global _redis_client, _redis_retry_after
    _redis_client = None
    _redis_retry_after = monotonic() + _REDIS_RETRY_COOLDOWN_SECONDS


def _get_redis():
    global _redis_client, _redis_retry_after
    settings = get_settings()
    if settings.app_env.strip().lower() in {"test", "testing"}:
        return None
    if _redis_client is not None:
        return _redis_client
    now = monotonic()
    if now < _redis_retry_after:
        return None
    try:
        import redis

        client = redis.Redis.from_url(
            settings.redis_url,
            socket_connect_timeout=0.5,
            socket_timeout=0.5,
            decode_responses=True,
        )
        client.ping()
        _redis_client = client
        _redis_retry_after = 0.0
    except Exception:
        _invalidate_redis_client()
    return _redis_client


def reset_auth_security_stores() -> None:
    """Reset in-memory rate limit, refresh-token & idempotency stores & cached Redis handle (for automated tests)."""
    global _redis_client, _redis_retry_after
    with _lock:
        _failure_windows.clear()
        _refresh_jtis.clear()
        _idempotency_keys.clear()
        _oidc_states.clear()
    _redis_client = None
    _redis_retry_after = 0.0


def check_login_rate_limit(
    key: str, *, max_failures: int = 10, window_seconds: int = 60
) -> None:
    r = _get_redis()
    if r is not None:
        try:
            count = int(r.get(f"rl:{key}") or 0)
            if count >= max_failures:
                raise AppError(
                    code="RATE_LIMIT_EXCEEDED",
                    message="Quá nhiều lần đăng nhập thất bại. Vui lòng thử lại sau 1 phút.",
                    status_code=429,
                )
            return
        except AppError:
            raise
        except Exception:
            _invalidate_redis_client()

    now = monotonic()
    cutoff = now - window_seconds
    with _lock:
        dq = _failure_windows.get(key)
        if dq is None:
            return
        while dq and dq[0] < cutoff:
            dq.popleft()
        if len(dq) >= max_failures:
            raise AppError(
                code="RATE_LIMIT_EXCEEDED",
                message="Quá nhiều lần đăng nhập thất bại. Vui lòng thử lại sau 1 phút.",
                status_code=429,
            )


def record_login_failure(key: str, *, window_seconds: int = 60) -> None:
    r = _get_redis()
    if r is not None:
        try:
            pipe = r.pipeline()
            pipe.incr(f"rl:{key}")
            pipe.expire(f"rl:{key}", window_seconds)
            pipe.execute()
            return
        except Exception:
            _invalidate_redis_client()

    now = monotonic()
    cutoff = now - window_seconds
    with _lock:
        dq = _failure_windows.setdefault(key, deque())
        while dq and dq[0] < cutoff:
            dq.popleft()
        dq.append(now)


def clear_login_failures(key: str) -> None:
    r = _get_redis()
    if r is not None:
        try:
            r.delete(f"rl:{key}")
            return
        except Exception:
            _invalidate_redis_client()

    with _lock:
        _failure_windows.pop(key, None)


def register_refresh_jti(jti: str, ttl_seconds: int) -> None:
    if not jti:
        return
    r = _get_redis()
    if r is not None:
        try:
            r.setex(f"rt:{jti}", max(60, ttl_seconds), "active")
            return
        except Exception:
            _invalidate_redis_client()

    settings = get_settings()
    if not settings.is_dev_or_test:
        return

    expires_at = monotonic() + max(60, ttl_seconds)
    with _lock:
        _refresh_jtis[jti] = ("active", expires_at)


def consume_refresh_jti(jti: str, ttl_seconds: int) -> Literal["ok", "reused", "unknown"]:
    """
    Atomically rotate a refresh token JTI:
    - 'active' -> transitions to 'used' and returns 'ok'
    - 'used'   -> indicates refresh-token replay/theft -> returns 'reused'
    - missing  -> returns 'unknown'
    """
    if not jti:
        return "unknown"
    r = _get_redis()
    if r is not None:
        try:
            key = f"rt:{jti}"
            # Atomic SET ... XX GET EX (Redis 6.2+/7): never creates a spurious key for unknown JTIs
            prev = r.set(key, "used", xx=True, get=True, ex=max(60, ttl_seconds))
            if prev is None:
                return "unknown"
            if prev == "active":
                return "ok"
            return "reused"
        except Exception:
            _invalidate_redis_client()

    # Fail closed in production when Redis is unreachable (never fall back to per-worker RAM)
    settings = get_settings()
    if not settings.is_dev_or_test:
        return "unknown"

    now = monotonic()
    with _lock:
        entry = _refresh_jtis.get(jti)
        if entry is None:
            return "unknown"
        state, exp = entry
        if exp < now:
            _refresh_jtis.pop(jti, None)
            return "unknown"
        if state == "used":
            return "reused"
        _refresh_jtis[jti] = ("used", exp)
        return "ok"


def claim_idempotency_key(
    scope_key: str,
    *,
    in_progress_ttl_seconds: int = 30,
    wait_seconds: float = 1.5,
) -> tuple[Literal["acquired", "completed", "in_progress"], str | None]:
    """Atomically claim a request idempotency key (Redis-backed with in-memory fallback)."""
    redis_key = f"idemp:{scope_key}"
    r = _get_redis()
    if r is not None:
        try:
            acquired = r.set(redis_key, "in_progress", nx=True, ex=max(5, in_progress_ttl_seconds))
            if acquired:
                return "acquired", None
            deadline = monotonic() + wait_seconds
            while True:
                val = r.get(redis_key)
                if val is None:
                    if r.set(redis_key, "in_progress", nx=True, ex=max(5, in_progress_ttl_seconds)):
                        return "acquired", None
                elif isinstance(val, str) and val.startswith("done:"):
                    return "completed", val[5:]
                if monotonic() >= deadline:
                    return "in_progress", None
                sleep(0.05)
        except Exception:
            _invalidate_redis_client()

    deadline = monotonic() + wait_seconds
    while True:
        now = monotonic()
        with _lock:
            entry = _idempotency_keys.get(scope_key)
            if entry is None or entry[1] < now:
                _idempotency_keys[scope_key] = ("in_progress", now + max(5, in_progress_ttl_seconds))
                return "acquired", None
            val = entry[0]
            if val.startswith("done:"):
                return "completed", val[5:]
        if monotonic() >= deadline:
            return "in_progress", None
        sleep(0.05)


def complete_idempotency_key(
    scope_key: str, result_id: str, *, ttl_seconds: int = 300
) -> None:
    payload = f"done:{result_id}"
    r = _get_redis()
    if r is not None:
        try:
            r.setex(f"idemp:{scope_key}", max(30, ttl_seconds), payload)
            return
        except Exception:
            _invalidate_redis_client()

    with _lock:
        _idempotency_keys[scope_key] = (payload, monotonic() + max(30, ttl_seconds))


def release_idempotency_key(scope_key: str) -> None:
    r = _get_redis()
    if r is not None:
        try:
            r.delete(f"idemp:{scope_key}")
            return
        except Exception:
            _invalidate_redis_client()

    with _lock:
        _idempotency_keys.pop(scope_key, None)


def store_oidc_state(
    state: str, payload_json: str, *, ttl_seconds: int = 600
) -> bool:
    """Persist single-use OIDC PKCE/nonce state (Redis-backed, fail-closed in production)."""
    if not state:
        return False
    ttl = max(60, ttl_seconds)
    r = _get_redis()
    if r is not None:
        try:
            r.setex(f"oidc_state:{state}", ttl, payload_json)
            return True
        except Exception:
            _invalidate_redis_client()

    settings = get_settings()
    if not settings.is_dev_or_test:
        return False

    with _lock:
        _oidc_states[state] = (payload_json, monotonic() + ttl)
    return True


def consume_oidc_state(state: str) -> str | None:
    """Atomically consume a single-use OIDC state token (prevents CSRF and replay attacks)."""
    if not state:
        return None
    r = _get_redis()
    if r is not None:
        try:
            key = f"oidc_state:{state}"
            val = r.getdel(key)
            return val if isinstance(val, str) else None
        except Exception:
            _invalidate_redis_client()

    settings = get_settings()
    if not settings.is_dev_or_test:
        return None

    now = monotonic()
    with _lock:
        entry = _oidc_states.pop(state, None)
    if entry is None:
        return None
    payload_json, exp = entry
    if exp < now:
        return None
    return payload_json
