"""3-Tier Profit KPI (USD) service: Sales Rep -> Department (Dept Mgr) -> Office/Group (Group Mgr) -> Company."""

from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenError, ValidationAppError
from app.core.timezone import business_today
from app.shared.audit import AuditService
from app.shared.auth.context import AccessContext
from app.shared.enums import UserRole
from app.shared.models import Department, SalesGroup, SystemSetting, User

KPI_SETTING_KEY = "kpi.profit_targets_usd"
_PERIOD_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_Q4 = Decimal("0.0001")
_Q2 = Decimal("0.01")


def current_kpi_period(now_utc: datetime | None = None) -> str:
    today = business_today(now_utc)
    return f"{today.year:04d}-{today.month:02d}"


def _parse_decimal(raw: Any) -> Decimal | None:
    if raw is None or raw == "":
        return None
    try:
        val = Decimal(str(raw))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValidationAppError(
            "INVALID_KPI_AMOUNT", f"Giá trị chỉ tiêu KPI '{raw}' không hợp lệ."
        ) from exc
    if val < Decimal("0"):
        raise ValidationAppError(
            "NEGATIVE_KPI_AMOUNT", "Chỉ tiêu KPI lợi nhuận (USD) không được nhỏ hơn 0."
        )
    return val.quantize(_Q4)


def calc_kpi_completion_pct(actual_usd: Decimal, target_usd: Decimal | None) -> str | None:
    if target_usd is None or target_usd <= Decimal("0"):
        return None
    return format(((actual_usd * Decimal("100")) / target_usd).quantize(_Q2), "f")


class KpiTargetService:
    @staticmethod
    def _load_periods_dict(db: Session) -> dict[str, dict[str, Any]]:
        row = db.get(SystemSetting, KPI_SETTING_KEY)
        if row and isinstance(row.value_json, dict):
            periods = row.value_json.get("periods")
            if isinstance(periods, dict):
                return periods
        return {}

    @classmethod
    def get_resolved_period_targets(
        cls, db: Session, period: str | None = None
    ) -> dict[str, Any]:
        """Return explicit + rolled-up 3-tier USD Profit KPI targets for a YYYY-MM period."""
        period_key = period or current_kpi_period()
        periods = cls._load_periods_dict(db)
        raw = periods.get(period_key) or {}

        raw_sales: dict[str, str] = dict(raw.get("sales_reps") or {})
        raw_depts: dict[str, str] = dict(raw.get("departments") or {})
        raw_groups: dict[str, str] = dict(raw.get("groups") or {})
        raw_company: str | None = raw.get("company")

        sales_targets: dict[UUID, Decimal] = {}
        for uid_s, val_s in raw_sales.items():
            try:
                dec = _parse_decimal(val_s)
                if dec is not None:
                    sales_targets[UUID(str(uid_s))] = dec
            except Exception:
                continue

        # Auto roll-up from Sales Reps -> Departments when explicit dept target is unset
        depts = list(db.scalars(select(Department).where(Department.is_active.is_(True))).all())
        users = list(
            db.scalars(
                select(User).where(
                    User.is_active.is_(True),
                    User.department_id.is_not(None),
                )
            ).all()
        )
        users_by_dept: dict[UUID, list[UUID]] = {}
        for u in users:
            if u.department_id is not None:
                users_by_dept.setdefault(u.department_id, []).append(u.id)

        dept_targets: dict[UUID, Decimal] = {}
        for d in depts:
            if str(d.id) in raw_depts:
                dec = _parse_decimal(raw_depts[str(d.id)])
                if dec is not None:
                    dept_targets[d.id] = dec
                    continue
            member_targets = [
                sales_targets[uid] for uid in users_by_dept.get(d.id, []) if uid in sales_targets
            ]
            if member_targets:
                dept_targets[d.id] = sum(member_targets, Decimal("0.0000")).quantize(_Q4)

        # Auto roll-up from Departments -> Groups when explicit group target is unset
        groups = list(db.scalars(select(SalesGroup).where(SalesGroup.is_active.is_(True))).all())
        group_targets: dict[UUID, Decimal] = {}
        for g in groups:
            if str(g.id) in raw_groups:
                dec = _parse_decimal(raw_groups[str(g.id)])
                if dec is not None:
                    group_targets[g.id] = dec
                    continue
            g_dept_targets = [
                dept_targets[d.id] for d in depts if d.group_id == g.id and d.id in dept_targets
            ]
            if g_dept_targets:
                group_targets[g.id] = sum(g_dept_targets, Decimal("0.0000")).quantize(_Q4)

        # Auto roll-up from Groups -> Company when explicit company target is unset
        company_target: Decimal | None = None
        if raw_company is not None and raw_company != "":
            company_target = _parse_decimal(raw_company)
        elif group_targets:
            company_target = sum(group_targets.values(), Decimal("0.0000")).quantize(_Q4)
        elif dept_targets:
            company_target = sum(dept_targets.values(), Decimal("0.0000")).quantize(_Q4)

        return {
            "period": period_key,
            "sales_reps": sales_targets,
            "departments": dept_targets,
            "groups": group_targets,
            "company": company_target,
            "explicit_sales_reps": {str(k): format(v, "f") for k, v in sales_targets.items()},
            "explicit_departments": {
                k: format(_parse_decimal(v), "f")
                for k, v in raw_depts.items()
                if _parse_decimal(v) is not None
            },
            "explicit_groups": {
                k: format(_parse_decimal(v), "f")
                for k, v in raw_groups.items()
                if _parse_decimal(v) is not None
            },
            "explicit_company": (
                format(_parse_decimal(raw_company), "f")
                if raw_company not in (None, "") and _parse_decimal(raw_company) is not None
                else None
            ),
        }

    @classmethod
    def get_targets_payload(
        cls, db: Session, ctx: AccessContext, period: str | None = None
    ) -> dict[str, Any]:
        if ctx.role == UserRole.IT_ADMIN:
            raise ForbiddenError(
                "FORBIDDEN_IT_KPI_ACCESS",
                "Bộ phận IT không truy cập hoặc chỉnh sửa chỉ tiêu KPI kinh doanh.",
            )
        if ctx.role == UserRole.DIRECTOR_ASSISTANT and not ctx.active_delegations:
            raise ForbiddenError(
                "FORBIDDEN_NO_ACTIVE_DELEGATION",
                "Trợ lý Giám đốc cần quyết định ủy quyền đang hiệu lực.",
            )
        period_key = period or current_kpi_period()
        if not _PERIOD_RE.match(period_key):
            raise ValidationAppError(
                "INVALID_KPI_PERIOD", "Kỳ KPI phải theo định dạng YYYY-MM (VD: 2026-12)."
            )
        resolved = cls.get_resolved_period_targets(db, period_key)
        active_groups = list(
            db.scalars(
                select(SalesGroup)
                .where(SalesGroup.is_active.is_(True))
                .order_by(SalesGroup.code.asc())
            ).all()
        )
        active_depts = list(
            db.scalars(
                select(Department)
                .where(Department.is_active.is_(True))
                .order_by(Department.code.asc())
            ).all()
        )
        dept_code_map = {d.id: d.code for d in active_depts}
        active_reps = list(
            db.scalars(
                select(User)
                .where(
                    User.is_active.is_(True),
                    User.role == UserRole.SALES_REP.value,
                )
                .order_by(User.full_name.asc())
            ).all()
        )
        return {
            "period": period_key,
            "currency_code": "USD",
            "sales_reps": {str(k): format(v, "f") for k, v in resolved["sales_reps"].items()},
            "departments": {str(k): format(v, "f") for k, v in resolved["departments"].items()},
            "groups": {str(k): format(v, "f") for k, v in resolved["groups"].items()},
            "company": format(resolved["company"], "f") if resolved["company"] is not None else None,
            "explicit_departments": resolved["explicit_departments"],
            "explicit_groups": resolved["explicit_groups"],
            "user_rows": [
                {
                    "user_id": str(u.id),
                    "full_name": u.full_name,
                    "role": u.role,
                    "department_id": str(u.department_id) if u.department_id else None,
                    "department_code": dept_code_map.get(u.department_id) if u.department_id else None,
                    "target_profit_usd": (
                        format(resolved["sales_reps"][u.id], "f")
                        if u.id in resolved["sales_reps"]
                        else None
                    ),
                }
                for u in active_reps
            ],
            "department_rows": [
                {
                    "department_id": str(d.id),
                    "department_code": d.code,
                    "department_name": d.name,
                    "group_id": str(d.group_id),
                    "explicit_target_usd": resolved["explicit_departments"].get(str(d.id)),
                    "effective_target_usd": (
                        format(resolved["departments"][d.id], "f")
                        if d.id in resolved["departments"]
                        else None
                    ),
                }
                for d in active_depts
            ],
            "group_rows": [
                {
                    "group_id": str(g.id),
                    "group_code": g.code,
                    "group_name": g.name,
                    "explicit_target_usd": resolved["explicit_groups"].get(str(g.id)),
                    "effective_target_usd": (
                        format(resolved["groups"][g.id], "f")
                        if g.id in resolved["groups"]
                        else None
                    ),
                }
                for g in active_groups
            ],
        }

    @classmethod
    def upsert_period_targets(
        cls,
        db: Session,
        ctx: AccessContext,
        *,
        period: str,
        sales_reps: dict[str, str],
        departments: dict[str, str],
        groups: dict[str, str],
        company: str | None,
        reason: str,
    ) -> dict[str, Any]:
        if ctx.role == UserRole.IT_ADMIN:
            raise ForbiddenError(
                "FORBIDDEN_IT_KPI_MANAGEMENT",
                "Bộ phận IT không có quyền thiết lập chỉ tiêu KPI lợi nhuận kinh doanh.",
            )
        if not (ctx.role == UserRole.DIRECTOR or ctx.has_director_authority()):
            raise ForbiddenError(
                "FORBIDDEN_KPI_MANAGEMENT",
                "Chỉ Giám đốc (hoặc Trợ lý được Giám đốc ủy quyền toàn quyền) mới có quyền thiết lập chỉ tiêu KPI lợi nhuận.",
            )
        if not _PERIOD_RE.match(period):
            raise ValidationAppError(
                "INVALID_KPI_PERIOD", "Kỳ KPI phải theo định dạng YYYY-MM (VD: 2026-12)."
            )

        clean_sales: dict[str, str] = {}
        for uid_s, val_s in sales_reps.items():
            uid = UUID(str(uid_s))
            dec = _parse_decimal(val_s)
            if dec is not None:
                clean_sales[str(uid)] = format(dec, "f")

        clean_depts: dict[str, str] = {}
        for did_s, val_s in departments.items():
            did = UUID(str(did_s))
            dec = _parse_decimal(val_s)
            if dec is not None:
                clean_depts[str(did)] = format(dec, "f")

        clean_groups: dict[str, str] = {}
        for gid_s, val_s in groups.items():
            gid = UUID(str(gid_s))
            dec = _parse_decimal(val_s)
            if dec is not None:
                clean_groups[str(gid)] = format(dec, "f")

        clean_company = _parse_decimal(company) if company not in (None, "") else None

        setting = db.get(SystemSetting, KPI_SETTING_KEY)
        before_val = dict(setting.value_json) if (setting and isinstance(setting.value_json, dict)) else {"periods": {}}
        periods_copy = dict(before_val.get("periods") or {})
        periods_copy[period] = {
            "sales_reps": clean_sales,
            "departments": clean_depts,
            "groups": clean_groups,
            "company": format(clean_company, "f") if clean_company is not None else None,
        }
        new_value_json = {"periods": periods_copy}

        if setting is None:
            setting = SystemSetting(
                key=KPI_SETTING_KEY,
                value_json=new_value_json,
                description="Chỉ tiêu KPI lợi nhuận 3 tầng theo kỳ bằng USD (Nhân viên -> Phòng -> Văn phòng -> Công ty)",
                updated_by_user_id=ctx.user_id,
            )
            db.add(setting)
        else:
            setting.value_json = new_value_json
            setting.updated_by_user_id = ctx.user_id

        AuditService.record(
            db,
            actor_user_id=ctx.user_id,
            actor_role=ctx.role,
            delegation_grant_id=ctx.primary_delegation_grant_id,
            module_name="shared-kpi",
            entity_type="kpi_profit_targets",
            action="kpi_targets.updated",
            before_data={"period": period, "previous": (before_val.get("periods") or {}).get(period)},
            after_data={"period": period, "current": periods_copy[period]},
            reason=reason.strip(),
        )
        db.commit()
        return cls.get_targets_payload(db, ctx, period=period)
