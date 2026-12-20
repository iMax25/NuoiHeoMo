"""REST API Routers for Module 2 (02-opportunity)."""

from datetime import date
from decimal import Decimal
from typing import Any
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import ConflictError, ValidationAppError
from app.core.rate_limit import (
    claim_idempotency_key,
    complete_idempotency_key,
    release_idempotency_key,
)
from app.core.schemas import PaginatedResponse, PeriodFilterParams, PeriodKind
from app.modules.opportunity.alerts_service import OpportunityAlertService
from app.modules.opportunity.analytics_service import OpportunityAnalyticsService
from app.modules.opportunity.engagement_service import OpportunityEngagementService
from app.modules.opportunity.order_link_service import OpportunityOrderLinkService
from app.modules.opportunity.pipeline_service import OpportunityPipelineService
from app.modules.opportunity.profit_service import OpportunityProfitService
from app.modules.opportunity.quotation_service import OpportunityQuotationService
from app.modules.opportunity.schemas import (
    CompetitorCreateRequest,
    CompetitorOut,
    CompetitorUpdateRequest,
    DepartmentAlertThresholdUpsert,
    ExportCostAllocationSummaryOut,
    ExportCostAllocationsUpdate,
    ExportCostItemCreate,
    ExportCostItemOut,
    ExportCostItemUpdate,
    FxRateRequestCreate,
    FxRateRequestDecide,
    FxRateRequestOut,
    LineItemHistoryOut,
    LineItemInput,
    LineItemRemoveRequest,
    LineItemUpdateRequest,
    LinkExistingActivityRequest,
    NegotiationNoteCreate,
    NegotiationNoteOut,
    NegotiationNoteUpdate,
    OpportunityActivityCreate,
    OpportunityAlertStatusUpdate,
    OpportunityAssignRequest,
    OpportunityCreateRequest,
    OpportunityDirectStageUpdate,
    OpportunityNextActionComplete,
    OpportunityNextActionCreate,
    OpportunityNextActionOut,
    OpportunityNextActionReschedule,
    OpportunityNextActionUpdateStatus,
    OpportunityOrderLinkCreate,
    OpportunityOrderLinkOut,
    OpportunityOut,
    OpportunityPriorityProposalCreate,
    OpportunityPriorityProposalDecide,
    OpportunityPriorityProposalOut,
    OpportunityStageHistoryOut,
    OpportunityStageRequestCreate,
    OpportunityStageRequestDecide,
    OpportunityStageRequestOut,
    OpportunityUpdateRequest,
    OrderProfitAllocationsPut,
    ProfitVersionConfirmRequest,
    ProfitVersionCreateRequest,
    ProfitVersionOut,
    QuotationCreateRequest,
    QuotationDecideRequest,
    QuotationMarkSentRequest,
    QuotationOut,
    QuotationSubmitRequest,
    QuotationUpdateDraftRequest,
)
from app.modules.opportunity.service import OpportunityService
from app.modules.opportunity.tasks import (
    enqueue_opportunity_excel_export,
    enqueue_opportunity_report_export,
)
from app.shared.auth.context import AccessContext, get_current_access_context

opportunity_router = APIRouter(prefix="/opportunities", tags=["Module 02 — Opportunities"])
opportunity_ops_router = APIRouter(tags=["Module 02 — Pipeline, Quotations, Profit, Alerts & Analytics"])


# ---------------- Core CRUD, Line Items & Competitors ----------------


@opportunity_router.get("", response_model=PaginatedResponse[OpportunityOut])
def list_opportunities(
    q: str | None = Query(default=None),
    buyer_id: UUID | None = Query(default=None),
    group_id: UUID | None = Query(default=None),
    department_id: UUID | None = Query(default=None),
    owner_user_id: UUID | None = Query(default=None),
    country_code: str | None = Query(default=None),
    product_group_id: UUID | None = Query(default=None),
    pipeline_stage: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    is_on_hold: bool | None = Query(default=None),
    won_type: str | None = Query(default=None),
    estimated_profit_min: Decimal | None = Query(default=None),
    estimated_profit_max: Decimal | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> PaginatedResponse[OpportunityOut]:
    return OpportunityService.list_opportunities(
        db,
        ctx,
        q=q,
        buyer_id=buyer_id,
        group_id=group_id,
        department_id=department_id,
        owner_user_id=owner_user_id,
        country_code=country_code,
        product_group_id=product_group_id,
        pipeline_stage=pipeline_stage,
        priority=priority,
        is_on_hold=is_on_hold,
        won_type=won_type,
        estimated_profit_min=estimated_profit_min,
        estimated_profit_max=estimated_profit_max,
        page=page,
        page_size=page_size,
    )


@opportunity_router.post("", response_model=OpportunityOut, status_code=status.HTTP_201_CREATED)
def create_opportunity(
    payload: OpportunityCreateRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=128),
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> OpportunityOut:
    cleaned_key = (idempotency_key or "").strip()
    if not cleaned_key:
        return OpportunityService.create_opportunity(db, ctx, payload)

    scope_key = f"opp_create:{ctx.user_id}:{cleaned_key}"
    state, existing_id = claim_idempotency_key(scope_key)
    if state == "completed" and existing_id:
        return OpportunityService.get_opportunity(db, UUID(existing_id), ctx)
    if state == "in_progress":
        raise ConflictError(
            "DUPLICATE_SUBMISSION_IN_PROGRESS",
            "Yêu cầu tạo Cơ hội kinh doanh đang được xử lý, vui lòng không nhấn đúp.",
        )

    try:
        created = OpportunityService.create_opportunity(db, ctx, payload)
        complete_idempotency_key(scope_key, str(created.id))
        return created
    except Exception:
        release_idempotency_key(scope_key)
        raise


@opportunity_router.post("/export-jobs", status_code=status.HTTP_202_ACCEPTED)
def enqueue_opportunities_excel_export_job(
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return enqueue_opportunity_excel_export(db, ctx)


@opportunity_router.post("/export")
def export_opportunities_excel(
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> Response:
    content, log_id = OpportunityAnalyticsService.export_opportunities_excel(db, ctx)
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": "attachment; filename=vietdelta-opportunities.xlsx",
            "X-Export-Log-Id": str(log_id),
        },
    )


@opportunity_router.get("/{opp_id}", response_model=OpportunityOut)
def get_opportunity(
    opp_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> OpportunityOut:
    return OpportunityService.get_opportunity(db, opp_id, ctx)


@opportunity_router.patch("/{opp_id}", response_model=OpportunityOut)
def update_opportunity(
    opp_id: UUID,
    payload: OpportunityUpdateRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> OpportunityOut:
    return OpportunityService.update_opportunity(db, opp_id, ctx, payload)


@opportunity_router.post("/{opp_id}/reassign", response_model=OpportunityOut)
def reassign_opportunity(
    opp_id: UUID,
    payload: OpportunityAssignRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> OpportunityOut:
    return OpportunityService.reassign_opportunity(db, opp_id, ctx, payload)


@opportunity_router.post(
    "/{opp_id}/line-items", response_model=OpportunityOut, status_code=status.HTTP_201_CREATED
)
def add_line_item(
    opp_id: UUID,
    payload: LineItemInput,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> OpportunityOut:
    return OpportunityService.add_line_item(db, opp_id, ctx, payload)


@opportunity_router.patch("/{opp_id}/line-items/{line_item_id}", response_model=OpportunityOut)
def update_line_item(
    opp_id: UUID,
    line_item_id: UUID,
    payload: LineItemUpdateRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> OpportunityOut:
    return OpportunityService.update_line_item(db, opp_id, line_item_id, ctx, payload)


@opportunity_router.post(
    "/{opp_id}/line-items/{line_item_id}/remove", response_model=OpportunityOut
)
def remove_line_item(
    opp_id: UUID,
    line_item_id: UUID,
    payload: LineItemRemoveRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> OpportunityOut:
    return OpportunityService.remove_line_item(db, opp_id, line_item_id, ctx, payload)


@opportunity_router.get("/{opp_id}/line-items/history", response_model=list[LineItemHistoryOut])
def list_line_item_history(
    opp_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[LineItemHistoryOut]:
    return OpportunityService.list_line_item_history(db, opp_id, ctx)


@opportunity_router.post(
    "/{opp_id}/competitors", response_model=CompetitorOut, status_code=status.HTTP_201_CREATED
)
def add_competitor(
    opp_id: UUID,
    payload: CompetitorCreateRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> CompetitorOut:
    return OpportunityService.add_competitor(db, opp_id, ctx, payload)


@opportunity_router.patch("/{opp_id}/competitors/{competitor_id}", response_model=CompetitorOut)
def update_competitor(
    opp_id: UUID,
    competitor_id: UUID,
    payload: CompetitorUpdateRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> CompetitorOut:
    return OpportunityService.update_competitor(db, opp_id, competitor_id, ctx, payload)


# ---------------- Priority & Pipeline Stages ----------------


@opportunity_router.post(
    "/{opp_id}/priority-proposals",
    response_model=OpportunityPriorityProposalOut,
    status_code=status.HTTP_201_CREATED,
)
def create_priority_proposal(
    opp_id: UUID,
    payload: OpportunityPriorityProposalCreate,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> OpportunityPriorityProposalOut:
    return OpportunityService.create_priority_proposal(db, opp_id, ctx, payload)


@opportunity_router.post("/{opp_id}/stage", response_model=OpportunityOut)
def update_stage_direct(
    opp_id: UUID,
    payload: OpportunityDirectStageUpdate,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> OpportunityOut:
    return OpportunityPipelineService.update_stage_direct(db, opp_id, ctx, payload)


@opportunity_router.post(
    "/{opp_id}/stage-requests",
    response_model=OpportunityStageRequestOut,
    status_code=status.HTTP_201_CREATED,
)
def create_stage_request(
    opp_id: UUID,
    payload: OpportunityStageRequestCreate,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> OpportunityStageRequestOut:
    return OpportunityPipelineService.create_stage_request(db, opp_id, ctx, payload)


@opportunity_router.get("/{opp_id}/stage-history", response_model=list[OpportunityStageHistoryOut])
def list_stage_history(
    opp_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[OpportunityStageHistoryOut]:
    return OpportunityPipelineService.list_stage_history(db, opp_id, ctx)


# ---------------- Estimated Profit, Export Costs & FX ----------------


@opportunity_router.get("/{opp_id}/export-costs", response_model=list[ExportCostItemOut])
def list_export_costs(
    opp_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[ExportCostItemOut]:
    return OpportunityProfitService.list_export_costs(db, opp_id, ctx)


@opportunity_router.post(
    "/{opp_id}/export-costs",
    response_model=ExportCostItemOut,
    status_code=status.HTTP_201_CREATED,
)
def add_export_cost(
    opp_id: UUID,
    payload: ExportCostItemCreate,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> ExportCostItemOut:
    return OpportunityProfitService.add_export_cost(db, opp_id, ctx, payload)


@opportunity_router.patch("/{opp_id}/export-costs/{cost_id}", response_model=ExportCostItemOut)
def update_export_cost(
    opp_id: UUID,
    cost_id: UUID,
    payload: ExportCostItemUpdate,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> ExportCostItemOut:
    return OpportunityProfitService.update_export_cost(db, opp_id, cost_id, ctx, payload)


@opportunity_router.post("/{opp_id}/export-costs/{cost_id}/remove")
def remove_export_cost(
    opp_id: UUID,
    cost_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    return OpportunityProfitService.remove_export_cost(db, opp_id, cost_id, ctx)


@opportunity_router.get(
    "/{opp_id}/export-cost-allocations", response_model=ExportCostAllocationSummaryOut
)
def get_cost_allocations(
    opp_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> ExportCostAllocationSummaryOut:
    return OpportunityProfitService.get_cost_allocation_summary(db, opp_id, ctx)


@opportunity_router.put(
    "/{opp_id}/export-cost-allocations", response_model=ExportCostAllocationSummaryOut
)
def update_cost_allocations(
    opp_id: UUID,
    payload: ExportCostAllocationsUpdate,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> ExportCostAllocationSummaryOut:
    return OpportunityProfitService.update_cost_allocations(db, opp_id, ctx, payload)


@opportunity_router.post(
    "/{opp_id}/fx-rate-requests",
    response_model=FxRateRequestOut,
    status_code=status.HTTP_201_CREATED,
)
def create_fx_rate_request(
    opp_id: UUID,
    payload: FxRateRequestCreate,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> FxRateRequestOut:
    return OpportunityProfitService.create_fx_rate_request(db, opp_id, ctx, payload)


@opportunity_router.get("/{opp_id}/profit-versions", response_model=list[ProfitVersionOut])
def list_profit_versions(
    opp_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[ProfitVersionOut]:
    return OpportunityProfitService.list_profit_versions(db, opp_id, ctx)


@opportunity_router.post(
    "/{opp_id}/profit-versions",
    response_model=ProfitVersionOut,
    status_code=status.HTTP_201_CREATED,
)
def create_profit_version(
    opp_id: UUID,
    payload: ProfitVersionCreateRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> ProfitVersionOut:
    return OpportunityProfitService.create_profit_version(db, opp_id, ctx, payload)


@opportunity_router.get("/{opp_id}/profit-versions/compare")
def compare_profit_versions(
    opp_id: UUID,
    version_a: int = Query(..., ge=1),
    version_b: int = Query(..., ge=1),
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return OpportunityProfitService.compare_profit_versions(
        db, opp_id, ctx, version_a=version_a, version_b=version_b
    )


# ---------------- Quotations ----------------


@opportunity_router.get("/{opp_id}/quotations", response_model=list[QuotationOut])
def list_opportunity_quotations(
    opp_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[QuotationOut]:
    return OpportunityQuotationService.list_quotations_for_opportunity(db, opp_id, ctx)


@opportunity_router.post(
    "/{opp_id}/quotations", response_model=QuotationOut, status_code=status.HTTP_201_CREATED
)
def create_opportunity_quotation(
    opp_id: UUID,
    payload: QuotationCreateRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> QuotationOut:
    return OpportunityQuotationService.create_quotation_version(db, opp_id, ctx, payload)


# ---------------- Engagement: Negotiations, Activities, Timeline & Next Actions ----------------


@opportunity_router.get("/{opp_id}/negotiation-notes", response_model=list[NegotiationNoteOut])
def list_negotiation_notes(
    opp_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[NegotiationNoteOut]:
    return OpportunityEngagementService.list_negotiation_notes(db, opp_id, ctx)


@opportunity_router.post(
    "/{opp_id}/negotiation-notes",
    response_model=NegotiationNoteOut,
    status_code=status.HTTP_201_CREATED,
)
def create_negotiation_note(
    opp_id: UUID,
    payload: NegotiationNoteCreate,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> NegotiationNoteOut:
    return OpportunityEngagementService.create_negotiation_note(db, opp_id, ctx, payload)


@opportunity_router.patch(
    "/{opp_id}/negotiation-notes/{note_id}", response_model=NegotiationNoteOut
)
def update_negotiation_note(
    opp_id: UUID,
    note_id: UUID,
    payload: NegotiationNoteUpdate,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> NegotiationNoteOut:
    return OpportunityEngagementService.update_negotiation_note(db, opp_id, note_id, ctx, payload)


@opportunity_router.post("/{opp_id}/activities", status_code=status.HTTP_201_CREATED)
def create_opportunity_activity(
    opp_id: UUID,
    payload: OpportunityActivityCreate,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return OpportunityEngagementService.create_opportunity_activity(db, opp_id, ctx, payload)


@opportunity_router.post("/{opp_id}/activities/link")
def link_existing_activity(
    opp_id: UUID,
    payload: LinkExistingActivityRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return OpportunityEngagementService.link_existing_activity(db, opp_id, ctx, payload)


@opportunity_router.get("/{opp_id}/timeline")
def get_opportunity_timeline(
    opp_id: UUID,
    event_kind: str | None = Query(default=None),
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return OpportunityEngagementService.get_unified_timeline(
        db, opp_id, ctx, event_kind=event_kind
    )


@opportunity_router.get(
    "/{opp_id}/next-actions", response_model=list[OpportunityNextActionOut]
)
def list_opportunity_next_actions(
    opp_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[OpportunityNextActionOut]:
    return OpportunityEngagementService.list_opportunity_next_actions(db, opp_id, ctx)


@opportunity_router.post(
    "/{opp_id}/next-actions",
    response_model=OpportunityNextActionOut,
    status_code=status.HTTP_201_CREATED,
)
def create_opportunity_next_action(
    opp_id: UUID,
    payload: OpportunityNextActionCreate,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> OpportunityNextActionOut:
    return OpportunityEngagementService.create_next_action(db, opp_id, ctx, payload)


# ---------------- Order Links (N-N with 05-export-order) ----------------


@opportunity_router.get(
    "/{opp_id}/order-links", response_model=list[OpportunityOrderLinkOut]
)
def list_opportunity_order_links(
    opp_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[OpportunityOrderLinkOut]:
    return OpportunityOrderLinkService.list_links_for_opportunity(db, opp_id, ctx)


@opportunity_router.post(
    "/{opp_id}/order-links",
    response_model=OpportunityOrderLinkOut,
    status_code=status.HTTP_201_CREATED,
)
def link_order_to_opportunity(
    opp_id: UUID,
    payload: OpportunityOrderLinkCreate,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> OpportunityOrderLinkOut:
    return OpportunityOrderLinkService.link_order_to_opportunity(db, opp_id, ctx, payload)


# ---------------- Top-level Approvals, Quotations, Next Actions, Order Allocations, Alerts & Reports ----------------


@opportunity_ops_router.get(
    "/opportunity-priority-proposals", response_model=list[OpportunityPriorityProposalOut]
)
def list_priority_proposals(
    decision_status: str | None = Query(default=None),
    opportunity_id: UUID | None = Query(default=None),
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[OpportunityPriorityProposalOut]:
    return OpportunityService.list_priority_proposals(
        db, ctx, decision_status=decision_status, opportunity_id=opportunity_id
    )


@opportunity_ops_router.post(
    "/opportunity-priority-proposals/{proposal_id}/decide",
    response_model=OpportunityPriorityProposalOut,
)
def decide_priority_proposal(
    proposal_id: UUID,
    payload: OpportunityPriorityProposalDecide,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> OpportunityPriorityProposalOut:
    return OpportunityService.decide_priority_proposal(db, proposal_id, ctx, payload)


@opportunity_ops_router.get(
    "/opportunity-stage-requests", response_model=list[OpportunityStageRequestOut]
)
def list_stage_requests(
    decision_status: str | None = Query(default=None),
    request_kind: str | None = Query(default=None),
    opportunity_id: UUID | None = Query(default=None),
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[OpportunityStageRequestOut]:
    return OpportunityPipelineService.list_stage_requests(
        db,
        ctx,
        decision_status=decision_status,
        request_kind=request_kind,
        opportunity_id=opportunity_id,
    )


@opportunity_ops_router.post(
    "/opportunity-stage-requests/{request_id}/decide",
    response_model=OpportunityStageRequestOut,
)
def decide_stage_request(
    request_id: UUID,
    payload: OpportunityStageRequestDecide,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> OpportunityStageRequestOut:
    return OpportunityPipelineService.decide_stage_request(db, request_id, ctx, payload)


@opportunity_ops_router.get(
    "/opportunity-fx-rate-requests", response_model=list[FxRateRequestOut]
)
def list_fx_rate_requests(
    decision_status: str | None = Query(default=None),
    opportunity_id: UUID | None = Query(default=None),
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[FxRateRequestOut]:
    return OpportunityProfitService.list_fx_rate_requests(
        db, ctx, decision_status=decision_status, opportunity_id=opportunity_id
    )


@opportunity_ops_router.post(
    "/opportunity-fx-rate-requests/{request_id}/decide", response_model=FxRateRequestOut
)
def decide_fx_rate_request(
    request_id: UUID,
    payload: FxRateRequestDecide,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> FxRateRequestOut:
    return OpportunityProfitService.decide_fx_rate_request(db, request_id, ctx, payload)


@opportunity_ops_router.post(
    "/opportunity-profit-versions/{version_id}/confirm", response_model=ProfitVersionOut
)
def confirm_profit_version(
    version_id: UUID,
    payload: ProfitVersionConfirmRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> ProfitVersionOut:
    return OpportunityProfitService.confirm_profit_version(db, version_id, ctx, payload)


@opportunity_ops_router.get("/quotations", response_model=list[QuotationOut])
def list_all_quotations(
    approval_status: str | None = Query(default=None),
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[QuotationOut]:
    return OpportunityQuotationService.list_quotations(db, ctx, approval_status=approval_status)


@opportunity_ops_router.get("/quotations/{quotation_id}", response_model=QuotationOut)
def get_quotation(
    quotation_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> QuotationOut:
    return OpportunityQuotationService.get_quotation(db, quotation_id, ctx)


@opportunity_ops_router.patch("/quotations/{quotation_id}", response_model=QuotationOut)
def update_draft_quotation(
    quotation_id: UUID,
    payload: QuotationUpdateDraftRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> QuotationOut:
    return OpportunityQuotationService.update_draft_quotation(db, quotation_id, ctx, payload)


@opportunity_ops_router.post("/quotations/{quotation_id}/submit", response_model=QuotationOut)
def submit_quotation(
    quotation_id: UUID,
    payload: QuotationSubmitRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> QuotationOut:
    return OpportunityQuotationService.submit_for_approval(db, quotation_id, ctx, payload)


@opportunity_ops_router.post("/quotations/{quotation_id}/decide", response_model=QuotationOut)
def decide_quotation(
    quotation_id: UUID,
    payload: QuotationDecideRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> QuotationOut:
    return OpportunityQuotationService.decide_quotation(db, quotation_id, ctx, payload)


@opportunity_ops_router.post("/quotations/{quotation_id}/mark-sent", response_model=QuotationOut)
def mark_quotation_sent(
    quotation_id: UUID,
    payload: QuotationMarkSentRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> QuotationOut:
    return OpportunityQuotationService.mark_quotation_sent(db, quotation_id, ctx, payload)


@opportunity_ops_router.get("/quotations/{quotation_id}/pdf")
def download_quotation_pdf(
    quotation_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> Response:
    pdf_bytes, filename = OpportunityQuotationService.render_quotation_pdf(db, quotation_id, ctx)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )


@opportunity_ops_router.get(
    "/opportunity-next-actions", response_model=list[OpportunityNextActionOut]
)
def list_global_next_actions(
    overdue_only: bool = Query(default=False),
    due_on_or_before: date | None = Query(default=None),
    assigned_to_me: bool = Query(default=False),
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[OpportunityNextActionOut]:
    return OpportunityEngagementService.list_next_actions_global(
        db,
        ctx,
        overdue_only=overdue_only,
        due_on_or_before=due_on_or_before,
        assigned_to_me=assigned_to_me,
    )


@opportunity_ops_router.patch(
    "/opportunity-next-actions/{na_id}/status", response_model=OpportunityNextActionOut
)
def update_opportunity_next_action_status(
    na_id: UUID,
    payload: OpportunityNextActionUpdateStatus,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> OpportunityNextActionOut:
    return OpportunityEngagementService.update_next_action_status(db, na_id, ctx, payload)


@opportunity_ops_router.post(
    "/opportunity-next-actions/{na_id}/complete", response_model=OpportunityNextActionOut
)
def complete_opportunity_next_action(
    na_id: UUID,
    payload: OpportunityNextActionComplete,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> OpportunityNextActionOut:
    return OpportunityEngagementService.complete_next_action(db, na_id, ctx, payload)


@opportunity_ops_router.post(
    "/opportunity-next-actions/{na_id}/reschedule", response_model=OpportunityNextActionOut
)
def reschedule_opportunity_next_action(
    na_id: UUID,
    payload: OpportunityNextActionReschedule,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> OpportunityNextActionOut:
    return OpportunityEngagementService.reschedule_next_action(db, na_id, ctx, payload)


@opportunity_ops_router.get("/export-orders/{order_id}/order-links")
def list_order_links_for_order(
    order_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return OpportunityOrderLinkService.list_links_for_order(db, order_id, ctx)


@opportunity_ops_router.put("/export-orders/{order_id}/profit-allocations")
def allocate_order_profit(
    order_id: UUID,
    payload: OrderProfitAllocationsPut,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return OpportunityOrderLinkService.allocate_order_profit(db, order_id, ctx, payload)


# ---------------- Alerts & Department Thresholds ----------------


@opportunity_ops_router.get("/opportunity-alerts")
def list_opportunity_alerts(
    status_filter: str | None = Query(default=None, alias="status"),
    alert_type: str | None = Query(default=None),
    assigned_to_me: bool = Query(default=False),
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return OpportunityAlertService.list_alerts(
        db,
        ctx,
        status_filter=status_filter,
        alert_type=alert_type,
        assigned_to_me=assigned_to_me,
    )


@opportunity_ops_router.get("/opportunity-alerts/{alert_id}/history")
def get_opportunity_alert_history(
    alert_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return OpportunityAlertService.get_alert_history(db, alert_id, ctx)


@opportunity_ops_router.patch("/opportunity-alerts/{alert_id}/status")
def update_opportunity_alert_status(
    alert_id: UUID,
    payload: OpportunityAlertStatusUpdate,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return OpportunityAlertService.update_alert_status(db, alert_id, ctx, payload)


@opportunity_ops_router.post("/opportunity-alerts/run-sweep")
def run_opportunity_alerts_sweep(
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    from app.core.exceptions import ForbiddenError

    if not (ctx.role.value in {"director", "dept_manager", "group_manager"} or ctx.has_director_authority()):
        raise ForbiddenError("FORBIDDEN_SWEEP", "Không có quyền kích hoạt quét cảnh báo kinh doanh.")
    return OpportunityAlertService.run_sweep(db)


@opportunity_ops_router.get("/department-alert-thresholds")
def list_department_alert_thresholds(
    department_id: UUID | None = Query(default=None),
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return OpportunityAlertService.list_department_thresholds(
        db, ctx, department_id=department_id
    )


@opportunity_ops_router.put("/department-alert-thresholds")
def upsert_department_alert_threshold(
    payload: DepartmentAlertThresholdUpsert,
    department_id: UUID | None = Query(default=None),
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return OpportunityAlertService.upsert_department_threshold(
        db, ctx, payload, department_id=department_id
    )


# ---------------- 6 Management Metric Groups Reports ----------------


def _build_period_params(
    period: PeriodKind,
    date_from: date | None,
    date_to: date | None,
    compare_previous: bool,
    timezone_name: str,
) -> PeriodFilterParams:
    try:
        return PeriodFilterParams(
            period=period,
            date_from=date_from,
            date_to=date_to,
            compare_previous=compare_previous,
            timezone=timezone_name,
        )
    except Exception as exc:
        raise ValidationAppError("INVALID_PERIOD_FILTER", str(exc)) from exc


@opportunity_ops_router.get("/opportunity-reports/{metric_group}")
def get_opportunity_report(
    metric_group: str,
    period: PeriodKind = Query(default="this_month"),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    compare_previous: bool = Query(default=True),
    timezone_name: str = Query(default="Asia/Ho_Chi_Minh", alias="timezone"),
    group_id: UUID | None = Query(default=None),
    department_id: UUID | None = Query(default=None),
    owner_user_id: UUID | None = Query(default=None),
    buyer_id: UUID | None = Query(default=None),
    country_code: str | None = Query(default=None),
    product_group_id: UUID | None = Query(default=None),
    pipeline_stage: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    outcome_status: str | None = Query(default=None),
    estimated_profit_min: Decimal | None = Query(default=None),
    estimated_profit_max: Decimal | None = Query(default=None),
    actual_order_profit_min: Decimal | None = Query(default=None),
    actual_order_profit_max: Decimal | None = Query(default=None),
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    params = _build_period_params(period, date_from, date_to, compare_previous, timezone_name)
    return OpportunityAnalyticsService.get_report(
        db,
        ctx,
        metric_group,
        params,
        group_id=group_id,
        department_id=department_id,
        owner_user_id=owner_user_id,
        buyer_id=buyer_id,
        country_code=country_code,
        product_group_id=product_group_id,
        pipeline_stage=pipeline_stage,
        priority=priority,
        outcome_status=outcome_status,
        estimated_profit_min=estimated_profit_min,
        estimated_profit_max=estimated_profit_max,
        actual_order_profit_min=actual_order_profit_min,
        actual_order_profit_max=actual_order_profit_max,
    )


@opportunity_ops_router.post(
    "/opportunity-reports/{metric_group}/export-jobs",
    status_code=status.HTTP_202_ACCEPTED,
)
def enqueue_opportunity_report_export_job(
    metric_group: str,
    file_format: str = Query(default="xlsx"),
    period: PeriodKind = Query(default="this_month"),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    compare_previous: bool = Query(default=True),
    timezone_name: str = Query(default="Asia/Ho_Chi_Minh", alias="timezone"),
    group_id: UUID | None = Query(default=None),
    department_id: UUID | None = Query(default=None),
    owner_user_id: UUID | None = Query(default=None),
    buyer_id: UUID | None = Query(default=None),
    country_code: str | None = Query(default=None),
    product_group_id: UUID | None = Query(default=None),
    pipeline_stage: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    outcome_status: str | None = Query(default=None),
    estimated_profit_min: Decimal | None = Query(default=None),
    estimated_profit_max: Decimal | None = Query(default=None),
    actual_order_profit_min: Decimal | None = Query(default=None),
    actual_order_profit_max: Decimal | None = Query(default=None),
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    params = _build_period_params(period, date_from, date_to, compare_previous, timezone_name)
    return enqueue_opportunity_report_export(
        db,
        ctx,
        metric_group=metric_group,
        file_format=file_format,
        params=params,
        filters={
            "group_id": group_id,
            "department_id": department_id,
            "owner_user_id": owner_user_id,
            "buyer_id": buyer_id,
            "country_code": country_code,
            "product_group_id": product_group_id,
            "pipeline_stage": pipeline_stage,
            "priority": priority,
            "outcome_status": outcome_status,
            "estimated_profit_min": estimated_profit_min,
            "estimated_profit_max": estimated_profit_max,
            "actual_order_profit_min": actual_order_profit_min,
            "actual_order_profit_max": actual_order_profit_max,
        },
    )


@opportunity_ops_router.post("/opportunity-reports/{metric_group}/export")
def export_opportunity_report(
    metric_group: str,
    file_format: str = Query(default="xlsx"),
    period: PeriodKind = Query(default="this_month"),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    compare_previous: bool = Query(default=True),
    timezone_name: str = Query(default="Asia/Ho_Chi_Minh", alias="timezone"),
    group_id: UUID | None = Query(default=None),
    department_id: UUID | None = Query(default=None),
    owner_user_id: UUID | None = Query(default=None),
    buyer_id: UUID | None = Query(default=None),
    country_code: str | None = Query(default=None),
    product_group_id: UUID | None = Query(default=None),
    pipeline_stage: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    outcome_status: str | None = Query(default=None),
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> Response:
    params = _build_period_params(period, date_from, date_to, compare_previous, timezone_name)
    content, log_id = OpportunityAnalyticsService.export_report(
        db,
        ctx,
        metric_group,
        file_format,
        params,
        group_id=group_id,
        department_id=department_id,
        owner_user_id=owner_user_id,
        buyer_id=buyer_id,
        country_code=country_code,
        product_group_id=product_group_id,
        pipeline_stage=pipeline_stage,
        priority=priority,
        outcome_status=outcome_status,
    )
    media = (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        if file_format.lower() == "xlsx"
        else "application/pdf"
    )
    return Response(
        content=content,
        media_type=media,
        headers={
            "Content-Disposition": f"attachment; filename=vietdelta-opp-{metric_group}.{file_format.lower()}",
            "X-Export-Log-Id": str(log_id),
        },
    )
