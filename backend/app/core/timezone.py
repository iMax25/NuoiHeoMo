"""Business timezone utilities for Viet Delta CRM (Asia/Ho_Chi_Minh, UTC+7)."""

from datetime import UTC, date, datetime, timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

BUSINESS_TIMEZONE_NAME = "Asia/Ho_Chi_Minh"
_UTC_PLUS_7 = timezone(timedelta(hours=7), name="Asia/Ho_Chi_Minh")


def get_business_tz() -> tzinfo:
    """Return Asia/Ho_Chi_Minh ZoneInfo, falling back to fixed UTC+7 if tzdata is absent."""
    try:
        return ZoneInfo(BUSINESS_TIMEZONE_NAME)
    except (ZoneInfoNotFoundError, KeyError, ValueError):
        return _UTC_PLUS_7


def business_now(now_utc: datetime | None = None) -> datetime:
    """Convert a UTC (or naive-as-UTC) datetime to Viet Delta business time (UTC+7)."""
    base = now_utc or datetime.now(UTC)
    if base.tzinfo is None:
        base = base.replace(tzinfo=UTC)
    return base.astimezone(get_business_tz())


def business_today(now_utc: datetime | None = None) -> date:
    """Return current business calendar date in Asia/Ho_Chi_Minh (UTC+7)."""
    return business_now(now_utc).date()
