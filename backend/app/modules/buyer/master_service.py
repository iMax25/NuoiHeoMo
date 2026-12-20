"""Phase M1-MD (Plan A): Hidden Back-Office Buyer Master Data service, governance & multi-dept overview.

Architectural Rules (Plan A — 01/01/2027):
- Tier 1 (`buyer_masters`) is 100% HIDDEN from `sales_rep`, `dept_manager`, and `it_admin`:
  - All `/api/v1/buyer-masters/*` endpoints return `403` for those roles.
  - `buyers` creates/edits/imports resolve and link `buyer_master_id` silently in the background.
  - Director edits or merges on `buyer_masters` NEVER overwrite department-owned fields on `buyers`.
- `group_manager` and scoped `director_assistant` may ONLY observe `multi-department`, `overview`,
  `detail`, and `edit-history` for Masters active inside their allowed department scope (404 outside
  scope, with cross-scope actor IDs & reasons redacted).
- Master governance (`search`, `PATCH`, `verify`, `merge`) is strictly restricted to `director` and
  `director_assistant` holding company-wide `full_director_authority` (`ctx.has_director_authority()`).
"""

import re
import unicodedata
from datetime import UTC, datetime
from decimal import Decimal
from difflib import SequenceMatcher
from typing import Any
from urllib.parse import urlparse
from uuid import UUID

from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session

from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationAppError,
)
from app.core.schemas import PaginatedResponse, PaginationMeta
from app.modules.buyer.models import (
    Buyer,
    BuyerDuplicateFlag,
    BuyerMaster,
    BuyerMasterCodeAlias,
    BuyerMasterCodeSequence,
    BuyerMasterEditHistory,
)
from app.modules.buyer.ports import (
    get_opportunity_read_port,
    get_order_history_read_port,
)
from app.modules.buyer.schemas import (
    BuyerMasterEditHistoryOut,
    BuyerMasterPublicOut,
    BuyerMasterUpdateRequest,
    BuyerMasterVerifyRequest,
    MasterOverview360Out,
    MultiDeptBuyerAccountOut,
    MultiDeptMasterItemOut,
)
from app.shared.audit import AuditService
from app.shared.auth.context import AccessContext
from app.shared.enums import UserRole
from app.shared.models import (
    BuyerTypeCatalog,
    Country,
    Department,
    MarketRegion,
    SalesGroup,
    SystemSetting,
    User,
)

MASTER_IDENTITY_FIELDS = (
    "legal_name",
    "trading_name",
    "abbreviated_name",
    "country_code",
    "city_state_province",
    "detailed_address",
    "website",
    "buyer_type",
    "buyer_type_other_detail",
)

_NON_ALNUM_RE = re.compile(r"[^a-z0-9\s]+")
_CORP_SUFFIXES = {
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
}


def _clean_opt(val: str | None) -> str | None:
    if val is None:
        return None
    stripped = val.strip()
    return stripped if stripped else None


def strip_vietnamese_accents(val: str) -> str:
    mapped = val.replace("đ", "d").replace("Đ", "D")
    decomposed = unicodedata.normalize("NFKD", mapped)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def normalize_company_name(raw: str | None) -> str:
    if not raw:
        return ""
    ascii_str = strip_vietnamese_accents(raw)
    cleaned = _NON_ALNUM_RE.sub(" ", ascii_str.strip().lower())
    tokens = [t for t in cleaned.split() if t and t not in _CORP_SUFFIXES]
    return " ".join(tokens) if tokens else " ".join(cleaned.split())


def derive_display_name(
    legal_name: str | None, trading_name: str | None, abbreviated_name: str | None
) -> str:
    for candidate in (trading_name, legal_name, abbreviated_name):
        if candidate and candidate.strip():
            return candidate.strip()
    raise ValidationAppError(
        code="COMPANY_NAME_REQUIRED",
        message="Bắt buộc nhập ít nhất một trường tên công ty.",
    )


def extract_normalized_domain(website: str | None) -> str | None:
    cleaned = _clean_opt(website)
    if not cleaned:
        return None
    url = cleaned if "://" in cleaned else f"https://{cleaned}"
    parsed = urlparse(url)
    host = (parsed.hostname or "").strip().lower()
    if host.startswith("www."):
        host = host[4:]
    return host or None


def next_master_buyer_code(db: Session) -> str:
    prefix = "VD-BM"
    pad_length = 6
    setting = db.get(SystemSetting, "buyer_master.code_prefix")
    if setting and isinstance(setting.value_json, dict):
        prefix = str(setting.value_json.get("value", prefix))
        pad_length = int(setting.value_json.get("pad_length", pad_length))

    dialect_name = db.bind.dialect.name if db.bind is not None else ""
    if dialect_name == "postgresql":
        seq_val = int(db.execute(text("SELECT nextval('seq_buyer_master_code')")).scalar_one())
    else:
        counter = db.get(BuyerMasterCodeSequence, 1)
        if counter is None:
            counter = BuyerMasterCodeSequence(id=1, last_value=1)
            db.add(counter)
            db.flush()
            seq_val = 1
        else:
            counter.last_value += 1
            db.flush()
            seq_val = counter.last_value

    return f"{prefix}{seq_val:0{pad_length}d}"


def _master_identity_snapshot(master: BuyerMaster) -> dict[str, Any]:
    return {
        "legal_name": master.legal_name,
        "trading_name": master.trading_name,
        "abbreviated_name": master.abbreviated_name,
        "display_name": master.display_name,
        "country_code": master.country_code,
        "city_state_province": master.city_state_province,
        "detailed_address": master.detailed_address,
        "website": master.website,
        "buyer_type": master.buyer_type,
        "buyer_type_other_detail": master.buyer_type_other_detail,
    }


def _master_normalized_names(master: BuyerMaster) -> list[str]:
    names: list[str] = []
    for raw in (
        master.legal_name,
        master.trading_name,
        master.abbreviated_name,
        master.display_name,
    ):
        norm = normalize_company_name(raw)
        if norm and norm not in names:
            names.append(norm)
    return names


def _canonical_pair(id1: UUID, id2: UUID) -> tuple[UUID, UUID]:
    return (id1, id2) if str(id1) < str(id2) else (id2, id1)


def _get_fuzzy_threshold(db: Session) -> float:
    setting = db.get(SystemSetting, "duplicate.fuzzy_name_threshold")
    if setting and isinstance(setting.value_json, dict):
        try:
            return float(setting.value_json.get("value", 0.75))
        except (TypeError, ValueError):
            return 0.75
    return 0.75


def _build_master_search_filter(
    db: Session,
    search_q: str,
) -> tuple[list[Any], str, bool]:
    """Builds LIKE + alias search conditions safely escaped and accent-normalized."""
    bounded_q = search_q[:200].lower()
    is_pg = db.bind is not None and db.bind.dialect.name == "postgresql"
    norm_q = strip_vietnamese_accents(bounded_q).lower()
    escaped_q = bounded_q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    escaped_norm = norm_q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    pattern = f"%{escaped_q}%"
    norm_pattern = f"%{escaped_norm}%"

    if is_pg:
        exact_conds: list[Any] = [
            func.fn_normalize_search_text(BuyerMaster.legal_name).like(norm_pattern, escape="\\"),
            func.fn_normalize_search_text(BuyerMaster.trading_name).like(norm_pattern, escape="\\"),
            func.fn_normalize_search_text(BuyerMaster.abbreviated_name).like(norm_pattern, escape="\\"),
            func.fn_normalize_search_text(BuyerMaster.display_name).like(norm_pattern, escape="\\"),
            BuyerMaster.normalized_company_name.like(norm_pattern, escape="\\"),
            func.lower(BuyerMaster.master_buyer_code).like(pattern, escape="\\"),
            func.lower(func.coalesce(BuyerMaster.website, "")).like(pattern, escape="\\"),
            func.lower(func.coalesce(BuyerMaster.normalized_domain, "")).like(pattern, escape="\\"),
        ]
    else:
        exact_conds = [
            func.lower(func.coalesce(BuyerMaster.legal_name, "")).like(pattern, escape="\\"),
            func.lower(func.coalesce(BuyerMaster.trading_name, "")).like(pattern, escape="\\"),
            func.lower(func.coalesce(BuyerMaster.abbreviated_name, "")).like(pattern, escape="\\"),
            func.lower(BuyerMaster.display_name).like(pattern, escape="\\"),
            BuyerMaster.normalized_company_name.like(norm_pattern, escape="\\"),
            func.lower(BuyerMaster.master_buyer_code).like(pattern, escape="\\"),
            func.lower(func.coalesce(BuyerMaster.website, "")).like(pattern, escape="\\"),
            func.lower(func.coalesce(BuyerMaster.normalized_domain, "")).like(pattern, escape="\\"),
        ]

    matched_alias_master_ids = list(
        db.scalars(
            select(BuyerMasterCodeAlias.master_id).where(
                func.lower(BuyerMasterCodeAlias.legacy_master_buyer_code).like(
                    pattern, escape="\\"
                )
            )
        ).all()
    )
    if matched_alias_master_ids:
        exact_conds.append(BuyerMaster.id.in_(matched_alias_master_ids))

    return exact_conds, norm_q, is_pg


class BuyerMasterService:
    """Manages Tier 1 Hidden Back-Office Buyer Master Data & Management Governance (Plan A)."""

    @staticmethod
    def can_observe_master(ctx: AccessContext) -> bool:
        """True ONLY for group_manager, director, or director_assistant with active delegations."""
        if ctx.role in {UserRole.GROUP_MANAGER, UserRole.DIRECTOR}:
            return True
        if ctx.role == UserRole.DIRECTOR_ASSISTANT and bool(ctx.active_delegations):
            return True
        return False

    @staticmethod
    def can_govern_master(ctx: AccessContext) -> bool:
        """
        BUG-MD-01 fix: Strictly requires company-wide full director authority.
        A department-scoped or group-scoped Director Assistant CANNOT govern global Master records.
        """
        if ctx.role == UserRole.DIRECTOR:
            return True
        if ctx.role == UserRole.DIRECTOR_ASSISTANT and ctx.has_director_authority():
            return True
        return False

    @classmethod
    def _ensure_master_observer(cls, ctx: AccessContext) -> None:
        if ctx.role == UserRole.IT_ADMIN:
            raise ForbiddenError(
                code="FORBIDDEN_IT_BUSINESS_ACCESS",
                message="Bộ phận IT chỉ quản trị kỹ thuật, không truy cập danh mục và nghiệp vụ Master Buyer.",
            )
        if ctx.role == UserRole.DIRECTOR_ASSISTANT and not ctx.active_delegations:
            raise ForbiddenError(
                code="FORBIDDEN_NO_ACTIVE_DELEGATION",
                message="Trợ lý Giám đốc cần quyết định ủy quyền đang hiệu lực từ Giám đốc để truy cập Master Buyer.",
            )
        if not cls.can_observe_master(ctx):
            raise ForbiddenError(
                code="FORBIDDEN_MASTER_MANAGEMENT_ONLY",
                message="Dữ liệu chủ Master Buyer chỉ dành cho cấp Quản trị (Trưởng nhóm, Giám đốc và Trợ lý được ủy quyền).",
            )

    @classmethod
    def _ensure_master_governor(cls, ctx: AccessContext) -> None:
        cls._ensure_master_observer(ctx)
        if not cls.can_govern_master(ctx):
            raise ForbiddenError(
                code="FORBIDDEN_MASTER_GOVERNANCE_ONLY",
                message="Chỉ Giám đốc (hoặc Trợ lý có ủy quyền toàn quyền phạm vi toàn công ty) mới có quyền quản trị dữ liệu chủ Master Buyer.",
            )

    @staticmethod
    def count_active_departments(db: Session, master_id: UUID) -> int:
        val = db.scalar(
            select(func.count(func.distinct(Buyer.department_id))).where(
                Buyer.buyer_master_id == master_id,
                Buyer.is_merged.is_(False),
            )
        )
        return int(val or 0)

    @staticmethod
    def count_active_departments_batch(
        db: Session, master_ids: list[UUID]
    ) -> dict[UUID, int]:
        unique_ids = list(dict.fromkeys(master_ids))
        if not unique_ids:
            return {}
        rows = db.execute(
            select(Buyer.buyer_master_id, func.count(func.distinct(Buyer.department_id)))
            .where(Buyer.buyer_master_id.in_(unique_ids), Buyer.is_merged.is_(False))
            .group_by(Buyer.buyer_master_id)
        ).all()
        return {row[0]: int(row[1] or 0) for row in rows}

    @staticmethod
    def _assert_master_in_observer_scope_or_404(
        db: Session, master: BuyerMaster, ctx: AccessContext
    ) -> None:
        """For group_manager or scoped assistant, ensure Master has >=1 active buyer in allowed depts."""
        if ctx.allowed_department_ids is None:
            return
        if not ctx.allowed_department_ids:
            raise NotFoundError(
                "BUYER_MASTER_NOT_FOUND", "Không tìm thấy hồ sơ Master Buyer trong phạm vi."
            )
        exists = db.scalar(
            select(Buyer.id).where(
                Buyer.buyer_master_id == master.id,
                Buyer.is_merged.is_(False),
                Buyer.department_id.in_(ctx.allowed_department_ids),
            )
        )
        if exists is None:
            raise NotFoundError(
                "BUYER_MASTER_NOT_FOUND", "Không tìm thấy hồ sơ Master Buyer trong phạm vi."
            )

    @staticmethod
    def resolve_canonical_master(db: Session, master_id: UUID) -> BuyerMaster | None:
        master = db.get(BuyerMaster, master_id)
        if master is None:
            return None
        visited: set[UUID] = set()
        while master.is_merged and master.merged_into_master_id is not None:
            if master.id in visited:
                break
            visited.add(master.id)
            nxt = db.get(BuyerMaster, master.merged_into_master_id)
            if nxt is None:
                break
            master = nxt
        return master

    @classmethod
    def to_public_out(
        cls,
        db: Session,
        master: BuyerMaster,
        ctx: AccessContext,
        *,
        country_map: dict[str, Country] | None = None,
        region_map: dict[UUID, MarketRegion] | None = None,
        dept_count_map: dict[UUID, int] | None = None,
    ) -> BuyerMasterPublicOut:
        country = (
            country_map.get(master.country_code)
            if country_map is not None
            else db.get(Country, master.country_code)
        )
        region = (
            region_map.get(master.market_region_id)
            if region_map is not None
            else db.get(MarketRegion, master.market_region_id)
        )
        if dept_count_map is not None:
            active_count = dept_count_map.get(master.id, 0)
        elif ctx.allowed_department_ids is not None:
            if not ctx.allowed_department_ids:
                active_count = 0
            else:
                active_count = int(
                    db.scalar(
                        select(func.count(func.distinct(Buyer.department_id))).where(
                            Buyer.buyer_master_id == master.id,
                            Buyer.is_merged.is_(False),
                            Buyer.department_id.in_(ctx.allowed_department_ids),
                        )
                    )
                    or 0
                )
        else:
            active_count = cls.count_active_departments(db, master.id)

        return BuyerMasterPublicOut(
            id=master.id,
            master_buyer_code=master.master_buyer_code,
            legal_name=master.legal_name,
            trading_name=master.trading_name,
            abbreviated_name=master.abbreviated_name,
            display_name=master.display_name,
            country_code=master.country_code,
            country_name=country.name if country else None,
            market_region_id=master.market_region_id,
            market_region_name=region.name if region else None,
            city_state_province=master.city_state_province,
            detailed_address=master.detailed_address,
            website=master.website,
            normalized_domain=master.normalized_domain,
            buyer_type=master.buyer_type,
            buyer_type_other_detail=master.buyer_type_other_detail,
            verification_status=master.verification_status,  # type: ignore[arg-type]
            version=master.version,
            active_department_count=active_count,
            created_at=master.created_at,
            updated_at=master.updated_at,
        )

    # ---------------- Governance Directory Search (Director / Company-Wide Assistant ONLY) ----------------

    @classmethod
    def search_public_masters(
        cls,
        db: Session,
        ctx: AccessContext,
        *,
        q: str | None = None,
        country_code: str | None = None,
        verification_status: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResponse[BuyerMasterPublicOut]:
        """Plan A: Strictly restricted to company-wide Master Governors (blocks scraping & dept leakage)."""
        cls._ensure_master_governor(ctx)
        stmt = select(BuyerMaster).where(BuyerMaster.is_merged.is_(False))

        if country_code:
            stmt = stmt.where(BuyerMaster.country_code == country_code.strip().upper())
        if verification_status:
            stmt = stmt.where(BuyerMaster.verification_status == verification_status)

        search_q = _clean_opt(q)
        used_fuzzy = False
        fuzzy_rank_expr = None
        if search_q:
            exact_conds, norm_q, is_pg = _build_master_search_filter(db, search_q)
            exact_stmt = stmt.where(or_(*exact_conds))
            exact_total = db.scalar(select(func.count()).select_from(exact_stmt.subquery())) or 0

            if exact_total == 0 and len(norm_q) >= 3 and is_pg:
                combined = func.fn_normalize_search_text(
                    func.coalesce(BuyerMaster.legal_name, "")
                    + " "
                    + func.coalesce(BuyerMaster.trading_name, "")
                    + " "
                    + func.coalesce(BuyerMaster.abbreviated_name, "")
                )
                stmt = stmt.where(
                    or_(
                        func.strict_word_similarity(norm_q, combined) >= 0.45,
                        func.word_similarity(norm_q, combined) >= 0.5,
                        func.similarity(BuyerMaster.normalized_company_name, norm_q) >= 0.35,
                    )
                )
                total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
                used_fuzzy = True
                fuzzy_rank_expr = func.greatest(
                    func.strict_word_similarity(norm_q, combined),
                    func.word_similarity(norm_q, combined),
                    func.similarity(BuyerMaster.normalized_company_name, norm_q),
                )
            else:
                stmt = exact_stmt
                total = exact_total
        else:
            total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0

        if used_fuzzy and fuzzy_rank_expr is not None:
            ordered = stmt.order_by(fuzzy_rank_expr.desc(), BuyerMaster.updated_at.desc())
        else:
            ordered = stmt.order_by(BuyerMaster.updated_at.desc(), BuyerMaster.created_at.desc())

        rows = list(db.scalars(ordered.offset((page - 1) * page_size).limit(page_size)).all())
        master_ids = [m.id for m in rows]
        country_map = {c.code: c for c in db.scalars(select(Country)).all()}
        region_map = {r.id: r for r in db.scalars(select(MarketRegion)).all()}
        dept_count_map = cls.count_active_departments_batch(db, master_ids)

        items = [
            cls.to_public_out(
                db,
                m,
                ctx,
                country_map=country_map,
                region_map=region_map,
                dept_count_map=dept_count_map,
            )
            for m in rows
        ]
        return PaginatedResponse[BuyerMasterPublicOut](
            items=items,
            pagination=PaginationMeta.build(page=page, page_size=page_size, total_items=total),
        )

    # ---------------- Silent Back-Office Matching, Creation & Duplicate Scan ----------------

    @staticmethod
    def find_exact_master_match(
        db: Session,
        *,
        country_code: str,
        names: list[str | None],
        normalized_domain: str | None,
        exclude_master_id: UUID | None = None,
    ) -> tuple[BuyerMaster | None, list[str]]:
        """
        Checks Tier 1 BuyerMaster definite match (normalized_domain OR normalized_company_name + country_code).
        Returns (matched_master, signals).
        """
        cc = country_code.strip().upper()
        domain = normalized_domain.strip().lower() if normalized_domain else None
        norm_names = list(
            dict.fromkeys(n for raw in names if (n := normalize_company_name(raw)))
        )

        if domain:
            stmt = select(BuyerMaster).where(
                BuyerMaster.normalized_domain == domain,
                BuyerMaster.is_merged.is_(False),
            )
            if exclude_master_id is not None:
                stmt = stmt.where(BuyerMaster.id != exclude_master_id)
            by_dom = db.scalar(stmt)
            if by_dom is not None:
                return by_dom, ["same_domain"]

        if norm_names:
            stmt = select(BuyerMaster).where(
                BuyerMaster.country_code == cc,
                BuyerMaster.is_merged.is_(False),
            )
            if exclude_master_id is not None:
                stmt = stmt.where(BuyerMaster.id != exclude_master_id)
            candidates = list(db.scalars(stmt).all())
            for cand in candidates:
                cand_norms = set(_master_normalized_names(cand))
                cand_norms.add(cand.normalized_company_name)
                if any(n in cand_norms for n in norm_names):
                    return cand, ["same_company_name_and_country"]

        return None, []

    @classmethod
    def create_master_record(
        cls,
        db: Session,
        ctx: AccessContext,
        *,
        legal_name: str | None,
        trading_name: str | None,
        abbreviated_name: str | None,
        country: Country,
        city_state_province: str | None,
        detailed_address: str | None,
        website: str | None,
        buyer_type: str | None,
        buyer_type_other_detail: str | None,
        now: datetime | None = None,
    ) -> BuyerMaster:
        ts = now or datetime.now(UTC)
        display_name = derive_display_name(legal_name, trading_name, abbreviated_name)
        norm_name = normalize_company_name(display_name)
        if not norm_name:
            norm_name = display_name.strip().lower()
        norm_domain = extract_normalized_domain(website)

        master = BuyerMaster(
            master_buyer_code=next_master_buyer_code(db),
            legal_name=legal_name,
            trading_name=trading_name,
            abbreviated_name=abbreviated_name,
            display_name=display_name,
            normalized_company_name=norm_name,
            country_code=country.code,
            market_region_id=country.market_region_id,
            city_state_province=city_state_province,
            detailed_address=detailed_address,
            website=website,
            normalized_domain=norm_domain,
            buyer_type=buyer_type,
            buyer_type_other_detail=buyer_type_other_detail,
            verification_status="unverified",
            is_merged=False,
            version=1,
            created_at=ts,
            created_by_user_id=ctx.user_id,
            updated_at=ts,
            updated_by_user_id=ctx.user_id,
        )
        db.add(master)
        db.flush()

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=None,
            module_name="01-buyer",
            entity_type="buyer_master",
            entity_id=master.id,
            action="buyer_master.created",
            after_data={
                "master_buyer_code": master.master_buyer_code,
                **_master_identity_snapshot(master),
            },
        )
        cls.scan_master_possible_duplicates(db, master)
        return master

    @classmethod
    def resolve_or_create_master_silently(
        cls,
        db: Session,
        ctx: AccessContext,
        *,
        legal_name: str | None,
        trading_name: str | None,
        abbreviated_name: str | None,
        country: Country,
        city_state_province: str | None,
        detailed_address: str | None,
        website: str | None,
        buyer_type: str | None,
        buyer_type_other_detail: str | None,
        now: datetime | None = None,
    ) -> BuyerMaster:
        """Plan A back-office resolver: attach silently to exact existing Master or create a new one."""
        display_name = derive_display_name(legal_name, trading_name, abbreviated_name)
        norm_domain = extract_normalized_domain(website)
        matched, _ = cls.find_exact_master_match(
            db,
            country_code=country.code,
            names=[legal_name, trading_name, abbreviated_name, display_name],
            normalized_domain=norm_domain,
        )
        if matched is not None:
            return matched
        return cls.create_master_record(
            db,
            ctx,
            legal_name=legal_name,
            trading_name=trading_name,
            abbreviated_name=abbreviated_name,
            country=country,
            city_state_province=city_state_province,
            detailed_address=detailed_address,
            website=website,
            buyer_type=buyer_type,
            buyer_type_other_detail=buyer_type_other_detail,
            now=now,
        )

    @classmethod
    def _close_master_flags_as_merged(
        cls,
        db: Session,
        source_master_id: UUID,
        *,
        actor_user_id: UUID,
        reason: str,
        now: datetime,
    ) -> None:
        from app.modules.buyer.alerts_service import AlertEscalationService

        rel_flags = db.scalars(
            select(BuyerDuplicateFlag).where(
                or_(
                    BuyerDuplicateFlag.master_a_id == source_master_id,
                    BuyerDuplicateFlag.master_b_id == source_master_id,
                )
            )
        ).all()
        for flg in rel_flags:
            flg.status = "merged"
            flg.reviewed_by_user_id = actor_user_id
            flg.reviewed_at = now
            flg.review_note = reason
            AlertEscalationService.sync_alert_for_duplicate_flag(db, flg, now=now)

    @classmethod
    def _archive_empty_source_master_into_target(
        cls,
        db: Session,
        *,
        source_master: BuyerMaster,
        target_master: BuyerMaster,
        ctx: AccessContext,
        reason: str,
        audit_action: str,
        now: datetime,
    ) -> None:
        """Silently merges an empty (0 active dept) unverified source Master into target Master."""
        if source_master.id == target_master.id or source_master.is_merged:
            return
        db.add(
            BuyerMasterCodeAlias(
                master_id=target_master.id,
                legacy_master_buyer_code=source_master.master_buyer_code,
                source_master_id=source_master.id,
                merged_at=now,
                merged_by_user_id=ctx.user_id,
            )
        )
        for old_alias in db.scalars(
            select(BuyerMasterCodeAlias).where(
                BuyerMasterCodeAlias.master_id == source_master.id
            )
        ).all():
            old_alias.master_id = target_master.id

        source_master.is_merged = True
        source_master.merged_into_master_id = target_master.id
        source_master.merged_at = now
        source_master.merged_by_user_id = ctx.user_id
        source_master.updated_at = now
        source_master.updated_by_user_id = ctx.user_id

        cls._close_master_flags_as_merged(
            db, source_master.id, actor_user_id=ctx.user_id, reason=reason, now=now
        )
        db.add(
            BuyerMasterEditHistory(
                buyer_master_id=target_master.id,
                before_data={"merged_source_master_code": source_master.master_buyer_code},
                after_data={
                    "target_master_buyer_code": target_master.master_buyer_code,
                    "absorbed_master_buyer_code": source_master.master_buyer_code,
                },
                change_reason=reason,
                acted_by_user_id=ctx.user_id,
                acted_at=now,
            )
        )
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=None,
            module_name="01-buyer",
            entity_type="buyer_master",
            entity_id=target_master.id,
            action=audit_action,
            after_data={
                "target_master_id": str(target_master.id),
                "target_master_buyer_code": target_master.master_buyer_code,
                "source_master_id": str(source_master.id),
                "source_master_buyer_code": source_master.master_buyer_code,
            },
            reason=reason,
        )

    @classmethod
    def sync_or_relink_master_for_buyer_update(
        cls,
        db: Session,
        buyer: Buyer,
        ctx: AccessContext,
        *,
        now: datetime | None = None,
    ) -> None:
        """
        Plan A back-office Master maintenance on Tier 2 buyer update:
        - If linked Master has >= 2 active depts OR is verified: leave Master untouched!
        - If linked Master is sole-dept & unverified:
          (a) If buyer's updated identity now matches another existing Master cleanly, re-link
              silently and archive the empty old Master into it (no orphan left behind).
          (b) Otherwise, update the sole Master one-way with audit + edit history + fuzzy scan.
        """
        ts = now or datetime.now(UTC)
        master = cls.resolve_canonical_master(db, buyer.buyer_master_id)
        if master is None:
            return
        if master.verification_status == "verified":
            return
        if cls.count_active_departments(db, master.id) > 1:
            return

        before = _master_identity_snapshot(master)
        new_norm_name = (
            normalize_company_name(buyer.display_name) or buyer.display_name.strip().lower()
        )
        # Check whether the updated buyer now matches another existing active Master
        other_master, _ = cls.find_exact_master_match(
            db,
            country_code=buyer.country_code,
            names=[
                buyer.legal_name,
                buyer.trading_name,
                buyer.abbreviated_name,
                buyer.display_name,
            ],
            normalized_domain=buyer.normalized_domain,
            exclude_master_id=master.id,
        )
        if other_master is not None:
            # Ensure department does not already hold another active buyer on other_master
            same_dept_conflict = db.scalar(
                select(Buyer.id).where(
                    Buyer.buyer_master_id == other_master.id,
                    Buyer.department_id == buyer.department_id,
                    Buyer.id != buyer.id,
                    Buyer.is_merged.is_(False),
                )
            )
            if same_dept_conflict is None:
                buyer.buyer_master_id = other_master.id
                db.flush()
                if cls.count_active_departments(db, master.id) == 0:
                    cls._archive_empty_source_master_into_target(
                        db,
                        source_master=master,
                        target_master=other_master,
                        ctx=ctx,
                        reason="Tự động chuyển liên kết & dọn Master rỗng khi cập nhật thông tin hồ sơ độc quyền.",
                        audit_action="buyer_master.auto_relinked_and_merged",
                        now=ts,
                    )
            return

        # Sole-dept unverified Master: apply 1-way sync from buyer to master if anything changed
        new_snap = {
            "legal_name": buyer.legal_name,
            "trading_name": buyer.trading_name,
            "abbreviated_name": buyer.abbreviated_name,
            "display_name": buyer.display_name,
            "country_code": buyer.country_code,
            "city_state_province": buyer.city_state_province,
            "detailed_address": buyer.detailed_address,
            "website": buyer.website,
            "buyer_type": buyer.buyer_type,
            "buyer_type_other_detail": buyer.buyer_type_other_detail,
        }
        if new_snap == before:
            return

        master.legal_name = buyer.legal_name
        master.trading_name = buyer.trading_name
        master.abbreviated_name = buyer.abbreviated_name
        master.display_name = buyer.display_name
        master.normalized_company_name = new_norm_name
        master.country_code = buyer.country_code
        master.market_region_id = buyer.market_region_id
        master.city_state_province = buyer.city_state_province
        master.detailed_address = buyer.detailed_address
        master.website = buyer.website
        master.normalized_domain = buyer.normalized_domain
        master.buyer_type = buyer.buyer_type
        master.buyer_type_other_detail = buyer.buyer_type_other_detail
        master.version += 1
        master.updated_at = ts
        master.updated_by_user_id = ctx.user_id

        db.add(
            BuyerMasterEditHistory(
                buyer_master_id=master.id,
                before_data=before,
                after_data=new_snap,
                change_reason="Đồng bộ tự động từ cập nhật hồ sơ phòng độc quyền",
                acted_by_user_id=ctx.user_id,
                acted_at=ts,
            )
        )
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=None,
            module_name="01-buyer",
            entity_type="buyer_master",
            entity_id=master.id,
            action="buyer_master.updated",
            before_data=before,
            after_data=new_snap,
            reason="Đồng bộ tự động từ cập nhật hồ sơ phòng độc quyền",
        )
        cls.scan_master_possible_duplicates(db, master)

    @classmethod
    def cleanup_orphan_master_after_intra_dept_merge(
        cls,
        db: Session,
        *,
        source_master_id: UUID,
        target_master_id: UUID,
        ctx: AccessContext,
        reason: str,
        now: datetime | None = None,
    ) -> None:
        """
        BUG-MD-09 fix: When intra-dept merge leaves source_master with 0 active buyers:
        - If unverified: auto-merge source_master into target_master (no orphan blocking unique domain/name).
        - If verified: create a master_level flag + Director alert for governance review.
        """
        ts = now or datetime.now(UTC)
        src_m = cls.resolve_canonical_master(db, source_master_id)
        tgt_m = cls.resolve_canonical_master(db, target_master_id)
        if src_m is None or tgt_m is None or src_m.id == tgt_m.id or src_m.is_merged:
            return
        if cls.count_active_departments(db, src_m.id) > 0:
            return

        if src_m.verification_status != "verified":
            cls._archive_empty_source_master_into_target(
                db,
                source_master=src_m,
                target_master=tgt_m,
                ctx=ctx,
                reason=f"Tự động hợp nhất Master mồ côi sau hợp nhất nội bộ phòng: {reason}",
                audit_action="buyer_master.merged",
                now=ts,
            )
            return

        # Verified orphan master -> flag for Director governance review
        from app.modules.buyer.alerts_service import AlertEscalationService

        a_id, b_id = _canonical_pair(src_m.id, tgt_m.id)
        existing = db.scalar(
            select(BuyerDuplicateFlag).where(
                BuyerDuplicateFlag.master_a_id == a_id,
                BuyerDuplicateFlag.master_b_id == b_id,
            )
        )
        signals = {
            "orphan_after_intra_dept_merge": True,
            "same_country": src_m.country_code == tgt_m.country_code,
        }
        if existing is None:
            flg = BuyerDuplicateFlag(
                scope="master_level",
                match_level="possible",
                master_a_id=a_id,
                master_b_id=b_id,
                match_signals=signals,
                status="open",
                created_at=ts,
                updated_at=ts,
            )
            db.add(flg)
            db.flush()
            AlertEscalationService.sync_alert_for_duplicate_flag(db, flg, now=ts)

    @classmethod
    def scan_master_possible_duplicates(
        cls, db: Session, target_master: BuyerMaster
    ) -> int:
        """Creates scope='master_level' flags (+ Director alert) for fuzzy-similar Masters in same country."""
        if target_master.is_merged:
            return 0
        threshold = _get_fuzzy_threshold(db)
        target_names = _master_normalized_names(target_master)
        if not target_names:
            return 0

        from app.modules.buyer.alerts_service import AlertEscalationService

        others = list(
            db.scalars(
                select(BuyerMaster).where(
                    BuyerMaster.id != target_master.id,
                    BuyerMaster.is_merged.is_(False),
                    BuyerMaster.country_code == target_master.country_code,
                )
            ).all()
        )
        now = datetime.now(UTC)
        created = 0
        for other in others:
            other_names = _master_normalized_names(other)
            best_sim = 0.0
            for na in target_names:
                for nb in other_names:
                    ratio = SequenceMatcher(None, na, nb).ratio()
                    if ratio > best_sim:
                        best_sim = ratio
            best_sim = round(best_sim, 4)
            if best_sim < threshold:
                continue

            a_id, b_id = _canonical_pair(target_master.id, other.id)
            existing = db.scalar(
                select(BuyerDuplicateFlag).where(
                    BuyerDuplicateFlag.master_a_id == a_id,
                    BuyerDuplicateFlag.master_b_id == b_id,
                )
            )
            signals = {
                "name_similarity": best_sim,
                "same_country": True,
                "same_domain": False,
            }
            if existing is None:
                flg = BuyerDuplicateFlag(
                    scope="master_level",
                    match_level="possible",
                    master_a_id=a_id,
                    master_b_id=b_id,
                    match_signals=signals,
                    status="open",
                    created_at=now,
                    updated_at=now,
                )
                db.add(flg)
                db.flush()
                AlertEscalationService.sync_alert_for_duplicate_flag(db, flg, now=now)
                created += 1
            elif existing.status == "open":
                existing.match_signals = signals
                existing.updated_at = now
                AlertEscalationService.sync_alert_for_duplicate_flag(db, existing, now=now)
        return created

    # ---------------- Governance Detail, Golden Record Edit & Verify ----------------

    @classmethod
    def get_master_detail(
        cls, db: Session, master_id: UUID, ctx: AccessContext
    ) -> BuyerMasterPublicOut:
        cls._ensure_master_observer(ctx)
        master = cls.resolve_canonical_master(db, master_id)
        if master is None:
            raise NotFoundError("BUYER_MASTER_NOT_FOUND", "Không tìm thấy hồ sơ Master Buyer.")
        cls._assert_master_in_observer_scope_or_404(db, master, ctx)
        return cls.to_public_out(db, master, ctx)

    @classmethod
    def _validate_and_apply_master_changes(
        cls,
        db: Session,
        master: BuyerMaster,
        changes: dict[str, Any],
        *,
        ctx: AccessContext,
        reason: str | None = None,
    ) -> BuyerMaster:
        before = _master_identity_snapshot(master)

        legal_name = (
            _clean_opt(changes["legal_name"]) if "legal_name" in changes else master.legal_name
        )
        trading_name = (
            _clean_opt(changes["trading_name"])
            if "trading_name" in changes
            else master.trading_name
        )
        abbreviated_name = (
            _clean_opt(changes["abbreviated_name"])
            if "abbreviated_name" in changes
            else master.abbreviated_name
        )
        display_name = derive_display_name(legal_name, trading_name, abbreviated_name)
        norm_name = normalize_company_name(display_name) or display_name.strip().lower()

        country_code = master.country_code
        market_region_id = master.market_region_id
        if "country_code" in changes and changes["country_code"] is not None:
            cc = str(changes["country_code"]).strip().upper()
            country = db.get(Country, cc)
            if country is None or not country.is_active:
                raise ValidationAppError("INVALID_COUNTRY", f"Mã quốc gia '{cc}' không hợp lệ.")
            country_code = country.code
            market_region_id = country.market_region_id

        city = (
            _clean_opt(changes["city_state_province"])
            if "city_state_province" in changes
            else master.city_state_province
        )
        address = (
            _clean_opt(changes["detailed_address"])
            if "detailed_address" in changes
            else master.detailed_address
        )
        website = _clean_opt(changes["website"]) if "website" in changes else master.website
        norm_domain = extract_normalized_domain(website)

        buyer_type = master.buyer_type
        if "buyer_type" in changes:
            raw_bt = changes["buyer_type"]
            if raw_bt is None or not str(raw_bt).strip():
                buyer_type = None
            else:
                bt_code = str(raw_bt).strip().lower()
                bt_row = db.get(BuyerTypeCatalog, bt_code)
                if bt_row is None or not bt_row.is_active:
                    raise ValidationAppError(
                        "INVALID_BUYER_TYPE",
                        f"Loại Buyer '{bt_code}' không hợp lệ hoặc đã ngừng kích hoạt.",
                    )
                buyer_type = bt_row.code

        buyer_type_other = (
            _clean_opt(changes["buyer_type_other_detail"])
            if "buyer_type_other_detail" in changes
            else master.buyer_type_other_detail
        )
        cur_bt_row = db.get(BuyerTypeCatalog, buyer_type) if buyer_type else None
        bt_requires = cur_bt_row.requires_other_detail if cur_bt_row else (buyer_type == "other")
        if bt_requires and not buyer_type_other:
            raise ValidationAppError(
                "BUYER_TYPE_OTHER_REQUIRED",
                "Khi chọn Buyer Type yêu cầu ghi rõ, bắt buộc nhập ghi chú chi tiết.",
            )
        if not bt_requires:
            buyer_type_other = None

        matched, signals = cls.find_exact_master_match(
            db,
            country_code=country_code,
            names=[legal_name, trading_name, abbreviated_name, display_name],
            normalized_domain=norm_domain,
            exclude_master_id=master.id,
        )
        if matched is not None:
            raise ConflictError(
                code="DUPLICATE_BUYER_MASTER",
                message=(
                    f"Thông tin định danh mới trùng rõ ràng với Master Buyer "
                    f"{matched.master_buyer_code} ({matched.display_name}). "
                    "Nếu đây là cùng một doanh nghiệp, vui lòng sử dụng chức năng Hợp nhất Master."
                ),
                details={
                    "match_signals": signals,
                    "matched_master_id": str(matched.id),
                    "master_buyer_code": matched.master_buyer_code,
                    "display_name": matched.display_name,
                    "country_code": matched.country_code,
                    "website": matched.website,
                },
            )

        now = datetime.now(UTC)
        master.legal_name = legal_name
        master.trading_name = trading_name
        master.abbreviated_name = abbreviated_name
        master.display_name = display_name
        master.normalized_company_name = norm_name
        master.country_code = country_code
        master.market_region_id = market_region_id
        master.city_state_province = city
        master.detailed_address = address
        master.website = website
        master.normalized_domain = norm_domain
        master.buyer_type = buyer_type
        master.buyer_type_other_detail = buyer_type_other
        master.version += 1
        master.updated_at = now
        master.updated_by_user_id = ctx.user_id

        # Plan A: NEVER overwrite department-owned fields on `buyers`!
        after = _master_identity_snapshot(master)
        db.add(
            BuyerMasterEditHistory(
                buyer_master_id=master.id,
                before_data=before,
                after_data=after,
                change_reason=_clean_opt(reason),
                acted_by_user_id=ctx.user_id,
                acted_at=now,
            )
        )
        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=None,
            module_name="01-buyer",
            entity_type="buyer_master",
            entity_id=master.id,
            action="buyer_master.updated",
            before_data=before,
            after_data=after,
            reason=_clean_opt(reason),
        )
        cls.scan_master_possible_duplicates(db, master)
        return master

    @classmethod
    def update_master_direct(
        cls,
        db: Session,
        master_id: UUID,
        ctx: AccessContext,
        payload: BuyerMasterUpdateRequest,
        *,
        commit: bool = True,
    ) -> BuyerMasterPublicOut:
        """Plan A: Strictly company-wide Master Governor edits Golden Record on `buyer_masters` only."""
        cls._ensure_master_governor(ctx)

        master = cls.resolve_canonical_master(db, master_id)
        if master is None:
            raise NotFoundError("BUYER_MASTER_NOT_FOUND", "Không tìm thấy hồ sơ Master Buyer.")

        if payload.expected_version is not None and master.version != payload.expected_version:
            raise ConflictError(
                code="CONCURRENT_MODIFICATION",
                message="Thông tin doanh nghiệp (Master Buyer) vừa được cập nhật bởi người khác. Vui lòng tải lại trước khi lưu.",
            )

        fields_set = payload.model_fields_set
        changes = {k: getattr(payload, k) for k in MASTER_IDENTITY_FIELDS if k in fields_set}
        if not changes:
            return cls.to_public_out(db, master, ctx)

        cls._validate_and_apply_master_changes(
            db, master, changes, ctx=ctx, reason=payload.reason
        )
        if commit:
            db.commit()
            db.refresh(master)
        return cls.to_public_out(db, master, ctx)

    @classmethod
    def verify_master(
        cls,
        db: Session,
        master_id: UUID,
        ctx: AccessContext,
        payload: BuyerMasterVerifyRequest,
    ) -> BuyerMasterPublicOut:
        cls._ensure_master_governor(ctx)
        master = cls.resolve_canonical_master(db, master_id)
        if master is None:
            raise NotFoundError("BUYER_MASTER_NOT_FOUND", "Không tìm thấy hồ sơ Master Buyer.")

        now = datetime.now(UTC)
        prev = master.verification_status
        master.verification_status = payload.verification_status
        if payload.verification_status == "verified":
            master.verified_by_user_id = ctx.user_id
            master.verified_at = now
        else:
            master.verified_by_user_id = None
            master.verified_at = None
        master.updated_at = now
        master.updated_by_user_id = ctx.user_id

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=None,
            module_name="01-buyer",
            entity_type="buyer_master",
            entity_id=master.id,
            action="buyer_master.verification_changed",
            before_data={"verification_status": prev},
            after_data={"verification_status": master.verification_status},
            reason=_clean_opt(payload.reason),
        )
        db.commit()
        db.refresh(master)
        return cls.to_public_out(db, master, ctx)

    # ---------------- Master Edit History (Strictly Scoped & Cross-Group Redacted) ----------------

    @classmethod
    def list_master_edit_history(
        cls, db: Session, master_id: UUID, ctx: AccessContext
    ) -> list[BuyerMasterEditHistoryOut]:
        """
        BUG-MD-03 & BUG-MD-09 fix:
        - Blocked (403) for sales_rep, dept_manager, it_admin.
        - Scoped observers (group_manager / scoped assistant) receive 404 for Masters outside scope.
        - Includes edit history from merged source Masters (append-only safe with PG immutability trigger).
        - Redacts actor UUID, actor name, and free-text reason if actor belongs to an out-of-scope dept/group.
        """
        cls._ensure_master_observer(ctx)
        master = cls.resolve_canonical_master(db, master_id)
        if master is None:
            raise NotFoundError("BUYER_MASTER_NOT_FOUND", "Không tìm thấy hồ sơ Master Buyer.")
        cls._assert_master_in_observer_scope_or_404(db, master, ctx)

        merged_source_ids = list(
            db.scalars(
                select(BuyerMasterCodeAlias.source_master_id).where(
                    BuyerMasterCodeAlias.master_id == master.id
                )
            ).all()
        )
        history_master_ids = list(dict.fromkeys([master.id, *merged_source_ids]))

        rows = list(
            db.scalars(
                select(BuyerMasterEditHistory)
                .where(BuyerMasterEditHistory.buyer_master_id.in_(history_master_ids))
                .order_by(BuyerMasterEditHistory.acted_at.desc())
            ).all()
        )
        u_ids = {r.acted_by_user_id for r in rows}
        user_map = (
            {u.id: u for u in db.scalars(select(User).where(User.id.in_(u_ids))).all()}
            if u_ids
            else {}
        )

        is_scoped_observer = ctx.allowed_department_ids is not None
        out: list[BuyerMasterEditHistoryOut] = []
        for r in rows:
            actor = user_map.get(r.acted_by_user_id)
            actor_uid: UUID | None = r.acted_by_user_id
            actor_name = actor.full_name if actor else None
            reason_val = r.change_reason

            if is_scoped_observer:
                actor_out_of_scope = (
                    actor is None
                    or (
                        actor.department_id is not None
                        and actor.department_id not in (ctx.allowed_department_ids or frozenset())
                    )
                    or actor.role == UserRole.DIRECTOR.value
                    or actor.role == UserRole.DIRECTOR_ASSISTANT.value
                )
                if actor_out_of_scope:
                    actor_uid = None
                    actor_name = "Quản trị dữ liệu chủ"
                    reason_val = "Cập nhật chuẩn hóa dữ liệu chủ"

            out.append(
                BuyerMasterEditHistoryOut(
                    id=r.id,
                    buyer_master_id=r.buyer_master_id,
                    before_data=r.before_data,
                    after_data=r.after_data,
                    change_reason=reason_val,
                    change_request_id=r.change_request_id,
                    acted_by_user_id=actor_uid,
                    acted_by_name=actor_name,
                    acted_at=r.acted_at,
                )
            )
        return out

    # ---------------- Master-Level Merge (Governance Only) ----------------

    @classmethod
    def merge_masters(
        cls,
        db: Session,
        ctx: AccessContext,
        *,
        target_master_id: UUID,
        source_master_ids: list[UUID],
        reason: str,
    ) -> BuyerMasterPublicOut:
        cls._ensure_master_governor(ctx)

        unique_sources = [sid for sid in dict.fromkeys(source_master_ids) if sid != target_master_id]
        if not unique_sources:
            raise ValidationAppError(
                "MERGE_SOURCE_REQUIRED",
                "Bắt buộc chọn ít nhất 1 Master Buyer nguồn khác với Master chính để hợp nhất.",
            )

        target = db.get(BuyerMaster, target_master_id)
        if target is None or target.is_merged:
            raise NotFoundError(
                "TARGET_MASTER_NOT_FOUND", "Không tìm thấy Master Buyer chính hợp lệ."
            )

        sources: list[BuyerMaster] = []
        for sid in unique_sources:
            src = db.get(BuyerMaster, sid)
            if src is None or src.is_merged:
                raise NotFoundError(
                    "SOURCE_MASTER_NOT_FOUND",
                    f"Master Buyer nguồn '{sid}' không tồn tại hoặc đã được hợp nhất.",
                )
            sources.append(src)

        all_master_ids = [target.id, *[s.id for s in sources]]
        active_buyers = list(
            db.scalars(
                select(Buyer).where(
                    Buyer.buyer_master_id.in_(all_master_ids),
                    Buyer.is_merged.is_(False),
                )
            ).all()
        )
        buyers_by_dept: dict[UUID, list[Buyer]] = {}
        for b in active_buyers:
            buyers_by_dept.setdefault(b.department_id, []).append(b)

        conflicting_depts = [
            (dept_id, blist) for dept_id, blist in buyers_by_dept.items() if len(blist) > 1
        ]
        if conflicting_depts:
            dept_map = {d.id: d for d in db.scalars(select(Department)).all()}
            conflict_details = [
                {
                    "department_id": str(dept_id),
                    "department_code": dept_map[dept_id].code if dept_id in dept_map else None,
                    "buyer_codes": [b.buyer_code for b in blist],
                }
                for dept_id, blist in conflicting_depts
            ]
            dept_codes_str = ", ".join(
                str(c["department_code"] or c["department_id"]) for c in conflict_details
            )
            raise ConflictError(
                code="MASTER_MERGE_INTRA_DEPT_CONFLICT",
                message=(
                    f"Không thể hợp nhất Master vì các phòng ({dept_codes_str}) đang tồn tại đồng thời "
                    "nhiều hồ sơ Buyer ở cả Master chính và Master nguồn. Vui lòng yêu cầu Trưởng phòng "
                    "hợp nhất nội bộ phòng trước để bảo toàn dữ liệu kinh doanh."
                ),
                details={"conflicting_departments": conflict_details},
            )

        now = datetime.now(UTC)
        legacy_codes: list[str] = []

        for src in sources:
            legacy_codes.append(src.master_buyer_code)

            # 1. Re-point all department Buyers from src to target (WITHOUT overwriting dept-owned buyer fields!)
            src_buyers = list(
                db.scalars(select(Buyer).where(Buyer.buyer_master_id == src.id)).all()
            )
            for b in src_buyers:
                b.buyer_master_id = target.id
            db.flush()

            # 2. Preserve legacy master_buyer_code + chain existing aliases
            db.add(
                BuyerMasterCodeAlias(
                    master_id=target.id,
                    legacy_master_buyer_code=src.master_buyer_code,
                    source_master_id=src.id,
                    merged_at=now,
                    merged_by_user_id=ctx.user_id,
                )
            )
            for old_alias in db.scalars(
                select(BuyerMasterCodeAlias).where(BuyerMasterCodeAlias.master_id == src.id)
            ).all():
                old_alias.master_id = target.id

            # 3. Mark source master merged (never hard-delete!)
            src.is_merged = True
            src.merged_into_master_id = target.id
            src.merged_at = now
            src.merged_by_user_id = ctx.user_id
            src.updated_at = now
            src.updated_by_user_id = ctx.user_id

            # 4. Close related master-level duplicate flags & sync Alerts
            cls._close_master_flags_as_merged(
                db, src.id, actor_user_id=ctx.user_id, reason=reason.strip(), now=now
            )

        db.flush()
        target.version += 1
        target.updated_at = now
        target.updated_by_user_id = ctx.user_id

        # 5. Record merge event in append-only BuyerMasterEditHistory (BUG-MD-09)
        db.add(
            BuyerMasterEditHistory(
                buyer_master_id=target.id,
                before_data={"merged_source_master_codes": legacy_codes},
                after_data={
                    "target_master_buyer_code": target.master_buyer_code,
                    "merged_source_master_codes": legacy_codes,
                },
                change_reason=f"Hợp nhất tầng Master: {reason.strip()}",
                acted_by_user_id=ctx.user_id,
                acted_at=now,
            )
        )

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=None,
            module_name="01-buyer",
            entity_type="buyer_master",
            entity_id=target.id,
            action="buyer_master.merged",
            after_data={
                "target_master_id": str(target.id),
                "target_master_buyer_code": target.master_buyer_code,
                "source_master_ids": [str(s.id) for s in sources],
                "legacy_master_buyer_codes": legacy_codes,
            },
            reason=reason.strip(),
        )
        db.commit()
        db.refresh(target)
        return cls.to_public_out(db, target, ctx)

    # ---------------- Multi-Department Observation & Master Buyer 360° ----------------

    @classmethod
    def _build_department_accounts_for_master(
        cls,
        db: Session,
        buyers: list[Buyer],
        ctx: AccessContext,
        *,
        dept_map: dict[UUID, Department],
        group_map: dict[UUID, SalesGroup],
        user_map: dict[UUID, User],
    ) -> tuple[list[MultiDeptBuyerAccountOut], int, int, Decimal]:
        opp_port = get_opportunity_read_port()
        order_port = get_order_history_read_port()

        accounts: list[MultiDeptBuyerAccountOut] = []
        total_active_opps = 0
        total_orders = 0
        total_profit = Decimal("0.0000")

        for b in buyers:
            dept = dept_map.get(b.department_id)
            grp = group_map.get(dept.group_id) if dept else None
            owner = user_map.get(b.owner_user_id) if b.owner_user_id else None

            _, opp_dtos = opp_port.get_buyer_opportunities(b.id, ctx)
            active_opp_cnt = sum(1 for o in opp_dtos if o.is_active)
            ord_hist = order_port.get_buyer_order_history(b.id, ctx)

            total_active_opps += active_opp_cnt
            total_orders += ord_hist.total_orders
            total_profit += ord_hist.cumulative_profit

            accounts.append(
                MultiDeptBuyerAccountOut(
                    buyer_id=b.id,
                    buyer_code=b.buyer_code,
                    department_id=b.department_id,
                    department_code=dept.code if dept else None,
                    department_name=dept.name if dept else None,
                    group_id=grp.id if grp else None,
                    group_code=grp.code if grp else None,
                    owner_user_id=b.owner_user_id,
                    owner_full_name=owner.full_name if owner else None,
                    status=b.status,
                    potential_level=b.potential_level,
                    buyer_source=b.buyer_source,
                    active_opportunity_count=active_opp_cnt,
                    total_orders=ord_hist.total_orders,
                    cumulative_profit_usd=ord_hist.cumulative_profit,
                    last_substantive_interaction_at=b.last_substantive_interaction_at,
                    created_at=b.created_at,
                )
            )
        return accounts, total_active_opps, total_orders, total_profit

    @classmethod
    def list_multi_department_masters(
        cls,
        db: Session,
        ctx: AccessContext,
        *,
        q: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResponse[MultiDeptMasterItemOut]:
        cls._ensure_master_observer(ctx)

        buyer_scope = select(
            Buyer.buyer_master_id,
            func.count(func.distinct(Buyer.department_id)).label("dept_cnt"),
        ).where(Buyer.is_merged.is_(False))

        if ctx.allowed_department_ids is not None:
            if not ctx.allowed_department_ids:
                return PaginatedResponse[MultiDeptMasterItemOut](
                    items=[],
                    pagination=PaginationMeta.build(page=page, page_size=page_size, total_items=0),
                )
            buyer_scope = buyer_scope.where(Buyer.department_id.in_(ctx.allowed_department_ids))

        multi_subq = (
            buyer_scope.group_by(Buyer.buyer_master_id)
            .having(func.count(func.distinct(Buyer.department_id)) >= 2)
            .subquery()
        )

        stmt = (
            select(BuyerMaster)
            .join(multi_subq, BuyerMaster.id == multi_subq.c.buyer_master_id)
            .where(BuyerMaster.is_merged.is_(False))
        )
        search_q = _clean_opt(q)
        if search_q:
            # BUG-MD-11 fix: escaped LIKE + unaccent/đ + legal/trading/abbreviated/legacy_code
            exact_conds, _, _ = _build_master_search_filter(db, search_q)
            stmt = stmt.where(or_(*exact_conds))

        total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        masters = list(
            db.scalars(
                stmt.order_by(BuyerMaster.updated_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
        )
        if not masters:
            return PaginatedResponse[MultiDeptMasterItemOut](
                items=[],
                pagination=PaginationMeta.build(page=page, page_size=page_size, total_items=total),
            )

        master_ids = [m.id for m in masters]
        buyers_stmt = select(Buyer).where(
            Buyer.buyer_master_id.in_(master_ids),
            Buyer.is_merged.is_(False),
        )
        if ctx.allowed_department_ids is not None:
            buyers_stmt = buyers_stmt.where(Buyer.department_id.in_(ctx.allowed_department_ids))
        scoped_buyers = list(db.scalars(buyers_stmt.order_by(Buyer.created_at.asc())).all())
        buyers_by_master: dict[UUID, list[Buyer]] = {}
        for b in scoped_buyers:
            buyers_by_master.setdefault(b.buyer_master_id, []).append(b)

        country_map = {c.code: c for c in db.scalars(select(Country)).all()}
        region_map = {r.id: r for r in db.scalars(select(MarketRegion)).all()}
        dept_map = {d.id: d for d in db.scalars(select(Department)).all()}
        group_map = {g.id: g for g in db.scalars(select(SalesGroup)).all()}
        owner_ids = {b.owner_user_id for b in scoped_buyers if b.owner_user_id is not None}
        user_map = (
            {u.id: u for u in db.scalars(select(User).where(User.id.in_(owner_ids))).all()}
            if owner_ids
            else {}
        )
        dept_count_map = {
            mid: len({b.department_id for b in blist}) for mid, blist in buyers_by_master.items()
        }

        items: list[MultiDeptMasterItemOut] = []
        for m in masters:
            blist = buyers_by_master.get(m.id, [])
            accounts, tot_opps, tot_orders, tot_profit = cls._build_department_accounts_for_master(
                db, blist, ctx, dept_map=dept_map, group_map=group_map, user_map=user_map
            )
            items.append(
                MultiDeptMasterItemOut(
                    master=cls.to_public_out(
                        db,
                        m,
                        ctx,
                        country_map=country_map,
                        region_map=region_map,
                        dept_count_map=dept_count_map,
                    ),
                    active_department_count=len({b.department_id for b in blist}),
                    total_active_opportunities=tot_opps,
                    total_orders=tot_orders,
                    total_profit_usd=tot_profit,
                    currency_code="USD",
                    department_accounts=accounts,
                )
            )
        return PaginatedResponse[MultiDeptMasterItemOut](
            items=items,
            pagination=PaginationMeta.build(page=page, page_size=page_size, total_items=total),
        )

    @classmethod
    def get_master_overview_360(
        cls, db: Session, master_id: UUID, ctx: AccessContext
    ) -> MasterOverview360Out:
        cls._ensure_master_observer(ctx)
        master = cls.resolve_canonical_master(db, master_id)
        if master is None:
            raise NotFoundError("BUYER_MASTER_NOT_FOUND", "Không tìm thấy hồ sơ Master Buyer.")

        buyers_stmt = select(Buyer).where(
            Buyer.buyer_master_id == master.id,
            Buyer.is_merged.is_(False),
        )
        if ctx.allowed_department_ids is not None:
            if not ctx.allowed_department_ids:
                raise NotFoundError(
                    "BUYER_MASTER_NOT_FOUND", "Không tìm thấy hồ sơ Master Buyer trong phạm vi."
                )
            buyers_stmt = buyers_stmt.where(Buyer.department_id.in_(ctx.allowed_department_ids))
        scoped_buyers = list(db.scalars(buyers_stmt.order_by(Buyer.created_at.asc())).all())
        if ctx.allowed_department_ids is not None and not scoped_buyers:
            raise NotFoundError(
                "BUYER_MASTER_NOT_FOUND", "Không tìm thấy hồ sơ Master Buyer trong phạm vi."
            )

        dept_map = {d.id: d for d in db.scalars(select(Department)).all()}
        group_map = {g.id: g for g in db.scalars(select(SalesGroup)).all()}
        owner_ids = {b.owner_user_id for b in scoped_buyers if b.owner_user_id is not None}
        user_map = (
            {u.id: u for u in db.scalars(select(User).where(User.id.in_(owner_ids))).all()}
            if owner_ids
            else {}
        )

        accounts, tot_opps, tot_orders, tot_profit = cls._build_department_accounts_for_master(
            db, scoped_buyers, ctx, dept_map=dept_map, group_map=group_map, user_map=user_map
        )
        legacy_codes = list(
            db.scalars(
                select(BuyerMasterCodeAlias.legacy_master_buyer_code)
                .where(BuyerMasterCodeAlias.master_id == master.id)
                .order_by(BuyerMasterCodeAlias.merged_at.asc())
            ).all()
        )
        edit_hist = cls.list_master_edit_history(db, master.id, ctx)

        return MasterOverview360Out(
            master=cls.to_public_out(
                db,
                master,
                ctx,
                dept_count_map={master.id: len({b.department_id for b in scoped_buyers})},
            ),
            legacy_master_codes=legacy_codes,
            active_department_count=len({b.department_id for b in scoped_buyers}),
            total_active_opportunities=tot_opps,
            total_orders=tot_orders,
            total_profit_usd=tot_profit,
            currency_code="USD",
            department_accounts=accounts,
            edit_history=edit_hist,
        )
