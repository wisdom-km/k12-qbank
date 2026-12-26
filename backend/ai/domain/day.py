"""The daily AI allowance follows the school day in Beijing, not the UTC day."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

SCHOOL_ZONE = timezone(timedelta(hours=8))
STALE_AFTER = timedelta(minutes=30)


def school_day(now: datetime | None = None) -> str:
    return (now or datetime.now(timezone.utc)).astimezone(SCHOOL_ZONE).strftime("%Y-%m-%d")


def day_bounds(day: str) -> tuple[datetime, datetime]:
    start = datetime.fromisoformat(day + "T00:00:00+08:00")
    return start, start + timedelta(days=1)
