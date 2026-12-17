"""Teacher switches and card activation. Feedback never writes mastery."""

from __future__ import annotations

import uuid
from datetime import datetime

from backend.kernel.result import Err, Ok, StoreFault
from backend.practice.application.learning_report import SUBJECTS
from backend.practice.domain.student_portal import (
    RATINGS,
    SOURCES,
    FeedbackResult,
    PortalGrant,
    ReviewCard,
    ReviewEvent,
    apply_rating,
    card_public,
    default_grant,
    grant_ok,
)

_SUBJECTS = frozenset(code for code, _label in SUBJECTS)
_PRIVATE = "validation_failed"


def save_portal_grant(
    actor: object,
    student_id: str,
    subject_id: str,
    fields: dict[str, object],
    auth: object,
    portal: object,
    students: object,
    now: datetime,
) -> Ok[dict[str, object]] | Err:
    refused = _teacher_or_admin(actor, student_id, subject_id, auth, students)
    if refused is not None:
        return refused
    limit = _int(fields.get("daily_card_limit"), 10)
    minutes = _int(fields.get("daily_minutes_target"), 20)
    if not grant_ok(limit, minutes):
        return Err(_PRIVATE, _PRIVATE)
    grant = PortalGrant(
        student_id=student_id,
        subject_id=subject_id,
        allow_mistakes=bool(fields.get("allow_mistakes", True)),
        allow_mistake_answers=bool(fields.get("allow_mistake_answers", False)),
        allow_mistake_images=bool(fields.get("allow_mistake_images", False)),
        allow_reports=bool(fields.get("allow_reports", True)),
        allow_boards=bool(fields.get("allow_boards", False)),
        daily_card_limit=limit,
        daily_minutes_target=minutes,
        updated_by=_actor_id(actor),
        updated_at=now,
    )
    stored = portal.save_grant(grant)  # type: ignore[attr-defined]
    return Ok(_grant_body(stored))


def activate_review_card(
    actor: object,
    student_id: str,
    subject_id: str,
    card_id: str,
    source_kind: str,
    auth: object,
    portal: object,
    students: object,
    bank: object,
    now: datetime,
) -> Ok[dict[str, object]] | Err:
    if _role(actor) != "teacher":
        return Err("permission_denied", "permission_denied")
    refused = _teacher_or_admin(actor, student_id, subject_id, auth, students)
    if refused is not None:
        return refused
    if source_kind not in SOURCES:
        return Err(_PRIVATE, _PRIVATE)
    locked = _approved_version(bank, card_id, subject_id)
    if isinstance(locked, Err):
        return locked
    version_no = locked
    if portal.find_card(student_id, card_id, version_no) is not None:  # type: ignore[attr-defined]
        return Err(_PRIVATE, _PRIVATE)
    card = ReviewCard(
        record_id="srev-" + uuid.uuid4().hex,
        student_id=student_id,
        subject_id=subject_id,
        card_id=card_id,
        card_version_no=version_no,
        source_kind=source_kind,
        state="active",
        interval_days=0,
        consecutive_easy=0,
        due_at=now,
        last_reviewed_at=None,
        revision=1,
        created_at=now,
        updated_at=now,
    )
    try:
        stored = portal.insert_card(card)  # type: ignore[attr-defined]
    except StoreFault as exc:
        if exc.code == "duplicate":
            return Err(_PRIVATE, _PRIVATE)
        raise
    return Ok(card_public(stored))


def submit_feedback(
    actor: object,
    record_id: str,
    rating: str,
    operation_key: str,
    expected_revision: int,
    db: object,
    portal: object,
    now: datetime,
) -> Ok[dict[str, object]] | Err:
    student_id, refused = _bound(db, actor)
    if refused is not None:
        return refused
    key = operation_key.strip()
    if rating not in RATINGS or not key or len(key) > 80 or expected_revision < 1:
        return Err(_PRIVATE, _PRIVATE)
    current = portal.card(record_id)  # type: ignore[attr-defined]
    if current is None or current.student_id != student_id:
        return Err("not_found", "not_found")
    existing = _existing(portal, record_id, key)
    if existing is not None:
        return Ok(_feedback_body(existing, True))
    if current.revision != expected_revision:
        return Err("conflict", "conflict", extra={"revision": current.revision})
    updated = apply_rating(current, rating, now)
    event = ReviewEvent(
        event_id="srevt-" + uuid.uuid4().hex,
        record_id=record_id,
        student_id=student_id,
        operation_key=key,
        rating=rating,
        prev_interval_days=current.interval_days,
        next_interval_days=updated.interval_days,
        result_state=updated.state,
        result_revision=updated.revision,
        result_due_at=updated.due_at,
        created_at=now,
    )
    try:
        stored, idempotent = portal.apply_feedback(updated, event, expected_revision)  # type: ignore[attr-defined]
    except StoreFault as exc:
        if exc.code == "conflict":
            revision = int((exc.detail or {}).get("revision") or current.revision)
            return Err("conflict", "conflict", extra={"revision": revision})
        if exc.code == "not_found":
            return Err("not_found", "not_found")
        raise
    return Ok(_feedback_body(stored, idempotent))


def read_portal_grant(
    actor: object,
    student_id: str,
    subject_id: str,
    auth: object,
    portal: object,
    students: object,
) -> Ok[dict[str, object]] | Err:
    refused = _teacher_or_admin(actor, student_id, subject_id, auth, students)
    if refused is not None:
        return refused
    return Ok(_grant_body(load_grant(portal, student_id, subject_id)))


def load_grant(portal: object, student_id: str, subject_id: str) -> PortalGrant:
    found = portal.grant(student_id, subject_id)  # type: ignore[attr-defined]
    if found is None:
        return default_grant(student_id, subject_id)
    return found


def _existing(portal: object, record_id: str, operation_key: str) -> ReviewEvent | None:
    for event in portal.events_for(record_id):  # type: ignore[attr-defined]
        if event.operation_key == operation_key:
            return event
    return None


def _approved_version(bank: object, card_id: str, subject_id: str) -> int | Err:
    getter = getattr(bank, "get_card", None)
    if getter is None or not card_id.strip():
        return Err(_PRIVATE, _PRIVATE)
    try:
        card, versions = getter("admin", "student-portal", card_id)
    except Exception as exc:
        if type(exc).__name__ != "KnowledgeFault":
            raise
        return Err(_PRIVATE, _PRIVATE)
    if str(getattr(card, "subject_id", "")) != subject_id:
        return Err(_PRIVATE, _PRIVATE)
    if str(getattr(card, "status", "")) != "approved":
        return Err(_PRIVATE, _PRIVATE)
    if str(getattr(card, "scope", "")) != "org_standard":
        return Err(_PRIVATE, _PRIVATE)
    version_no = int(getattr(card, "active_version_no", 0) or 0)
    matched = next((item for item in versions if int(item.version_no) == version_no), None)
    if version_no < 1 or matched is None or str(getattr(matched, "review_status", "")) != "approved":
        return Err(_PRIVATE, _PRIVATE)
    return version_no


def _teacher_or_admin(
    actor: object,
    student_id: str,
    subject_id: str,
    auth: object,
    students: object,
) -> Err | None:
    if _role(actor) not in {"admin", "teacher"} or not _actor_id(actor):
        return Err("permission_denied", "permission_denied")
    if subject_id not in _SUBJECTS or not student_id.strip():
        return Err(_PRIVATE, _PRIVATE)
    student = students.by_id(student_id)  # type: ignore[attr-defined]
    if student is None:
        return Err("not_found", "not_found")
    if _role(actor) == "admin":
        return None
    allow = getattr(auth, "allow", None)
    if allow is None or not allow(_actor_id(actor), student_id, subject_id):
        return Err("permission_denied", "permission_denied")
    return None


def bound_student(db: object, actor: object) -> tuple[str, Err | None]:
    return _bound(db, actor)


def _bound(db: object, actor: object) -> tuple[str, Err | None]:
    if _role(actor) != "student" or not _actor_id(actor):
        return "", Err("permission_denied", "permission_denied")
    links = getattr(db, "links", None)
    row = None if links is None else links.by_user(_actor_id(actor))
    if row is None or str(getattr(row, "status", "")) != "active":
        return "", Err("unauthenticated", "sign in")
    return str(row.student_id), None


def _feedback_body(event: ReviewEvent, idempotent: bool) -> dict[str, object]:
    body = FeedbackResult(
        record_id=event.record_id,
        operation_key=event.operation_key,
        rating=event.rating,
        interval_days=event.next_interval_days,
        revision=event.result_revision,
        state=event.result_state,
        due_at=event.result_due_at,
        idempotent=idempotent,
    )
    return {
        "record_id": body.record_id,
        "operation_key": body.operation_key,
        "rating": body.rating,
        "interval_days": body.interval_days,
        "revision": body.revision,
        "state": body.state,
        "due_at": body.due_at.isoformat(),
        "idempotent": body.idempotent,
    }


def _grant_body(grant: PortalGrant) -> dict[str, object]:
    return {
        "student_id": grant.student_id,
        "subject_id": grant.subject_id,
        "allow_mistakes": grant.allow_mistakes,
        "allow_mistake_answers": grant.allow_mistake_answers,
        "allow_mistake_images": grant.allow_mistake_images,
        "allow_reports": grant.allow_reports,
        "allow_boards": grant.allow_boards,
        "daily_card_limit": grant.daily_card_limit,
        "daily_minutes_target": grant.daily_minutes_target,
    }


def _int(value: object, fallback: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        return fallback
    return value


def _role(actor: object) -> str:
    return str(getattr(actor, "role", "") or "")


def _actor_id(actor: object) -> str:
    return str(getattr(actor, "user_id", "") or "")
