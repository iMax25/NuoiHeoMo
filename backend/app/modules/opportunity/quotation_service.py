"""Phase M2-4: Immutable Versioned Quotations, Multi-tier Approval & Unicode PDF Export (Sections 18-19)."""

from datetime import UTC, datetime
from decimal import Decimal
from io import BytesIO
from uuid import UUID
from xml.sax.saxutils import escape as xml_escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationAppError,
)
from app.core.pdf_utils import get_unicode_pdf_fonts
from app.modules.buyer.public_service import BuyerPublicService
from app.modules.opportunity.models import (
    Opportunity,
    OpportunityLineItem,
    OpportunityProfitVersion,
    OpportunityQuotation,
    OpportunityQuotationApproval,
    OpportunityQuotationItem,
    OpportunityStageHistory,
)
from app.modules.opportunity.schemas import (
    QuotationApprovalOut,
    QuotationCreateRequest,
    QuotationDecideRequest,
    QuotationItemOut,
    QuotationMarkSentRequest,
    QuotationOut,
    QuotationSubmitRequest,
    QuotationUpdateDraftRequest,
)
from app.modules.opportunity.service import (
    OpportunityService,
    _q4,
    _resolve_opportunity_fx,
    recalculate_opportunity_aggregates,
)
from app.shared.audit import AuditService
from app.shared.auth.context import AccessContext
from app.shared.enums import OpportunityStage, QuotationStatus, UserRole
from app.shared.models import Attachment, SystemSetting, User

QUANT_6 = Decimal("0.000001")


def _get_decimal_setting(db: Session, key: str, default: Decimal) -> Decimal:
    row = db.get(SystemSetting, key)
    if row and isinstance(row.value_json, dict):
        try:
            return Decimal(str(row.value_json.get("value", default)))
        except Exception:
            return default
    return default


def _evaluate_executive_approval_requirement(
    db: Session,
    *,
    total_selling_usd: Decimal,
    estimated_profit_usd: Decimal | None,
    estimated_margin_pct: Decimal | None,
) -> tuple[bool, str | None]:
    """Decision B6: Auto-detect when quotation exceeds Dept Manager authority."""
    min_margin = _get_decimal_setting(db, "quotation.dept_mgr_min_margin_pct", Decimal("5.00"))
    max_val = _get_decimal_setting(db, "quotation.dept_mgr_max_value_usd", Decimal("200000.0000"))

    reasons: list[str] = []
    if estimated_profit_usd is not None and estimated_profit_usd < Decimal("0"):
        reasons.append(f"Lợi nhuận dự kiến âm ({format(estimated_profit_usd, 'f')} USD)")
    if estimated_margin_pct is not None and estimated_margin_pct < min_margin:
        reasons.append(
            f"Biên lợi nhuận ({format(estimated_margin_pct.quantize(Decimal('0.01')), 'f')}%) thấp hơn ngưỡng tối thiểu Trưởng phòng ({format(min_margin, 'f')}%)"
        )
    if total_selling_usd > max_val:
        reasons.append(
            f"Tổng giá trị báo giá ({format(total_selling_usd, 'f')} USD) vượt hạn mức Trưởng phòng ({format(max_val, 'f')} USD)"
        )
    if reasons:
        return True, "; ".join(reasons)
    return False, None


class OpportunityQuotationService:
    @classmethod
    def create_quotation_version(
        cls,
        db: Session,
        opp_id: UUID,
        ctx: AccessContext,
        payload: QuotationCreateRequest,
    ) -> QuotationOut:
        """Create a new immutable Quotation version without overwriting or deleting older versions (Section 18)."""
        opp = OpportunityService.get_scoped_opportunity_or_404(db, opp_id, ctx)
        OpportunityService.ensure_can_mutate_opportunity(opp, ctx)
        recalculate_opportunity_aggregates(db, opp)

        if opp.pipeline_stage in {OpportunityStage.WON.value, OpportunityStage.LOST.value}:
            raise ConflictError(
                "OPPORTUNITY_CLOSED",
                "Không thể tạo phiên bản báo giá mới trên Opportunity đã Won hoặc Lost.",
            )

        if payload.file_attachment_id is not None:
            att = db.get(Attachment, payload.file_attachment_id)
            if att is None or not att.is_active or att.department_id != opp.department_id:
                raise ValidationAppError("INVALID_ATTACHMENT", "Tệp báo giá đính kèm không hợp lệ.")

        if payload.supersedes_quotation_id is not None:
            old_q = db.get(OpportunityQuotation, payload.supersedes_quotation_id)
            if old_q is None or old_q.opportunity_id != opp.id:
                raise ValidationAppError("INVALID_SUPERSEDED_QUOTATION", "Phiên bản báo giá cũ không thuộc Opportunity này.")
            if old_q.approval_status == QuotationStatus.APPROVED.value:
                old_q.approval_status = QuotationStatus.SUPERSEDED.value

        max_ver = (
            db.scalar(
                select(func.max(OpportunityQuotation.version_no)).where(
                    OpportunityQuotation.opportunity_id == opp.id
                )
            )
            or 0
        )
        ver_no = int(max_ver) + 1
        q_code = f"{opp.opportunity_code}-Q{ver_no:02d}"

        ccy = (payload.currency_code or opp.currency_code or "USD").strip().upper()
        fx_rate, _ = _resolve_opportunity_fx(db, opp, ccy)

        # Build quotation items from explicit payload or snapshot current active Opportunity Line Items
        q_items_data: list[dict] = []
        if payload.items:
            for idx, it in enumerate(payload.items, start=1):
                q_items_data.append(
                    {
                        "line_item_id": it.line_item_id,
                        "line_no": idx,
                        "product_group_id": it.product_group_id,
                        "product_name": it.product_name.strip(),
                        "product_specification": it.product_specification.strip()
                        if it.product_specification
                        else None,
                        "quantity": it.quantity,
                        "unit": it.unit.strip().upper() if it.unit else None,
                        "packaging": it.packaging.strip() if it.packaging else None,
                        "unit_selling_price": it.unit_selling_price,
                        "total_selling_amount": _q4(it.total_selling_amount),
                        "notes": it.notes.strip() if it.notes else None,
                    }
                )
        else:
            active_lines = list(
                db.scalars(
                    select(OpportunityLineItem)
                    .where(
                        OpportunityLineItem.opportunity_id == opp.id,
                        OpportunityLineItem.is_active.is_(True),
                    )
                    .order_by(OpportunityLineItem.line_no.asc())
                ).all()
            )
            if not active_lines:
                raise ValidationAppError(
                    "NO_LINE_ITEMS_FOR_QUOTATION",
                    "Opportunity chưa có dòng sản phẩm đang hoạt động để lập báo giá.",
                )
            for idx, ln in enumerate(active_lines, start=1):
                total_amt = _q4(Decimal(str(ln.estimated_selling_amount or Decimal("0.0000"))))
                q_items_data.append(
                    {
                        "line_item_id": ln.id,
                        "line_no": idx,
                        "product_group_id": ln.product_group_id,
                        "product_name": ln.product_name,
                        "product_specification": ln.product_specification,
                        "quantity": ln.quantity,
                        "unit": ln.unit,
                        "packaging": ln.packaging,
                        "unit_selling_price": ln.unit_selling_price,
                        "total_selling_amount": total_amt,
                        "notes": ln.notes,
                    }
                )

        total_selling = _q4(
            sum((d["total_selling_amount"] for d in q_items_data), Decimal("0.0000"))
        )
        total_selling_usd = _q4(total_selling * fx_rate)

        latest_pv = db.scalar(
            select(OpportunityProfitVersion)
            .where(OpportunityProfitVersion.opportunity_id == opp.id)
            .order_by(OpportunityProfitVersion.version_no.desc())
        )
        est_profit_usd = (
            latest_pv.estimated_profit_usd
            if latest_pv is not None
            else opp.estimated_profit_usd
        )
        est_margin_pct: Decimal | None = None
        if est_profit_usd is not None and total_selling_usd > Decimal("0"):
            est_margin_pct = (est_profit_usd * Decimal("100") / total_selling_usd).quantize(QUANT_6)

        req_exec, trig_reason = _evaluate_executive_approval_requirement(
            db,
            total_selling_usd=total_selling_usd,
            estimated_profit_usd=est_profit_usd,
            estimated_margin_pct=est_margin_pct,
        )

        now = datetime.now(UTC)
        q = OpportunityQuotation(
            opportunity_id=opp.id,
            department_id=opp.department_id,
            version_no=ver_no,
            quotation_code=q_code,
            quotation_date=payload.quotation_date or now.date(),
            currency_code=ccy,
            exchange_rate_to_usd=fx_rate,
            incoterms=(payload.incoterms or opp.incoterms or "").strip().upper() or None,
            payment_terms=(payload.payment_terms or opp.payment_terms or "").strip().upper() or None,
            payment_details=payload.payment_details or opp.payment_details,
            delivery_time=payload.delivery_time or opp.expected_delivery_time,
            validity_date=payload.validity_date,
            commercial_terms_note=payload.commercial_terms_note.strip()
            if payload.commercial_terms_note
            else None,
            total_selling_amount=total_selling,
            total_selling_usd=total_selling_usd,
            linked_profit_version_id=latest_pv.id if latest_pv else None,
            estimated_profit_usd=est_profit_usd,
            estimated_margin_pct=est_margin_pct,
            file_attachment_id=payload.file_attachment_id,
            approval_status=QuotationStatus.DRAFT.value,
            requires_executive_approval=req_exec,
            escalation_trigger_reason=trig_reason,
            prepared_by_user_id=ctx.user_id,
            supersedes_quotation_id=payload.supersedes_quotation_id,
            created_at=now,
            updated_at=now,
        )
        db.add(q)
        db.flush()

        for d in q_items_data:
            db.add(OpportunityQuotationItem(quotation_id=q.id, **d))

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=opp.department_id,
            module_name="02-opportunity",
            entity_type="opportunity_quotation",
            entity_id=q.id,
            action="opportunity_quotation.created",
            after_data={
                "quotation_code": q.quotation_code,
                "version_no": q.version_no,
                "total_selling_usd": format(q.total_selling_usd, "f"),
                "requires_executive_approval": q.requires_executive_approval,
            },
        )
        db.commit()
        return cls.get_quotation(db, q.id, ctx)

    @classmethod
    def update_draft_quotation(
        cls,
        db: Session,
        quotation_id: UUID,
        ctx: AccessContext,
        payload: QuotationUpdateDraftRequest,
    ) -> QuotationOut:
        """Only draft / revision_requested versions can be edited; approved/sent versions are strictly immutable (Section 18-19)."""
        q = cls._get_scoped_quotation_or_404(db, quotation_id, ctx)
        opp = OpportunityService.get_scoped_opportunity_or_404(db, q.opportunity_id, ctx)
        OpportunityService.ensure_can_mutate_opportunity(opp, ctx)

        if q.approval_status not in {
            QuotationStatus.DRAFT.value,
            QuotationStatus.REVISION_REQUESTED.value,
        }:
            raise ConflictError(
                "QUOTATION_IMMUTABLE_CREATE_NEW_VERSION",
                "Phiên bản báo giá đã gửi duyệt, đã phê duyệt hoặc đã gửi Buyer không được sửa đè. Vui lòng tạo phiên bản báo giá mới và thực hiện phê duyệt lại (Mục 18–19).",
            )

        if payload.quotation_date is not None:
            q.quotation_date = payload.quotation_date
        if payload.incoterms is not None:
            q.incoterms = payload.incoterms.strip().upper() or None
        if payload.payment_terms is not None:
            q.payment_terms = payload.payment_terms.strip().upper() or None
        if payload.payment_details is not None:
            q.payment_details = payload.payment_details.strip() or None
        if payload.delivery_time is not None:
            q.delivery_time = payload.delivery_time.strip() or None
        if payload.validity_date is not None:
            q.validity_date = payload.validity_date
        if payload.commercial_terms_note is not None:
            q.commercial_terms_note = payload.commercial_terms_note.strip() or None
        if payload.file_attachment_id is not None:
            att = db.get(Attachment, payload.file_attachment_id)
            if att is None or not att.is_active or att.department_id != opp.department_id:
                raise ValidationAppError("INVALID_ATTACHMENT", "Tệp báo giá đính kèm không hợp lệ.")
            q.file_attachment_id = att.id

        if payload.items is not None:
            for old_item in list(q.items):
                db.delete(old_item)
            db.flush()
            total_amt = Decimal("0.0000")
            for idx, it in enumerate(payload.items, start=1):
                amt = _q4(it.total_selling_amount)
                total_amt += amt
                db.add(
                    OpportunityQuotationItem(
                        quotation_id=q.id,
                        line_item_id=it.line_item_id,
                        line_no=idx,
                        product_group_id=it.product_group_id,
                        product_name=it.product_name.strip(),
                        product_specification=it.product_specification.strip()
                        if it.product_specification
                        else None,
                        quantity=it.quantity,
                        unit=it.unit.strip().upper() if it.unit else None,
                        packaging=it.packaging.strip() if it.packaging else None,
                        unit_selling_price=it.unit_selling_price,
                        total_selling_amount=amt,
                        notes=it.notes.strip() if it.notes else None,
                    )
                )
            q.total_selling_amount = _q4(total_amt)
            q.total_selling_usd = _q4(total_amt * Decimal(str(q.exchange_rate_to_usd)))

        recalculate_opportunity_aggregates(db, opp)
        if opp.estimated_profit_usd is not None:
            q.estimated_profit_usd = opp.estimated_profit_usd
            if q.total_selling_usd > Decimal("0"):
                q.estimated_margin_pct = (
                    q.estimated_profit_usd * Decimal("100") / q.total_selling_usd
                ).quantize(QUANT_6)

        req_exec, trig_reason = _evaluate_executive_approval_requirement(
            db,
            total_selling_usd=q.total_selling_usd,
            estimated_profit_usd=q.estimated_profit_usd,
            estimated_margin_pct=q.estimated_margin_pct,
        )
        q.requires_executive_approval = req_exec
        q.escalation_trigger_reason = trig_reason
        q.approval_status = QuotationStatus.DRAFT.value
        q.updated_at = datetime.now(UTC)

        db.commit()
        return cls.get_quotation(db, q.id, ctx)

    @classmethod
    def submit_for_approval(
        cls,
        db: Session,
        quotation_id: UUID,
        ctx: AccessContext,
        payload: QuotationSubmitRequest,
    ) -> QuotationOut:
        q = cls._get_scoped_quotation_or_404(db, quotation_id, ctx)
        opp = OpportunityService.get_scoped_opportunity_or_404(db, q.opportunity_id, ctx)
        OpportunityService.ensure_can_mutate_opportunity(opp, ctx)

        if q.approval_status not in {
            QuotationStatus.DRAFT.value,
            QuotationStatus.REVISION_REQUESTED.value,
        }:
            raise ConflictError(
                "QUOTATION_CANNOT_SUBMIT",
                "Chỉ có thể gửi duyệt phiên bản báo giá đang ở trạng thái Nháp hoặc Yêu cầu chỉnh sửa.",
            )
        if not q.items:
            raise ValidationAppError("EMPTY_QUOTATION", "Báo giá phải có ít nhất 1 dòng sản phẩm.")

        now = datetime.now(UTC)
        q.approval_status = QuotationStatus.PENDING_DEPT_APPROVAL.value
        q.updated_at = now

        db.add(
            OpportunityQuotationApproval(
                quotation_id=q.id,
                department_id=q.department_id,
                step_role=ctx.role.value,
                action="submitted",
                actor_user_id=ctx.user_id,
                comment=payload.comment.strip() if payload.comment else "Gửi yêu cầu phê duyệt báo giá",
                acted_at=now,
            )
        )
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=q.department_id,
            module_name="02-opportunity",
            entity_type="opportunity_quotation",
            entity_id=q.id,
            action="opportunity_quotation.submitted",
            after_data={"approval_status": q.approval_status},
        )
        db.commit()
        return cls.get_quotation(db, q.id, ctx)

    @classmethod
    def decide_quotation(
        cls,
        db: Session,
        quotation_id: UUID,
        ctx: AccessContext,
        payload: QuotationDecideRequest,
    ) -> QuotationOut:
        """Multi-tier approval: Dept Mgr (within authority) -> Group Mgr (review & forward) -> Director (above authority)."""
        q = cls._get_scoped_quotation_or_404(db, quotation_id, ctx)
        now = datetime.now(UTC)
        action = payload.action
        comment = payload.comment.strip()

        if q.approval_status == QuotationStatus.PENDING_DEPT_APPROVAL.value:
            is_dept_mgr = (
                ctx.role == UserRole.DEPT_MANAGER and ctx.department_id == q.department_id
            )
            if not (is_dept_mgr or ctx.has_director_authority(q.department_id)):
                raise ForbiddenError(
                    "FORBIDDEN_QUOTATION_DEPT_APPROVAL",
                    "Báo giá đang chờ Trưởng phòng quản lý phòng này kiểm tra và phê duyệt.",
                )
            if action == "approved":
                if q.requires_executive_approval and not ctx.has_director_authority(q.department_id):
                    raise ForbiddenError(
                        "QUOTATION_EXCEEDS_DEPT_AUTHORITY",
                        f"Báo giá vượt thẩm quyền Trưởng phòng ({q.escalation_trigger_reason}). Vui lòng chọn 'Trình vượt cấp lên Trưởng nhóm' (forwarded_to_group).",
                    )
                q.approval_status = QuotationStatus.APPROVED.value
                q.approved_by_user_id = ctx.user_id
                q.approved_at = now
                step_role = ctx.role.value
            elif action == "forwarded_to_group":
                q.approval_status = QuotationStatus.PENDING_GROUP_REVIEW.value
                q.requires_executive_approval = True
                if not q.escalation_trigger_reason:
                    q.escalation_trigger_reason = f"Trưởng phòng chủ động trình vượt cấp: {comment}"
                step_role = ctx.role.value
            elif action == "revision_requested":
                q.approval_status = QuotationStatus.REVISION_REQUESTED.value
                step_role = ctx.role.value
            elif action == "rejected":
                q.approval_status = QuotationStatus.REJECTED.value
                step_role = ctx.role.value
            else:
                raise ValidationAppError("INVALID_APPROVAL_ACTION", "Hành động không hợp lệ ở bước Trưởng phòng.")

        elif q.approval_status == QuotationStatus.PENDING_GROUP_REVIEW.value:
            is_group_mgr = (
                ctx.role == UserRole.GROUP_MANAGER and ctx.can_read_department(q.department_id)
            )
            if not (is_group_mgr or ctx.has_director_authority(q.department_id)):
                raise ForbiddenError(
                    "FORBIDDEN_QUOTATION_GROUP_REVIEW",
                    "Báo giá vượt thẩm quyền đang chờ Trưởng nhóm xem xét và chuyển Giám đốc phê duyệt.",
                )
            if action == "endorsed_to_director":
                q.approval_status = QuotationStatus.PENDING_DIRECTOR_APPROVAL.value
                step_role = UserRole.GROUP_MANAGER.value
            elif action == "approved" and ctx.has_director_authority(q.department_id):
                q.approval_status = QuotationStatus.APPROVED.value
                q.approved_by_user_id = ctx.user_id
                q.approved_at = now
                step_role = UserRole.DIRECTOR.value
            elif action == "revision_requested":
                q.approval_status = QuotationStatus.REVISION_REQUESTED.value
                step_role = ctx.role.value
            elif action == "rejected":
                q.approval_status = QuotationStatus.REJECTED.value
                step_role = ctx.role.value
            else:
                raise ValidationAppError(
                    "INVALID_GROUP_ACTION",
                    "Ở bước Trưởng nhóm chỉ được chuyển tiếp lên Giám đốc (endorsed_to_director), yêu cầu chỉnh sửa hoặc từ chối.",
                )

        elif q.approval_status == QuotationStatus.PENDING_DIRECTOR_APPROVAL.value:
            if not ctx.has_director_authority(q.department_id):
                raise ForbiddenError(
                    "FORBIDDEN_QUOTATION_DIRECTOR_APPROVAL",
                    "Báo giá đang chờ Giám đốc phê duyệt cuối cùng.",
                )
            if action == "approved":
                q.approval_status = QuotationStatus.APPROVED.value
                q.approved_by_user_id = ctx.user_id
                q.approved_at = now
                step_role = UserRole.DIRECTOR.value
            elif action == "revision_requested":
                q.approval_status = QuotationStatus.REVISION_REQUESTED.value
                step_role = UserRole.DIRECTOR.value
            elif action == "rejected":
                q.approval_status = QuotationStatus.REJECTED.value
                step_role = UserRole.DIRECTOR.value
            else:
                raise ValidationAppError("INVALID_DIRECTOR_ACTION", "Hành động phê duyệt không hợp lệ ở cấp Giám đốc.")
        else:
            raise ConflictError(
                "QUOTATION_NOT_PENDING_APPROVAL",
                "Phiên bản báo giá này hiện không ở trạng thái chờ phê duyệt.",
            )

        q.updated_at = now
        db.add(
            OpportunityQuotationApproval(
                quotation_id=q.id,
                department_id=q.department_id,
                step_role=step_role,
                action=action,
                actor_user_id=ctx.user_id,
                comment=comment,
                acted_at=now,
            )
        )
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=q.department_id,
            module_name="02-opportunity",
            entity_type="opportunity_quotation",
            entity_id=q.id,
            action=f"opportunity_quotation.{action}",
            after_data={"approval_status": q.approval_status},
            reason=comment,
        )
        db.commit()
        return cls.get_quotation(db, q.id, ctx)

    @classmethod
    def mark_quotation_sent(
        cls,
        db: Session,
        quotation_id: UUID,
        ctx: AccessContext,
        payload: QuotationMarkSentRequest,
    ) -> QuotationOut:
        """Section 19: Strictly block official sending before valid approval."""
        q = cls._get_scoped_quotation_or_404(db, quotation_id, ctx)
        opp = OpportunityService.get_scoped_opportunity_or_404(db, q.opportunity_id, ctx)
        OpportunityService.ensure_can_mutate_opportunity(opp, ctx)

        if q.approval_status != QuotationStatus.APPROVED.value:
            raise ConflictError(
                "QUOTATION_NOT_APPROVED",
                "Không thể gửi báo giá chính thức cho Buyer trước khi có phê duyệt hợp lệ (Mục 19).",
            )

        now = datetime.now(UTC)
        q.approval_status = QuotationStatus.SENT.value
        q.sent_at = now
        q.sent_by_user_id = ctx.user_id
        q.sent_channel = payload.sent_channel
        q.updated_at = now

        # Auto-advance Pipeline to quotation_sent if currently in early stages (1-3)
        if opp.pipeline_stage in {
            OpportunityStage.IDENTIFIED_NEED.value,
            OpportunityStage.INQUIRY_RFQ_RECEIVED.value,
            OpportunityStage.SOURCING_COSTING.value,
        } and not opp.is_on_hold:
            prev_st = opp.pipeline_stage
            opp.pipeline_stage = OpportunityStage.QUOTATION_SENT.value
            opp.stage_entered_at = now
            opp.updated_by_user_id = ctx.user_id
            opp.updated_at = now
            db.add(
                OpportunityStageHistory(
                    opportunity_id=opp.id,
                    department_id=opp.department_id,
                    from_stage=prev_st,
                    to_stage=OpportunityStage.QUOTATION_SENT.value,
                    event_type="auto_quotation_sent",
                    reason=f"Tự động cập nhật khi gửi báo giá đã duyệt {q.quotation_code}",
                    acted_by_user_id=ctx.user_id,
                    acted_at=now,
                )
            )

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=q.department_id,
            module_name="02-opportunity",
            entity_type="opportunity_quotation",
            entity_id=q.id,
            action="opportunity_quotation.sent",
            after_data={"quotation_code": q.quotation_code, "sent_channel": q.sent_channel},
            reason=payload.note,
        )
        db.commit()
        return cls.get_quotation(db, q.id, ctx)

    @classmethod
    def render_quotation_pdf(
        cls, db: Session, quotation_id: UUID, ctx: AccessContext
    ) -> tuple[bytes, str]:
        q = cls._get_scoped_quotation_or_404(db, quotation_id, ctx)
        opp = OpportunityService.get_scoped_opportunity_or_404(db, q.opportunity_id, ctx)
        buyer_dto = BuyerPublicService.get_buyer_summary(db, opp.buyer_id, ctx)

        reg_font, bold_font = get_unicode_pdf_fonts()
        buf = BytesIO()
        doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=36, rightMargin=36, topMargin=36, bottomMargin=36)
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle("QTitle", parent=styles["Title"], fontName=bold_font, fontSize=15)
        normal_style = ParagraphStyle("QNorm", parent=styles["Normal"], fontName=reg_font, fontSize=9.5, leading=13)
        bold_style = ParagraphStyle("QBold", parent=styles["Normal"], fontName=bold_font, fontSize=9.5, leading=13)

        elems = [
            Paragraph("VIET DELTA INDUSTRIAL CO., LTD. — BÁO GIÁ XUẤT KHẨU", title_style),
            Spacer(1, 8),
            Paragraph(
                f"<b>Mã báo giá:</b> {xml_escape(q.quotation_code)} &nbsp;|&nbsp; "
                f"<b>Ngày lập:</b> {q.quotation_date.strftime('%d/%m/%Y')} &nbsp;|&nbsp; "
                f"<b>Trạng thái:</b> {xml_escape(q.approval_status.upper())}",
                normal_style,
            ),
            Paragraph(
                f"<b>Khách hàng (Buyer):</b> {xml_escape(buyer_dto.display_name)} ({xml_escape(buyer_dto.buyer_code)})",
                normal_style,
            ),
            Paragraph(
                f"<b>Điều kiện thương mại:</b> Incoterms {xml_escape(q.incoterms or '-')} · "
                f"Thanh toán {xml_escape(q.payment_terms or '-')} · "
                f"Giao hàng {xml_escape(q.delivery_time or '-')} · "
                f"Đồng tiền {xml_escape(q.currency_code)}",
                normal_style,
            ),
            Spacer(1, 12),
        ]

        rows = [
            [
                Paragraph("<b>STT</b>", bold_style),
                Paragraph("<b>Sản phẩm & Quy cách</b>", bold_style),
                Paragraph("<b>Số lượng</b>", bold_style),
                Paragraph("<b>Đơn giá</b>", bold_style),
                Paragraph(f"<b>Thành tiền ({xml_escape(q.currency_code)})</b>", bold_style),
            ]
        ]
        for item in q.items:
            spec_part = f"<br/>{xml_escape(item.product_specification)}" if item.product_specification else ""
            qty_str = f"{format(item.quantity, 'f')} {item.unit or ''}".strip() if item.quantity else "-"
            up_str = format(item.unit_selling_price, "f") if item.unit_selling_price is not None else "-"
            rows.append(
                [
                    Paragraph(str(item.line_no), normal_style),
                    Paragraph(f"{xml_escape(item.product_name)}{spec_part}", normal_style),
                    Paragraph(xml_escape(qty_str), normal_style),
                    Paragraph(xml_escape(up_str), normal_style),
                    Paragraph(format(item.total_selling_amount, "f"), normal_style),
                ]
            )
        rows.append(
            [
                Paragraph("", normal_style),
                Paragraph("<b>TỔNG GIÁ TRỊ BÁO GIÁ</b>", bold_style),
                Paragraph("", normal_style),
                Paragraph("", normal_style),
                Paragraph(f"<b>{format(q.total_selling_amount, 'f')} {xml_escape(q.currency_code)}</b>", bold_style),
            ]
        )

        tbl = Table(rows, colWidths=[35, 225, 80, 85, 95])
        tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e3a5f")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#f1f5f9")),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        elems.append(tbl)
        if q.commercial_terms_note:
            elems.append(Spacer(1, 10))
            elems.append(Paragraph(f"<b>Ghi chú thương mại:</b> {xml_escape(q.commercial_terms_note)}", normal_style))
        doc.build(elems)
        return buf.getvalue(), f"{q.quotation_code}.pdf"

    @classmethod
    def list_quotations_for_opportunity(
        cls, db: Session, opp_id: UUID, ctx: AccessContext
    ) -> list[QuotationOut]:
        opp = OpportunityService.get_scoped_opportunity_or_404(db, opp_id, ctx)
        rows = list(
            db.scalars(
                select(OpportunityQuotation)
                .options(
                    selectinload(OpportunityQuotation.items),
                    selectinload(OpportunityQuotation.approvals),
                )
                .where(OpportunityQuotation.opportunity_id == opp.id)
                .order_by(OpportunityQuotation.version_no.desc())
            ).all()
        )
        return [cls._to_quotation_out(db, r) for r in rows]

    @classmethod
    def list_quotations(
        cls,
        db: Session,
        ctx: AccessContext,
        *,
        approval_status: str | None = None,
    ) -> list[QuotationOut]:
        OpportunityService.ensure_business_read_allowed(ctx)
        stmt = select(OpportunityQuotation).options(
            selectinload(OpportunityQuotation.items),
            selectinload(OpportunityQuotation.approvals),
        )
        if ctx.role == UserRole.SALES_REP:
            opp_sub = select(Opportunity.id).where(
                Opportunity.department_id == ctx.department_id,
                Opportunity.owner_user_id == ctx.user_id,
            )
            stmt = stmt.where(OpportunityQuotation.opportunity_id.in_(opp_sub))
        elif ctx.role == UserRole.DEPT_MANAGER:
            stmt = stmt.where(OpportunityQuotation.department_id == ctx.department_id)
        elif ctx.allowed_department_ids is not None:
            if not ctx.allowed_department_ids:
                return []
            stmt = stmt.where(
                OpportunityQuotation.department_id.in_(ctx.allowed_department_ids)
            )
        if approval_status:
            stmt = stmt.where(OpportunityQuotation.approval_status == approval_status)
        rows = list(db.scalars(stmt.order_by(OpportunityQuotation.updated_at.desc())).all())
        return [cls._to_quotation_out(db, r) for r in rows]

    @classmethod
    def get_quotation(
        cls, db: Session, quotation_id: UUID, ctx: AccessContext
    ) -> QuotationOut:
        q = cls._get_scoped_quotation_or_404(db, quotation_id, ctx)
        return cls._to_quotation_out(db, q)

    @classmethod
    def _get_scoped_quotation_or_404(
        cls, db: Session, quotation_id: UUID, ctx: AccessContext
    ) -> OpportunityQuotation:
        OpportunityService.ensure_business_read_allowed(ctx)
        q = db.scalar(
            select(OpportunityQuotation)
            .execution_options(populate_existing=True)
            .options(
                selectinload(OpportunityQuotation.items),
                selectinload(OpportunityQuotation.approvals),
            )
            .where(OpportunityQuotation.id == quotation_id)
        )
        if q is None:
            raise NotFoundError("QUOTATION_NOT_FOUND", "Không tìm thấy phiên bản báo giá.")
        # Verify visibility via scoped Opportunity lookup
        OpportunityService.get_scoped_opportunity_or_404(db, q.opportunity_id, ctx)
        return q

    @staticmethod
    def _to_quotation_out(db: Session, q: OpportunityQuotation) -> QuotationOut:
        opp = db.get(Opportunity, q.opportunity_id)
        user_ids = {q.prepared_by_user_id} | {a.actor_user_id for a in q.approvals}
        if q.approved_by_user_id:
            user_ids.add(q.approved_by_user_id)
        users = (
            {u.id: u.full_name for u in db.scalars(select(User).where(User.id.in_(user_ids))).all()}
            if user_ids
            else {}
        )
        return QuotationOut(
            id=q.id,
            opportunity_id=q.opportunity_id,
            opportunity_code=opp.opportunity_code if opp else None,
            opportunity_name=opp.opportunity_name if opp else None,
            department_id=q.department_id,
            version_no=q.version_no,
            quotation_code=q.quotation_code,
            quotation_date=q.quotation_date,
            currency_code=q.currency_code,
            exchange_rate_to_usd=q.exchange_rate_to_usd,
            incoterms=q.incoterms,
            payment_terms=q.payment_terms,
            payment_details=q.payment_details,
            delivery_time=q.delivery_time,
            validity_date=q.validity_date,
            commercial_terms_note=q.commercial_terms_note,
            total_selling_amount=q.total_selling_amount,
            total_selling_usd=q.total_selling_usd,
            linked_profit_version_id=q.linked_profit_version_id,
            estimated_profit_usd=q.estimated_profit_usd,
            estimated_margin_pct=q.estimated_margin_pct,
            file_attachment_id=q.file_attachment_id,
            approval_status=QuotationStatus(q.approval_status),
            requires_executive_approval=q.requires_executive_approval,
            escalation_trigger_reason=q.escalation_trigger_reason,
            prepared_by_user_id=q.prepared_by_user_id,
            prepared_by_name=users.get(q.prepared_by_user_id),
            approved_by_user_id=q.approved_by_user_id,
            approved_by_name=users.get(q.approved_by_user_id) if q.approved_by_user_id else None,
            approved_at=q.approved_at,
            sent_at=q.sent_at,
            sent_by_user_id=q.sent_by_user_id,
            sent_channel=q.sent_channel,
            supersedes_quotation_id=q.supersedes_quotation_id,
            items=[QuotationItemOut.model_validate(i) for i in q.items],
            approvals=[
                QuotationApprovalOut(
                    id=a.id,
                    step_role=a.step_role,
                    action=a.action,
                    actor_user_id=a.actor_user_id,
                    actor_name=users.get(a.actor_user_id),
                    comment=a.comment,
                    acted_at=a.acted_at,
                )
                for a in q.approvals
            ],
            created_at=q.created_at,
            updated_at=q.updated_at,
        )
