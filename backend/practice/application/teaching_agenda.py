"""One teacher's lessons in a short date range, across every subject and course."""

from __future__ import annotations

from datetime import date

from backend.kernel.result import Err, Ok

_MAX_DAYS = 31


def list_agenda(actor: object, first: str, last: str, teaching: object) -> Ok[dict[str, object]] | Err:
    actor_id = str(getattr(actor, "user_id", "") or "")
    if str(getattr(actor, "role", "")) not in {"admin", "teacher"} or not actor_id:
        return Err("permission_denied", "permission_denied")
    start, end = _day(first), _day(last)
    if start is None or end is None or not 0 <= (end - start).days < _MAX_DAYS:
        return Err("validation_failed", "日期范围不合法")
    rows = teaching.sessions_between(actor_id, start.isoformat(), end.isoformat())  # type: ignore[attr-defined]
    return Ok({"sessions": [_brief(row, teaching.course(row.course_id)) for row in rows]})  # type: ignore[attr-defined]


def _brief(session: object, course: object | None) -> dict[str, object]:
    return {
        "session_id": session.session_id,  # type: ignore[attr-defined]
        "course_id": session.course_id,  # type: ignore[attr-defined]
        "course_title": "" if course is None else str(course.title),  # type: ignore[attr-defined]
        "student_count": 0 if course is None else len(course.student_ids),  # type: ignore[attr-defined]
        "subject_id": session.subject_id,  # type: ignore[attr-defined]
        "title": session.title,  # type: ignore[attr-defined]
        "scheduled_on": session.scheduled_on,  # type: ignore[attr-defined]
        "duration_minutes": session.duration_minutes,  # type: ignore[attr-defined]
        "status": session.status,  # type: ignore[attr-defined]
    }


def _day(value: str) -> date | None:
    try:
        return date.fromisoformat(value) if len(value) == 10 else None
    except ValueError:
        return None
