"""Student reads. The student id comes from the session binding."""

from __future__ import annotations

import copy
from datetime import datetime

from backend.kernel.result import Err, Ok
from backend.practice.application.learning_report import SUBJECTS
from backend.practice.application.student_portal_desk import bound_student, load_grant
from backend.practice.domain.intake_image import content_type_of, image_kind
from backend.practice.domain.student_portal import card_public, due_slice, public_sections

_SUBJECTS = frozenset(code for code, _label in SUBJECTS)
_HIDDEN = frozenset({
    "teacher_note",
    "teacher_analysis",
    "internal_observation",
    "unconfirmed_inference",
    "ai_explanation",
    "mastered_by",
})
_ISSUED = "已发放"


def student_today(
    actor: object,
    subject_id: str,
    db: object,
    portal: object,
    mistakes: object,
    practice: object,
    now: datetime,
) -> Ok[dict[str, object]] | Err:
    student_id, refused = _student(db, actor, subject_id)
    if refused is not None:
        return refused
    grant = load_grant(portal, student_id, subject_id)
    cards = portal.cards_for(student_id, subject_id)  # type: ignore[attr-defined]
    shown, remaining = due_slice(cards, now, grant.daily_card_limit)
    rows = _own_mistakes(mistakes, student_id, subject_id)
    assigned = _assigned_count(practice, student_id, subject_id)
    correction = sum(1 for row in rows if row.lifecycle_status == "pending_correction")
    verification = sum(1 for row in rows if row.lifecycle_status == "pending_verification")
    working = bool(shown or assigned or correction or verification)
    return Ok({
        "subject_id": subject_id,
        "assigned_task_count": assigned,
        "pending_correction_count": correction,
        "pending_verification_count": verification,
        "due_total": len(shown) + remaining,
        "cards": [card_public(card) for card in shown],
        "estimated_minutes": grant.daily_minutes_target if working else 0,
        "remaining_count": remaining,
        "daily_card_limit": grant.daily_card_limit,
        "daily_minutes_target": grant.daily_minutes_target,
    })


def student_knowledge(
    actor: object,
    subject_id: str,
    db: object,
    points: object,
    bank: object,
) -> Ok[dict[str, object]] | Err:
    _student_id, refused = _student(db, actor, subject_id)
    if refused is not None:
        return refused
    listed = points.list_points(subject_id)  # type: ignore[attr-defined]
    methods = bank.list_methods(subject_id)  # type: ignore[attr-defined]
    cards = bank.list_cards(  # type: ignore[attr-defined]
        "admin",
        "student-portal",
        subject_id=subject_id,
        status="approved",
        scope="org_standard",
    )
    return Ok({
        "subject_id": subject_id,
        "points": [_point(row) for row in listed if str(getattr(row, "status", "")) == "approved"],
        "methods": [_method(row) for row in methods if str(getattr(row, "status", "")) == "approved"],
        "cards": [body for body in (_cards(bank, row) for row in cards) if body is not None],
    })


def student_mistakes(
    actor: object,
    subject_id: str,
    db: object,
    portal: object,
    mistakes: object,
    approvals: object,
    intake: object,
    items: object,
) -> Ok[dict[str, object]] | Err:
    student_id, refused = _student(db, actor, subject_id)
    if refused is not None:
        return refused
    grant = load_grant(portal, student_id, subject_id)
    if not grant.allow_mistakes:
        return Ok({"subject_id": subject_id, "open": False, "mistakes": []})
    body = [
        _mistake(row, grant.allow_mistake_answers, grant.allow_mistake_images, approvals, intake, items)
        for row in _own_mistakes(mistakes, student_id, subject_id)
    ]
    return Ok({"subject_id": subject_id, "open": True, "mistakes": body})


def student_mistake_image(
    actor: object,
    mistake_id: str,
    db: object,
    portal: object,
    mistakes: object,
    intake: object,
    items: object,
    files: object,
) -> Ok[tuple[bytes, str]] | Err:
    """The student's own page photo, only while the teacher keeps the photo switch on."""
    student_id, refused = bound_student(db, actor)
    if refused is not None:
        return refused
    row = mistakes.get(mistake_id)  # type: ignore[attr-defined]
    if row is None or str(row.student_id) != student_id or str(row.lifecycle_status) == "invalidated":
        return Err("not_found", "not_found")
    grant = load_grant(portal, student_id, str(row.subject_id))
    if not grant.allow_mistakes or not grant.allow_mistake_images:
        return Err("not_found", "not_found")
    file_id = _photo_file(row, intake, items)
    data = files.read(file_id) if file_id else None  # type: ignore[attr-defined]
    kind = image_kind(data) if data else None
    if data is None or kind is None:
        return Err("not_found", "not_found")
    return Ok((data, content_type_of(kind)))


def student_reports(
    actor: object,
    subject_id: str,
    db: object,
    portal: object,
    editions: object,
) -> Ok[dict[str, object]] | Err:
    student_id, refused = _student(db, actor, subject_id)
    if refused is not None:
        return refused
    grant = load_grant(portal, student_id, subject_id)
    if not grant.allow_reports:
        return Ok({"subject_id": subject_id, "open": False, "reports": []})
    rows = [
        _report(row)
        for row in editions.rows_of(student_id, subject_id)  # type: ignore[attr-defined]
        if str(getattr(row, "status", "")) == "published"
    ]
    return Ok({"subject_id": subject_id, "open": True, "reports": rows})


def student_report_pdf(
    actor: object,
    publication_id: str,
    db: object,
    portal: object,
    editions: object,
) -> Ok[dict[str, object]] | Err:
    student_id, refused = bound_student(db, actor)
    if refused is not None:
        return refused
    row = editions.by_id(publication_id)  # type: ignore[attr-defined]
    if row is None or str(row.student_id) != student_id or str(row.status) != "published":
        return Err("not_found", "not_found")
    grant = load_grant(portal, student_id, str(row.subject_id))
    if not grant.allow_reports:
        return Err("not_found", "not_found")
    return Ok({
        "publication_id": row.publication_id,
        "edition_no": row.edition_no,
        "status": row.status,
        "snapshot": _public_snapshot(row.snapshot),
    })


def student_review_cards(
    actor: object,
    subject_id: str,
    db: object,
    portal: object,
) -> Ok[dict[str, object]] | Err:
    student_id, refused = _student(db, actor, subject_id)
    if refused is not None:
        return refused
    cards = portal.cards_for(student_id, subject_id)  # type: ignore[attr-defined]
    return Ok({"subject_id": subject_id, "cards": [card_public(card) for card in cards]})


def _student(db: object, actor: object, subject_id: str) -> tuple[str, Err | None]:
    if subject_id not in _SUBJECTS:
        return "", Err("validation_failed", "validation_failed")
    return bound_student(db, actor)


def _own_mistakes(mistakes: object, student_id: str, subject_id: str) -> tuple[object, ...]:
    return tuple(
        row
        for row in mistakes.all_records()  # type: ignore[attr-defined]
        if str(row.student_id) == student_id
        and str(row.subject_id) == subject_id
        and str(getattr(row, "lifecycle_status", "")) != "invalidated"
    )


def _assigned_count(practice: object, student_id: str, subject_id: str) -> int:
    finder = getattr(practice, "list_papers_for_students", None)
    if finder is None:
        return 0
    papers = finder([student_id])
    return sum(
        1
        for paper in papers
        if str(getattr(paper, "student_id", "")) == student_id
        and str(getattr(paper, "subject_id", "")) == subject_id
        and str(getattr(paper, "status", "")) == _ISSUED
    )


def _mistake(
    row: object,
    show_answer: bool,
    show_image: bool,
    approvals: object,
    intake: object,
    items: object,
) -> dict[str, object]:
    version_id = str(getattr(row, "source_question_version_id", "") or "")
    snapshot = approvals.read_snapshot(version_id) if version_id else None  # type: ignore[attr-defined]
    stem = "" if snapshot is None else str(getattr(snapshot, "stem", "") or "")
    answer = "" if snapshot is None or not show_answer else str(getattr(snapshot, "answer_text", "") or "")
    body: dict[str, object] = {
        "mistake_id": str(row.mistake_id),  # type: ignore[attr-defined]
        "subject_id": str(row.subject_id),  # type: ignore[attr-defined]
        "lifecycle_status": str(row.lifecycle_status),  # type: ignore[attr-defined]
        "stem": stem,
        "options": [] if snapshot is None else [str(line) for line in getattr(snapshot, "options", ()) or ()],
        "answer_text": answer,
    }
    if show_image:
        file_id = _photo_file(row, intake, items)
        if file_id:
            body["image_file_id"] = file_id
    return body


def _photo_file(row: object, intake: object, items: object) -> str:
    """The live photo of the page this question was printed on. Empty when there is none to show."""
    paper_id = str(row.source_paper_id)  # type: ignore[attr-defined]
    order_no = int(row.source_order_no)  # type: ignore[attr-defined]
    printed = [int(item.page_no) for item in items.items_of(paper_id) if int(item.order_no) == order_no]  # type: ignore[attr-defined]
    page = intake.current(paper_id, printed[0]) if printed else None  # type: ignore[attr-defined]
    if page is None or getattr(page, "archived_at", None):
        return ""
    return str(getattr(page, "file_id", "") or "")


def _point(row: object) -> dict[str, str]:
    return {
        "knowledge_point_id": str(row.knowledge_point_id),  # type: ignore[attr-defined]
        "display_name": str(row.display_name),  # type: ignore[attr-defined]
        "status": str(row.status),  # type: ignore[attr-defined]
    }


def _method(row: object) -> dict[str, str]:
    return {
        "method_id": str(row.method_id),  # type: ignore[attr-defined]
        "display_name": str(row.display_name),  # type: ignore[attr-defined]
        "status": str(row.status),  # type: ignore[attr-defined]
    }


def _cards(bank: object, card: object) -> dict[str, object] | None:
    if str(getattr(card, "status", "")) != "approved" or str(getattr(card, "scope", "")) != "org_standard":
        return None
    version_no = int(getattr(card, "active_version_no", 0) or 0)
    try:
        _card, versions = bank.get_card("admin", "student-portal", str(card.card_id))  # type: ignore[attr-defined]
    except Exception as exc:
        if type(exc).__name__ == "KnowledgeFault":
            return None
        raise
    matched = next((item for item in versions if int(item.version_no) == version_no), None)
    if matched is None or str(getattr(matched, "review_status", "")) != "approved":
        return None
    sections = tuple((str(heading), str(body)) for heading, body in matched.sections)
    return {
        "card_id": str(card.card_id),  # type: ignore[attr-defined]
        "card_version_no": version_no,
        "card_type": str(getattr(card, "card_type", "") or ""),
        "title": str(getattr(matched, "title", "") or getattr(card, "title", "") or ""),
        "sections": list(public_sections(sections)),
    }


def _report(row: object) -> dict[str, object]:
    return {
        "publication_id": str(row.publication_id),  # type: ignore[attr-defined]
        "edition_no": int(row.edition_no),  # type: ignore[attr-defined]
        "subject_id": str(row.subject_id),  # type: ignore[attr-defined]
        "period_kind": str(row.period_kind),  # type: ignore[attr-defined]
        "period_key": str(row.period_key),  # type: ignore[attr-defined]
        "status": str(row.status),  # type: ignore[attr-defined]
        "snapshot": _public_snapshot(row.snapshot),  # type: ignore[attr-defined]
    }


def _public_snapshot(snapshot: object) -> dict[str, object]:
    if not isinstance(snapshot, dict):
        return {}
    return _strip(copy.deepcopy(snapshot))


def _strip(value: dict[str, object]) -> dict[str, object]:
    cleaned: dict[str, object] = {}
    for key, item in value.items():
        if key in _HIDDEN:
            continue
        cleaned[key] = _scrub(item)
    return cleaned


def _scrub(item: object) -> object:
    if isinstance(item, dict):
        return _strip(item)
    if isinstance(item, list):
        return [_scrub(child) for child in item]
    return item
