"""Read and save the institution calendar. Callers pass plain values."""

from __future__ import annotations

from datetime import date

from backend.identity.application.guard import admin_only, signed_in
from backend.identity.application.notes import note, started
from backend.identity.domain.academic_calendar import (
    current_term,
    entry_academic_year,
    fall_start,
    resolve_student_grade,
    spring_start,
)
from backend.identity.domain.academic_settings import (
    SUBJECT_LABELS,
    AcademicSettings,
    clean_settings,
    default_settings,
)
from backend.identity.domain.records import EnrollmentEvent
from backend.kernel.result import Err, Ok


def read_academic(db: object, actor: object, today: date) -> Ok[dict[str, object]] | Err:
    refused = signed_in(actor)
    if refused is not None:
        return refused
    return Ok(academic_summary(db, actor, today))


def save_academic(
    db: object,
    actor: object,
    payload: dict[str, object],
    deps: object,
    request_id: str,
    today: date,
) -> Ok[dict[str, object]] | Err:
    mark = started()
    refused = admin_only(actor)
    if refused is not None:
        note(deps, request_id, mark, action="academic_settings_updated", actor=actor, target_kind="institution", target_id="academic", outcome="err", reason_code="permission_denied")  # type: ignore[arg-type]
        return refused
    cleaned = clean_settings(
        payload.get("enabled_subjects"),
        payload.get("max_grade_code"),
        payload.get("term_overrides"),
    )
    if cleaned is None:
        note(deps, request_id, mark, action="academic_settings_updated", actor=actor, target_kind="institution", target_id="academic", outcome="err", reason_code="validation_failed")  # type: ignore[arg-type]
        return Err("validation_failed", "validation_failed")
    db.academic.save(cleaned)  # type: ignore[attr-defined]
    note(deps, request_id, mark, action="academic_settings_updated", actor=actor, target_kind="institution", target_id="academic", outcome="ok")  # type: ignore[arg-type]
    return Ok(academic_summary(db, actor, today))


def academic_summary(db: object, actor: object, today: date) -> dict[str, object]:
    settings = load_settings(db)
    overrides = settings.override_map()
    term = current_term(today, overrides)
    spring_default = spring_start(today.year, {})
    fall_default = fall_start(today.year, {})
    spring_on = spring_start(today.year, overrides)
    fall_on = fall_start(today.year, overrides)
    enabled = [
        {"id": code, "label": SUBJECT_LABELS.get(code, code)}
        for code in settings.enabled_subjects
    ]
    return {
        "enabled_subjects": enabled,
        "max_grade_code": settings.max_grade_code,
        "term": {
            "academic_year": term.academic_year,
            "semester": term.semester,
            "term_key": term.term_key,
            "term_label": term.term_label,
        },
        "year": today.year,
        "spring_on": spring_on.isoformat(),
        "fall_on": fall_on.isoformat(),
        "spring_default": spring_default.isoformat(),
        "fall_default": fall_default.isoformat(),
        "spring_overridden": f"{today.year}-spring" in overrides,
        "fall_overridden": f"{today.year}-fall" in overrides,
        "term_overrides": overrides,
        "role": str(getattr(actor, "role", "") or ""),
        "student_roster_scope": _scope(actor),
        "can_view_all_subjects": bool(getattr(actor, "can_view_all_subjects", False)),
    }


def term_for_date(db: object, day: date) -> str:
    settings = load_settings(db)
    return current_term(day, settings.override_map()).term_key


def load_settings(db: object) -> AcademicSettings:
    store = getattr(db, "academic", None)
    if store is None:
        return default_settings()
    return store.read()


def issue_stamp(db: object, student_id: str, today: date) -> dict[str, str]:
    """Plain strings for a paper or a score. Practice does not import this module's domain."""
    settings = load_settings(db)
    student = db.students.by_id(student_id)  # type: ignore[attr-defined]
    if student is None:
        term = current_term(today, settings.override_map())
        return {"grade_snapshot": "", "term_key": term.term_key, "class_name_snapshot": ""}
    view = resolve_student_grade(student, today, settings.max_grade_code, settings.override_map())
    return {
        "grade_snapshot": view.label,
        "term_key": view.term_key,
        "class_name_snapshot": str(getattr(student, "class_name", "") or ""),
    }


def subject_ids(db: object, student: object) -> tuple[str, ...]:
    store = getattr(db, "subjects", None)
    if store is not None:
        found = tuple(store.list_for(student.student_id))
        if found:
            return found
    primary = str(getattr(student, "subject_id", "") or "")
    if primary:
        return (primary,)
    return ()


def add_event(
    db: object,
    *,
    student_id: str,
    event_type: str,
    occurred_at: object,
    grade_label: str,
    class_name: str,
    grade_offset: int,
    actor_user_id: str,
    note_text: str,
) -> None:
    store = getattr(db, "events", None)
    if store is None:
        return
    store.add(
        EnrollmentEvent(
            event_id=_event_id(),
            student_id=student_id,
            event_type=event_type,
            occurred_at=occurred_at,  # type: ignore[arg-type]
            grade_label=grade_label,
            class_name=class_name,
            grade_offset=grade_offset,
            actor_user_id=actor_user_id,
            note=note_text,
        )
    )


def enrollment_year(enrolled_on: date, db: object) -> int:
    return entry_academic_year(enrolled_on, load_settings(db).override_map())


def _scope(actor: object) -> str:
    if str(getattr(actor, "role", "")) == "admin":
        return "school"
    return str(getattr(actor, "student_roster_scope", "none") or "none")


def _event_id() -> str:
    import uuid

    return "enr-" + uuid.uuid4().hex
