"""L1–L5 archive. Suggestions stay suggestions until a teacher confirms them."""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from backend.kernel.logger import Logger
from backend.kernel.result import Err, Ok
from backend.kernel.use_log import emit
from backend.practice.application.learning_report import SUBJECTS, _open_report
from backend.practice.application.student_history import _actor_id, _item_rows, _report_papers, _role
from backend.practice.domain.mastery import (
    CONFIRMED_LEVELS,
    KINDS,
    LEVELS,
    VERDICTS,
    MasteryRecord,
    evidence_digest,
    level_dropped,
    suggest_level,
)

_MODULE = "practice"
_NOTE_CAP = 500


@dataclass(frozen=True)
class _Hit:
    paper_id: str
    order_no: int
    question_id: str
    decision: object | None
    hard: bool
    point_ids: tuple[str, ...]
    method_ids: tuple[str, ...]


def read_mastery(
    actor: object,
    student_id: str,
    subject_id: str,
    auth: object,
    practice: object,
    catalog: object,
    *,
    students: object,
    grants: object,
    items: object,
    decisions: object,
    mistakes: object,
    tagger: object,
    points: object,
    methods: object,
    mastery: object,
) -> Ok[dict[str, object]] | Err:
    opened = _open(actor, student_id, subject_id, students, grants, write=False)
    if isinstance(opened, Err):
        return opened
    _student, subject = opened
    view = build_mastery(
        actor,
        student_id,
        subject,
        auth,
        practice,
        catalog,
        items=items,
        decisions=decisions,
        mistakes=mistakes,
        tagger=tagger,
        points=points,
        methods=methods,
        mastery=mastery,
    )
    return Ok(view)


def confirm_mastery(
    actor: object,
    student_id: str,
    payload: dict[str, object],
    auth: object,
    practice: object,
    catalog: object,
    *,
    students: object,
    grants: object,
    items: object,
    decisions: object,
    mistakes: object,
    tagger: object,
    points: object,
    methods: object,
    mastery: object,
    logger: Logger,
    request_id: str,
) -> Ok[dict[str, object]] | Err:
    started = time.perf_counter()
    subject = _subject(payload.get("subject_id"))
    if subject is None:
        return Err("validation_failed", "validation_failed")
    raw_items = payload.get("items")
    if not isinstance(raw_items, list) or not raw_items:
        return Err("validation_failed", "请至少确认一项掌握度")
    opened = _open(actor, student_id, subject, students, grants, write=True)
    if isinstance(opened, Err):
        _audit(logger, request_id, started, actor, "err", "", subject, "", "")
        return opened
    view = build_mastery(
        actor,
        student_id,
        subject,
        auth,
        practice,
        catalog,
        items=items,
        decisions=decisions,
        mistakes=mistakes,
        tagger=tagger,
        points=points,
        methods=methods,
        mastery=mastery,
    )
    live = {
        (str(row["target_kind"]), str(row["target_id"])): row
        for row in [*view["points"], *view["methods"]]  # type: ignore[misc]
    }
    stored = {
        (row.target_kind, row.target_id): row
        for row in mastery.rows_of(student_id, subject)  # type: ignore[attr-defined]
    }
    cleaned, refused = _clean_items(raw_items, subject, points, methods, live, stored)
    if refused is not None:
        _audit(logger, request_id, started, actor, "err", "", subject, "", "")
        return refused
    moment = datetime.now(timezone.utc).replace(microsecond=0)
    actor_id = _actor_id(actor)
    pending: list[MasteryRecord] = []
    for item in cleaned:
        kind, target_id, level, note = item
        current = live.get((kind, target_id), {})
        previous = stored.get((kind, target_id))
        digest = str(current.get("evidence_digest") or "")
        pending.append(
            MasteryRecord(
                record_id="mst-" + uuid.uuid4().hex,
                student_id=student_id,
                subject_id=subject,
                target_kind=kind,
                target_id=target_id,
                suggested_level=str(current.get("suggested_level") or "insufficient_evidence"),
                confirmed_level=level,
                evidence_count=int(current.get("evidence_count") or 0),
                verified_count=int(current.get("verified_count") or 0),
                evidence_digest=digest,
                teacher_note=note,
                confirmed_by=actor_id,
                confirmed_at=moment,
                updated_at=moment,
            )
        )
        del previous
    saved = mastery.save_many(tuple(pending))  # type: ignore[attr-defined]
    for row in saved:
        _audit(
            logger,
            request_id,
            started,
            actor,
            "ok",
            row.record_id,
            subject,
            row.target_kind,
            row.confirmed_level,
            row.target_id,
        )
    fresh = build_mastery(
        actor,
        student_id,
        subject,
        auth,
        practice,
        catalog,
        items=items,
        decisions=decisions,
        mistakes=mistakes,
        tagger=tagger,
        points=points,
        methods=methods,
        mastery=mastery,
    )
    return Ok(fresh)


def build_mastery(
    actor: object,
    student_id: str,
    subject: str,
    auth: object,
    practice: object,
    catalog: object,
    *,
    items: object,
    decisions: object,
    mistakes: object,
    tagger: object,
    points: object,
    methods: object,
    mastery: object,
) -> dict[str, object]:
    """Live suggestions. A stored confirmation is never replaced here."""
    hits = _hits(actor, student_id, subject, auth, practice, catalog, items, decisions, tagger)
    records = _mistake_rows(mistakes, student_id, subject)
    stored = {
        (row.target_kind, row.target_id): row
        for row in mastery.rows_of(student_id, subject)  # type: ignore[attr-defined]
    }
    targets: set[tuple[str, str]] = set(stored)
    for hit in hits:
        for point_id in hit.point_ids:
            targets.add(("point", point_id))
        for method_id in hit.method_ids:
            targets.add(("method", method_id))
    for record in records:
        if record.lifecycle_status == "invalidated":
            continue
        if record.attributed_point_id:
            targets.add(("point", record.attributed_point_id))
        if record.attributed_method_id:
            targets.add(("method", record.attributed_method_id))
    points_out: list[dict[str, object]] = []
    methods_out: list[dict[str, object]] = []
    flagged: list[dict[str, object]] = []
    for kind, target_id in sorted(targets):
        body = _row_body(kind, target_id, hits, records, stored.get((kind, target_id)), points, methods)
        if kind == "method":
            methods_out.append(body)
        else:
            points_out.append(body)
        if body["evidence_changed"] or body["regression_flagged"]:
            flagged.append(
                {
                    "target_kind": body["target_kind"],
                    "target_id": body["target_id"],
                    "target_name": body["target_name"],
                    "suggested_level": body["suggested_level"],
                    "confirmed_level": body["confirmed_level"],
                    "evidence_changed": body["evidence_changed"],
                    "regression_flagged": body["regression_flagged"],
                }
            )
    return {
        "subject_id": subject,
        "points": points_out,
        "methods": methods_out,
        "conflicts_or_regressions": flagged,
    }


def _row_body(
    kind: str,
    target_id: str,
    hits: list[_Hit],
    records: list[object],
    stored: MasteryRecord | None,
    points: object,
    methods: object,
) -> dict[str, object]:
    measured = _measure(kind, target_id, hits, records)
    suggested = suggest_level(
        measured["evidence"],
        measured["correct"],
        measured["verified"],
        measured["hard_correct"],
    )
    confirmed = "" if stored is None else stored.confirmed_level
    locked = "" if stored is None else stored.evidence_digest
    changed = bool(confirmed) and locked != measured["digest"]
    dropped = level_dropped(confirmed, suggested)
    regression = changed and (dropped or measured["bad"])
    return {
        "target_kind": kind,
        "target_id": target_id,
        "target_name": _target_name(kind, target_id, points, methods),
        "suggested_level": suggested,
        "confirmed_level": confirmed,
        "evidence_count": measured["evidence"],
        "verified_count": measured["verified"],
        "evidence_digest": measured["digest"],
        "evidence_changed": changed,
        "regression_flagged": regression,
        "teacher_note": "" if stored is None else stored.teacher_note,
        "confirmed_by": "" if stored is None else stored.confirmed_by,
        "confirmed_at": None if stored is None or stored.confirmed_at is None else _iso(stored.confirmed_at),
    }


def _measure(kind: str, target_id: str, hits: list[_Hit], records: list[object]) -> dict[str, object]:
    tagged_questions = {
        hit.question_id
        for hit in hits
        if target_id in (hit.point_ids if kind == "point" else hit.method_ids)
    }
    lines: list[str] = []
    evidence = correct = verified = hard_correct = 0
    bad = False
    for hit in hits:
        tagged = hit.question_id in tagged_questions
        verifies = _verifies_target(hit, records, kind, target_id, tagged)
        if not tagged and not verifies:
            continue
        decision = hit.decision
        if decision is None:
            continue
        needs = bool(getattr(decision, "needs_recheck", False))
        verdict = str(getattr(decision, "verdict", "") or "")
        lines.append(
            "d|"
            + hit.paper_id
            + "|"
            + str(hit.order_no)
            + "|"
            + hit.question_id
            + "|"
            + verdict
            + "|"
            + str(getattr(decision, "decision_id", "") or "")
            + "|"
            + ("1" if needs else "0")
        )
        if needs or verdict not in VERDICTS:
            continue
        evidence += 1
        if verdict == "correct":
            correct += 1
            if hit.hard:
                hard_correct += 1
            if verifies:
                verified += 1
    for record in records:
        if not _mistake_linked(record, kind, target_id, tagged_questions):
            continue
        lines.append(
            "m|"
            + str(getattr(record, "mistake_id", "") or "")
            + "|"
            + str(getattr(record, "lifecycle_status", "") or "")
            + "|"
            + str(int(getattr(record, "repeat_error_count", 0) or 0))
            + "|"
            + str(getattr(record, "verification_question_version_id", "") or "")
        )
        status = str(getattr(record, "lifecycle_status", "") or "")
        repeats = int(getattr(record, "repeat_error_count", 0) or 0)
        if status != "invalidated" and (status == "reopened" or repeats > 0):
            bad = True
    return {
        "evidence": evidence,
        "correct": correct,
        "verified": verified,
        "hard_correct": hard_correct,
        "digest": evidence_digest(lines),
        "bad": bad,
    }


def _verifies_target(hit: _Hit, records: list[object], kind: str, target_id: str, tagged: bool) -> bool:
    for record in records:
        if not _is_verification(record, hit):
            continue
        attributed = _attributed(record, kind, target_id)
        if tagged or attributed:
            return True
    return False


def _is_verification(record: object, hit: _Hit) -> bool:
    version = str(getattr(record, "verification_question_version_id", "") or "")
    source = str(getattr(record, "source_question_version_id", "") or "")
    if not version or version == source or version != hit.question_id:
        return False
    if str(getattr(record, "verification_paper_id", "") or "") != hit.paper_id:
        return False
    return int(getattr(record, "verification_order_no", 0) or 0) == hit.order_no


def _mistake_linked(record: object, kind: str, target_id: str, tagged_questions: set[str]) -> bool:
    if _attributed(record, kind, target_id):
        return True
    source = str(getattr(record, "source_question_version_id", "") or "")
    version = str(getattr(record, "verification_question_version_id", "") or "")
    return source in tagged_questions or version in tagged_questions


def _attributed(record: object, kind: str, target_id: str) -> bool:
    if kind == "point":
        return str(getattr(record, "attributed_point_id", "") or "") == target_id
    return str(getattr(record, "attributed_method_id", "") or "") == target_id


def _hits(
    actor: object,
    student_id: str,
    subject: str,
    auth: object,
    practice: object,
    catalog: object,
    items: object,
    decisions: object,
    tagger: object,
) -> list[_Hit]:
    found: list[_Hit] = []
    for paper in _report_papers(actor, student_id, subject, auth, practice):
        currents = {
            int(row.order_no): row
            for row in decisions.currents(paper.paper_id)  # type: ignore[attr-defined]
        }
        for item in _item_rows(items, paper, catalog):
            question_id = str(getattr(item, "question_version_id", "") or "")
            order_no = int(getattr(item, "order_no", 0) or 0)
            snapshot = catalog.read_snapshot(question_id) if question_id else None  # type: ignore[attr-defined]
            difficulty = "" if snapshot is None else str(getattr(snapshot, "difficulty", "") or "")
            found.append(
                _Hit(
                    paper_id=str(paper.paper_id),
                    order_no=order_no,
                    question_id=question_id,
                    decision=currents.get(order_no),
                    hard=difficulty == "hard",
                    point_ids=_tag_ids(tagger, "points_on", question_id, "knowledge_point_id"),
                    method_ids=_tag_ids(tagger, "methods_on", question_id, "method_id"),
                )
            )
    return found


def _tag_ids(tagger: object, name: str, question_id: str, attr: str) -> tuple[str, ...]:
    if not question_id or tagger is None:
        return ()
    reader = getattr(tagger, name, None)
    if reader is None:
        return ()
    try:
        rows = tuple(reader(question_id) or ())
    except Exception as exc:
        code = str(getattr(exc, "code", "") or "")
        if code in {"not_approved", "not_found"}:
            return ()
        raise
    found: list[str] = []
    for row in rows:
        value = str(getattr(row, attr, "") or "").strip()
        if value and value not in found:
            found.append(value)
    return tuple(found)


def _mistake_rows(mistakes: object, student_id: str, subject: str) -> list[object]:
    reader = getattr(mistakes, "all_records", None)
    if reader is None:
        return []
    return [
        row
        for row in tuple(reader() or ())
        if str(getattr(row, "student_id", "") or "") == student_id
        and str(getattr(row, "subject_id", "") or "") == subject
    ]


def _clean_items(
    raw_items: list[object],
    subject: str,
    points: object,
    methods: object,
    live: dict[tuple[str, str], dict[str, object]],
    stored: dict[tuple[str, str], MasteryRecord],
) -> tuple[list[tuple[str, str, str, str]], Err | None]:
    cleaned: list[tuple[str, str, str, str]] = []
    seen: set[tuple[str, str]] = set()
    for raw in raw_items:
        if not isinstance(raw, dict):
            return [], Err("validation_failed", "validation_failed")
        kind = str(raw.get("target_kind") or "").strip()
        target_id = str(raw.get("target_id") or "").strip()
        level = str(raw.get("confirmed_level") or "").strip()
        if kind not in KINDS or not target_id:
            return [], Err("validation_failed", "validation_failed")
        if (kind, target_id) in seen:
            return [], Err("validation_failed", "请不要重复确认同一个目标")
        seen.add((kind, target_id))
        if level not in LEVELS:
            return [], Err("validation_failed", "掌握等级不合法")
        if level not in CONFIRMED_LEVELS or level == "":
            return [], Err("validation_failed", "掌握等级不合法")
        located = _require_target(kind, target_id, subject, points, methods)
        if isinstance(located, Err):
            return [], located
        note = _note(raw, stored.get((kind, target_id)))
        if note is None:
            return [], Err("validation_failed", "validation_failed")
        del live
        cleaned.append((kind, target_id, level, note))
    return cleaned, None


def _note(raw: dict[str, object], previous: MasteryRecord | None) -> str | None:
    if "teacher_note" not in raw or raw.get("teacher_note") is None:
        return "" if previous is None else previous.teacher_note
    value = raw.get("teacher_note")
    if not isinstance(value, str):
        return None
    text = value.strip()
    if len(text) > _NOTE_CAP:
        return None
    return text


def _require_target(kind: str, target_id: str, subject: str, points: object, methods: object) -> object | Err:
    if kind == "point":
        reader = None if points is None else getattr(points, "by_id", None)
        found = None if reader is None else reader(target_id)
    else:
        found = _method(methods, target_id)
    if found is None:
        return Err("not_found", "not_found")
    if str(getattr(found, "subject_id", "") or "") != subject:
        return Err("validation_failed", "目标不属于这个学科")
    return found


def _method(methods: object, target_id: str) -> object | None:
    if methods is None:
        return None
    named = getattr(methods, "method_of", None)
    if named is not None:
        found = named(target_id)
        if found is not None:
            return found
    reader = getattr(methods, "by_id", None)
    if reader is None:
        return None
    return reader(target_id)


def _target_name(kind: str, target_id: str, points: object, methods: object) -> str:
    if kind == "point":
        reader = None if points is None else getattr(points, "by_id", None)
        found = None if reader is None else _quiet(reader, target_id)
    else:
        found = _quiet_method(methods, target_id)
    if found is None:
        return ""
    return str(getattr(found, "display_name", "") or "")


def _quiet(reader: object, target_id: str) -> object | None:
    try:
        return reader(target_id)  # type: ignore[operator]
    except Exception as exc:
        code = str(getattr(exc, "code", "") or "")
        if code in {"not_approved", "not_found"}:
            return None
        raise


def _quiet_method(methods: object, target_id: str) -> object | None:
    try:
        return _method(methods, target_id)
    except Exception as exc:
        code = str(getattr(exc, "code", "") or "")
        if code in {"not_approved", "not_found"}:
            return None
        raise


def _open(
    actor: object,
    student_id: str,
    subject_id: str,
    students: object,
    grants: object,
    *,
    write: bool,
) -> tuple[object, str] | Err:
    subject = _subject(subject_id)
    if subject is None:
        return Err("validation_failed", "validation_failed")
    role = _role(actor)
    if role not in {"admin", "teacher"}:
        return Err("permission_denied", "permission_denied")
    student = _open_report(actor, student_id, subject, students, grants, write=write)
    if isinstance(student, Err):
        return student
    return student, subject


def _subject(value: object) -> str | None:
    text = str(value or "").strip()
    if text in {code for code, _label in SUBJECTS}:
        return text
    return None


def _iso(value: datetime) -> str:
    moment = value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).replace(microsecond=0).isoformat()


def _audit(
    logger: Logger,
    request_id: str,
    started: float,
    actor: object,
    outcome: str,
    record_id: str,
    subject: str,
    target_kind: str,
    confirmed_level: str,
    target_id: str = "",
) -> None:
    detail = {
        "subject_id": subject,
        "target_kind": target_kind,
        "target_id": target_id,
        "confirmed_level": confirmed_level,
    }
    emit(
        logger,
        level="INFO" if outcome == "ok" else "WARN",
        event="mastery_confirmed",
        request_id=request_id,
        module=_MODULE,
        outcome="ok" if outcome == "ok" else "err",
        started=started,
        actor_user_id=_actor_id(actor),
        actor_role=_role(actor),
        target_kind="mastery_record",
        target_id=record_id,
        audit=True,
        action="mastery_confirmed",
        detail=json.dumps(detail, ensure_ascii=True, separators=(",", ":")),
    )
