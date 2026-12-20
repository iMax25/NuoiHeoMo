from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.middleware import RequestContextMiddleware
from app.core.wiring import wire_cross_module_ports
from app.modules.buyer.analytics_alerts_router import analytics_alerts_router
from app.modules.buyer.duplicate_dispute_router import duplicate_dispute_router
from app.modules.buyer.import_export_router import import_export_router
from app.modules.buyer.master_router import buyer_master_router
from app.modules.buyer.router import buyer_engagement_router, buyer_router
from app.modules.export_order.router import export_order_adj_router, export_order_router
from app.modules.opportunity.router import opportunity_ops_router, opportunity_router
from app.shared.attachments.router import attachments_router
from app.shared.audit import build_audit_router
from app.shared.auth.router import auth_router, delegation_router, users_router
from app.shared.catalogs.router import admin_router, catalogs_router
from app.shared.dashboard import unified_dashboard_router


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        docs_url="/api/docs" if settings.app_debug else None,
        redoc_url="/api/redoc" if settings.app_debug else None,
    )

    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID", "Idempotency-Key"],
    )
    register_exception_handlers(app)

    @app.get("/api/v1/health", tags=["Health"])
    def health_check() -> dict[str, str]:
        return {"status": "ok", "env": settings.app_env}

    api_prefix = "/api/v1"
    app.include_router(auth_router, prefix=api_prefix)
    app.include_router(users_router, prefix=api_prefix)
    app.include_router(delegation_router, prefix=api_prefix)
    app.include_router(catalogs_router, prefix=api_prefix)
    app.include_router(admin_router, prefix=api_prefix)
    app.include_router(attachments_router, prefix=api_prefix)
    app.include_router(unified_dashboard_router, prefix=api_prefix)
    app.include_router(build_audit_router(), prefix=api_prefix)
    app.include_router(buyer_master_router, prefix=api_prefix)
    app.include_router(buyer_router, prefix=api_prefix)
    app.include_router(buyer_engagement_router, prefix=api_prefix)
    # Microsoft 365 Outlook auto-sync belongs to a later implementation phase (not mounted in initial phase)
    app.include_router(duplicate_dispute_router, prefix=api_prefix)
    app.include_router(import_export_router, prefix=api_prefix)
    app.include_router(analytics_alerts_router, prefix=api_prefix)
    app.include_router(opportunity_router, prefix=api_prefix)
    app.include_router(opportunity_ops_router, prefix=api_prefix)
    app.include_router(export_order_router, prefix=api_prefix)
    app.include_router(export_order_adj_router, prefix=api_prefix)

    # Wire live cross-module ports (01-buyer <-> 02-opportunity <-> 05-export-order core)
    wire_cross_module_ports()

    return app


app = create_app()
