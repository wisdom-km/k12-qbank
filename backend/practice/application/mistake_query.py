"""List and read the mistake center. Reading never writes."""

from __future__ import annotations

import re
import time
from datetime import datetime

from backend.kernel.logger import Logger
from backend.kernel.result import Err, Ok
from backend.practice.application.mistake_commit import refuse
from backend.practice.application.paper_access import granted_pairs, may_read_student
from backend.practice.application.student_history import _granted
from backend.practice.domain.mistake import CAUSES, LIFECYCLE, MistakeRecord, summary

_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_CANDIDATE_CAP = 8


def list_mistakes(
    actor: object,
    filters: dict[str, str],
    *,
    mistakes: object,
    decisions: object,
    items: object,
    intake: object,
    approvals: object,
    students: object,
    grants: object,
    auth: object,
    tagger: object | None,
    bank: object | None,
    logger: Logger,
    request_id: str,
) -> Ok[dict[str, object]] | Err:
    started = time.perf_counter()
    role = _role(actor)
    if role not in {"admin", "teacher"}:
        return refuse(logger, request_id, started, "permission_denied", "permission_denied")
    parsed = _parsed_filters(filters)
    if isinstance(parsed, Err):
        return refuse(logger, request_id, started, parsed.code, parsed.message)
    student_id = parsed["student_id"]
    subject_id = parsed["subject_id"]
    if student_id and role == "teacher" and not _teacher_may(actor, auth, grants, student_id, subject_id):
        return refuse(logger, request_id, started, "permission_denied", "permission_denied")
    rows = _readable(actor, mistakes, grants, student_id, subject_id)
    people = _people(students, {row.student_id for row in rows})
    scoped = [row for row in rows if _scope(row, people, student_id, parsed["class_name"], parsed["grade"], subject_id)]
    waiting = _waiting(decisions, scoped)
    visible = [row for row in scoped if (row.source_paper_id, row.source_order_no) not in waiting]
    cache = _Cache(approvals, items, tagger)
    cache.prime(visible)
    any_status = [row for row in visible if _facet_keep(row, cache, {**parsed, "status": ""})]
    faceted = [row for row in any_status if not parsed["status"] or row.lifecycle_status == parsed["status"]]
    if not parsed["status"]:
        faceted = [row for row in faceted if row.lifecycle_status != "invalidated"]
    summary_rows = [row for row in faceted if row.lifecycle_status != "invalidated"]
    page = faceted[parsed["offset"] : parsed["offset"] + parsed["limit"]]
    return Ok(
        {
            "items": [_item(row, cache, bank, decisions, intake, False, with_events=None) for row in page],
            "total": len(faceted),
            "summary": summary(summary_rows),
            "status_counts": summary([row for row in any_status if row.lifecycle_status != "invalidated"]),
            "facets": _facets(visible, cache),
        }
    )


def get_mistake(
    actor: object,
    mistake_id: str,
    *,
    mistakes: object,
    decisions: object,
    items: object,
    intake: object,
    approvals: object,
    auth: object,
    tagger: object | None,
    bank: object | None,
    logger: Logger,
    request_id: str,
) -> Ok[dict[str, object]] | Err:
    started = time.perf_counter()
    record = mistakes.get(mistake_id)  # type: ignore[attr-defined]
    if record is None:
        return refuse(logger, request_id, started, "not_found", "not_found")
    if not may_read_student(auth, _role(actor), str(getattr(actor, "user_id", "") or ""), record.student_id, record.subject_id):
        return refuse(logger, request_id, started, "permission_denied", "permission_denied")
    cache = _Cache(approvals, items, tagger)
    paused = _source_paused(decisions, record)
    body = _item(record, cache, bank, decisions, intake, paused, mistakes.events(mistake_id))  # type: ignore[attr-defined]
    return Ok(body)


def _live_photo(intake: object, paper_id: str, page_no: int) -> object | None:
    if intake is None:
        return None
    reader = getattr(intake, "current_unlocked", None)
    if reader is None:
        reader = getattr(intake, "current", None)
    if reader is None:
        return None
    row = reader(paper_id, page_no)
    if row is None or getattr(row, "archived_at", None) or getattr(row, "superseded_at", None):
        return None
    return row


def _parsed_filters(filters: dict[str, str]) -> dict[str, object] | Err:
    try:
        limit = _limit(filters.get("limit", ""))
        offset = _offset(filters.get("offset", ""))
    except ValueError:
        return Err("validation_failed", "validation_failed")
    start = _day(filters.get("date_from", ""), False)
    end = _day(filters.get("date_to", ""), True)
    if isinstance(start, Err):
        return start
    if isinstance(end, Err):
        return end
    status = filters.get("status", "").strip()
    cause = filters.get("cause_category", "").strip()
    if status and status not in LIFECYCLE:
        return Err("validation_failed", "状态无效")
    if cause and cause not in CAUSES:
        return Err("validation_failed", "错因类别无效")
    return {
        "student_id": filters.get("student_id", "").strip(),
        "class_name": filters.get("class_name", "").strip(),
        "grade": filters.get("grade", "").strip(),
        "subject_id": filters.get("subject_id", "").strip(),
        "date_from": start,
        "date_to": end,
        "question_type": filters.get("question_type", "").strip(),
        "q": filters.get("q", "").strip()[:80].lower(),
        "point_id": filters.get("point_id", "").strip(),
        "method_id": filters.get("method_id", "").strip(),
        "status": status,
        "cause_category": cause,
        "limit": limit,
        "offset": offset,
    }


def _limit(raw: str) -> int:
    text = raw.strip()
    if not text:
        return 50
    if not text.isdigit():
        raise ValueError(text)
    return min(max(int(text), 1), 200)


def _offset(raw: str) -> int:
    text = raw.strip()
    if not text:
        return 0
    if text.startswith("-"):
        return 0
    if not text.isdigit():
        raise ValueError(text)
    return int(text)


def _day(raw: str, end: bool) -> str | Err:
    text = raw.strip()
    if not text:
        return ""
    if _DAY.fullmatch(text) is None:
        return Err("validation_failed", "日期格式应为 YYYY-MM-DD")
    try:
        datetime.strptime(text, "%Y-%m-%d")
    except ValueError:
        return Err("validation_failed", "日期格式应为 YYYY-MM-DD")
    return text + ("T23:59:59Z" if end else "T00:00:00Z")


def _scope(
    row: MistakeRecord,
    people: dict[str, object],
    student_id: str,
    class_name: str,
    grade: str,
    subject_id: str,
) -> bool:
    if student_id and row.student_id != student_id:
        return False
    if subject_id and row.subject_id != subject_id:
        return False
    person = people.get(row.student_id)
    if class_name and (person is None or str(getattr(person, "class_name", "") or "") != class_name):
        return False
    if grade and (person is None or str(getattr(person, "grade", "") or "") != grade):
        return False
    return True


def _facet_keep(row: MistakeRecord, cache: _Cache, parsed: dict[str, object]) -> bool:
    if parsed["status"] and row.lifecycle_status != parsed["status"]:
        return False
    if parsed["cause_category"] and row.cause_category != parsed["cause_category"]:
        return False
    created = row.created_at
    if parsed["date_from"] and created < str(parsed["date_from"]):
        return False
    if parsed["date_to"] and created > str(parsed["date_to"]):
        return False
    if parsed["q"] and str(parsed["q"]) not in cache.stem(row).lower():
        return False
    if parsed["question_type"] and cache.question_type(row) != parsed["question_type"]:
        return False
    if parsed["point_id"] and not cache.has_point(row, str(parsed["point_id"])):
        return False
    if parsed["method_id"] and not cache.has_method(row, str(parsed["method_id"])):
        return False
    return True


def _facets(rows: list[MistakeRecord], cache: _Cache) -> dict[str, list[str]]:
    types: list[str] = []
    points: list[str] = []
    methods: list[str] = []
    statuses: list[str] = []
    causes: list[str] = []
    for row in rows:
        _add(types, cache.question_type(row))
        for point_id in cache.point_ids(row):
            _add(points, point_id)
        if row.attributed_point_id:
            _add(points, row.attributed_point_id)
        for method_id in cache.method_ids(row):
            _add(methods, method_id)
        if row.attributed_method_id:
            _add(methods, row.attributed_method_id)
        _add(statuses, row.lifecycle_status)
        _add(causes, row.cause_category)
    return {
        "question_types": types,
        "point_ids": points,
        "method_ids": methods,
        "statuses": statuses,
        "cause_categories": causes,
    }


def _item(
    row: MistakeRecord,
    cache: _Cache,
    bank: object | None,
    decisions: object,
    intake: object,
    paused: bool,
    with_events: object | None,
) -> dict[str, object]:
    item = cache.item(row)
    page_no = 1 if item is None else int(item.page_no)
    photo = _live_photo(intake, row.source_paper_id, page_no) is not None
    body: dict[str, object] = {
        "mistake_id": row.mistake_id,
        "student_id": row.student_id,
        "subject_id": row.subject_id,
        "source_paper_id": row.source_paper_id,
        "source_order_no": row.source_order_no,
        "source_question_version_id": row.source_question_version_id,
        "source_decision_id": row.source_decision_id,
        "first_verdict": row.first_verdict,
        "lifecycle_status": row.lifecycle_status,
        "cause_category": row.cause_category,
        "attributed_point_id": row.attributed_point_id,
        "attributed_method_id": row.attributed_method_id,
        "teacher_analysis": row.teacher_analysis,
        "ai_explanation": row.ai_explanation,
        "correction_paper_id": row.correction_paper_id,
        "correction_order_no": row.correction_order_no,
        "verification_paper_id": row.verification_paper_id,
        "verification_order_no": row.verification_order_no,
        "verification_question_version_id": row.verification_question_version_id,
        "verification_confirmed_at": row.verification_confirmed_at,
        "repeat_error_count": row.repeat_error_count,
        "previous_mastery_status": row.previous_mastery_status,
        "mastered_by": row.mastered_by,
        "mastered_at": row.mastered_at,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
        "stem": cache.stem(row),
        "answer_text": cache.answer(row),
        "question_type": cache.question_type(row),
        "point_ids": list(cache.point_ids(row)),
        "method_ids": list(cache.method_ids(row)),
        "source_needs_recheck": paused,
        "photo_available": photo,
        "page_no": page_no,
        "candidates": _candidates(row, cache, bank),
    }
    if with_events is not None:
        body["events"] = [_event_body(event) for event in with_events]
    return body


def _event_body(event: object) -> dict[str, object]:
    return {
        "event_id": event.event_id,
        "event_type": event.event_type,
        "from_status": event.from_status,
        "to_status": event.to_status,
        "paper_id": event.paper_id,
        "order_no": event.order_no,
        "question_version_id": event.question_version_id,
        "decision_id": event.decision_id,
        "actor_user_id": event.actor_user_id,
        "note": event.note,
        "occurred_at": event.occurred_at,
    }


def _candidates(row: MistakeRecord, cache: _Cache, bank: object | None) -> list[dict[str, object]]:
    if cache.tagger is None:
        return []
    point_ids = list(cache.point_ids(row))
    peer = getattr(bank, "peer_point_ids", None)
    if peer is not None:
        for point_id in list(point_ids):
            for other in peer(point_id):
                if other not in point_ids:
                    point_ids.append(str(other))
    found: list[dict[str, object]] = []
    seen: set[str] = set()
    for point_id in point_ids:
        for version_id in cache.cited_by(point_id):
            if version_id in seen or version_id == row.source_question_version_id:
                continue
            seen.add(version_id)
            snapshot = cache.snapshot(version_id)
            if snapshot is None or not snapshot.question_approved or not snapshot.answer_approved or snapshot.retired:
                continue
            if snapshot.subject_id != row.subject_id:
                continue
            found.append(
                {
                    "question_version_id": version_id,
                    "stem": snapshot.stem,
                    "question_type": snapshot.type,
                }
            )
            if len(found) >= _CANDIDATE_CAP:
                return found
    return found


def _source_paused(decisions: object, row: MistakeRecord) -> bool:
    current = decisions.current(row.source_paper_id, row.source_order_no)  # type: ignore[attr-defined]
    return current is not None and bool(current.needs_recheck)


def _people(students: object, identifiers: set[str]) -> dict[str, object]:
    if not identifiers:
        return {}
    return {row.student_id: row for row in students.list_all() if row.student_id in identifiers}  # type: ignore[attr-defined]


def _teacher_may(actor: object, auth: object, grants: object, student_id: str, subject_id: str) -> bool:
    teacher_id = str(getattr(actor, "user_id", "") or "")
    if subject_id:
        return bool(auth.allow(teacher_id, student_id, subject_id))  # type: ignore[attr-defined]
    return _granted(grants, teacher_id, student_id)


def _readable(
    actor: object, mistakes: object, grants: object, student_id: str, subject_id: str
) -> list[MistakeRecord]:
    """One read, narrowed to the students this person may see."""
    asked = [student_id] if student_id else None
    if _role(actor) == "admin":
        return list(mistakes.records_of(asked, subject_id))  # type: ignore[attr-defined]
    pairs = granted_pairs(grants, str(getattr(actor, "user_id", "") or ""))
    students = sorted({pair[0] for pair in pairs}) if asked is None else asked
    rows = mistakes.records_of(students, subject_id)  # type: ignore[attr-defined]
    return [row for row in rows if (row.student_id, row.subject_id) in pairs]


def _waiting(decisions: object, rows: list[MistakeRecord]) -> set[tuple[str, int]]:
    """Source answers whose photo was replaced. They stay out of the list until the teacher looks again."""
    papers = sorted({row.source_paper_id for row in rows})
    current = decisions.currents_of_many(papers) if papers else {}  # type: ignore[attr-defined]
    return {(paper_id, int(row.order_no)) for paper_id, found in current.items() for row in found if row.needs_recheck}


def _role(actor: object) -> str:
    return str(getattr(actor, "role", "") or "")


def _item_of(items: object, paper_id: str, order_no: int) -> object | None:
    for row in items.items_of(paper_id):  # type: ignore[attr-defined]
        if int(row.order_no) == order_no:
            return row
    return None


def _add(bucket: list[str], value: str) -> None:
    if value and value not in bucket:
        bucket.append(value)


class _Cache:
    def __init__(self, approvals: object, items: object, tagger: object | None) -> None:
        self.approvals = approvals
        self.items = items
        self.tagger = tagger
        self._snapshots: dict[str, object | None] = {}
        self._items: dict[tuple[str, int], object | None] = {}
        self._points: dict[str, tuple[str, ...]] = {}
        self._methods: dict[str, tuple[str, ...]] = {}
        self._cited: dict[str, tuple[str, ...]] = {}

    def prime(self, rows: list[MistakeRecord]) -> None:
        """Four reads for the whole list, however long it is."""
        if not rows:
            return
        versions = sorted({row.source_question_version_id for row in rows})
        found = self.approvals.read_snapshots_many(versions)  # type: ignore[attr-defined]
        self._snapshots = {version: found.get(version) for version in versions}
        for paper_id, items in self.items.items_of_many(sorted({row.source_paper_id for row in rows})).items():  # type: ignore[attr-defined]
            for item in items:
                self._items[(paper_id, int(item.order_no))] = item
        for row in rows:
            self._items.setdefault((row.source_paper_id, row.source_order_no), None)
        if self.tagger is not None:
            points = self.tagger.points_on_many(versions)  # type: ignore[attr-defined]
            methods = self.tagger.methods_on_many(versions)  # type: ignore[attr-defined]
            self._points = {version: tuple(str(link.knowledge_point_id) for link in points.get(version, ())) for version in versions}
            self._methods = {version: tuple(str(link.method_id) for link in methods.get(version, ())) for version in versions}

    def cited_by(self, point_id: str) -> tuple[str, ...]:
        if point_id not in self._cited:
            self._cited[point_id] = tuple(self.tagger.versions_for_point(point_id))  # type: ignore[attr-defined]
        return self._cited[point_id]

    def snapshot(self, question_version_id: str) -> object | None:
        if question_version_id not in self._snapshots:
            self._snapshots[question_version_id] = self.approvals.read_snapshot(question_version_id)  # type: ignore[attr-defined]
        return self._snapshots[question_version_id]

    def item(self, row: MistakeRecord) -> object | None:
        key = (row.source_paper_id, row.source_order_no)
        if key not in self._items:
            self._items[key] = _item_of(self.items, row.source_paper_id, row.source_order_no)
        return self._items[key]

    def stem(self, row: MistakeRecord) -> str:
        item = self.item(row)
        if item is not None and str(getattr(item, "stem_text", "") or ""):
            return str(item.stem_text)
        snapshot = self.snapshot(row.source_question_version_id)
        return "" if snapshot is None else str(getattr(snapshot, "stem", "") or "")

    def answer(self, row: MistakeRecord) -> str:
        item = self.item(row)
        if item is not None and str(getattr(item, "answer_text", "") or ""):
            return str(item.answer_text)
        snapshot = self.snapshot(row.source_question_version_id)
        return "" if snapshot is None else str(getattr(snapshot, "answer_text", "") or "")

    def question_type(self, row: MistakeRecord) -> str:
        snapshot = self.snapshot(row.source_question_version_id)
        return "" if snapshot is None else str(getattr(snapshot, "type", "") or "")

    def point_ids(self, row: MistakeRecord) -> tuple[str, ...]:
        if self.tagger is None:
            return ()
        version = row.source_question_version_id
        if version not in self._points:
            self._points[version] = tuple(str(link.knowledge_point_id) for link in self.tagger.points_on(version))  # type: ignore[attr-defined]
        return self._points[version]

    def method_ids(self, row: MistakeRecord) -> tuple[str, ...]:
        if self.tagger is None:
            return ()
        version = row.source_question_version_id
        if version not in self._methods:
            self._methods[version] = tuple(str(link.method_id) for link in self.tagger.methods_on(version))  # type: ignore[attr-defined]
        return self._methods[version]

    def has_point(self, row: MistakeRecord, point_id: str) -> bool:
        return point_id in self.point_ids(row) or row.attributed_point_id == point_id

    def has_method(self, row: MistakeRecord, method_id: str) -> bool:
        return method_id in self.method_ids(row) or row.attributed_method_id == method_id
