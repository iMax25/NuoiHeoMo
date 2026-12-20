"""Phase 5: Department-scoped Excel Buyer Import (Section XX) & Policy-enforced Excel Export (Section XIX.3)."""

from datetime import UTC, datetime
from io import BytesIO
from typing import Any
from uuid import UUID

from openpyxl import Workbook, load_workbook
from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.excel_utils import (
    MAX_IMPORT_ROWS,
    sanitize_excel_row,
    validate_xlsx_archive_safe,
)
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationAppError,
)
from app.modules.buyer.duplicate_dispute_service import (
    DuplicateDisputeService,
    _best_name_similarity,
    _buyer_normalized_names,
    _get_fuzzy_threshold,
)
from app.modules.buyer.master_service import (
    BuyerMasterService,
    _clean_opt,
)
from app.modules.buyer.master_service import derive_display_name as _derive_display_name
from app.modules.buyer.master_service import extract_normalized_domain as _extract_normalized_domain
from app.modules.buyer.master_service import normalize_company_name as _normalize_company_name
from app.modules.buyer.models import (
    Buyer,
    BuyerAssignmentHistory,
    BuyerContact,
    BuyerImportJob,
    BuyerImportRow,
    BuyerMaster,
    BuyerPrimaryContactHistory,
    BuyerProductInterest,
    ExportLog,
)
from app.modules.buyer.schemas import _validate_safe_web_url
from app.modules.buyer.service import (
    BuyerService,
    _next_buyer_code,
)
from app.shared.audit import AuditService
from app.shared.auth.context import AccessContext
from app.shared.enums import UserRole
from app.shared.models import (
    BuyerSourceCatalog,
    BuyerTypeCatalog,
    Country,
    Department,
    MarketRegion,
    ProductGroup,
    RoleExportPolicy,
    User,
)

_EMAIL_ADAPTER = TypeAdapter(EmailStr)

TEMPLATE_COLUMNS = [
    "legal_name",
    "trading_name",
    "abbreviated_name",
    "country_code",
    "city_state_province",
    "detailed_address",
    "website",
    "buyer_source",
    "buyer_source_other_detail",
    "buyer_type",
    "buyer_type_other_detail",
    "product_interests",
    "owner_email",
    "contact_name",
    "contact_job_title",
    "contact_email",
    "contact_phone",
    "contact_whatsapp",
]


def _cell_str(value: Any) -> str | None:
    if value is None:
        return None
    s = str(value).strip()
    return s if s else None


class BuyerImportExportService:
    # ---------------- Excel Import Template ----------------

    @staticmethod
    def generate_import_template(db: Session, *, ctx: AccessContext | None = None) -> bytes:
        if ctx is not None:
            if ctx.role == UserRole.IT_ADMIN:
                raise ForbiddenError(
                    "FORBIDDEN_IT_BUYER_IMPORT",
                    "Bộ phận IT bị chặn khỏi mọi giao diện và API nghiệp vụ nhập dữ liệu Buyer.",
                )
            if ctx.role == UserRole.DIRECTOR_ASSISTANT and not ctx.active_delegations:
                raise ForbiddenError(
                    "FORBIDDEN_NO_ACTIVE_DELEGATION",
                    "Trợ lý Giám đốc cần quyết định ủy quyền đang hiệu lực.",
                )
        wb = Workbook()
        ws = wb.active
        ws.title = "BuyerImportTemplate"
        ws.append(TEMPLATE_COLUMNS)
        ws.append(
            [
                "Sample Foods GmbH",
                "Sample Fresh",
                "SFG",
                "DE",
                "Hamburg",
                "Port Road 12",
                "https://samplefoods.de",
                "alibaba",
                "",
                "importer",
                "",
                "frozen_food,coconut_products",
                "sales1@vietdelta.com.vn",
                "Hans Mueller",
                "Purchasing Manager",
                "hans@samplefoods.de",
                "+49 40 123456",
                "+49170123456",
            ]
        )

        ref = wb.create_sheet("DanhMucHopLe")
        ref.append(["buyer_source", "buyer_type", "product_group_code", "country_code", "country_name"])
        countries = list(
            db.scalars(select(Country).where(Country.is_active.is_(True)).order_by(Country.code.asc())).all()
        )
        pgs = list(
            db.scalars(
                select(ProductGroup).where(ProductGroup.is_active.is_(True)).order_by(ProductGroup.code.asc())
            ).all()
        )
        sources = list(
            db.scalars(
                select(BuyerSourceCatalog.code)
                .where(BuyerSourceCatalog.is_active.is_(True))
                .order_by(BuyerSourceCatalog.display_order.asc(), BuyerSourceCatalog.code.asc())
            ).all()
        )
        types = list(
            db.scalars(
                select(BuyerTypeCatalog.code)
                .where(BuyerTypeCatalog.is_active.is_(True))
                .order_by(BuyerTypeCatalog.display_order.asc(), BuyerTypeCatalog.code.asc())
            ).all()
        )
        max_len = max(len(sources), len(types), len(pgs), len(countries))
        for i in range(max_len):
            ref.append(
                [
                    sources[i] if i < len(sources) else "",
                    types[i] if i < len(types) else "",
                    pgs[i].code if i < len(pgs) else "",
                    countries[i].code if i < len(countries) else "",
                    countries[i].name if i < len(countries) else "",
                ]
            )

        buf = BytesIO()
        wb.save(buf)
        return buf.getvalue()

    # ---------------- Upload, Validate & Preview (No Auto-Overwrite) ----------------

    @classmethod
    def upload_and_preview_import(
        cls,
        db: Session,
        ctx: AccessContext,
        *,
        file_name: str,
        file_bytes: bytes,
        department_id: UUID | None = None,
    ) -> BuyerImportJob:
        if ctx.role == UserRole.IT_ADMIN:
            raise ForbiddenError(
                "FORBIDDEN_IT_BUYER_IMPORT",
                "Bộ phận IT bị chặn khỏi mọi giao diện và API nghiệp vụ nhập dữ liệu Buyer.",
            )
        if ctx.role == UserRole.DEPT_MANAGER:
            if ctx.department_id is None:
                raise ForbiddenError("NO_DEPARTMENT", "Tài khoản Trưởng phòng chưa gắn phòng.")
            if department_id is not None and department_id != ctx.department_id:
                raise ForbiddenError(
                    "FORBIDDEN_CROSS_DEPARTMENT_IMPORT",
                    "Trưởng phòng chỉ được tải lên và nhập dữ liệu Buyer cho phòng của mình.",
                )
            target_dept_id = ctx.department_id
        elif ctx.has_director_authority():
            if department_id is None:
                raise ValidationAppError(
                    "DEPARTMENT_REQUIRED",
                    "Bắt buộc chọn phòng kinh doanh cho file Excel nhập Buyer.",
                )
            target_dept_id = department_id
        else:
            raise ForbiddenError(
                "FORBIDDEN_BUYER_IMPORT",
                "Chỉ Trưởng phòng (hoặc Giám đốc / Trợ lý được ủy quyền toàn quyền) mới được tải lên file nhập Buyer Excel.",
            )

        dept = db.get(Department, target_dept_id)
        if dept is None or not dept.is_active:
            raise NotFoundError("DEPARTMENT_NOT_FOUND", "Phòng kinh doanh không tồn tại.")

        validate_xlsx_archive_safe(file_bytes, file_name)
        try:
            wb = load_workbook(filename=BytesIO(file_bytes), read_only=True, data_only=True)
        except Exception as exc:
            raise ValidationAppError(
                "INVALID_EXCEL_FILE",
                "File tải lên không phải định dạng Excel (.xlsx) hợp lệ.",
            ) from exc

        try:
            ws = wb.active
            rows_iter: list[tuple[Any, ...]] = []
            for idx, r in enumerate(ws.iter_rows(values_only=True)):
                if idx > MAX_IMPORT_ROWS:
                    raise ValidationAppError(
                        "EXCEL_TOO_MANY_ROWS",
                        f"File Excel vượt quá giới hạn tối đa {MAX_IMPORT_ROWS} dòng/lần nhập.",
                    )
                rows_iter.append(r)
        finally:
            wb.close()
        if not rows_iter:
            raise ValidationAppError("EMPTY_EXCEL_FILE", "File Excel trống.")

        headers = [str(c).strip().lower() if c is not None else "" for c in rows_iter[0]]
        missing_headers = [h for h in ("country_code", "buyer_source") if h not in headers]
        if missing_headers:
            raise ValidationAppError(
                "INVALID_EXCEL_TEMPLATE",
                f"File Excel thiếu cột bắt buộc theo mẫu Viet Delta: {', '.join(missing_headers)}.",
            )

        valid_sources = {
            s.code: s
            for s in db.scalars(
                select(BuyerSourceCatalog).where(BuyerSourceCatalog.is_active.is_(True))
            ).all()
        }
        valid_types = {
            t.code: t
            for t in db.scalars(
                select(BuyerTypeCatalog).where(BuyerTypeCatalog.is_active.is_(True))
            ).all()
        }
        countries = {
            c.code: c
            for c in db.scalars(select(Country).where(Country.is_active.is_(True))).all()
        }
        product_groups = {
            pg.code.lower(): pg
            for pg in db.scalars(select(ProductGroup).where(ProductGroup.is_active.is_(True))).all()
        }
        dept_users = {
            u.email.lower(): u
            for u in db.scalars(
                select(User).where(
                    User.is_active.is_(True),
                    User.department_id == target_dept_id,
                    User.role.in_([UserRole.SALES_REP.value, UserRole.DEPT_MANAGER.value]),
                )
            ).all()
        }
        existing_buyers = list(
            db.scalars(
                select(Buyer)
                .options(selectinload(Buyer.contacts))
                .where(Buyer.department_id == target_dept_id, Buyer.is_merged.is_(False))
            ).all()
        )
        fuzzy_threshold = _get_fuzzy_threshold(db)

        now = datetime.now(UTC)
        job = BuyerImportJob(
            department_id=target_dept_id,
            uploaded_by_user_id=ctx.user_id,
            file_name=file_name[:255],
            status="preview_ready",
            created_at=now,
        )
        db.add(job)
        db.flush()

        seen_in_file: list[tuple[int, str, str, str | None]] = []
        total_rows = 0
        valid_rows = 0
        error_rows = 0
        dup_warning_rows = 0

        for row_idx, raw_tuple in enumerate(rows_iter[1:], start=2):
            if all(v is None or str(v).strip() == "" for v in raw_tuple):
                continue
            total_rows += 1
            raw_dict: dict[str, Any] = {}
            for col_i, h in enumerate(headers):
                if h:
                    raw_dict[h] = _cell_str(raw_tuple[col_i]) if col_i < len(raw_tuple) else None

            errors: list[str] = []
            legal = _clean_opt(raw_dict.get("legal_name"))
            trading = _clean_opt(raw_dict.get("trading_name"))
            abbr = _clean_opt(raw_dict.get("abbreviated_name"))
            if not any((legal, trading, abbr)):
                errors.append("Thiếu tên công ty (bắt buộc ít nhất 1 trong 3 cột legal_name/trading_name/abbreviated_name).")

            cc = (raw_dict.get("country_code") or "").strip().upper()
            if not cc or cc not in countries:
                errors.append(f"Mã quốc gia '{cc}' không hợp lệ hoặc bị trống.")

            src = (raw_dict.get("buyer_source") or "").strip().lower()
            src_other = _clean_opt(raw_dict.get("buyer_source_other_detail"))
            src_row = valid_sources.get(src)
            if src_row is None:
                errors.append(f"Buyer Source '{src}' không thuộc danh mục chuẩn đang hoạt động.")
            elif src_row.requires_other_detail and not src_other:
                errors.append(f"Buyer Source '{src}' bắt buộc điền buyer_source_other_detail.")

            btype = (raw_dict.get("buyer_type") or "").strip().lower() or None
            btype_other = _clean_opt(raw_dict.get("buyer_type_other_detail"))
            btype_row = None
            if btype is not None:
                btype_row = valid_types.get(btype)
                if btype_row is None:
                    errors.append(f"Buyer Type '{btype}' không thuộc danh mục chuẩn đang hoạt động.")
                elif btype_row.requires_other_detail and not btype_other:
                    errors.append(f"Buyer Type '{btype}' bắt buộc điền buyer_type_other_detail.")

            pg_ids: list[str] = []
            raw_pgs = _clean_opt(raw_dict.get("product_interests"))
            if raw_pgs:
                for token in raw_pgs.split(","):
                    code = token.strip().lower()
                    if not code:
                        continue
                    if code not in product_groups:
                        errors.append(f"Nhóm sản phẩm '{code}' không tồn tại.")
                    else:
                        pg_ids.append(str(product_groups[code].id))

            owner_email = (raw_dict.get("owner_email") or "").strip().lower() or None
            owner_user_id: str | None = None
            if owner_email:
                owner = dept_users.get(owner_email)
                if owner is None:
                    errors.append(
                        f"Nhân sự '{owner_email}' không hoạt động hoặc không thuộc phòng {dept.code}."
                    )
                else:
                    owner_user_id = str(owner.id)

            website = _clean_opt(raw_dict.get("website"))
            if website:
                try:
                    website = _validate_safe_web_url(website)
                except ValueError as exc:
                    errors.append(f"Website '{website}' không hợp lệ: {exc}")
            norm_domain = _extract_normalized_domain(website)
            contact_email = _clean_opt(raw_dict.get("contact_email"))
            if contact_email:
                try:
                    contact_email = str(_EMAIL_ADAPTER.validate_python(contact_email))
                except ValidationError:
                    errors.append(f"Email người liên hệ '{contact_email}' không đúng định dạng hợp lệ.")
            contact_email_norm = contact_email.lower() if contact_email else None

            # Plan A (Hidden Master): Preview scans ONLY intra-department & same-file duplicates.
            # NEVER expose global BuyerMaster candidates or other departments on Excel Preview!
            dup_candidates: list[dict[str, Any]] = []
            if not errors:
                display_val = _derive_display_name(legal, trading, abbr)
                row_names = [
                    n
                    for n in (
                        _normalize_company_name(trading),
                        _normalize_company_name(legal),
                        _normalize_company_name(abbr),
                        _normalize_company_name(display_val),
                    )
                    if n
                ]
                # 1. Check against existing Buyers strictly inside this department
                for eb in existing_buyers:
                    same_domain = bool(
                        norm_domain and eb.normalized_domain and norm_domain == eb.normalized_domain
                    )
                    same_email = bool(
                        contact_email_norm
                        and any(
                            c.is_active and c.email_normalized == contact_email_norm
                            for c in eb.contacts
                        )
                    )
                    sim, exact = _best_name_similarity(row_names, _buyer_normalized_names(eb))
                    same_country = cc == eb.country_code
                    if same_domain or same_email or (exact and same_country):
                        dup_candidates.append(
                            {
                                "source": "existing_buyer",
                                "buyer_id": str(eb.id),
                                "buyer_code": eb.buyer_code,
                                "display_name": eb.display_name,
                                "match_level": "definite",
                                "name_similarity": sim,
                            }
                        )
                    elif same_country and sim >= fuzzy_threshold:
                        dup_candidates.append(
                            {
                                "source": "existing_buyer",
                                "buyer_id": str(eb.id),
                                "buyer_code": eb.buyer_code,
                                "display_name": eb.display_name,
                                "match_level": "possible",
                                "name_similarity": sim,
                            }
                        )

                # 2. Detect duplicates within earlier rows of the same Excel file (BUG-MD-12: use normalized display_name!)
                primary_norm = _normalize_company_name(display_val) or (
                    row_names[0] if row_names else ""
                )
                for prev_row_num, prev_norm, prev_cc, prev_dom in seen_in_file:
                    if (norm_domain and prev_dom and norm_domain == prev_dom) or (
                        primary_norm and prev_norm == primary_norm and cc == prev_cc
                    ):
                        dup_candidates.append(
                            {
                                "source": "same_file_row",
                                "row_number": prev_row_num,
                                "match_level": "definite",
                            }
                        )
                seen_in_file.append((row_idx, primary_norm, cc, norm_domain))

            normalized_payload = None
            if not errors:
                normalized_payload = {
                    "legal_name": legal,
                    "trading_name": trading,
                    "abbreviated_name": abbr,
                    "display_name": _derive_display_name(legal, trading, abbr),
                    "country_code": cc,
                    "market_region_id": str(countries[cc].market_region_id),
                    "city_state_province": _clean_opt(raw_dict.get("city_state_province")),
                    "detailed_address": _clean_opt(raw_dict.get("detailed_address")),
                    "website": website,
                    "normalized_domain": norm_domain,
                    "buyer_source": src,
                    "buyer_source_other_detail": (
                        src_other if (src_row and src_row.requires_other_detail) else None
                    ),
                    "buyer_type": btype,
                    "buyer_type_other_detail": (
                        btype_other if (btype_row and btype_row.requires_other_detail) else None
                    ),
                    "product_group_ids": list(dict.fromkeys(pg_ids)),
                    "owner_user_id": owner_user_id,
                    "contact_name": _clean_opt(raw_dict.get("contact_name")),
                    "contact_job_title": _clean_opt(raw_dict.get("contact_job_title")),
                    "contact_email": contact_email,
                    "contact_phone": _clean_opt(raw_dict.get("contact_phone")),
                    "contact_whatsapp": _clean_opt(raw_dict.get("contact_whatsapp")),
                }

            if errors:
                error_rows += 1
                default_action = "skip"
            elif dup_candidates:
                valid_rows += 1
                dup_warning_rows += 1
                # CRITICAL (Section XX): Never auto-overwrite or silently create on duplicate warning!
                default_action = "pending"
            else:
                valid_rows += 1
                default_action = "create_new"

            db.add(
                BuyerImportRow(
                    job_id=job.id,
                    row_number=row_idx,
                    raw_payload=raw_dict,
                    normalized_payload=normalized_payload,
                    validation_errors=errors,
                    matched_master_id=None,
                    duplicate_candidates=dup_candidates,
                    resolution_action=default_action,
                )
            )

        job.total_rows = total_rows
        job.valid_rows = valid_rows
        job.error_rows = error_rows
        job.duplicate_warning_rows = dup_warning_rows
        db.flush()

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=target_dept_id,
            module_name="01-buyer",
            entity_type="buyer_import_job",
            entity_id=job.id,
            action="buyer_import.uploaded_preview",
            after_data={
                "file_name": job.file_name,
                "total_rows": total_rows,
                "valid_rows": valid_rows,
                "error_rows": error_rows,
                "duplicate_warning_rows": dup_warning_rows,
            },
        )
        db.commit()
        return cls.get_import_job(db, job.id, ctx)

    @classmethod
    def _ensure_can_view_job(cls, job: BuyerImportJob, ctx: AccessContext) -> None:
        if ctx.role == UserRole.IT_ADMIN:
            raise ForbiddenError(
                "FORBIDDEN_IT_BUYER_IMPORT",
                "Bộ phận IT bị chặn khỏi mọi giao diện và API nghiệp vụ nhập dữ liệu Buyer.",
            )
        if ctx.has_director_authority(job.department_id):
            return
        if ctx.role == UserRole.DEPT_MANAGER and job.department_id == ctx.department_id:
            return
        if ctx.role == UserRole.GROUP_MANAGER and ctx.can_read_department(job.department_id):
            return
        raise ForbiddenError(
            "FORBIDDEN_IMPORT_JOB_ACCESS",
            "Bạn không có quyền xem phiên nhập Excel của phòng kinh doanh này.",
        )

    @classmethod
    def list_import_jobs(cls, db: Session, ctx: AccessContext) -> list[BuyerImportJob]:
        if ctx.role == UserRole.IT_ADMIN:
            raise ForbiddenError(
                "FORBIDDEN_IT_BUYER_IMPORT",
                "Bộ phận IT bị chặn khỏi mọi giao diện và API nghiệp vụ nhập dữ liệu Buyer.",
            )
        stmt = select(BuyerImportJob).order_by(BuyerImportJob.created_at.desc())
        if ctx.role == UserRole.DEPT_MANAGER:
            stmt = stmt.where(BuyerImportJob.department_id == ctx.department_id)
        elif ctx.role == UserRole.GROUP_MANAGER:
            if not ctx.allowed_department_ids:
                return []
            stmt = stmt.where(BuyerImportJob.department_id.in_(ctx.allowed_department_ids))
        elif ctx.role == UserRole.DIRECTOR or ctx.has_director_authority():
            if ctx.allowed_department_ids is not None:
                if not ctx.allowed_department_ids:
                    return []
                stmt = stmt.where(BuyerImportJob.department_id.in_(ctx.allowed_department_ids))
        else:
            raise ForbiddenError("FORBIDDEN_IMPORT_LIST", "Không có quyền xem lịch sử nhập Excel.")
        return list(db.scalars(stmt).all())

    @classmethod
    def export_import_error_rows_excel(
        cls, db: Session, job_id: UUID, ctx: AccessContext
    ) -> bytes:
        job = cls.get_import_job(db, job_id, ctx)
        err_rows = [r for r in job.rows if r.validation_errors]
        wb = Workbook()
        ws = wb.active
        ws.title = "ImportErrors"
        ws.append(["row_number", *TEMPLATE_COLUMNS, "validation_errors"])
        for r in err_rows:
            raw = r.raw_payload or {}
            row_vals = [
                r.row_number,
                *[raw.get(col) or "" for col in TEMPLATE_COLUMNS],
                "; ".join(r.validation_errors or []),
            ]
            ws.append(sanitize_excel_row(row_vals))
        buf = BytesIO()
        wb.save(buf)
        return buf.getvalue()

    @classmethod
    def get_import_job(cls, db: Session, job_id: UUID, ctx: AccessContext) -> BuyerImportJob:
        job = db.scalar(
            select(BuyerImportJob)
            .options(selectinload(BuyerImportJob.rows))
            .where(BuyerImportJob.id == job_id)
        )
        if job is None:
            raise NotFoundError("IMPORT_JOB_NOT_FOUND", "Không tìm thấy phiên nhập dữ liệu Excel.")
        cls._ensure_can_view_job(job, ctx)
        return job

    @classmethod
    def update_import_row_resolution(
        cls,
        db: Session,
        job_id: UUID,
        row_id: UUID,
        ctx: AccessContext,
        *,
        resolution_action: str,
        target_buyer_id: UUID | None = None,
        matched_master_id: UUID | None = None,
    ) -> BuyerImportRow:
        job = cls.get_import_job(db, job_id, ctx)
        if ctx.role != UserRole.DEPT_MANAGER or job.department_id != ctx.department_id:
            raise ForbiddenError(
                "FORBIDDEN_DEPT_MANAGER_IMPORT_ONLY",
                "Chỉ Trưởng phòng của phòng này mới được quyết định xử lý từng dòng trùng trước khi nhập chính thức.",
            )
        if job.status != "preview_ready":
            raise ConflictError("IMPORT_JOB_NOT_EDITABLE", "Phiên nhập này đã hoàn tất hoặc bị hủy.")

        row = next((r for r in job.rows if r.id == row_id), None)
        if row is None:
            raise NotFoundError("IMPORT_ROW_NOT_FOUND", "Không tìm thấy dòng dữ liệu trong phiên nhập.")
        if row.validation_errors and resolution_action != "skip":
            raise ValidationAppError(
                "CANNOT_IMPORT_INVALID_ROW",
                "Không thể nhập dòng đang có lỗi dữ liệu bắt buộc.",
            )
        if resolution_action == "create_new" and any(
            isinstance(c, dict) and c.get("match_level") == "definite"
            for c in (row.duplicate_candidates or [])
        ):
            raise ConflictError(
                "DUPLICATE_BUYER_INTRA_DEPARTMENT",
                "Dòng dữ liệu này trùng rõ ràng với khách hàng đã tồn tại trong phòng (hoặc dòng trước đó trong cùng file). Hệ thống không cho phép tạo mới bản ghi trùng — vui lòng chọn 'Bỏ qua' hoặc 'Xác nhận cập nhật' vào hồ sơ hiện có.",
            )
        if resolution_action == "verified_update":
            if target_buyer_id is None:
                raise ValidationAppError(
                    "TARGET_BUYER_REQUIRED",
                    "Khi chọn xác nhận cập nhật (verified_update), bắt buộc chỉ định target_buyer_id trong cùng phòng.",
                )
            tb = db.get(Buyer, target_buyer_id)
            if tb is None or tb.department_id != job.department_id or tb.is_merged:
                raise ForbiddenError(
                    "INVALID_TARGET_BUYER",
                    "Hồ sơ đích phải thuộc cùng phòng kinh doanh và chưa bị hợp nhất.",
                )
            row.target_buyer_id = tb.id
        else:
            row.target_buyer_id = None

        row.resolution_action = resolution_action
        db.commit()
        db.refresh(row)
        return row

    @classmethod
    def confirm_and_commit_import(
        cls,
        db: Session,
        job_id: UUID,
        ctx: AccessContext,
        *,
        confirmation_note: str | None = None,
    ) -> BuyerImportJob:
        """Rule XX: ONLY the department's Dept Manager may confirm official Excel import."""
        job = cls.get_import_job(db, job_id, ctx)
        if ctx.role != UserRole.DEPT_MANAGER or job.department_id != ctx.department_id:
            raise ForbiddenError(
                code="FORBIDDEN_DEPT_MANAGER_IMPORT_CONFIRM_ONLY",
                message="Trưởng phòng chịu trách nhiệm xác nhận dữ liệu phòng trước khi nhập chính thức. IT và các vai trò khác không tự xác nhận nhập.",
            )
        if job.status != "preview_ready":
            raise ConflictError("IMPORT_JOB_ALREADY_PROCESSED", "Phiên nhập này đã được xử lý trước đó.")

        unresolved = [r.row_number for r in job.rows if r.resolution_action == "pending"]
        if unresolved:
            raise ValidationAppError(
                code="UNRESOLVED_DUPLICATE_ROWS",
                message="Còn dòng nghi trùng chưa được xác minh (bỏ qua / tạo mới / xác nhận cập nhật). Hệ thống không tự ghi đè khi chưa xác minh.",
                details={"pending_row_numbers": unresolved},
            )

        now = datetime.now(UTC)
        imported = 0
        skipped = 0

        for row in job.rows:
            if row.resolution_action == "skip" or row.normalized_payload is None:
                skipped += 1
                continue

            np = row.normalized_payload
            if row.resolution_action == "verified_update" and row.target_buyer_id is not None:
                existing = db.get(Buyer, row.target_buyer_id)
                # M-03 (3) TOCTOU guard: verify target buyer is still unmerged & in same department
                if (
                    existing is not None
                    and not existing.is_merged
                    and existing.department_id == job.department_id
                ):
                    before_snap = {
                        "website": existing.website,
                        "city_state_province": existing.city_state_province,
                        "detailed_address": existing.detailed_address,
                    }
                    # Plan A + BUG-MD-10: Enrich blank department Buyer fields, then sync/relink Master
                    # ONLY if sole-dept & unverified (recording full BuyerMasterEditHistory & AuditLog).
                    if np.get("website") and not existing.website:
                        existing.website = np["website"]
                        existing.normalized_domain = np["normalized_domain"]
                    if np.get("city_state_province") and not existing.city_state_province:
                        existing.city_state_province = np["city_state_province"]
                    if np.get("detailed_address") and not existing.detailed_address:
                        existing.detailed_address = np["detailed_address"]
                    BuyerMasterService.sync_or_relink_master_for_buyer_update(
                        db, existing, ctx, now=now
                    )

                    # BUG-18.6: Append missing Product Interests & Contact from Excel row
                    existing_pg_ids = set(
                        db.scalars(
                            select(BuyerProductInterest.product_group_id).where(
                                BuyerProductInterest.buyer_id == existing.id
                            )
                        ).all()
                    )
                    for pg_id_str in np.get("product_group_ids") or []:
                        pg_uuid = UUID(pg_id_str)
                        if pg_uuid not in existing_pg_ids:
                            db.add(
                                BuyerProductInterest(
                                    buyer_id=existing.id,
                                    product_group_id=pg_uuid,
                                    created_at=now,
                                    created_by_user_id=ctx.user_id,
                                )
                            )
                            existing_pg_ids.add(pg_uuid)

                    if np.get("contact_name"):
                        c_email = np.get("contact_email")
                        c_email_norm = c_email.lower() if c_email else None
                        existing_contacts = list(
                            db.scalars(
                                select(BuyerContact).where(
                                    BuyerContact.buyer_id == existing.id,
                                    BuyerContact.is_active.is_(True),
                                )
                            ).all()
                        )
                        dup_contact = any(
                            (c_email_norm and c.email_normalized == c_email_norm)
                            or c.contact_name.strip().lower() == str(np["contact_name"]).strip().lower()
                            for c in existing_contacts
                        )
                        if not dup_contact:
                            has_primary = any(c.is_primary for c in existing_contacts)
                            new_c = BuyerContact(
                                buyer_id=existing.id,
                                department_id=job.department_id,
                                contact_name=np["contact_name"],
                                job_title=np.get("contact_job_title"),
                                email=c_email,
                                email_normalized=c_email_norm,
                                phone=np.get("contact_phone"),
                                whatsapp=np.get("contact_whatsapp"),
                                is_primary=not has_primary,
                                is_active=True,
                                created_at=now,
                                created_by_user_id=ctx.user_id,
                                updated_at=now,
                                updated_by_user_id=ctx.user_id,
                            )
                            db.add(new_c)
                            db.flush()
                            if not has_primary:
                                db.add(
                                    BuyerPrimaryContactHistory(
                                        buyer_id=existing.id,
                                        previous_contact_id=None,
                                        new_contact_id=new_c.id,
                                        changed_by_user_id=ctx.user_id,
                                        changed_at=now,
                                        reason=f"Bổ sung người liên hệ chính từ bảng tính ({job.file_name})",
                                    )
                                )

                    existing.updated_by_user_id = ctx.user_id
                    existing.updated_at = now
                    AuditService.record(
                        db,
                        actor_user_id=ctx.user_id,
                        actor_role=ctx.role,
                        delegation_grant_id=ctx.primary_delegation_grant_id,
                        department_id=job.department_id,
                        module_name="01-buyer",
                        entity_type="buyer",
                        entity_id=existing.id,
                        action="buyer.import_verified_update",
                        before_data=before_snap,
                        after_data={
                            "website": existing.website,
                            "city_state_province": existing.city_state_province,
                            "detailed_address": existing.detailed_address,
                            "import_job_id": str(job.id),
                            "row_number": row.row_number,
                        },
                        reason=confirmation_note or f"Bổ sung từ Excel ({job.file_name}, dòng {row.row_number})",
                    )
                    row.created_buyer_id = existing.id
                    imported += 1
                else:
                    skipped += 1
                continue

            # Plan A: Silently resolve/create Tier 1 Master during commit, preserving department's own fields!
            c_email_norm_set = (
                {str(np["contact_email"]).strip().lower()}
                if np.get("contact_email")
                else set()
            )
            country_obj = db.get(Country, np["country_code"])
            assert country_obj is not None
            resolved_master = BuyerMasterService.resolve_or_create_master_silently(
                db,
                ctx,
                legal_name=np["legal_name"],
                trading_name=np["trading_name"],
                abbreviated_name=np["abbreviated_name"],
                country=country_obj,
                city_state_province=np["city_state_province"],
                detailed_address=np["detailed_address"],
                website=np["website"],
                buyer_type=np["buyer_type"],
                buyer_type_other_detail=np["buyer_type_other_detail"],
                now=now,
            )

            DuplicateDisputeService.assert_no_intra_department_definite_duplicate(
                db,
                ctx=ctx,
                department_id=job.department_id,
                buyer_master_id=resolved_master.id,
                country_code=np["country_code"],
                names=[
                    np.get("legal_name"),
                    np.get("trading_name"),
                    np.get("abbreviated_name"),
                    np.get("display_name"),
                ],
                normalized_domain=np.get("normalized_domain"),
                contact_emails_normalized=c_email_norm_set,
            )
            row.matched_master_id = resolved_master.id

            # M-03 (3) TOCTOU guard: re-verify owner is still active & in job.department_id
            owner_uuid = UUID(np["owner_user_id"]) if np.get("owner_user_id") else None
            if owner_uuid is not None:
                owner_obj = db.get(User, owner_uuid)
                if (
                    owner_obj is None
                    or not owner_obj.is_active
                    or owner_obj.department_id != job.department_id
                ):
                    owner_uuid = None
            assign_status = "assigned" if owner_uuid is not None else "unassigned"
            buyer = Buyer(
                buyer_master_id=resolved_master.id,
                buyer_code=_next_buyer_code(db),
                department_id=job.department_id,
                legal_name=np["legal_name"],
                trading_name=np["trading_name"],
                abbreviated_name=np["abbreviated_name"],
                display_name=np["display_name"],
                country_code=country_obj.code,
                market_region_id=country_obj.market_region_id,
                city_state_province=np["city_state_province"],
                detailed_address=np["detailed_address"],
                website=np["website"],
                normalized_domain=np["normalized_domain"],
                buyer_source=np["buyer_source"],
                buyer_source_other_detail=np["buyer_source_other_detail"],
                buyer_type=np["buyer_type"],
                buyer_type_other_detail=np["buyer_type_other_detail"],
                status="newly_recorded",
                potential_level=None,
                assignment_status=assign_status,
                owner_user_id=owner_uuid,
                created_at=now,
                created_by_user_id=ctx.user_id,
                updated_at=now,
                updated_by_user_id=ctx.user_id,
            )
            db.add(buyer)
            db.flush()

            for pg_id_str in np.get("product_group_ids") or []:
                db.add(
                    BuyerProductInterest(
                        buyer_id=buyer.id,
                        product_group_id=UUID(pg_id_str),
                        created_at=now,
                        created_by_user_id=ctx.user_id,
                    )
                )

            db.add(
                BuyerAssignmentHistory(
                    buyer_id=buyer.id,
                    department_id=job.department_id,
                    previous_owner_user_id=None,
                    new_owner_user_id=owner_uuid,
                    previous_assignment_status=None,
                    new_assignment_status=assign_status,
                    event_type="initial_create",
                    reason=f"Nhập từ Excel ({job.file_name}, dòng {row.row_number})",
                    acted_by_user_id=ctx.user_id,
                    acted_at=now,
                )
            )

            if np.get("contact_name"):
                c_email = np.get("contact_email")
                contact = BuyerContact(
                    buyer_id=buyer.id,
                    department_id=job.department_id,
                    contact_name=np["contact_name"],
                    job_title=np.get("contact_job_title"),
                    email=c_email,
                    email_normalized=c_email.lower() if c_email else None,
                    phone=np.get("contact_phone"),
                    whatsapp=np.get("contact_whatsapp"),
                    is_primary=True,
                    is_active=True,
                    created_at=now,
                    created_by_user_id=ctx.user_id,
                    updated_at=now,
                    updated_by_user_id=ctx.user_id,
                )
                db.add(contact)
                db.flush()
                db.add(
                    BuyerPrimaryContactHistory(
                        buyer_id=buyer.id,
                        previous_contact_id=None,
                        new_contact_id=contact.id,
                        changed_by_user_id=ctx.user_id,
                        changed_at=now,
                        reason=f"Khởi tạo người liên hệ chính từ bảng tính ({job.file_name})",
                    )
                )

            DuplicateDisputeService.scan_for_buyer(db, buyer)
            row.created_buyer_id = buyer.id
            imported += 1

        job.status = "completed"
        job.imported_rows = imported
        job.skipped_rows = skipped
        job.confirmed_by_dept_mgr_id = ctx.user_id
        job.confirmed_at = now
        job.completed_at = datetime.now(UTC)
        job.confirmation_note = confirmation_note.strip() if confirmation_note else None

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            department_id=job.department_id,
            module_name="01-buyer",
            entity_type="buyer_import_job",
            entity_id=job.id,
            action="buyer_import.confirmed",
            after_data={
                "file_name": job.file_name,
                "imported_rows": imported,
                "skipped_rows": skipped,
            },
            reason=job.confirmation_note,
        )
        db.commit()
        return cls.get_import_job(db, job.id, ctx)

    # ---------------- Policy-Enforced Buyer Data Excel Export (Section XIX.3) ----------------

    @staticmethod
    def _ensure_can_export_buyer_excel(db: Session, ctx: AccessContext) -> None:
        if ctx.role == UserRole.IT_ADMIN:
            raise ForbiddenError(
                "FORBIDDEN_IT_EXPORT",
                "Bộ phận IT không tự ý xuất danh sách Buyer nghiệp vụ.",
            )
        if ctx.role == UserRole.DIRECTOR:
            return
        if ctx.role == UserRole.DIRECTOR_ASSISTANT:
            if not ctx.can_export_via_delegation():
                raise ForbiddenError(
                    "FORBIDDEN_DELEGATION_EXPORT",
                    "Quyết định ủy quyền hiện tại không bao gồm quyền xuất Excel dữ liệu Buyer.",
                )
            return

        policy = db.get(RoleExportPolicy, ctx.role.value)
        if policy is None or not policy.can_export_buyer_excel:
            raise ForbiddenError(
                code="FORBIDDEN_ROLE_EXPORT_POLICY",
                message="Vai trò hiện tại không được phép xuất danh sách Buyer ra Excel theo chính sách công ty.",
            )

    @classmethod
    def export_buyers_excel(
        cls,
        db: Session,
        ctx: AccessContext,
        *,
        country_code: str | None = None,
        status_filter: str | None = None,
        department_id: UUID | None = None,
    ) -> tuple[bytes, ExportLog]:
        cls._ensure_can_export_buyer_excel(db, ctx)

        stmt = (
            select(Buyer)
            .options(selectinload(Buyer.contacts), selectinload(Buyer.product_interests))
        )
        stmt = BuyerService._apply_visibility_scope(stmt, ctx)

        # H-03 (2): For Director Assistant, restrict export strictly to departments from export-capable grants
        export_scope = ctx.allowed_departments_for_export()
        if ctx.role == UserRole.DIRECTOR_ASSISTANT and export_scope is not None:
            if not export_scope:
                raise ForbiddenError(
                    "FORBIDDEN_DELEGATION_EXPORT",
                    "Quyết định ủy quyền hiện tại không có phạm vi phòng được phép xuất Excel.",
                )
            stmt = stmt.where(Buyer.department_id.in_(export_scope))

        if department_id is not None:
            can_export_dept = (
                export_scope is None or department_id in export_scope
                if ctx.role == UserRole.DIRECTOR_ASSISTANT
                else ctx.can_read_department(department_id)
            )
            if not can_export_dept:
                raise ForbiddenError(
                    "FORBIDDEN_CROSS_DEPARTMENT_EXPORT",
                    "Không được xuất dữ liệu Buyer vượt phạm vi phòng kinh doanh được phân quyền.",
                )
            stmt = stmt.where(Buyer.department_id == department_id)
        if country_code:
            stmt = stmt.where(Buyer.country_code == country_code.strip().upper())
        if status_filter:
            stmt = stmt.where(Buyer.status == status_filter)

        buyers = list(db.scalars(stmt.order_by(Buyer.buyer_code.asc())).all())
        dept_map = {d.id: d for d in db.scalars(select(Department)).all()}
        country_map = {c.code: c for c in db.scalars(select(Country)).all()}
        region_map = {r.id: r for r in db.scalars(select(MarketRegion)).all()}
        pg_map = {p.id: p for p in db.scalars(select(ProductGroup)).all()}
        owner_ids = {b.owner_user_id for b in buyers if b.owner_user_id is not None}
        user_map = (
            {u.id: u for u in db.scalars(select(User).where(User.id.in_(owner_ids))).all()}
            if owner_ids
            else {}
        )

        include_master_col = BuyerMasterService.can_observe_master(ctx)
        master_ids = list({b.buyer_master_id for b in buyers}) if include_master_col else []
        master_code_map = (
            {
                m.id: m.master_buyer_code
                for m in db.scalars(
                    select(BuyerMaster).where(BuyerMaster.id.in_(master_ids))
                ).all()
            }
            if master_ids
            else {}
        )

        wb = Workbook()
        ws = wb.active
        ws.title = "Buyers"
        header_row = [
            "Buyer Code",
            "Display Name",
            "Legal Name",
            "Trading Name",
            "Abbreviated Name",
            "Department",
            "Owner",
            "Assignment Status",
            "Country",
            "Market/Region",
            "Buyer Source",
            "Buyer Type",
            "Status",
            "Special Classification",
            "Potential",
            "Product Interests",
            "Primary Contact",
            "Primary Email",
            "Website",
            "Created At (UTC)",
        ]
        if include_master_col:
            header_row.append("Master Buyer Code")
        ws.append(header_row)

        for b in buyers:
            dept = dept_map.get(b.department_id)
            country = country_map.get(b.country_code)
            region = region_map.get(b.market_region_id)
            owner = user_map.get(b.owner_user_id) if b.owner_user_id else None
            primary = next((c for c in b.contacts if c.is_primary and c.is_active), None)
            interests = ", ".join(
                pg_map[link.product_group_id].name
                for link in b.product_interests
                if link.product_group_id in pg_map
            )
            data_row = [
                b.buyer_code,
                b.display_name,
                b.legal_name or "",
                b.trading_name or "",
                b.abbreviated_name or "",
                dept.code if dept else "",
                owner.full_name if owner else "",
                b.assignment_status,
                country.name if country else b.country_code,
                region.name if region else "",
                b.buyer_source,
                b.buyer_type or "",
                b.status,
                b.special_classification or "",
                b.potential_level or "",
                interests,
                primary.contact_name if primary else "",
                primary.email if primary else "",
                b.website or "",
                b.created_at.isoformat(),
            ]
            if include_master_col:
                data_row.append(master_code_map.get(b.buyer_master_id, ""))
            ws.append(sanitize_excel_row(data_row))

        buf = BytesIO()
        wb.save(buf)
        xlsx_bytes = buf.getvalue()

        scope_summary = {
            "data_scope": ctx.data_scope_label,
            "department_id": str(department_id) if department_id else None,
            "country_code": country_code,
            "status": status_filter,
        }
        export_log = ExportLog(
            exported_by_user_id=ctx.user_id,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=ctx.department_id,
            export_kind="buyer_data",
            report_type="buyer_data_excel",
            file_format="xlsx",
            scope_summary=scope_summary,
            row_count=len(buyers),
            exported_at=datetime.now(UTC),
        )
        db.add(export_log)
        db.flush()

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            department_id=ctx.department_id,
            module_name="01-buyer",
            entity_type="export_log",
            entity_id=export_log.id,
            action="buyer_data.exported",
            after_data={"row_count": len(buyers), "format": "xlsx", "scope": scope_summary},
        )
        db.commit()
        db.refresh(export_log)
        return xlsx_bytes, export_log
