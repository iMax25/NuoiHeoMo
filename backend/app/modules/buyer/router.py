from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.schemas import PaginatedResponse
from app.modules.buyer.engagement_service import BuyerEngagementService
from app.modules.buyer.schemas import (
    ActivityAdjustmentRequestInput,
    ActivityQualityAdjustRequest,
    AssigneeOptionOut,
    BuyerActivityCreateRequest,
    BuyerActivityEditHistoryOut,
    BuyerActivityOut,
    BuyerActivityUpdateRequest,
    BuyerAssignmentHistoryOut,
    BuyerAssignRequest,
    BuyerCreateRequest,
    BuyerNextActionOut,
    BuyerOut,
    BuyerPotentialDirectUpdateRequest,
    BuyerPotentialHistoryOut,
    BuyerPotentialProposalCreateRequest,
    BuyerPotentialProposalDecision,
    BuyerPotentialProposalOut,
    BuyerReassignRequest,
    BuyerRevokePriorityRequest,
    BuyerSpecialClassificationDirectRequest,
    BuyerStatusDirectUpdateRequest,
    BuyerStatusHistoryOut,
    BuyerStatusProposalCreateRequest,
    BuyerStatusRequestDecision,
    BuyerStatusRequestOut,
    BuyerUpdateRequest,
    ContactCreateRequest,
    ContactOut,
    ContactUpdateRequest,
    NextActionCancelRequest,
    NextActionCompleteRequest,
    NextActionCreateRequest,
    NextActionRescheduleRequest,
    PrimaryContactHistoryOut,
    ProposalCancelRequest,
    SetPrimaryContactRequest,
)
from app.modules.buyer.service import BuyerService
from app.shared.auth.context import AccessContext, get_current_access_context

buyer_router = APIRouter(prefix="/buyers", tags=["Module 01 — Buyers"])
buyer_engagement_router = APIRouter(tags=["Module 01 — Status, Potential, Activities & Next Actions"])


@buyer_router.get("/module-info")
def buyer_module_info(ctx: AccessContext = Depends(get_current_access_context)) -> dict[str, object]:
    BuyerService._ensure_business_read_allowed(ctx)
    return {
        "module": "01-buyer",
        "phase": "live-integrated",
        "actor_role": ctx.role.value,
        "data_scope": ctx.data_scope_label,
        "allowed_department_count": (
            "all" if ctx.allowed_department_ids is None else len(ctx.allowed_department_ids)
        ),
        "ports": {
            "02-opportunity": "connected",
            "05-export-order": "connected_minimal_core",
        },
    }


@buyer_router.get("/department-assignees", response_model=list[AssigneeOptionOut])
def list_department_assignees(
    department_id: UUID | None = Query(default=None),
    for_filter: bool = Query(default=False),
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[AssigneeOptionOut]:
    return BuyerService.list_department_assignees(
        db, ctx, department_id=department_id, for_filter=for_filter
    )


@buyer_router.get("", response_model=PaginatedResponse[BuyerOut])
def list_buyers(
    q: str | None = Query(default=None),
    country_code: str | None = Query(default=None),
    market_region_id: UUID | None = Query(default=None),
    product_group_id: UUID | None = Query(default=None),
    buyer_type: str | None = Query(default=None),
    buyer_source: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    potential_level: str | None = Query(default=None),
    assignment_status: str | None = Query(default=None),
    owner_user_id: UUID | None = Query(default=None),
    department_id: UUID | None = Query(default=None),
    overdue_only: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> PaginatedResponse[BuyerOut]:
    return BuyerService.list_buyers(
        db,
        ctx,
        q=q,
        country_code=country_code,
        market_region_id=market_region_id,
        product_group_id=product_group_id,
        buyer_type=buyer_type,
        buyer_source=buyer_source,
        status_filter=status_filter,
        potential_level=potential_level,
        assignment_status=assignment_status,
        owner_user_id=owner_user_id,
        department_id=department_id,
        overdue_only=overdue_only,
        page=page,
        page_size=page_size,
    )


@buyer_router.post("", response_model=BuyerOut, status_code=status.HTTP_201_CREATED)
def create_buyer(
    payload: BuyerCreateRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> BuyerOut:
    return BuyerService.create_buyer(db, ctx, payload)


@buyer_router.get("/{buyer_id}", response_model=BuyerOut)
def get_buyer(
    buyer_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> BuyerOut:
    return BuyerService.get_buyer(db, buyer_id, ctx)


@buyer_router.patch("/{buyer_id}", response_model=BuyerOut)
def update_buyer(
    buyer_id: UUID,
    payload: BuyerUpdateRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> BuyerOut:
    return BuyerService.update_buyer(db, buyer_id, ctx, payload)


# NOTE: By business rule (Section XXII), NO DELETE endpoint exists for Buyers.


@buyer_router.get("/{buyer_id}/contacts", response_model=list[ContactOut])
def list_contacts(
    buyer_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[ContactOut]:
    return BuyerService.list_contacts(db, buyer_id, ctx)


@buyer_router.post(
    "/{buyer_id}/contacts",
    response_model=ContactOut,
    status_code=status.HTTP_201_CREATED,
)
def add_contact(
    buyer_id: UUID,
    payload: ContactCreateRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> ContactOut:
    return BuyerService.add_contact(db, buyer_id, ctx, payload)


@buyer_router.patch("/{buyer_id}/contacts/{contact_id}", response_model=ContactOut)
def update_contact(
    buyer_id: UUID,
    contact_id: UUID,
    payload: ContactUpdateRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> ContactOut:
    return BuyerService.update_contact(db, buyer_id, contact_id, ctx, payload)


@buyer_router.post("/{buyer_id}/contacts/{contact_id}/set-primary", response_model=ContactOut)
def set_primary_contact(
    buyer_id: UUID,
    contact_id: UUID,
    payload: SetPrimaryContactRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> ContactOut:
    return BuyerService.set_primary_contact(db, buyer_id, contact_id, ctx, payload)


@buyer_router.get(
    "/{buyer_id}/primary-contact-history",
    response_model=list[PrimaryContactHistoryOut],
)
def list_primary_contact_history(
    buyer_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[PrimaryContactHistoryOut]:
    return BuyerService.list_primary_contact_history_out(db, buyer_id, ctx)


@buyer_router.post("/{buyer_id}/assign", response_model=BuyerOut)
def assign_buyer(
    buyer_id: UUID,
    payload: BuyerAssignRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> BuyerOut:
    return BuyerService.assign_buyer(db, buyer_id, ctx, payload)


@buyer_router.post("/{buyer_id}/reassign", response_model=BuyerOut)
def reassign_buyer(
    buyer_id: UUID,
    payload: BuyerReassignRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> BuyerOut:
    return BuyerService.reassign_buyer(db, buyer_id, ctx, payload)


@buyer_router.post("/{buyer_id}/revoke-priority", response_model=BuyerOut)
def revoke_priority(
    buyer_id: UUID,
    payload: BuyerRevokePriorityRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> BuyerOut:
    return BuyerService.revoke_priority(db, buyer_id, ctx, payload)


@buyer_router.get(
    "/{buyer_id}/assignment-history",
    response_model=list[BuyerAssignmentHistoryOut],
)
def list_assignment_history(
    buyer_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[BuyerAssignmentHistoryOut]:
    rows = BuyerService.list_assignment_history(db, buyer_id, ctx)
    return [BuyerAssignmentHistoryOut.model_validate(r) for r in rows]


# ---------------- Phase 2: Status, Special Classification & Potential ----------------


@buyer_router.post("/{buyer_id}/status", response_model=BuyerOut)
def update_buyer_status_direct(
    buyer_id: UUID,
    payload: BuyerStatusDirectUpdateRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> BuyerOut:
    return BuyerEngagementService.update_status_direct(db, buyer_id, ctx, payload)


@buyer_router.post("/{buyer_id}/special-classification", response_model=BuyerOut)
def update_buyer_special_classification_direct(
    buyer_id: UUID,
    payload: BuyerSpecialClassificationDirectRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> BuyerOut:
    return BuyerEngagementService.update_special_classification_direct(db, buyer_id, ctx, payload)


@buyer_router.post("/{buyer_id}/potential", response_model=BuyerOut)
def update_buyer_potential_direct(
    buyer_id: UUID,
    payload: BuyerPotentialDirectUpdateRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> BuyerOut:
    return BuyerEngagementService.update_potential_direct(db, buyer_id, ctx, payload)


@buyer_router.post(
    "/{buyer_id}/status-requests",
    response_model=BuyerStatusRequestOut,
    status_code=status.HTTP_201_CREATED,
)
def create_buyer_status_request(
    buyer_id: UUID,
    payload: BuyerStatusProposalCreateRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> BuyerStatusRequestOut:
    return BuyerEngagementService.create_status_request(db, buyer_id, ctx, payload)


@buyer_router.get("/{buyer_id}/status-history", response_model=list[BuyerStatusHistoryOut])
def list_buyer_status_history(
    buyer_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[BuyerStatusHistoryOut]:
    return BuyerEngagementService.list_status_history(db, buyer_id, ctx)


@buyer_router.post(
    "/{buyer_id}/potential-proposals",
    response_model=BuyerPotentialProposalOut,
    status_code=status.HTTP_201_CREATED,
)
def create_buyer_potential_proposal(
    buyer_id: UUID,
    payload: BuyerPotentialProposalCreateRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> BuyerPotentialProposalOut:
    return BuyerEngagementService.create_potential_proposal(db, buyer_id, ctx, payload)


@buyer_router.get(
    "/{buyer_id}/potential-history",
    response_model=list[BuyerPotentialHistoryOut],
)
def list_buyer_potential_history(
    buyer_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[BuyerPotentialHistoryOut]:
    return BuyerEngagementService.list_potential_history(db, buyer_id, ctx)


@buyer_router.get("/{buyer_id}/activities", response_model=list[BuyerActivityOut])
def list_buyer_activities(
    buyer_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[BuyerActivityOut]:
    return BuyerEngagementService.list_activities(db, buyer_id, ctx)


@buyer_router.post(
    "/{buyer_id}/activities",
    response_model=BuyerActivityOut,
    status_code=status.HTTP_201_CREATED,
)
def create_buyer_activity(
    buyer_id: UUID,
    payload: BuyerActivityCreateRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> BuyerActivityOut:
    return BuyerEngagementService.create_activity(db, buyer_id, ctx, payload)


@buyer_router.get("/{buyer_id}/next-actions", response_model=list[BuyerNextActionOut])
def list_buyer_next_actions(
    buyer_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[BuyerNextActionOut]:
    return BuyerEngagementService.list_buyer_next_actions(db, buyer_id, ctx)


@buyer_router.post(
    "/{buyer_id}/next-actions",
    response_model=BuyerNextActionOut,
    status_code=status.HTTP_201_CREATED,
)
def create_buyer_next_action(
    buyer_id: UUID,
    payload: NextActionCreateRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> BuyerNextActionOut:
    return BuyerEngagementService.create_next_action(db, buyer_id, ctx, payload)


# ---------------- Top-Level Approval, Activity & Next Action Endpoints ----------------


@buyer_engagement_router.get(
    "/buyer-status-requests",
    response_model=list[BuyerStatusRequestOut],
)
def list_status_requests(
    decision_status: str | None = Query(default=None),
    buyer_id: UUID | None = Query(default=None),
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[BuyerStatusRequestOut]:
    return BuyerEngagementService.list_status_requests(
        db, ctx, decision_status=decision_status, buyer_id=buyer_id
    )


@buyer_engagement_router.post(
    "/buyer-status-requests/{request_id}/decide",
    response_model=BuyerStatusRequestOut,
)
def decide_status_request(
    request_id: UUID,
    payload: BuyerStatusRequestDecision,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> BuyerStatusRequestOut:
    return BuyerEngagementService.decide_status_request(db, request_id, ctx, payload)


@buyer_engagement_router.post(
    "/buyer-status-requests/{request_id}/cancel",
    response_model=BuyerStatusRequestOut,
)
def cancel_status_request(
    request_id: UUID,
    payload: ProposalCancelRequest | None = None,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> BuyerStatusRequestOut:
    return BuyerEngagementService.cancel_status_request(db, request_id, ctx, payload)


@buyer_engagement_router.get(
    "/buyer-potential-proposals",
    response_model=list[BuyerPotentialProposalOut],
)
def list_potential_proposals(
    decision_status: str | None = Query(default=None),
    buyer_id: UUID | None = Query(default=None),
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[BuyerPotentialProposalOut]:
    return BuyerEngagementService.list_potential_proposals(
        db, ctx, decision_status=decision_status, buyer_id=buyer_id
    )


@buyer_engagement_router.post(
    "/buyer-potential-proposals/{proposal_id}/decide",
    response_model=BuyerPotentialProposalOut,
)
def decide_potential_proposal(
    proposal_id: UUID,
    payload: BuyerPotentialProposalDecision,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> BuyerPotentialProposalOut:
    return BuyerEngagementService.decide_potential_proposal(db, proposal_id, ctx, payload)


@buyer_engagement_router.post(
    "/buyer-potential-proposals/{proposal_id}/cancel",
    response_model=BuyerPotentialProposalOut,
)
def cancel_potential_proposal(
    proposal_id: UUID,
    payload: ProposalCancelRequest | None = None,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> BuyerPotentialProposalOut:
    return BuyerEngagementService.cancel_potential_proposal(db, proposal_id, ctx, payload)


@buyer_engagement_router.patch(
    "/buyer-activities/{activity_id}",
    response_model=BuyerActivityOut,
)
def update_buyer_activity(
    activity_id: UUID,
    payload: BuyerActivityUpdateRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> BuyerActivityOut:
    return BuyerEngagementService.update_activity(db, activity_id, ctx, payload)


@buyer_engagement_router.get(
    "/buyer-activities/{activity_id}/edit-history",
    response_model=list[BuyerActivityEditHistoryOut],
)
def list_buyer_activity_edit_history(
    activity_id: UUID,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[BuyerActivityEditHistoryOut]:
    return BuyerEngagementService.list_activity_edit_history(db, activity_id, ctx)


@buyer_engagement_router.post(
    "/buyer-activities/{activity_id}/request-adjustment",
    response_model=BuyerActivityOut,
)
def request_buyer_activity_adjustment(
    activity_id: UUID,
    payload: ActivityAdjustmentRequestInput,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> BuyerActivityOut:
    return BuyerEngagementService.request_activity_adjustment(db, activity_id, ctx, payload)


@buyer_engagement_router.patch(
    "/buyer-activities/{activity_id}/quality",
    response_model=BuyerActivityOut,
)
def adjust_activity_quality(
    activity_id: UUID,
    payload: ActivityQualityAdjustRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> BuyerActivityOut:
    return BuyerEngagementService.adjust_activity_quality(db, activity_id, ctx, payload)


@buyer_engagement_router.get("/next-actions", response_model=list[BuyerNextActionOut])
def list_pending_next_actions(
    overdue_only: bool = Query(default=False),
    due_on_or_before: date | None = Query(default=None),
    assigned_to_me: bool = Query(default=False),
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> list[BuyerNextActionOut]:
    return BuyerEngagementService.list_overdue_or_upcoming_next_actions(
        db,
        ctx,
        overdue_only=overdue_only,
        due_on_or_before=due_on_or_before,
        assigned_to_me=assigned_to_me,
    )


@buyer_engagement_router.post(
    "/next-actions/{next_action_id}/complete",
    response_model=BuyerNextActionOut,
)
def complete_next_action(
    next_action_id: UUID,
    payload: NextActionCompleteRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> BuyerNextActionOut:
    return BuyerEngagementService.complete_next_action(db, next_action_id, ctx, payload)


@buyer_engagement_router.post(
    "/next-actions/{next_action_id}/reschedule",
    response_model=BuyerNextActionOut,
)
def reschedule_next_action(
    next_action_id: UUID,
    payload: NextActionRescheduleRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> BuyerNextActionOut:
    return BuyerEngagementService.reschedule_next_action(db, next_action_id, ctx, payload)


@buyer_engagement_router.post(
    "/next-actions/{next_action_id}/cancel",
    response_model=BuyerNextActionOut,
)
def cancel_next_action(
    next_action_id: UUID,
    payload: NextActionCancelRequest,
    ctx: AccessContext = Depends(get_current_access_context),
    db: Session = Depends(get_db),
) -> BuyerNextActionOut:
    return BuyerEngagementService.cancel_next_action(db, next_action_id, ctx, payload)
