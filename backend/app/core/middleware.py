import logging
import re
from contextvars import ContextVar
from ipaddress import ip_address
from uuid import uuid4

from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.core.database import init_request_db_holder, reset_request_db_holder

logger = logging.getLogger(__name__)

_SAFE_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_MAX_USER_AGENT_LEN = 512

request_id_ctx: ContextVar[str] = ContextVar("request_id", default="")
client_ip_ctx: ContextVar[str | None] = ContextVar("client_ip", default=None)
user_agent_ctx: ContextVar[str | None] = ContextVar("user_agent", default=None)


def _normalize_ip(host: str | None) -> str | None:
    if not host:
        return None
    try:
        return str(ip_address(host))
    except ValueError:
        return None


def _sanitize_request_id(raw: str | None) -> str:
    if raw:
        candidate = raw.strip()
        if _SAFE_REQUEST_ID_RE.fullmatch(candidate):
            return candidate
    return f"req_{uuid4().hex}"


def _sanitize_user_agent(raw: str | None) -> str | None:
    if not raw:
        return None
    cleaned = raw.replace("\r", " ").replace("\n", " ").strip()
    return cleaned[:_MAX_USER_AGENT_LEN] if cleaned else None


def _apply_security_headers(response: Response, req_id: str) -> Response:
    response.headers["X-Request-ID"] = req_id
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault(
        "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
    )
    return response


def get_request_id() -> str:
    return request_id_ctx.get() or f"req_{uuid4().hex}"


def get_client_ip() -> str | None:
    return client_ip_ctx.get()


def get_user_agent() -> str | None:
    return user_agent_ctx.get()


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Attaches sanitized X-Request-ID, security headers, and inner 500 JSON fallback inside CORS."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        req_id = _sanitize_request_id(request.headers.get("X-Request-ID"))
        req_token = request_id_ctx.set(req_id)
        db_token = init_request_db_holder()
        raw_host = request.client.host if request.client else None
        ip_token = client_ip_ctx.set(_normalize_ip(raw_host))
        ua_token = user_agent_ctx.set(_sanitize_user_agent(request.headers.get("User-Agent")))
        try:
            response = await call_next(request)
            if request.url.path.startswith("/api/v1/auth/"):
                response.headers.setdefault("Cache-Control", "no-store")
                response.headers.setdefault("Pragma", "no-cache")
            return _apply_security_headers(response, req_id)
        except Exception:
            logger.exception("Unhandled server exception [request_id=%s]", req_id)
            fallback = JSONResponse(
                status_code=500,
                content={
                    "error": {
                        "code": "INTERNAL_SERVER_ERROR",
                        "message": "Đã xảy ra lỗi hệ thống nội bộ. Vui lòng thử lại hoặc liên hệ Bộ phận IT.",
                        "details": {},
                        "request_id": req_id,
                    }
                },
            )
            return _apply_security_headers(fallback, req_id)
        finally:
            reset_request_db_holder(db_token)
            request_id_ctx.reset(req_token)
            client_ip_ctx.reset(ip_token)
            user_agent_ctx.reset(ua_token)
