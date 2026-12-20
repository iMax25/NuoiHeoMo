"""Phase 4: Intra-department duplicate merge, cross-department monitoring, and dispute resolution."""

import re
from datetime import UTC, datetime
from difflib import SequenceMatcher
from typing import Any
from uuid import UUID

from sqlalchemy import func, or_, select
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
from app.modules.buyer.models import (
    Buyer,
    BuyerActivity,
    BuyerAssignmentHistory,
    BuyerCodeAlias,
    BuyerContact,
    BuyerDispute,
    BuyerDisputeEvidence,
    BuyerDuplicateFlag,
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
from app.shared.models import Department, SystemSetting, User

_NON_ALNUM_RE = re.compile(r"[^a-z0-9\s]+")
_CORP_SUFFIXES = (
    "gmbh",
    "ltd",
    "limited",
    "llc",
    "inc",
    "corp",
    "corporation",
    "co",
    "company",
    "jsc",
    "bv",
    "ag",
    "pty",
    "pte",
    "sdn",
    "bhd",
)


def _normalize_company_name(raw: str | None) -> str:
    if not raw:
        return ""
    cleaned = _NON_ALNUM_RE.sub(" ", raw.strip().lower())
    tokens = [t for t in cleaned.split() if t and t not in _CORP_SUFFIXES]
    return " ".join(tokens) if tokens else " ".join(cleaned.split())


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


def _next_dispute_code(db: Session) -> str:
    count = db.scalar(select(func.count()).select_from(BuyerDispute)) or 0
    return f"VD-DSP-{count + 1:04d}"


class DuplicateDisputeService:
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
        - NEVER blocks creation.
        - Creates/updates BuyerDuplicateFlag rows separated cleanly by scope:
          intra_department | cross_department_same_group | cross_group.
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

        others = list(
            db.scalars(
                select(Buyer)
                .options(selectinload(Buyer.contacts))
                .where(Buyer.id != target_buyer.id, Buyer.is_merged.is_(False))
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

            if target_buyer.department_id == other.department_id:
                scope = "intra_department"
                group_id = target_dept.group_id
                default_status = "open"
            elif target_dept.group_id == other_dept.group_id:
                scope = "cross_department_same_group"
                group_id = target_dept.group_id
                default_status = "monitoring"
            else:
                scope = "cross_group"
                group_id = None
                default_status = "monitoring"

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
                db.add(
                    BuyerDuplicateFlag(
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
                )
                if visible_scopes is None or scope in visible_scopes:
                    flagged_count += 1
            elif existing.status in {"open", "monitoring"}:
                existing.match_level = match_level
                existing.match_signals = signals
                existing.updated_at = now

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

        buyer_ids = {f.buyer_a_id for f in flags} | {f.buyer_b_id for f in flags}
        buyers = {
            b.id: b for b in db.scalars(select(Buyer).where(Buyer.id.in_(buyer_ids))).all()
        }
        depts = {d.id: d for d in db.scalars(select(Department)).all()}

        out: list[dict[str, Any]] = []
        for f in flags:
            ba = buyers.get(f.buyer_a_id)
            bb = buyers.get(f.buyer_b_id)
            da = depts.get(f.department_a_id)
            db_obj = depts.get(f.department_b_id)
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
            # Anti-leakage: identical 404 if flag is outside dept or cross-department
            if flag.scope != "intra_department" or ctx.department_id is None or flag.department_a_id != ctx.department_id:
                raise NotFoundError("DUPLICATE_FLAG_NOT_FOUND", "Không tìm thấy cảnh báo trùng lặp.")
        elif ctx.role == UserRole.GROUP_MANAGER:
            if flag.scope == "cross_group" or ctx.group_id is None or flag.group_id != ctx.group_id:
                raise NotFoundError("DUPLICATE_FLAG_NOT_FOUND", "Không tìm thấy cảnh báo trùng lặp.")
            if flag.scope == "intra_department":
                raise ForbiddenError(
                    "FORBIDDEN_DISMISS_INTRA_DUPLICATE",
                    "Chỉ Trưởng phòng quản lý phòng này được xác minh cảnh báo trùng trong phòng.",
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

        db.flush()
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

    # ---------------- Cross-Department Disputes (Rule III.4 & Decision A3) ----------------

    @classmethod
    def create_dispute(
        cls,
        db: Session,
        ctx: AccessContext,
        *,
        buyer_ids: list[UUID],
        opening_note: str | None = None,
    ) -> dict[str, Any]:
        if not (ctx.role == UserRole.GROUP_MANAGER or ctx.has_director_authority()):
            raise ForbiddenError(
                code="FORBIDDEN_CREATE_DISPUTE",
                message="Chỉ Trưởng nhóm (tranh chấp trong nhóm) hoặc Giám đốc (toàn công ty) được mở hồ sơ tranh chấp liên phòng.",
            )

        unique_ids = list(dict.fromkeys(buyer_ids))
        if len(unique_ids) < 2:
            raise ValidationAppError(
                "DISPUTE_MIN_TWO_BUYERS",
                "Tranh chấp liên phòng phải gồm ít nhất 2 hồ sơ Buyer từ các phòng khác nhau.",
            )

        # H-08: Restrict lookup to caller's allowed departments for non-director actors so
        # nonexistent UUIDs and cross-group UUIDs produce the exact same error (no existence oracle).
        buyer_stmt = select(Buyer).where(Buyer.id.in_(unique_ids), Buyer.is_merged.is_(False))
        if ctx.allowed_department_ids is not None:
            buyer_stmt = buyer_stmt.where(Buyer.department_id.in_(ctx.allowed_department_ids))
        buyers = list(db.scalars(buyer_stmt).all())
        if len(buyers) != len(unique_ids):
            if ctx.role == UserRole.GROUP_MANAGER:
                raise ForbiddenError(
                    "FORBIDDEN_CROSS_GROUP_DISPUTE",
                    "Trưởng nhóm chỉ được mở tranh chấp cho các hồ sơ Buyer hợp lệ thuộc nhóm mình.",
                )
            raise NotFoundError("BUYER_NOT_FOUND", "Một hoặc nhiều hồ sơ Buyer không tồn tại.")

        dept_ids = list(dict.fromkeys(b.department_id for b in buyers))
        if len(dept_ids) < 2:
            raise ValidationAppError(
                "DISPUTE_REQUIRES_DISTINCT_DEPARTMENTS",
                "Tranh chấp liên phòng phải giữa ít nhất 2 phòng kinh doanh khác nhau (trùng trong cùng phòng dùng hợp nhất).",
            )

        depts = list(db.scalars(select(Department).where(Department.id.in_(dept_ids))).all())
        group_ids = {d.group_id for d in depts}

        if len(group_ids) == 1:
            scope = "same_group"
            group_id = next(iter(group_ids))
            supervisor_role = UserRole.GROUP_MANAGER.value
            if ctx.role == UserRole.GROUP_MANAGER and ctx.group_id != group_id:
                raise ForbiddenError("FORBIDDEN_CROSS_GROUP_DISPUTE", "Trưởng nhóm chỉ giám sát tranh chấp trong nhóm mình.")
        else:
            scope = "cross_group"
            group_id = None
            supervisor_role = UserRole.DIRECTOR.value
            if not ctx.has_director_authority():
                raise ForbiddenError(
                    "FORBIDDEN_CROSS_GROUP_DISPUTE",
                    "Tranh chấp giữa hai nhóm (Nhóm A và Nhóm B) thuộc thẩm quyền giám sát của Giám đốc.",
                )

        now = datetime.now(UTC)
        dispute = BuyerDispute(
            dispute_code=_next_dispute_code(db),
            scope=scope,
            group_id=group_id,
            supervisor_role=supervisor_role,
            buyer_ids=[str(bid) for bid in unique_ids],
            department_ids=[str(did) for did in dept_ids],
            status="open",
            created_by_user_id=ctx.user_id,
            created_at=now,
            updated_at=now,
        )
        db.add(dispute)
        db.flush()

        # Mark related duplicate flags as disputed
        for i in range(len(unique_ids)):
            for j in range(i + 1, len(unique_ids)):
                a_id, b_id = _canonical_pair(unique_ids[i], unique_ids[j])
                flg = db.scalar(
                    select(BuyerDuplicateFlag).where(
                        BuyerDuplicateFlag.buyer_a_id == a_id,
                        BuyerDuplicateFlag.buyer_b_id == b_id,
                    )
                )
                if flg is not None:
                    flg.status = "disputed"
                    flg.updated_at = now

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            module_name="01-buyer",
            entity_type="buyer_dispute",
            entity_id=dispute.id,
            action="buyer_dispute.created",
            after_data={
                "dispute_code": dispute.dispute_code,
                "scope": dispute.scope,
                "buyer_ids": dispute.buyer_ids,
                "department_ids": dispute.department_ids,
            },
            reason=opening_note,
        )
        db.commit()
        return cls.get_dispute(db, dispute.id, ctx)

    @classmethod
    def list_disputes(cls, db: Session, ctx: AccessContext) -> list[dict[str, Any]]:
        cls._require_duplicate_viewer(ctx)
        all_disputes = list(
            db.scalars(
                select(BuyerDispute)
                .options(selectinload(BuyerDispute.evidences))
                .order_by(BuyerDispute.created_at.desc())
            ).all()
        )
        visible: list[dict[str, Any]] = []
        for d in all_disputes:
            if cls._can_view_dispute(d, ctx):
                visible.append(cls._serialize_dispute(db, d, ctx))
        return visible

    @classmethod
    def get_dispute(cls, db: Session, dispute_id: UUID, ctx: AccessContext) -> dict[str, Any]:
        cls._require_duplicate_viewer(ctx)
        dispute = db.scalar(
            select(BuyerDispute)
            .options(selectinload(BuyerDispute.evidences))
            .where(BuyerDispute.id == dispute_id)
        )
        if dispute is None or not cls._can_view_dispute(dispute, ctx):
            raise NotFoundError("DISPUTE_NOT_FOUND", "Không tìm thấy hồ sơ tranh chấp.")
        return cls._serialize_dispute(db, dispute, ctx)

    @staticmethod
    def _can_view_dispute(dispute: BuyerDispute, ctx: AccessContext) -> bool:
        if ctx.has_director_authority() or (
            ctx.role == UserRole.DIRECTOR_ASSISTANT and ctx.allowed_department_ids is None
        ):
            return True
        if ctx.role == UserRole.GROUP_MANAGER:
            if ctx.group_id is not None and dispute.group_id == ctx.group_id:
                return True
            if ctx.allowed_department_ids:
                return any(UUID(did) in ctx.allowed_department_ids for did in dispute.department_ids)
            return False
        if ctx.role == UserRole.DEPT_MANAGER and ctx.department_id is not None:
            return str(ctx.department_id) in dispute.department_ids
        if ctx.allowed_department_ids:
            return any(UUID(did) in ctx.allowed_department_ids for did in dispute.department_ids)
        return False

    @staticmethod
    def _serialize_dispute(
        db: Session, dispute: BuyerDispute, ctx: AccessContext
    ) -> dict[str, Any]:
        buyer_uuids = [UUID(bid) for bid in dispute.buyer_ids]
        buyers = {
            b.id: b for b in db.scalars(select(Buyer).where(Buyer.id.in_(buyer_uuids))).all()
        }
        depts = {d.id: d for d in db.scalars(select(Department)).all()}
        users = {
            u.id: u
            for u in db.scalars(
                select(User).where(
                    User.id.in_(
                        {e.submitted_by_user_id for e in dispute.evidences}
                        | ({dispute.resolved_by_user_id} if dispute.resolved_by_user_id else set())
                    )
                )
            ).all()
        }

        # H-01: Redact ANY party, evidence, or winner outside caller's allowed_department_ids
        # (protects cross-group disputes from leaking Group B info to Group A Manager or scoped Assistant).
        parties = []
        for bid in buyer_uuids:
            b = buyers.get(bid)
            if b is None:
                continue
            if not ctx.can_read_department(b.department_id):
                parties.append(
                    {
                        "buyer_id": None,
                        "buyer_code": "REDACTED",
                        "display_name": "Hồ sơ ngoài phạm vi quản lý (ẩn theo phân quyền)",
                        "department_id": None,
                        "department_code": "REDACTED",
                        "status": None,
                    }
                )
            else:
                d = depts.get(b.department_id)
                parties.append(
                    {
                        "buyer_id": b.id,
                        "buyer_code": b.buyer_code,
                        "display_name": b.display_name,
                        "department_id": b.department_id,
                        "department_code": d.code if d else "",
                        "status": b.status,
                    }
                )

        evidences_out = []
        for e in dispute.evidences:
            if not ctx.can_read_department(e.department_id):
                continue
            submitter = users.get(e.submitted_by_user_id)
            evidences_out.append(
                {
                    "id": e.id,
                    "buyer_id": e.buyer_id,
                    "department_id": e.department_id,
                    "evidence_type": e.evidence_type,
                    "activity_id": e.activity_id,
                    "description": e.description,
                    "attachment_url": e.attachment_url,
                    "submitted_by_user_id": e.submitted_by_user_id,
                    "submitted_by_name": submitter.full_name if submitter else None,
                    "submitted_at": e.submitted_at,
                }
            )

        can_see_winner = (
            dispute.winning_department_id is not None
            and ctx.can_read_department(dispute.winning_department_id)
        )
        return {
            "id": dispute.id,
            "dispute_code": dispute.dispute_code,
            "scope": dispute.scope,
            "group_id": dispute.group_id,
            "supervisor_role": dispute.supervisor_role,
            "status": dispute.status,
            "parties": parties,
            "evidences": evidences_out,
            "winning_buyer_id": dispute.winning_buyer_id if can_see_winner else None,
            "winning_department_id": dispute.winning_department_id if can_see_winner else None,
            "resolution_reason": dispute.resolution_reason,
            "resolved_by_user_id": dispute.resolved_by_user_id,
            "resolved_at": dispute.resolved_at,
            "created_at": dispute.created_at,
        }

    @classmethod
    def add_dispute_evidence(
        cls,
        db: Session,
        dispute_id: UUID,
        ctx: AccessContext,
        *,
        buyer_id: UUID,
        evidence_type: str,
        description: str,
        activity_id: UUID | None = None,
        attachment_url: str | None = None,
    ) -> dict[str, Any]:
        cls._require_duplicate_viewer(ctx)
        dispute = db.get(BuyerDispute, dispute_id)
        if dispute is None or not cls._can_view_dispute(dispute, ctx):
            raise NotFoundError("DISPUTE_NOT_FOUND", "Không tìm thấy hồ sơ tranh chấp.")
        if dispute.status in {"resolved", "closed"}:
            raise ConflictError("DISPUTE_ALREADY_RESOLVED", "Hồ sơ tranh chấp đã được giải quyết.")
        if str(buyer_id) not in dispute.buyer_ids:
            raise ValidationAppError("BUYER_NOT_IN_DISPUTE", "Hồ sơ Buyer không thuộc tranh chấp này.")

        buyer = db.get(Buyer, buyer_id)
        if buyer is None:
            raise NotFoundError("BUYER_NOT_FOUND", "Không tìm thấy hồ sơ Buyer.")

        if ctx.role == UserRole.DEPT_MANAGER and buyer.department_id != ctx.department_id:
            raise ForbiddenError(
                "FORBIDDEN_SUBMIT_OTHER_DEPT_EVIDENCE",
                "Trưởng phòng chỉ được nộp bằng chứng cho hồ sơ Buyer của phòng mình.",
            )
        if ctx.role == UserRole.GROUP_MANAGER and not ctx.can_read_department(buyer.department_id):
            raise ForbiddenError(
                "FORBIDDEN_SUBMIT_OTHER_GROUP_EVIDENCE",
                "Trưởng nhóm chỉ được nộp bằng chứng cho hồ sơ Buyer thuộc nhóm mình quản lý.",
            )
        if ctx.role == UserRole.DIRECTOR_ASSISTANT and not ctx.has_director_authority(buyer.department_id):
            raise ForbiddenError("FORBIDDEN_READ_ONLY_DELEGATION", "Quyền ủy quyền không cho phép nộp bằng chứng cho hồ sơ này.")

        if activity_id is not None:
            act = db.get(BuyerActivity, activity_id)
            if act is None or act.buyer_id != buyer.id:
                raise ValidationAppError("INVALID_ACTIVITY", "Hoạt động tham chiếu không thuộc Buyer này.")

        now = datetime.now(UTC)
        ev = BuyerDisputeEvidence(
            dispute_id=dispute.id,
            buyer_id=buyer.id,
            department_id=buyer.department_id,
            evidence_type=evidence_type,
            activity_id=activity_id,
            description=description.strip(),
            attachment_url=attachment_url.strip() if attachment_url else None,
            submitted_by_user_id=ctx.user_id,
            submitted_at=now,
        )
        db.add(ev)
        if dispute.status == "open":
            dispute.status = "under_review"
            dispute.updated_at = now
        db.flush()

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=buyer.department_id,
            module_name="01-buyer",
            entity_type="buyer_dispute_evidence",
            entity_id=ev.id,
            action="buyer_dispute.evidence_submitted",
            after_data={
                "dispute_id": str(dispute.id),
                "buyer_id": str(buyer.id),
                "evidence_type": ev.evidence_type,
            },
        )
        db.commit()
        return cls.get_dispute(db, dispute.id, ctx)

    @classmethod
    def resolve_dispute(
        cls,
        db: Session,
        dispute_id: UUID,
        ctx: AccessContext,
        *,
        winning_buyer_id: UUID,
        resolution_reason: str,
    ) -> dict[str, Any]:
        dispute = db.scalar(
            select(BuyerDispute)
            .options(selectinload(BuyerDispute.evidences))
            .where(BuyerDispute.id == dispute_id)
        )
        if dispute is None:
            raise NotFoundError("DISPUTE_NOT_FOUND", "Không tìm thấy hồ sơ tranh chấp.")
        if dispute.status in {"resolved", "closed"}:
            raise ConflictError("DISPUTE_ALREADY_RESOLVED", "Hồ sơ tranh chấp đã được giải quyết trước đó.")

        # Enforce supervision authority (Rule III.4)
        if dispute.scope == "same_group":
            if not (
                (ctx.role == UserRole.GROUP_MANAGER and dispute.group_id == ctx.group_id)
                or ctx.has_director_authority()
            ):
                raise ForbiddenError(
                    "FORBIDDEN_RESOLVE_DISPUTE",
                    "Chỉ Trưởng nhóm phụ trách nhóm này hoặc Giám đốc mới có thẩm quyền giải quyết tranh chấp cùng nhóm.",
                )
        else:
            if not ctx.has_director_authority():
                raise ForbiddenError(
                    "FORBIDDEN_RESOLVE_CROSS_GROUP_DISPUTE",
                    "Tranh chấp giữa hai nhóm (Nhóm A và Nhóm B) chỉ do Giám đốc (hoặc Trợ lý được ủy quyền toàn quyền) giải quyết.",
                )

        if str(winning_buyer_id) not in dispute.buyer_ids:
            raise ValidationAppError(
                "WINNING_BUYER_NOT_IN_DISPUTE",
                "Hồ sơ Buyer được chọn thắng không nằm trong tranh chấp này.",
            )

        # Rule III.4: Must have concrete evidence for the winning Buyer (no arbitrary allocation)
        winner_evidences = [e for e in dispute.evidences if e.buyer_id == winning_buyer_id]
        if not winner_evidences:
            raise ValidationAppError(
                code="DISPUTE_EVIDENCE_REQUIRED_FOR_WINNER",
                message="Phải có ít nhất một bằng chứng phát triển/chốt khách hàng thực tế cho phòng thắng trước khi chốt giải quyết tranh chấp (Rule III.4).",
            )

        winner = db.get(Buyer, winning_buyer_id)
        if winner is None:
            raise NotFoundError("BUYER_NOT_FOUND", "Không tìm thấy hồ sơ Buyer thắng.")

        now = datetime.now(UTC)
        reason_clean = resolution_reason.strip()
        dispute.status = "resolved"
        dispute.winning_buyer_id = winner.id
        dispute.winning_department_id = winner.department_id
        dispute.resolution_reason = reason_clean
        dispute.resolved_by_user_id = ctx.user_id
        dispute.resolved_at = now
        dispute.updated_at = now

        # Decision A3: Auto-transition every losing Buyer to status='stopped' preserving independent histories!
        losing_ids = [UUID(bid) for bid in dispute.buyer_ids if UUID(bid) != winner.id]
        for lid in losing_ids:
            loser = db.get(Buyer, lid)
            if loser is None or loser.is_merged:
                continue
            prev_status = loser.status
            loser.status = "stopped"
            loser.updated_by_user_id = ctx.user_id
            loser.updated_at = now
            db.add(
                BuyerStatusHistory(
                    buyer_id=loser.id,
                    department_id=loser.department_id,
                    field_changed="status",
                    from_value=prev_status,
                    to_value="stopped",
                    reason=f"Tự động chuyển Ngừng khai thác theo kết quả tranh chấp {dispute.dispute_code}: {reason_clean}",
                    acted_by_user_id=ctx.user_id,
                    acted_at=now,
                )
            )
            AuditService.record(
                db,
                actor_user_id=ctx.user_id,
                actor_role=ctx.role,
                delegation_grant_id=ctx.primary_delegation_grant_id,
                department_id=loser.department_id,
                module_name="01-buyer",
                entity_type="buyer",
                entity_id=loser.id,
                action="buyer.stopped_by_dispute_resolution",
                before_data={"status": prev_status},
                after_data={"status": "stopped", "dispute_code": dispute.dispute_code},
                reason=reason_clean,
            )
            # Decision B6: Lock open Opportunities of the losing Buyer awaiting Dept Manager Lost closure
            get_opportunity_lifecycle_port().on_buyer_dispute_lost(
                db,
                losing_buyer_id=loser.id,
                dispute_code=dispute.dispute_code,
                reason=reason_clean,
                actor=ctx,
            )

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            module_name="01-buyer",
            entity_type="buyer_dispute",
            entity_id=dispute.id,
            action="buyer_dispute.resolved",
            after_data={
                "dispute_code": dispute.dispute_code,
                "winning_buyer_id": str(winner.id),
                "winning_department_id": str(winner.department_id),
                "stopped_losing_buyer_ids": [str(lid) for lid in losing_ids],
                "evidence_count": len(winner_evidences),
            },
            reason=reason_clean,
        )
        db.commit()
        return cls.get_dispute(db, dispute.id, ctx)
