"""Frozen report editions. A later regrade does not rewrite an old snapshot."""

from __future__ import annotations

import json
import time
import uuid
from datetime import date, datetime, timezone

from backend.kernel.logger import Logger
from backend.kernel.result import Err, Ok, StoreFault
from backend.kernel.use_log import emit
from backend.practice.application.analytics_dict import SCORE_NOTE, percent
from backend.practice.application.learning_report import SUBJECTS, _open_report, effective_term_key
from backend.practice.application.mastery_archive import build_mastery
from backend.practice.application.student_history import (
    _actor_id,
    _item_rows,
    _report_papers,
    _role,
)
from backend.practice.domain.mastery import (
    ABILITY_V2,
    HABITS,
    HABIT_STATUS,
    METRICS_VERSION,
    PERIODS,
    VERDICTS,
    evidence_digest,
)
from backend.practice.domain.report_edition import ReportEdition

_MODULE = "practice"
_TEXT_CAP = 500
_NOTE_CAP = 200
_RECHECK = "还有待复核的题目，不能发布正式报告"
_PAUSE = "这份发布版不能暂停"
_SUPERSEDE = "更正版必须指向当前已发布或已暂停的版本"


def publish_report(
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
    books: object,
    reports: object,
    mistakes: object,
    tagger: object,
    points: object,
    methods: object,
    mastery: object,
    editions: object,
    logger: Logger,
    request_id: str,
    term_of_date: object | None = None,
) -> Ok[dict[str, object]] | Err:
    del books
    started = time.perf_counter()
    cleaned = _payload(payload)
    if isinstance(cleaned, Err):
        return cleaned
    subject, kind, key, abilities, habits, texts, supersedes = cleaned
    opened = _open(actor, student_id, subject, students, grants, write=True)
    if isinstance(opened, Err):
        _audit(logger, request_id, started, actor, "err", "", subject, 0)
        return opened
    student, subject = opened
    papers = _scoped_papers(actor, student_id, subject, auth, practice, kind, key, term_of_date)
    if _pending(papers, items, decisions, catalog):
        _audit(logger, request_id, started, actor, "err", "", subject, 0)
        return Err("report_has_pending_recheck", _RECHECK)
    digest = _publication_digest(
        papers, items, decisions, catalog, reports, student_id, subject, kind, key, term_of_date
    )
    moment = datetime.now(timezone.utc).replace(microsecond=0)
    published_at = _iso(moment)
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
    snapshot = {
        "student": _student_body(student, subject),
        "period_kind": kind,
        "period_key": key,
        "edition_no": 0,
        "metrics_version": METRICS_VERSION,
        "evidence_digest": digest,
        "summary": _summary(papers, items, decisions, catalog),
        "confirmed_mastery": _confirmed(view),
        "ability_v2": abilities,
        "habits": habits,
        "strengths": texts[0],
        "weaknesses": texts[1],
        "suggestions": texts[2],
        "family_advice": texts[3],
        "next_plan": texts[4],
        "published_at": published_at,
    }
    draft = ReportEdition(
        publication_id="rpub-" + uuid.uuid4().hex,
        student_id=student_id,
        subject_id=subject,
        period_kind=kind,
        period_key=key,
        edition_no=0,
        status="published",
        supersedes_publication_id=supersedes,
        evidence_digest=digest,
        metrics_version=METRICS_VERSION,
        snapshot=snapshot,
        pause_reason="",
        published_by=_actor_id(actor),
        published_at=moment,
        paused_at=None,
    )
    try:
        stored = editions.publish_next(draft)  # type: ignore[attr-defined]
    except StoreFault as fault:
        if fault.code == "invalid_action":
            _audit(logger, request_id, started, actor, "err", "", subject, 0)
            return Err("invalid_action", _SUPERSEDE)
        raise
    _audit(logger, request_id, started, actor, "ok", stored.publication_id, subject, stored.edition_no)
    return Ok(_public(stored, False, False))


def list_publications(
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
    reports: object,
    editions: object,
    term_of_date: object | None = None,
) -> Ok[dict[str, object]] | Err:
    opened = _open(actor, student_id, subject_id, students, grants, write=False)
    if isinstance(opened, Err):
        return opened
    _student, subject = opened
    rows = editions.rows_of(student_id, subject)  # type: ignore[attr-defined]
    body = [
        _public(
            row,
            _changed(actor, student_id, subject, auth, practice, catalog, items, decisions, reports, row, term_of_date),
            _pending(
                _scoped_papers(
                    actor, student_id, subject, auth, practice, row.period_kind, row.period_key, term_of_date
                ),
                items,
                decisions,
                catalog,
            ),
        )
        for row in rows
    ]
    return Ok({"subject_id": subject, "publications": body})


def read_publication(
    actor: object,
    publication_id: str,
    auth: object,
    practice: object,
    catalog: object,
    *,
    students: object,
    grants: object,
    items: object,
    decisions: object,
    reports: object,
    editions: object,
    term_of_date: object | None = None,
) -> Ok[dict[str, object]] | Err:
    row = editions.by_id(publication_id)  # type: ignore[attr-defined]
    if row is None:
        return Err("not_found", "not_found")
    opened = _open(actor, row.student_id, row.subject_id, students, grants, write=False)
    if isinstance(opened, Err):
        return opened
    changed = _changed(
        actor,
        row.student_id,
        row.subject_id,
        auth,
        practice,
        catalog,
        items,
        decisions,
        reports,
        row,
        term_of_date,
    )
    pending = _pending(
        _scoped_papers(
            actor,
            row.student_id,
            row.subject_id,
            auth,
            practice,
            row.period_kind,
            row.period_key,
            term_of_date,
        ),
        items,
        decisions,
        catalog,
    )
    body = _public(row, changed, pending)
    body["snapshot"] = row.snapshot
    return Ok(body)


def pause_publication(
    actor: object,
    publication_id: str,
    payload: dict[str, object],
    *,
    students: object,
    grants: object,
    editions: object,
    logger: Logger,
    request_id: str,
) -> Ok[dict[str, object]] | Err:
    started = time.perf_counter()
    reason = payload.get("reason", "")
    if not isinstance(reason, str) or len(reason.strip()) > _TEXT_CAP:
        return Err("validation_failed", "validation_failed")
    row = editions.by_id(publication_id)  # type: ignore[attr-defined]
    if row is None:
        return Err("not_found", "not_found")
    opened = _open(actor, row.student_id, row.subject_id, students, grants, write=True)
    if isinstance(opened, Err):
        _audit(logger, request_id, started, actor, "err", row.publication_id, row.subject_id, row.edition_no)
        return opened
    if row.status != "published":
        _audit(logger, request_id, started, actor, "err", row.publication_id, row.subject_id, row.edition_no)
        return Err("invalid_action", _PAUSE)
    moment = datetime.now(timezone.utc).replace(microsecond=0)
    try:
        stored = editions.pause(publication_id, reason.strip(), moment)  # type: ignore[attr-defined]
    except StoreFault as fault:
        if fault.code == "invalid_action":
            return Err("invalid_action", _PAUSE)
        if fault.code == "not_found":
            return Err("not_found", "not_found")
        raise
    _audit(logger, request_id, started, actor, "ok", stored.publication_id, stored.subject_id, stored.edition_no)
    return Ok(_public(stored, False, False))


def _payload(
    payload: dict[str, object],
) -> tuple[str, str, str, list[dict[str, object]], list[dict[str, object]], tuple[str, str, str, str, str], str] | Err:
    subject = _subject(payload.get("subject_id"))
    kind = str(payload.get("period_kind") or "term").strip()
    key = payload.get("period_key", "")
    if subject is None or kind not in PERIODS or not isinstance(key, str) or len(key) > 64:
        return Err("validation_failed", "报告期间不合法" if subject is not None else "validation_failed")
    abilities = _abilities(payload.get("ability_v2", {}))
    habits = _habits(payload.get("habits", {}))
    texts = _texts(payload)
    supersedes = payload.get("supersedes_publication_id", "")
    if isinstance(abilities, Err):
        return abilities
    if isinstance(habits, Err):
        return habits
    if isinstance(texts, Err):
        return texts
    if not isinstance(supersedes, str) or len(supersedes) > 80:
        return Err("validation_failed", "validation_failed")
    return subject, kind, key, abilities, habits, texts, supersedes.strip()


def _abilities(raw: object) -> list[dict[str, object]] | Err:
    mapped, refused = _mapped(raw, {key for key, _label in ABILITY_V2})
    if refused is not None:
        return refused
    rows: list[dict[str, object]] = []
    for key, label in ABILITY_V2:
        item = mapped.get(key, {})
        score, evidence, note, refused = _score_fields(item)
        if refused is not None:
            return refused
        rows.append(
            {"key": key, "label": label, "score": score, "evidence_count": evidence, "note": note}
        )
    return rows


def _habits(raw: object) -> list[dict[str, object]] | Err:
    mapped, refused = _mapped(raw, {key for key, _label in HABITS})
    if refused is not None:
        return refused
    rows: list[dict[str, object]] = []
    for key, label in HABITS:
        item = mapped.get(key, {})
        if item is None:
            item = {}
        if isinstance(item, str):
            item = {"status": item}
        if not isinstance(item, dict):
            return Err("validation_failed", "validation_failed")
        status = str(item.get("status") or "")
        note = item.get("note", "")
        if status not in HABIT_STATUS or not isinstance(note, str) or len(note.strip()) > _NOTE_CAP:
            return Err("validation_failed", "validation_failed")
        rows.append({"key": key, "label": label, "status": status, "note": note.strip()})
    return rows


def _mapped(raw: object, known: set[str]) -> tuple[dict[str, object], Err | None]:
    if raw is None:
        raw = {}
    if isinstance(raw, list):
        mapped: dict[str, object] = {}
        for item in raw:
            if not isinstance(item, dict) or not isinstance(item.get("key"), str):
                return {}, Err("validation_failed", "validation_failed")
            mapped[str(item["key"])] = item
        raw = mapped
    if not isinstance(raw, dict):
        return {}, Err("validation_failed", "validation_failed")
    if any(str(key) not in known for key in raw):
        return {}, Err("validation_failed", "validation_failed")
    return {str(key): value for key, value in raw.items()}, None


def _score_fields(item: object) -> tuple[int | None, int, str, Err | None]:
    if item is None:
        item = {}
    if isinstance(item, bool):
        return None, 0, "", Err("validation_failed", "validation_failed")
    if isinstance(item, int):
        item = {"score": item}
    if not isinstance(item, dict):
        return None, 0, "", Err("validation_failed", "validation_failed")
    score = item.get("score", None)
    if score is None or score == "":
        parsed: int | None = None
    elif isinstance(score, bool) or not isinstance(score, int) or not 0 <= score <= 100:
        return None, 0, "", Err("validation_failed", "validation_failed")
    else:
        parsed = score
    evidence = item.get("evidence_count", 0)
    if isinstance(evidence, bool) or not isinstance(evidence, int) or evidence < 0 or evidence > 100000:
        return None, 0, "", Err("validation_failed", "validation_failed")
    note = item.get("note", "")
    if not isinstance(note, str) or len(note) > _NOTE_CAP:
        return None, 0, "", Err("validation_failed", "validation_failed")
    return parsed, evidence, note.strip(), None


def _texts(payload: dict[str, object]) -> tuple[str, str, str, str, str] | Err:
    values: list[str] = []
    for key in ("strengths", "weaknesses", "suggestions", "family_advice", "next_plan"):
        raw = payload.get(key, "")
        if not isinstance(raw, str) or len(raw.strip()) > _TEXT_CAP:
            return Err("validation_failed", "validation_failed")
        values.append(raw.strip())
    return values[0], values[1], values[2], values[3], values[4]


def _publication_digest(
    papers: list[object],
    items: object,
    decisions: object,
    catalog: object,
    reports: object,
    student_id: str,
    subject: str,
    kind: str,
    key: str,
    term_of_date: object | None,
) -> str:
    lines: list[str] = []
    for paper in papers:
        currents = {
            int(row.order_no): row
            for row in decisions.currents(paper.paper_id)  # type: ignore[attr-defined]
        }
        for item in _item_rows(items, paper, catalog):
            decision = currents.get(int(getattr(item, "order_no", 0) or 0))
            if decision is None:
                continue
            lines.append(
                "d|"
                + str(paper.paper_id)
                + "|"
                + str(int(getattr(item, "order_no", 0) or 0))
                + "|"
                + str(getattr(item, "question_version_id", "") or "")
                + "|"
                + str(getattr(decision, "verdict", "") or "")
                + "|"
                + str(getattr(decision, "decision_id", "") or "")
                + "|"
                + ("1" if getattr(decision, "needs_recheck", False) else "0")
            )
    for score in reports.scores_of(student_id, subject):  # type: ignore[attr-defined]
        if not _score_in(score, kind, key, term_of_date):
            continue
        lines.append(
            "s|"
            + score.score_id
            + "|"
            + f"{float(score.score):.1f}"
            + "|"
            + f"{float(score.max_score):.1f}"
            + "|"
            + str(score.taken_on)
        )
    return evidence_digest(lines)


def _summary(
    papers: list[object],
    items: object,
    decisions: object,
    catalog: object,
) -> dict[str, object]:
    confirmed = correct = partial = incorrect = blank = 0
    for paper in papers:
        currents = {
            int(row.order_no): row
            for row in decisions.currents(paper.paper_id)  # type: ignore[attr-defined]
        }
        for item in _item_rows(items, paper, catalog):
            decision = currents.get(int(getattr(item, "order_no", 0) or 0))
            if decision is None or getattr(decision, "needs_recheck", False):
                continue
            verdict = str(getattr(decision, "verdict", "") or "")
            if verdict not in VERDICTS:
                continue
            confirmed += 1
            if verdict == "correct":
                correct += 1
            elif verdict == "partial":
                partial += 1
            elif verdict == "blank":
                blank += 1
            else:
                incorrect += 1
    return {
        "confirmed_items": confirmed,
        "correct_items": correct,
        "partial_items": partial,
        "incorrect_items": incorrect,
        "blank_items": blank,
        "full_correct_rate": percent(correct, confirmed),
        "score_note": SCORE_NOTE,
    }


def _confirmed(view: dict[str, object]) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for bucket in ("points", "methods"):
        found = view.get(bucket)
        if not isinstance(found, list):
            continue
        for row in found:
            if not isinstance(row, dict) or not str(row.get("confirmed_level") or ""):
                continue
            rows.append(
                {
                    "target_kind": row.get("target_kind"),
                    "target_id": row.get("target_id"),
                    "target_name": row.get("target_name"),
                    "confirmed_level": row.get("confirmed_level"),
                    "evidence_count": row.get("evidence_count"),
                    "verified_count": row.get("verified_count"),
                }
            )
    return rows


def _pending(papers: list[object], items: object, decisions: object, catalog: object) -> bool:
    for paper in papers:
        currents = {
            int(row.order_no): row
            for row in decisions.currents(paper.paper_id)  # type: ignore[attr-defined]
        }
        for item in _item_rows(items, paper, catalog):
            decision = currents.get(int(getattr(item, "order_no", 0) or 0))
            if decision is not None and getattr(decision, "needs_recheck", False):
                return True
    return False


def _changed(
    actor: object,
    student_id: str,
    subject: str,
    auth: object,
    practice: object,
    catalog: object,
    items: object,
    decisions: object,
    reports: object,
    row: ReportEdition,
    term_of_date: object | None,
) -> bool:
    papers = _scoped_papers(
        actor, student_id, subject, auth, practice, row.period_kind, row.period_key, term_of_date
    )
    live = _publication_digest(
        papers,
        items,
        decisions,
        catalog,
        reports,
        student_id,
        subject,
        row.period_kind,
        row.period_key,
        term_of_date,
    )
    return live != row.evidence_digest


def _scoped_papers(
    actor: object,
    student_id: str,
    subject: str,
    auth: object,
    practice: object,
    kind: str,
    key: str,
    term_of_date: object | None,
) -> list[object]:
    papers = _report_papers(actor, student_id, subject, auth, practice)
    return [paper for paper in papers if _paper_in(paper, kind, key, term_of_date)]


def _paper_in(paper: object, kind: str, key: str, term_of_date: object | None) -> bool:
    if not key:
        return True
    if kind == "single":
        return str(getattr(paper, "paper_id", "") or "") == key
    issued = getattr(paper, "issued_on", "")
    if kind == "monthly":
        return str(issued or "")[:7] == key
    if kind == "weekly":
        return _week(issued) == key
    return effective_term_key(getattr(paper, "term_key", ""), issued, term_of_date) == key


def _score_in(score: object, kind: str, key: str, term_of_date: object | None) -> bool:
    if not key:
        return True
    if kind == "single":
        return False
    taken = str(getattr(score, "taken_on", "") or "")
    if kind == "monthly":
        return taken[:7] == key
    if kind == "weekly":
        return _week(taken) == key
    return effective_term_key(getattr(score, "term_key", ""), taken, term_of_date) == key


def _week(value: object) -> str:
    text = str(value or "").strip()
    if len(text) < 10:
        return ""
    try:
        day = date.fromisoformat(text[:10])
    except ValueError:
        return ""
    iso = day.isocalendar()
    return str(iso.year) + "-W" + f"{iso.week:02d}"


def _student_body(student: object, subject: str) -> dict[str, object]:
    return {
        "student_id": str(getattr(student, "student_id", "") or ""),
        "external_id": str(getattr(student, "external_id", "") or ""),
        "name": str(getattr(student, "name", "") or ""),
        "grade": str(getattr(student, "grade", "") or ""),
        "class_name": str(getattr(student, "class_name", "") or ""),
        "subject_id": subject,
    }


def _public(row: ReportEdition, changed: bool, pending: bool) -> dict[str, object]:
    published = row.snapshot.get("published_at") if isinstance(row.snapshot, dict) else None
    return {
        "publication_id": row.publication_id,
        "student_id": row.student_id,
        "subject_id": row.subject_id,
        "period_kind": row.period_kind,
        "period_key": row.period_key,
        "edition_no": row.edition_no,
        "status": row.status,
        "supersedes_publication_id": row.supersedes_publication_id,
        "evidence_digest": row.evidence_digest,
        "metrics_version": row.metrics_version,
        "pause_reason": row.pause_reason,
        "published_at": published if isinstance(published, str) and published else _iso(row.published_at),
        "paused_at": None if row.paused_at is None else _iso(row.paused_at),
        "evidence_changed": changed,
        "has_pending_recheck": pending,
    }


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
    if _role(actor) not in {"admin", "teacher"}:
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
    publication_id: str,
    subject: str,
    edition_no: int,
) -> None:
    detail = {"subject_id": subject, "edition_no": edition_no}
    emit(
        logger,
        level="INFO" if outcome == "ok" else "WARN",
        event="report_edition_changed",
        request_id=request_id,
        module=_MODULE,
        outcome="ok" if outcome == "ok" else "err",
        started=started,
        actor_user_id=_actor_id(actor),
        actor_role=_role(actor),
        target_kind="report_publication",
        target_id=publication_id,
        audit=True,
        action="report_edition_changed",
        detail=json.dumps(detail, ensure_ascii=True, separators=(",", ":")),
    )
