"""Phase 4: Intra-department duplicate block/merge & cross-department systematic observation."""

from datetime import UTC, datetime
from difflib import SequenceMatcher
from typing import Any
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationAppError,
)
from app.modules.buyer.engagement_service import (
    _recalculate_buyer_activity_timestamps,
    _sync_buyer_next_action_due_date,
)
from app.modules.buyer.master_service import BuyerMasterService
from app.modules.buyer.master_service import normalize_company_name as _normalize_company_name
from app.modules.buyer.models import (
    Buyer,
    BuyerActivity,
    BuyerAssignmentHistory,
    BuyerCodeAlias,
    BuyerContact,
    BuyerDuplicateFlag,
    BuyerMaster,
    BuyerNextAction,
    BuyerPotentialHistory,
    BuyerPotentialProposal,
    BuyerPrimaryContactHistory,
    BuyerProductInterest,
    BuyerStatusHistory,
    BuyerStatusRequest,
)
from app.modules.buyer.ports import get_opportunity_lifecycle_port
from app.modules.buyer.schemas import BuyerOut
from app.modules.buyer.service import BuyerService
from app.shared.audit import AuditService
from app.shared.auth.context import AccessContext
from app.shared.enums import UserRole
from app.shared.models import Department, SystemSetting


def _buyer_normalized_names(buyer: Buyer) -> list[str]:
    names: list[str] = []
    for raw in (buyer.legal_name, buyer.trading_name, buyer.abbreviated_name, buyer.display_name):
        norm = _normalize_company_name(raw)
        if norm and norm not in names:
            names.append(norm)
    return names


def _best_name_similarity(names_a: list[str], names_b: list[str]) -> tuple[float, bool]:
    best = 0.0
    exact = False
    for na in names_a:
        for nb in names_b:
            if na == nb:
                return (1.0, True)
            ratio = SequenceMatcher(None, na, nb).ratio()
            if ratio > best:
                best = ratio
    return (round(best, 4), exact)


def _get_fuzzy_threshold(db: Session) -> float:
    setting = db.get(SystemSetting, "duplicate.fuzzy_name_threshold")
    if setting and isinstance(setting.value_json, dict):
        try:
            return float(setting.value_json.get("value", 0.75))
        except (TypeError, ValueError):
            return 0.75
    return 0.75


def _canonical_pair(id1: UUID, id2: UUID) -> tuple[UUID, UUID]:
    return (id1, id2) if str(id1) < str(id2) else (id2, id1)


class DuplicateDisputeService:
    # ---------------- Intra-Department Definite Duplicate Hard-Block ----------------

    @classmethod
    def assert_no_intra_department_definite_duplicate(
        cls,
        db: Session,
        *,
        ctx: AccessContext,
        department_id: UUID,
        buyer_master_id: UUID | None = None,
        country_code: str | None = None,
        names: list[str | None] | None = None,
        normalized_domain: str | None = None,
        contact_emails_normalized: set[str] | None = None,
        exclude_buyer_id: UUID | None = None,
    ) -> None:
        """
        Hard-blocks creating or mutating a Buyer/Contact that definitely duplicates
        another active (non-merged) Buyer inside the SAME department.
        - Cross-department accounts on the same BuyerMaster remain 100% allowed.
        - Possible (fuzzy) intra-department duplicates remain allowed with warning flags.
        - Anti-leakage: for sales_rep colliding with another rep's Buyer in the same
          department, hides the existing Buyer's ID/code/name/owner.
        """
        norm_names: list[str] = []
        for raw in names or []:
            n = _normalize_company_name(raw)
            if n and n not in norm_names:
                norm_names.append(n)
        emails = {e.strip().lower() for e in (contact_emails_normalized or set()) if e and e.strip()}
        domain = normalized_domain.strip().lower() if normalized_domain else None
        cc = country_code.strip().upper() if country_code else None

        if not norm_names and not domain and not emails and buyer_master_id is None:
            return

        stmt = (
            select(Buyer)
            .options(selectinload(Buyer.contacts))
            .where(Buyer.department_id == department_id, Buyer.is_merged.is_(False))
        )
        if exclude_buyer_id is not None:
            stmt = stmt.where(Buyer.id != exclude_buyer_id)

        candidates = list(db.scalars(stmt).all())
        for other in candidates:
            signals: list[str] = []
            signal_labels: list[str] = []

            if buyer_master_id is not None and other.buyer_master_id == buyer_master_id:
                signals.append("same_buyer_master")
                signal_labels.append("đã có hồ sơ khai thác gắn cùng Master Buyer")

            if domain and other.normalized_domain and domain == other.normalized_domain:
                signals.append("same_domain")
                signal_labels.append("trùng tên miền website")

            if cc and norm_names and cc == other.country_code:
                _, exact_name = _best_name_similarity(norm_names, _buyer_normalized_names(other))
                if exact_name:
                    signals.append("same_company_name_and_country")
                    signal_labels.append("trùng tên công ty cùng quốc gia")

            if emails:
                other_emails = {
                    c.email_normalized
                    for c in other.contacts
                    if c.is_active and c.email_normalized
                }
                if emails.intersection(other_emails):
                    signals.append("same_contact_email")
                    signal_labels.append("trùng email người liên hệ")

            if signals:
                reasons_text = ", ".join(signal_labels)
                can_identify = (
                    ctx.role != UserRole.SALES_REP or other.owner_user_id == ctx.user_id
                )
                if can_identify:
                    raise ConflictError(
                        code="DUPLICATE_BUYER_INTRA_DEPARTMENT",
                        message=(
                            f"Không thể lưu do trùng rõ ràng với khách hàng "
                            f"{other.buyer_code} ({other.display_name}) trong cùng phòng kinh doanh "
                            f"({reasons_text}). Vui lòng sử dụng hồ sơ hiện có."
                        ),
                        details={
                            "match_signals": signals,
                            "existing_buyer_id": str(other.id),
                            "existing_buyer_code": other.buyer_code,
                            "existing_display_name": other.display_name,
                        },
                    )
                raise ConflictError(
                    code="DUPLICATE_BUYER_INTRA_DEPARTMENT",
                    message=(
                        f"Khách hàng này đã tồn tại trong phòng kinh doanh của bạn ({reasons_text}). "
                        "Hệ thống không cho phép tạo trùng rõ ràng trong cùng phòng; "
                        "vui lòng liên hệ Trưởng phòng để kiểm tra hoặc phân công."
                    ),
                    details={"match_signals": signals},
                )

    # ---------------- Duplicate Detection Engine ----------------

    @classmethod
    def scan_for_buyer(
        cls,
        db: Session,
        target_buyer: Buyer,
        *,
        visible_scopes: set[str] | None = None,
    ) -> int:
        """
        Scans target_buyer against all other non-merged Buyers across the system.
        - Cross-department creation is NEVER blocked.
        - Creates/updates BuyerDuplicateFlag rows separated cleanly by scope:
          intra_department (possible/legacy) | cross_department_same_group | cross_group.
        """
        if target_buyer.is_merged:
            return 0

        threshold = _get_fuzzy_threshold(db)
        dept_map = {d.id: d for d in db.scalars(select(Department)).all()}
        target_dept = dept_map.get(target_buyer.department_id)
        if target_dept is None:
            return 0

        target_names = _buyer_normalized_names(target_buyer)
        target_emails = set(
            db.scalars(
                select(BuyerContact.email_normalized).where(
                    BuyerContact.buyer_id == target_buyer.id,
                    BuyerContact.is_active.is_(True),
                    BuyerContact.email_normalized.is_not(None),
                )
            ).all()
        )

        # BUG-MD-02 fix (Plan A): Only scan intra-department duplicates here!
        # Cross-department multi-account sharing is observed cleanly via `/buyer-masters/multi-department`,
        # and cross-master fuzzy duplicates are scanned via `BuyerMasterService.scan_master_possible_duplicates`.
        others = list(
            db.scalars(
                select(Buyer)
                .options(selectinload(Buyer.contacts))
                .where(
                    Buyer.id != target_buyer.id,
                    Buyer.department_id == target_buyer.department_id,
                    Buyer.is_merged.is_(False),
                )
            ).all()
        )

        flagged_count = 0
        now = datetime.now(UTC)

        for other in others:
            other_dept = dept_map.get(other.department_id)
            if other_dept is None:
                continue

            same_country = target_buyer.country_code == other.country_code
            same_domain = bool(
                target_buyer.normalized_domain
                and other.normalized_domain
                and target_buyer.normalized_domain == other.normalized_domain
            )
            other_emails = {
                c.email_normalized
                for c in other.contacts
                if c.is_active and c.email_normalized
            }
            same_contact_email = bool(target_emails and other_emails and (target_emails & other_emails))

            sim, exact_name = _best_name_similarity(target_names, _buyer_normalized_names(other))

            match_level: str | None = None
            if same_domain or same_contact_email or (exact_name and same_country):
                match_level = "definite"
            elif same_country and sim >= threshold:
                match_level = "possible"

            if match_level is None:
                continue

            scope = "intra_department"
            group_id = target_dept.group_id
            default_status = "open"

            a_id, b_id = _canonical_pair(target_buyer.id, other.id)
            a_dept = target_buyer.department_id if a_id == target_buyer.id else other.department_id
            b_dept = other.department_id if a_id == target_buyer.id else target_buyer.department_id

            signals = {
                "name_similarity": sim,
                "exact_normalized_name": exact_name,
                "same_country": same_country,
                "same_domain": same_domain,
                "same_contact_email": same_contact_email,
            }

            existing = db.scalar(
                select(BuyerDuplicateFlag).where(
                    BuyerDuplicateFlag.buyer_a_id == a_id,
                    BuyerDuplicateFlag.buyer_b_id == b_id,
                )
            )
            if existing is None:
                new_flag = BuyerDuplicateFlag(
                    scope=scope,
                    match_level=match_level,
                    buyer_a_id=a_id,
                    buyer_b_id=b_id,
                    department_a_id=a_dept,
                    department_b_id=b_dept,
                    group_id=group_id,
                    match_signals=signals,
                    status=default_status,
                    created_at=now,
                    updated_at=now,
                )
                db.add(new_flag)
                db.flush()
                from app.modules.buyer.alerts_service import AlertEscalationService

                AlertEscalationService.sync_alert_for_duplicate_flag(db, new_flag, now=now)
                if visible_scopes is None or scope in visible_scopes:
                    flagged_count += 1
            elif existing.status in {"open", "monitoring"}:
                existing.match_level = match_level
                existing.match_signals = signals
                existing.updated_at = now
                from app.modules.buyer.alerts_service import AlertEscalationService

                AlertEscalationService.sync_alert_for_duplicate_flag(db, existing, now=now)

        return flagged_count

    @classmethod
    def scan_all_in_scope(cls, db: Session, ctx: AccessContext) -> int:
        cls._require_duplicate_viewer(ctx)
        if ctx.role == UserRole.DIRECTOR_ASSISTANT and not ctx.has_any_full_director_delegation():
            raise ForbiddenError(
                "FORBIDDEN_READ_ONLY_DELEGATION",
                "Quyền ủy quyền hiện tại không cho phép kích hoạt quét trùng lặp dữ liệu.",
            )
        stmt = select(Buyer).where(Buyer.is_merged.is_(False))
        visible_scopes: set[str] | None = None
        if ctx.role == UserRole.DEPT_MANAGER:
            if ctx.department_id is None:
                return 0
            stmt = stmt.where(Buyer.department_id == ctx.department_id)
            # H-08: Dept Manager MUST ONLY receive count of intra-department flags (no cross-dept existence oracle)
            visible_scopes = {"intra_department"}
        elif ctx.role == UserRole.GROUP_MANAGER:
            if ctx.allowed_department_ids is None or not ctx.allowed_department_ids:
                return 0
            stmt = stmt.where(Buyer.department_id.in_(ctx.allowed_department_ids))
            visible_scopes = {"intra_department", "cross_department_same_group"}
        elif ctx.allowed_department_ids is not None:
            if not ctx.allowed_department_ids:
                return 0
            stmt = stmt.where(Buyer.department_id.in_(ctx.allowed_department_ids))
            visible_scopes = {"intra_department"}
        buyers = list(db.scalars(stmt).all())
        total = 0
        for b in buyers:
            total += cls.scan_for_buyer(db, b, visible_scopes=visible_scopes)
        if BuyerMasterService.can_govern_master(ctx):
            masters = list(
                db.scalars(select(BuyerMaster).where(BuyerMaster.is_merged.is_(False))).all()
            )
            for m in masters:
                total += BuyerMasterService.scan_master_possible_duplicates(db, m)
        db.commit()
        return total

    # ---------------- Duplicate Flag Visibility & Dismiss ----------------

    @staticmethod
    def _require_duplicate_viewer(ctx: AccessContext) -> None:
        if ctx.role == UserRole.IT_ADMIN:
            raise ForbiddenError(
                "FORBIDDEN_IT_DUPLICATE_ACCESS",
                "Bộ phận IT không quản lý nghiệp vụ Buyer trùng lặp.",
            )
        if ctx.role == UserRole.SALES_REP:
            raise ForbiddenError(
                "FORBIDDEN_SALES_DUPLICATE_ACCESS",
                "Nhân viên kinh doanh không xem báo cáo trùng lặp giữa các nhân viên/phòng.",
            )
        if ctx.role == UserRole.DIRECTOR_ASSISTANT and not ctx.active_delegations:
            raise ForbiddenError(
                "FORBIDDEN_NO_ACTIVE_DELEGATION",
                "Trợ lý Giám đốc cần quyết định ủy quyền đang hiệu lực.",
            )

    @classmethod
    def list_duplicate_flags(
        cls,
        db: Session,
        ctx: AccessContext,
        *,
        scope_filter: str | None = None,
        status_filter: str | None = None,
    ) -> list[dict[str, Any]]:
        cls._require_duplicate_viewer(ctx)

        stmt = select(BuyerDuplicateFlag)
        if ctx.role == UserRole.DEPT_MANAGER:
            if ctx.department_id is None:
                return []
            # CRITICAL (Rule III.3 & XIII.3): Dept Manager sees ONLY intra-department flags in their own dept!
            stmt = stmt.where(
                BuyerDuplicateFlag.scope == "intra_department",
                BuyerDuplicateFlag.department_a_id == ctx.department_id,
            )
        elif ctx.role == UserRole.GROUP_MANAGER:
            if ctx.group_id is None:
                return []
            # Group Manager sees intra-dept and cross-dept flags strictly within their own group
            stmt = stmt.where(
                BuyerDuplicateFlag.group_id == ctx.group_id,
                BuyerDuplicateFlag.scope.in_(["intra_department", "cross_department_same_group"]),
            )
        elif ctx.role == UserRole.DIRECTOR_ASSISTANT and ctx.allowed_department_ids is not None:
            stmt = stmt.where(
                BuyerDuplicateFlag.department_a_id.in_(ctx.allowed_department_ids),
                BuyerDuplicateFlag.department_b_id.in_(ctx.allowed_department_ids),
            )

        if scope_filter:
            stmt = stmt.where(BuyerDuplicateFlag.scope == scope_filter)
        if status_filter:
            stmt = stmt.where(BuyerDuplicateFlag.status == status_filter)

        flags = list(
            db.scalars(stmt.order_by(BuyerDuplicateFlag.updated_at.desc())).all()
        )
        if not flags:
            return []

        buyer_ids = {f.buyer_a_id for f in flags if f.buyer_a_id is not None} | {
            f.buyer_b_id for f in flags if f.buyer_b_id is not None
        }
        master_ids = {f.master_a_id for f in flags if f.master_a_id is not None} | {
            f.master_b_id for f in flags if f.master_b_id is not None
        }
        buyers = (
            {b.id: b for b in db.scalars(select(Buyer).where(Buyer.id.in_(buyer_ids))).all()}
            if buyer_ids
            else {}
        )
        masters = (
            {
                m.id: m
                for m in db.scalars(
                    select(BuyerMaster).where(BuyerMaster.id.in_(master_ids))
                ).all()
            }
            if master_ids
            else {}
        )
        depts = {d.id: d for d in db.scalars(select(Department)).all()}

        out: list[dict[str, Any]] = []
        for f in flags:
            if f.scope == "master_level":
                ma = masters.get(f.master_a_id) if f.master_a_id else None
                mb = masters.get(f.master_b_id) if f.master_b_id else None
                out.append(
                    {
                        "id": f.id,
                        "scope": f.scope,
                        "match_level": f.match_level,
                        "status": f.status,
                        "match_signals": f.match_signals,
                        "master_a": {
                            "id": f.master_a_id,
                            "master_buyer_code": ma.master_buyer_code if ma else "",
                            "display_name": ma.display_name if ma else "",
                            "country_code": ma.country_code if ma else "",
                            "website": ma.website if ma else None,
                            "verification_status": ma.verification_status if ma else "unverified",
                        },
                        "master_b": {
                            "id": f.master_b_id,
                            "master_buyer_code": mb.master_buyer_code if mb else "",
                            "display_name": mb.display_name if mb else "",
                            "country_code": mb.country_code if mb else "",
                            "website": mb.website if mb else None,
                            "verification_status": mb.verification_status if mb else "unverified",
                        },
                        "buyer_a": None,
                        "buyer_b": None,
                        "review_note": f.review_note,
                        "reviewed_at": f.reviewed_at,
                        "created_at": f.created_at,
                    }
                )
                continue

            ba = buyers.get(f.buyer_a_id) if f.buyer_a_id else None
            bb = buyers.get(f.buyer_b_id) if f.buyer_b_id else None
            da = depts.get(f.department_a_id) if f.department_a_id else None
            db_obj = depts.get(f.department_b_id) if f.department_b_id else None
            out.append(
                {
                    "id": f.id,
                    "scope": f.scope,
                    "match_level": f.match_level,
                    "status": f.status,
                    "match_signals": f.match_signals,
                    "buyer_a": {
                        "id": f.buyer_a_id,
                        "buyer_code": ba.buyer_code if ba else "",
                        "display_name": ba.display_name if ba else "",
                        "country_code": ba.country_code if ba else "",
                        "department_id": f.department_a_id,
                        "department_code": da.code if da else "",
                        "status": ba.status if ba else "",
                    },
                    "buyer_b": {
                        "id": f.buyer_b_id,
                        "buyer_code": bb.buyer_code if bb else "",
                        "display_name": bb.display_name if bb else "",
                        "country_code": bb.country_code if bb else "",
                        "department_id": f.department_b_id,
                        "department_code": db_obj.code if db_obj else "",
                        "status": bb.status if bb else "",
                    },
                    "review_note": f.review_note,
                    "reviewed_at": f.reviewed_at,
                    "created_at": f.created_at,
                }
            )
        return out

    @classmethod
    def dismiss_duplicate_flag(
        cls, db: Session, flag_id: UUID, ctx: AccessContext, note: str
    ) -> dict[str, Any]:
        cls._require_duplicate_viewer(ctx)
        if ctx.role == UserRole.DIRECTOR_ASSISTANT and not ctx.has_director_authority():
            raise ForbiddenError(
                "FORBIDDEN_READ_ONLY_DELEGATION",
                "Quyền ủy quyền hiện tại không cho phép xác minh cảnh báo trùng lặp.",
            )
        flag = db.get(BuyerDuplicateFlag, flag_id)
        if flag is None:
            raise NotFoundError("DUPLICATE_FLAG_NOT_FOUND", "Không tìm thấy cảnh báo trùng lặp.")

        if ctx.role == UserRole.DEPT_MANAGER:
            # Anti-leakage: identical 404 if flag is outside dept or cross-department/master_level
            if flag.scope != "intra_department" or ctx.department_id is None or flag.department_a_id != ctx.department_id:
                raise NotFoundError("DUPLICATE_FLAG_NOT_FOUND", "Không tìm thấy cảnh báo trùng lặp.")
        elif ctx.role == UserRole.GROUP_MANAGER:
            if flag.scope in {"cross_group", "master_level"} or ctx.group_id is None or flag.group_id != ctx.group_id:
                raise NotFoundError("DUPLICATE_FLAG_NOT_FOUND", "Không tìm thấy cảnh báo trùng lặp.")
            if flag.scope == "intra_department":
                raise ForbiddenError(
                    "FORBIDDEN_DISMISS_INTRA_DUPLICATE",
                    "Chỉ Trưởng phòng quản lý phòng này được xác minh cảnh báo trùng trong phòng.",
                )
        elif flag.scope == "master_level":
            if not BuyerMasterService.can_govern_master(ctx):
                raise ForbiddenError(
                    "FORBIDDEN_MASTER_GOVERNANCE_ONLY",
                    "Chỉ Giám đốc (hoặc Trợ lý được ủy quyền quản trị Master) mới được xác minh cảnh báo trùng tầng Master.",
                )
        elif flag.scope == "intra_department":
            raise ForbiddenError(
                "FORBIDDEN_DISMISS_INTRA_DUPLICATE",
                "Chỉ Trưởng phòng quản lý phòng này được xác minh cảnh báo trùng trong phòng.",
            )
        elif not ctx.has_director_authority():
            raise ForbiddenError("FORBIDDEN_DISMISS_CROSS_GROUP", "Chỉ Giám đốc được xử lý cảnh báo này.")

        flag.status = "confirmed_not_duplicate"
        flag.reviewed_by_user_id = ctx.user_id
        flag.reviewed_at = datetime.now(UTC)
        flag.review_note = note.strip()

        from app.modules.buyer.alerts_service import AlertEscalationService

        AlertEscalationService.sync_alert_for_duplicate_flag(db, flag, now=flag.reviewed_at)

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=flag.department_a_id if flag.scope == "intra_department" else None,
            module_name="01-buyer",
            entity_type="buyer_duplicate_flag",
            entity_id=flag.id,
            action="buyer_duplicate.dismissed",
            reason=flag.review_note,
        )
        db.commit()
        return {"id": flag.id, "status": flag.status, "review_note": flag.review_note}

    # ---------------- Intra-Department Merge (Rule XIII.2) ----------------

    @classmethod
    def merge_intra_department_buyers(
        cls,
        db: Session,
        ctx: AccessContext,
        *,
        target_buyer_id: UUID,
        source_buyer_ids: list[UUID],
        reason: str,
    ) -> BuyerOut:
        if ctx.role != UserRole.DEPT_MANAGER or ctx.department_id is None:
            raise ForbiddenError(
                code="FORBIDDEN_MERGE_DEPT_MANAGER_ONLY",
                message="Chỉ Trưởng phòng được quyết định hợp nhất các hồ sơ Buyer trùng trong cùng phòng mình (cấm tự động hoặc hợp nhất liên phòng).",
            )

        unique_sources = [sid for sid in dict.fromkeys(source_buyer_ids) if sid != target_buyer_id]
        if not unique_sources:
            raise ValidationAppError(
                "MERGE_SOURCE_REQUIRED",
                "Bắt buộc chọn ít nhất 1 hồ sơ nguồn khác với hồ sơ chính để hợp nhất.",
            )

        target = db.get(Buyer, target_buyer_id)
        if target is None or target.is_merged:
            raise NotFoundError("TARGET_BUYER_NOT_FOUND", "Không tìm thấy hồ sơ Buyer chính hợp lệ.")
        if target.department_id != ctx.department_id:
            raise ForbiddenError(
                "FORBIDDEN_CROSS_DEPARTMENT_MERGE",
                "Không thể hợp nhất Buyer thuộc phòng kinh doanh khác.",
            )

        sources: list[Buyer] = []
        for sid in unique_sources:
            src = db.get(Buyer, sid)
            if src is None or src.is_merged:
                raise NotFoundError("SOURCE_BUYER_NOT_FOUND", f"Hồ sơ nguồn '{sid}' không tồn tại hoặc đã được hợp nhất.")
            if src.department_id != target.department_id:
                raise ForbiddenError(
                    "FORBIDDEN_CROSS_DEPARTMENT_MERGE",
                    "Cấm hợp nhất hồ sơ Buyer giữa các phòng kinh doanh khác nhau (Rule III.2 & XIII.3).",
                )
            sources.append(src)

        now = datetime.now(UTC)
        target_has_primary = (
            db.scalar(
                select(BuyerContact.id).where(
                    BuyerContact.buyer_id == target.id,
                    BuyerContact.is_primary.is_(True),
                    BuyerContact.is_active.is_(True),
                )
            )
            is not None
        )
        existing_pg_ids = set(
            db.scalars(
                select(BuyerProductInterest.product_group_id).where(
                    BuyerProductInterest.buyer_id == target.id
                )
            ).all()
        )

        legacy_codes: list[str] = []

        for src in sources:
            legacy_codes.append(src.buyer_code)

            # 1. Move Contacts while preserving unique Primary Contact constraint
            src_contacts = list(
                db.scalars(select(BuyerContact).where(BuyerContact.buyer_id == src.id)).all()
            )
            for contact in src_contacts:
                if contact.is_primary and target_has_primary:
                    contact.is_primary = False
                elif contact.is_primary and contact.is_active and not target_has_primary:
                    target_has_primary = True
                contact.buyer_id = target.id
                contact.updated_by_user_id = ctx.user_id
                contact.updated_at = now
            db.flush()

            # 2. Move all histories, activities, next actions, requests & proposals
            for model_cls in (
                BuyerPrimaryContactHistory,
                BuyerAssignmentHistory,
                BuyerStatusRequest,
                BuyerStatusHistory,
                BuyerPotentialProposal,
                BuyerPotentialHistory,
                BuyerActivity,
                BuyerNextAction,
            ):
                rows = db.scalars(select(model_cls).where(model_cls.buyer_id == src.id)).all()
                for row in rows:
                    row.buyer_id = target.id
            db.flush()

            # 3. Union Product Interests without violating composite PK
            src_pgs = list(
                db.scalars(
                    select(BuyerProductInterest).where(BuyerProductInterest.buyer_id == src.id)
                ).all()
            )
            for link in src_pgs:
                if link.product_group_id not in existing_pg_ids:
                    existing_pg_ids.add(link.product_group_id)
                    db.add(
                        BuyerProductInterest(
                            buyer_id=target.id,
                            product_group_id=link.product_group_id,
                            created_at=link.created_at,
                            created_by_user_id=link.created_by_user_id,
                        )
                    )
                db.delete(link)
            db.flush()

            # 4. Preserve legacy buyer_code history in buyer_code_aliases
            db.add(
                BuyerCodeAlias(
                    buyer_id=target.id,
                    legacy_buyer_code=src.buyer_code,
                    source_buyer_id=src.id,
                    merged_at=now,
                    merged_by_user_id=ctx.user_id,
                )
            )
            # Also re-point any previous aliases on src to target
            for old_alias in db.scalars(
                select(BuyerCodeAlias).where(BuyerCodeAlias.buyer_id == src.id)
            ).all():
                old_alias.buyer_id = target.id

            # 5. Mark source Buyer merged (never hard-delete!)
            src.is_merged = True
            src.merged_into_buyer_id = target.id
            src.merged_at = now
            src.merged_by_user_id = ctx.user_id
            src.updated_by_user_id = ctx.user_id
            src.updated_at = now

            # 6. Mark related duplicate flags as merged
            rel_flags = db.scalars(
                select(BuyerDuplicateFlag).where(
                    or_(
                        BuyerDuplicateFlag.buyer_a_id == src.id,
                        BuyerDuplicateFlag.buyer_b_id == src.id,
                    )
                )
            ).all()
            for flg in rel_flags:
                flg.status = "merged"
                flg.reviewed_by_user_id = ctx.user_id
                flg.reviewed_at = now
                flg.review_note = reason.strip()
                from app.modules.buyer.alerts_service import AlertEscalationService

                AlertEscalationService.sync_alert_for_duplicate_flag(db, flg, now=now)

        db.flush()
        # BUG-MD-09 fix: Handle orphan Masters (0 active depts) created by merging Buyers from different Masters
        for src in sources:
            BuyerMasterService.cleanup_orphan_master_after_intra_dept_merge(
                db,
                source_master_id=src.buyer_master_id,
                target_master_id=target.buyer_master_id,
                ctx=ctx,
                reason=reason.strip(),
                now=now,
            )

        _recalculate_buyer_activity_timestamps(db, target)
        _sync_buyer_next_action_due_date(db, target)
        target.updated_by_user_id = ctx.user_id
        target.updated_at = now

        # Decision B6: Notify Module 2 to re-point merged source Buyers' Opportunities to target Buyer
        get_opportunity_lifecycle_port().on_buyers_merged(
            db,
            target_buyer_id=target.id,
            source_buyer_ids=[s.id for s in sources],
            actor=ctx,
        )

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            department_id=target.department_id,
            module_name="01-buyer",
            entity_type="buyer",
            entity_id=target.id,
            action="buyer.merged",
            after_data={
                "target_buyer_id": str(target.id),
                "target_buyer_code": target.buyer_code,
                "source_buyer_ids": [str(s.id) for s in sources],
                "legacy_buyer_codes": legacy_codes,
            },
            reason=reason.strip(),
        )
        db.commit()
        return BuyerService.get_buyer(db, target.id, ctx)
