"""Stage report for one subject. Confirmed teacher decisions only. No student name in the audit."""

from __future__ import annotations

import json
import time
import uuid
from datetime import date, datetime, timezone

from backend.kernel.logger import Logger
from backend.kernel.result import Err, Ok
from backend.kernel.use_log import emit
from backend.practice.application.student_history import (
    _MODULE_VERDICTS,
    _actor_id,
    _can_read_subject,
    _can_write_subject,
    _item_rows,
    _place,
    _report_papers,
    _report_students,
    _role,
)
from backend.practice.domain.report import ExamScore, ReportReview

SUBJECTS = (
    ("math", "数学"),
    ("chinese", "语文"),
    ("english", "英语"),
    ("physics", "物理"),
    ("chemistry", "化学"),
    ("biology", "生物"),
    ("geography", "地理"),
)
ABILITIES = (
    ("concept", "概念基础"),
    ("calculation", "运算准确"),
    ("reasoning", "逻辑思维"),
    ("presentation", "解答规范"),
    ("reading", "读题审题"),
    ("application", "综合应用"),
)
_TYPE_DIM = {
    "single_choice": "concept",
    "multiple_choice": "concept",
    "fill_blank": "calculation",
    "solution": "reasoning",
    "composite": "application",
}
_SOURCE_ORDER = {"paper": 0, "institution": 1, "school": 2}
_MODULE = "practice"


def effective_term_key(stored: object, on: object, term_of_date: object | None) -> str:
    """Use the stored term. An empty term with a date follows the org calendar."""
    text = str(stored or "").strip()
    if text:
        return text
    raw = str(on or "").strip()
    if not raw or term_of_date is None:
        return ""
    try:
        day = date.fromisoformat(raw[:10])
    except ValueError:
        return ""
    return str(term_of_date(day) or "").strip()


def list_report_students(
    actor: object,
    subject_id: str,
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
) -> Ok[dict[str, object]] | Err:
    subject = _subject(subject_id)
    if subject is None:
        return Err("validation_failed", "validation_failed")
    visible = _report_students(actor, subject, students, grants)
    if isinstance(visible, Err):
        return visible
    rows: list[dict[str, object]] = []
    for student in visible:
        built = _assemble(
            actor,
            student,
            subject,
            auth,
            practice,
            catalog,
            items,
            decisions,
            books,
            reports,
        )
        summary = built["summary"]
        review = built["review"]
        rows.append(
            {
                "student_id": built["student"]["student_id"],
                "external_id": built["student"]["external_id"],
                "name": built["student"]["name"],
                "grade": built["student"]["grade"],
                "class_name": built["student"]["class_name"],
                "status": str(getattr(student, "status", "") or "active"),
                "latest_score": summary["latest_score"],
                "delta": summary["delta"],
                "teacher_rating": review["teacher_rating"],
                "record_count": summary["record_count"],
            }
        )
    rows.sort(key=lambda row: (str(row["external_id"]), str(row["student_id"])))
    return Ok({"subject_id": subject, "students": rows})


def read_learning_report(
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
    books: object,
    reports: object,
    term_key: str | None = None,
    term_of_date: object | None = None,
) -> Ok[dict[str, object]] | Err:
    subject = _subject(subject_id)
    if subject is None:
        return Err("validation_failed", "validation_failed")
    student = _open_report(actor, student_id, subject, students, grants, write=False)
    if isinstance(student, Err):
        return student
    return Ok(
        _assemble(
            actor,
            student,
            subject,
            auth,
            practice,
            catalog,
            items,
            decisions,
            books,
            reports,
            term_key,
            term_of_date,
        )
    )


def record_exam_score(
    actor: object,
    student_id: str,
    payload: dict[str, object],
    *,
    students: object,
    grants: object,
    reports: object,
    logger: Logger,
    request_id: str,
) -> Ok[dict[str, object]] | Err:
    started = time.perf_counter()
    cleaned = _score_fields(payload)
    if isinstance(cleaned, Err):
        _audit(logger, request_id, started, actor, "exam_score", student_id, "err", cleaned.code)
        return cleaned
    subject, source, title, score, max_score, taken_on = cleaned
    student = _open_report(actor, student_id, subject, students, grants, write=True)
    if isinstance(student, Err):
        _audit(logger, request_id, started, actor, "exam_score", student_id, "err", student.code)
        return student
    row = ExamScore(
        score_id="score-" + uuid.uuid4().hex,
        student_id=student_id,
        subject_id=subject,
        source=source,
        title=title,
        score=score,
        max_score=max_score,
        taken_on=taken_on,
        recorded_by=_actor_id(actor),
        created_at=datetime.now(timezone.utc),
        grade_snapshot=str(payload.get("grade_snapshot") or ""),
        term_key=str(payload.get("term_key") or ""),
    )
    reports.insert_score(row)  # type: ignore[attr-defined]
    _audit(logger, request_id, started, actor, "exam_score_recorded", row.score_id, "ok", "", subject, source)
    return Ok(_manual_point(row))


def remove_exam_score(
    actor: object,
    student_id: str,
    score_id: str,
    subject_id: str,
    *,
    students: object,
    grants: object,
    reports: object,
    logger: Logger,
    request_id: str,
) -> Ok[dict[str, object]] | Err:
    started = time.perf_counter()
    subject = _subject(subject_id)
    if subject is None:
        return Err("validation_failed", "validation_failed")
    student = _open_report(actor, student_id, subject, students, grants, write=True)
    if isinstance(student, Err):
        _audit(logger, request_id, started, actor, "exam_score_deleted", score_id, "err", student.code)
        return student
    found = reports.score_of(student_id, score_id)  # type: ignore[attr-defined]
    if found is None:
        _audit(logger, request_id, started, actor, "exam_score_deleted", score_id, "err", "not_found")
        return Err("not_found", "not_found")
    if str(found.subject_id) != subject:
        _audit(logger, request_id, started, actor, "exam_score_deleted", score_id, "err", "permission_denied")
        return Err("permission_denied", "permission_denied")
    removed = bool(reports.delete_score(student_id, score_id))  # type: ignore[attr-defined]
    if not removed:
        _audit(logger, request_id, started, actor, "exam_score_deleted", score_id, "err", "not_found")
        return Err("not_found", "not_found")
    _audit(logger, request_id, started, actor, "exam_score_deleted", score_id, "ok", "", subject)
    return Ok({"deleted": True, "score_id": score_id})


def save_report_review(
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
    logger: Logger,
    request_id: str,
) -> Ok[dict[str, object]] | Err:
    started = time.perf_counter()
    cleaned = _review_fields(payload)
    if isinstance(cleaned, Err):
        _audit(logger, request_id, started, actor, "report_review_saved", student_id, "err", cleaned.code)
        return cleaned
    subject = cleaned[0]
    student = _open_report(actor, student_id, subject, students, grants, write=True)
    if isinstance(student, Err):
        _audit(logger, request_id, started, actor, "report_review_saved", student_id, "err", student.code)
        return student
    if isinstance(cleaned, Err):
        _audit(logger, request_id, started, actor, "report_review_saved", student_id, "err", cleaned.code)
        return cleaned
    _subject_id, rating, abilities, strengths, weaknesses, suggestions = cleaned
    subject = _subject_id
    term_key = str(payload.get("term_key") or "")
    row = ReportReview(
        student_id=student_id,
        subject_id=subject,
        teacher_rating=rating,
        ability_scores=abilities,
        strengths=strengths,
        weaknesses=weaknesses,
        suggestions=suggestions,
        updated_by=_actor_id(actor),
        updated_at=datetime.now(timezone.utc),
        term_key=term_key,
    )
    reports.save_review(row)  # type: ignore[attr-defined]
    _audit(logger, request_id, started, actor, "report_review_saved", student_id, "ok", "", subject)
    fresh = read_learning_report(
        actor,
        student_id,
        subject,
        auth,
        practice,
        catalog,
        students=students,
        grants=grants,
        items=items,
        decisions=decisions,
        books=books,
        reports=reports,
        term_key=term_key or None,
    )
    if isinstance(fresh, Err):
        return fresh
    return Ok({"review": fresh.value["review"], "abilities": fresh.value["abilities"]})


def _assemble(
    actor: object,
    student: object,
    subject: str,
    auth: object,
    practice: object,
    catalog: object,
    items: object,
    decisions: object,
    books: object,
    reports: object,
    term_key: str | None = None,
    term_of_date: object | None = None,
) -> dict[str, object]:
    student_id = str(student.student_id)
    paper_points, confirmed, correct, partial, blank, by_type, lessons = _confirmed(
        actor,
        student_id,
        subject,
        auth,
        practice,
        items,
        decisions,
        catalog,
        books,
        term_key,
        term_of_date,
    )
    scored = reports.scores_of(student_id, subject)  # type: ignore[attr-defined]
    if term_key is not None:
        scored = tuple(row for row in scored if effective_term_key(row.term_key, row.taken_on, term_of_date) == term_key)
    manual = [_manual_point(row) for row in scored]
    for row, point in zip(scored, manual, strict=True):
        point["term_key"] = effective_term_key(row.term_key, row.taken_on, term_of_date)
    trajectory = paper_points + manual
    trajectory.sort(key=lambda row: (str(row["date"]), _SOURCE_ORDER.get(str(row["source"]), 9), str(row["id"])))
    latest = None if not trajectory else float(trajectory[-1]["pct_score"])
    first = None if not trajectory else float(trajectory[0]["pct_score"])
    delta = None if latest is None or first is None or len(trajectory) < 2 else round(latest - first, 1)
    earned = correct + 0.5 * partial
    avg_paper = None if confirmed <= 0 else round(earned / confirmed * 100, 1)
    stored = reports.review_of(student_id, subject, "" if term_key is None else term_key)  # type: ignore[attr-defined]
    abilities = _abilities(stored, confirmed, correct, partial, blank, by_type)
    review = _review_body(stored)
    weak = _weak_lesson(lessons)
    return {
        "student": _student_body(student, subject),
        "subject_id": subject,
        "subjects": [{"id": code, "label": label} for code, label in SUBJECTS],
        "trajectory": trajectory,
        "summary": {
            "latest_score": latest,
            "first_score": first,
            "delta": delta,
            "confirmed_items": confirmed,
            "avg_paper_rate": avg_paper,
            "record_count": len(trajectory),
            "score_note": "部分对按 50% 折算",
        },
        "abilities": abilities,
        "review": review,
        "auto_summary": _auto_summary(confirmed, avg_paper, delta, weak),
        "scores": manual,
    }


def _confirmed(
    actor: object,
    student_id: str,
    subject: str,
    auth: object,
    practice: object,
    items: object,
    decisions: object,
    catalog: object,
    books: object,
    term_key: str | None = None,
    term_of_date: object | None = None,
) -> tuple[list[dict[str, object]], int, int, int, int, dict[str, list[int]], dict[str, list[int]]]:
    papers = _report_papers(actor, student_id, subject, auth, practice)
    if term_key is not None:
        papers = tuple(
            paper
            for paper in papers
            if effective_term_key(getattr(paper, "term_key", ""), getattr(paper, "issued_on", ""), term_of_date) == term_key
        )
    points: list[dict[str, object]] = []
    confirmed = correct = partial = blank = 0
    by_type: dict[str, list[int]] = {}
    lessons: dict[str, list[int]] = {}
    for paper in papers:
        rows = _item_rows(items, paper, catalog)
        current = {row.order_no: row for row in decisions.currents(paper.paper_id)}  # type: ignore[attr-defined]
        page_confirmed = 0
        page_points = 0.0
        for item in rows:
            decision = current.get(item.order_no)
            if decision is not None and getattr(decision, "needs_recheck", False):
                continue
            verdict = "" if decision is None else str(decision.verdict)
            if verdict not in _MODULE_VERDICTS:
                continue
            snapshot = catalog.read_snapshot(item.question_version_id)  # type: ignore[attr-defined]
            kind = "" if snapshot is None else str(getattr(snapshot, "type", "") or "")
            _title_book, title = _place(snapshot, books)
            confirmed += 1
            page_confirmed += 1
            typed = by_type.setdefault(kind, [0, 0])
            typed[0] += 1
            lesson = lessons.setdefault(title, [0, 0])
            lesson[0] += 1
            if verdict == "correct":
                correct += 1
                page_points += 1
                typed[1] += 1
                lesson[1] += 1
            elif verdict == "partial":
                partial += 1
                page_points += 0.5
                typed[1] += 0.5
                lesson[1] += 0.5
            elif verdict == "blank":
                blank += 1
        if page_confirmed > 0:
            pct = round(page_points / page_confirmed * 100, 1)
            issued = str(getattr(paper, "issued_on", "") or "")
            points.append(
                {
                    "id": str(paper.paper_id),
                    "title": "纸卷 " + (issued or str(paper.paper_id)[:8]),
                    "date": issued,
                    "score": pct,
                    "max_score": 100.0,
                    "pct_score": pct,
                    "source": "paper",
                    "grade_snapshot": str(getattr(paper, "grade_snapshot", "") or ""),
                    "term_key": effective_term_key(getattr(paper, "term_key", ""), issued, term_of_date),
                }
            )
    return points, confirmed, correct, partial, blank, by_type, lessons


def _abilities(
    stored: ReportReview | None,
    confirmed: int,
    correct: int,
    partial: int,
    blank: int,
    by_type: dict[str, list[int]],
) -> dict[str, object]:
    saved = {} if stored is None else dict(stored.ability_scores)
    derived = _derived(confirmed, correct, partial, blank, by_type)
    if saved:
        source = "teacher"
    elif confirmed > 0:
        source = "derived"
    else:
        source = "empty"
    dimensions = []
    for key, label in ABILITIES:
        if key in saved:
            score: int | None = int(saved[key])
        elif source == "derived":
            score = derived[key]
        else:
            score = None
        dimensions.append({"key": key, "label": label, "score": score})
    return {"source": source, "dimensions": dimensions}


def _derived(
    confirmed: int,
    correct: int,
    partial: int,
    blank: int,
    by_type: dict[str, list[int]],
) -> dict[str, int]:
    overall = 0 if confirmed <= 0 else int(round((correct + 0.5 * partial) / confirmed * 100))
    typed: dict[str, list[int]] = {key: [0, 0] for key, _label in ABILITIES}
    for kind, counts in by_type.items():
        dim = _TYPE_DIM.get(kind)
        if dim is None:
            continue
        typed[dim][0] += counts[0]
        typed[dim][1] += counts[1]
    scores = {}
    for key, _label in ABILITIES:
        seen, hits = typed[key]
        scores[key] = overall if seen <= 0 else int(round(hits / seen * 100))
    if confirmed > 0:
        scores["presentation"] = int(round((confirmed - partial) / confirmed * 100))
        scores["reading"] = int(round((confirmed - blank) / confirmed * 100))
    return scores


def _auto_summary(
    confirmed: int,
    avg_paper: float | None,
    delta: float | None,
    weak: tuple[str, float] | None,
) -> dict[str, str]:
    strengths = ""
    if confirmed > 0 and avg_paper is not None:
        strengths = f"已确认 {confirmed} 题，正确率 {avg_paper:.1f}%。"
    if delta is not None:
        strengths += f"成绩较首次变化 {delta:+.1f}。"
    weaknesses = ""
    suggestions = ""
    if weak is not None:
        title, rate = weak
        weaknesses = f"薄弱课时：{title}，掌握率 {rate:.1f}%。"
        suggestions = f"建议针对已确认的薄弱课时「{title}」再练。"
    elif confirmed > 0:
        suggestions = "已确认答题里还没有低于 70% 的课时。"
    return {"strengths": strengths, "weaknesses": weaknesses, "suggestions": suggestions}


def _weak_lesson(lessons: dict[str, list[int]]) -> tuple[str, float] | None:
    ranked: list[tuple[float, int, str]] = []
    for title, counts in lessons.items():
        if counts[0] <= 0:
            continue
        rate = round(counts[1] / counts[0] * 100, 1)
        if rate < 70:
            ranked.append((rate, -counts[0], title))
    if not ranked:
        return None
    rate, _seen, title = min(ranked)
    return title, rate


def _manual_point(row: ExamScore) -> dict[str, object]:
    pct = round(row.score / row.max_score * 100, 1)
    return {
        "score_id": row.score_id,
        "id": row.score_id,
        "title": row.title,
        "source": row.source,
        "score": row.score,
        "max_score": row.max_score,
        "pct_score": pct,
        "taken_on": row.taken_on,
        "date": row.taken_on,
        "grade_snapshot": row.grade_snapshot,
        "term_key": row.term_key,
    }


def _review_body(stored: ReportReview | None) -> dict[str, object]:
    if stored is None:
        return {
            "teacher_rating": None,
            "strengths": "",
            "weaknesses": "",
            "suggestions": "",
            "updated_at": None,
        }
    return {
        "teacher_rating": stored.teacher_rating,
        "strengths": stored.strengths,
        "weaknesses": stored.weaknesses,
        "suggestions": stored.suggestions,
        "updated_at": stored.updated_at.isoformat(),
    }


def _student_body(student: object, subject: str) -> dict[str, object]:
    return {
        "student_id": str(student.student_id),
        "external_id": str(getattr(student, "external_id", "") or ""),
        "name": str(getattr(student, "name", "") or ""),
        "grade": str(getattr(student, "grade", "") or ""),
        "class_name": str(getattr(student, "class_name", "") or ""),
        "subject_id": subject,
    }


def _open_report(
    actor: object,
    student_id: str,
    subject_id: str,
    students: object,
    grants: object,
    *,
    write: bool,
) -> object | Err:
    role = _role(actor)
    if role not in {"admin", "teacher"}:
        return Err("permission_denied", "permission_denied")
    student = students.by_id(student_id)  # type: ignore[attr-defined]
    if student is None:
        return Err("not_found", "not_found")
    allowed = _can_write_subject(actor, grants, student_id, subject_id) if write else _can_read_subject(actor, grants, student_id, subject_id)
    if not allowed:
        return Err("permission_denied", "permission_denied")
    return student


def _subject(value: object) -> str | None:
    text = str(value or "").strip()
    if text in {code for code, _label in SUBJECTS}:
        return text
    return None


def _score_fields(
    payload: dict[str, object],
) -> tuple[str, str, str, float, float, str] | Err:
    subject = _subject(payload.get("subject_id"))
    source = str(payload.get("source") or "").strip()
    title = str(payload.get("title") or "").strip()
    taken = _day(payload.get("taken_on"))
    score = _tenth(payload.get("score"))
    max_score = _tenth(payload.get("max_score", 100))
    if subject is None or source not in {"institution", "school"}:
        return Err("validation_failed", "validation_failed")
    if not 1 <= len(title) <= 40 or taken is None or score is None or max_score is None:
        return Err("validation_failed", "validation_failed")
    if max_score <= 0 or max_score > 300 or score > max_score:
        return Err("validation_failed", "validation_failed")
    return subject, source, title, score, max_score, taken


def _review_fields(
    payload: dict[str, object],
) -> tuple[str, int | None, dict[str, int], str, str, str] | Err:
    subject = _subject(payload.get("subject_id"))
    if subject is None:
        return Err("validation_failed", "validation_failed")
    rating = _rating(payload.get("teacher_rating", None))
    abilities = _ability_map(payload.get("ability_scores", {}))
    strengths = _note(payload.get("strengths", ""))
    weaknesses = _note(payload.get("weaknesses", ""))
    suggestions = _note(payload.get("suggestions", ""))
    if rating is False or abilities is None or strengths is None or weaknesses is None or suggestions is None:
        return Err("validation_failed", "validation_failed")
    return subject, rating, abilities, strengths, weaknesses, suggestions


def _rating(value: object) -> int | None | bool:
    if value is None or value == "":
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        return False
    if 0 <= value <= 100:
        return value
    return False


def _ability_map(value: object) -> dict[str, int] | None:
    if not isinstance(value, dict):
        return None
    known = {key for key, _label in ABILITIES}
    cleaned: dict[str, int] = {}
    for key, raw in value.items():
        if key not in known or isinstance(raw, bool) or not isinstance(raw, int) or not 0 <= raw <= 100:
            return None
        cleaned[str(key)] = raw
    return cleaned


def _note(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if len(text) > 500:
        return None
    return text


def _tenth(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    if number < 0:
        return None
    scaled = round(number * 10)
    if abs(number * 10 - scaled) > 1e-6:
        return None
    return scaled / 10


def _day(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return None
    return value


def _audit(
    logger: Logger,
    request_id: str,
    started: float,
    actor: object,
    action: str,
    target_id: str,
    outcome: str,
    reason: str,
    subject: str = "",
    source: str = "",
) -> None:
    detail = {
        "student_id": target_id if action != "exam_score_recorded" else "",
        "score_id": target_id if action.startswith("exam_score") else "",
        "subject_id": subject,
        "source": source,
        "reason": reason,
    }
    emit(
        logger,
        level="INFO" if outcome == "ok" else "WARN",
        event=action,
        request_id=request_id,
        module=_MODULE,
        outcome=outcome if outcome in {"ok", "err"} else "err",
        started=started,
        actor_user_id=_actor_id(actor),
        actor_role=_role(actor),
        target_kind="student_report",
        target_id=target_id,
        audit=True,
        action=action,
        detail=json.dumps(detail, ensure_ascii=True, separators=(",", ":")),
    )
