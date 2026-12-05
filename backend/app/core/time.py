from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

BEIRUT = ZoneInfo("Asia/Beirut")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def to_beirut(value: datetime) -> datetime:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(BEIRUT)


def beirut_today() -> date:
    return datetime.now(BEIRUT).date()


def month_bounds(year: int, month: int) -> tuple[date, date]:
    start = date(year, month, 1)
    if month == 12:
        next_month = date(year + 1, 1, 1)
    else:
        next_month = date(year, month + 1, 1)
    return start, next_month - timedelta(days=1)


def parse_range(start: date | None, end: date | None) -> tuple[date, date]:
    today = beirut_today()
    if start is None and end is None:
        return today, today
    if start is None:
        start = end
    if end is None:
        end = start
    if start > end:
        raise ValueError("from must be on or before to")
    return start, end
