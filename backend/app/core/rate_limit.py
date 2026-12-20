"""Auth rate limiting & refresh-token JTI rotation store (Redis-backed with in-memory fallback)."""

from collections import deque
from threading import Lock
from time import monotonic
from typing import Literal

from app.core.config import get_settings
from app.core.exceptions import AppError

_lock = Lock()
# In-memory fallback stores (used in unit tests or when Redis is unavailable)
_failure_windows: dict[str, deque[float]] = {}
# jti -> (status: "active" | "used", expires_at_monotonic)
_refresh_jtis: dict[str, tuple[str, float]] = {}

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
    """Reset in-memory rate limit, refresh-token stores & cached Redis handle (for automated tests)."""
    global _redis_client, _redis_retry_after
    with _lock:
        _failure_windows.clear()
        _refresh_jtis.clear()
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
