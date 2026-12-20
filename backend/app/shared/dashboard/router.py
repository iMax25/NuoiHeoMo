from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.shared.auth.context import AccessContext, get_current_access_context
from app.shared.dashboard.service import UnifiedDashboardService

unified_dashboard_router = APIRouter(tags=["Unified Dashboard"])


@unified_dashboard_router.get("/dashboard/unified")
def get_unified_dashboard(
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return UnifiedDashboardService.get_unified_dashboard(db, ctx)
