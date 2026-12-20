from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from math import ceil
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    field_serializer,
    model_validator,
)

from app.core.timezone import BUSINESS_TIMEZONE_NAME, get_business_tz


class BaseSchema(BaseModel):
    """Base Pydantic schema enforcing Decimal-as-string and UTC ISO-8601 Z timestamps."""

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
        ser_json_timedelta="iso8601",
    )

    @field_serializer("*", mode="wrap", when_used="json", check_fields=False)
    def _serialize_common_types(
        self, value: object, nxt: SerializerFunctionWrapHandler
    ) -> object:
        if isinstance(value, Decimal):
            # Never convert Decimal to binary float when serializing to JSON
            return format(value, "f")
        if isinstance(value, datetime):
            dt_utc = value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)
            return dt_utc.isoformat().replace("+00:00", "Z")
        return nxt(value)


class PaginationParams(BaseSchema):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)
    sort_by: str | None = None
    sort_order: Literal["asc", "desc"] = "desc"

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


class PaginationMeta(BaseSchema):
    page: int
    page_size: int
    total_items: int
    total_pages: int

    @classmethod
    def build(cls, page: int, page_size: int, total_items: int) -> "PaginationMeta":
        total_pages = ceil(total_items / page_size) if total_items > 0 else 0
        return cls(
            page=page,
            page_size=page_size,
            total_items=total_items,
            total_pages=total_pages,
        )


class PaginatedResponse[T](BaseSchema):
    items: list[T]
    pagination: PaginationMeta


PeriodKind = Literal[
    "today",
    "this_week",
    "this_month",
    "this_quarter",
    "this_year",
    "custom",
]


class PeriodWindow(BaseSchema):
    start_utc: datetime
    end_utc: datetime
    prev_start_utc: datetime | None = None
    prev_end_utc: datetime | None = None


class PeriodFilterParams(BaseSchema):
    period: PeriodKind = "this_month"
    date_from: date | None = None
    date_to: date | None = None
    compare_previous: bool = True
    timezone_name: str = Field(default="Asia/Ho_Chi_Minh", alias="timezone")

    @model_validator(mode="after")
    def validate_custom_dates(self) -> "PeriodFilterParams":
        if self.timezone_name != BUSINESS_TIMEZONE_NAME:
            try:
                ZoneInfo(self.timezone_name)
            except (ZoneInfoNotFoundError, KeyError, ValueError) as exc:
                raise ValueError(f"Múi giờ '{self.timezone_name}' không hợp lệ.") from exc

        if self.period == "custom":
            if self.date_from is None or self.date_to is None:
                raise ValueError("Khi period=custom bắt buộc truyền date_from và date_to.")
            if self.date_from > self.date_to:
                raise ValueError("date_from không được lớn hơn date_to.")
            if not (2000 <= self.date_from.year <= 2100 and 2000 <= self.date_to.year <= 2100):
                raise ValueError("Khoảng ngày báo cáo phải nằm trong năm 2000 đến 2100.")
            if (self.date_to - self.date_from).days > 3660:
                raise ValueError("Khoảng thời gian tùy chọn không được vượt quá 10 năm.")
        return self

    def resolve_utc_window(self, now_utc: datetime | None = None) -> PeriodWindow:
        tz = (
            get_business_tz()
            if self.timezone_name == BUSINESS_TIMEZONE_NAME
            else ZoneInfo(self.timezone_name)
        )
        now_local = (now_utc or datetime.now(UTC)).astimezone(tz)
        today = now_local.date()

        if self.period == "today":
            start_d = today
            end_d = today
            prev_start_d = today - timedelta(days=1)
            prev_end_d = prev_start_d
        elif self.period == "this_week":
            start_d = today - timedelta(days=today.weekday())
            end_d = start_d + timedelta(days=6)
            prev_start_d = start_d - timedelta(days=7)
            prev_end_d = end_d - timedelta(days=7)
        elif self.period == "this_month":
            start_d = today.replace(day=1)
            next_month = (start_d.replace(day=28) + timedelta(days=4)).replace(day=1)
            end_d = next_month - timedelta(days=1)
            prev_end_d = start_d - timedelta(days=1)
            prev_start_d = prev_end_d.replace(day=1)
        elif self.period == "this_quarter":
            q_start_month = ((today.month - 1) // 3) * 3 + 1
            start_d = date(today.year, q_start_month, 1)
            next_q_month = q_start_month + 3
            if next_q_month > 12:
                next_q_start = date(today.year + 1, 1, 1)
            else:
                next_q_start = date(today.year, next_q_month, 1)
            end_d = next_q_start - timedelta(days=1)
            prev_end_d = start_d - timedelta(days=1)
            prev_q_month = ((prev_end_d.month - 1) // 3) * 3 + 1
            prev_start_d = date(prev_end_d.year, prev_q_month, 1)
        elif self.period == "this_year":
            start_d = date(today.year, 1, 1)
            end_d = date(today.year, 12, 31)
            prev_start_d = date(today.year - 1, 1, 1)
            prev_end_d = date(today.year - 1, 12, 31)
        else:
            assert self.date_from is not None and self.date_to is not None
            start_d = self.date_from
            end_d = self.date_to
            span_days = (end_d - start_d).days + 1
            prev_end_d = start_d - timedelta(days=1)
            prev_start_d = prev_end_d - timedelta(days=span_days - 1)

        start_utc = datetime.combine(start_d, time.min, tzinfo=tz).astimezone(UTC)
        # Exclusive upper bound at next day 00:00 local -> UTC
        end_utc = datetime.combine(end_d + timedelta(days=1), time.min, tzinfo=tz).astimezone(UTC)

        if not self.compare_previous:
            return PeriodWindow(start_utc=start_utc, end_utc=end_utc)

        prev_start_utc = datetime.combine(prev_start_d, time.min, tzinfo=tz).astimezone(UTC)
        prev_end_utc = datetime.combine(prev_end_d + timedelta(days=1), time.min, tzinfo=tz).astimezone(UTC)
        return PeriodWindow(
            start_utc=start_utc,
            end_utc=end_utc,
            prev_start_utc=prev_start_utc,
            prev_end_utc=prev_end_utc,
        )
