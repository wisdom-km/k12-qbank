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
    _actor_id,
    _can_read_subject,
    _can_write_subject,
    _report_students,
    _role,
)
from backend.practice.application.analytics_dict import ABILITIES, SCORE_NOTE, percent
from backend.practice.application.report_truth import build_abilities, collect_papers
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
    counted = collect_papers(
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
    paper_points = counted["trajectory"]
    confirmed = int(counted["confirmed"])
    correct = int(counted["correct"])
    partial = int(counted["partial"])
    incorrect = int(counted["incorrect"])
    blank = int(counted["blank"])
    by_type = counted["by_type"]
    lessons = counted["lessons"]
    assert isinstance(paper_points, list)
    assert isinstance(by_type, dict)
    assert isinstance(lessons, dict)
    scored = reports.scores_of(student_id, subject)  # type: ignore[attr-defined]
    if term_key is not None:
        scored = tuple(row for row in scored if effective_term_key(row.term_key, row.taken_on, term_of_date) == term_key)
    manual = [_manual_point(row) for row in scored]
    for row, point in zip(scored, manual, strict=True):
        point["term_key"] = effective_term_key(row.term_key, row.taken_on, term_of_date)
    trajectory = list(paper_points) + manual
    trajectory.sort(key=lambda row: (str(row["date"]), _SOURCE_ORDER.get(str(row["source"]), 9), str(row["id"])))
    latest = None if not trajectory else float(trajectory[-1]["pct_score"])
    first = None if not trajectory else float(trajectory[0]["pct_score"])
    delta = None if latest is None or first is None or len(trajectory) < 2 else round(latest - first, 1)
    paper_scores = [float(row["pct_score"]) for row in paper_points if isinstance(row, dict)]
    avg_paper = None if not paper_scores else round(sum(paper_scores) / len(paper_scores), 1)
    full_rate = percent(correct, confirmed)
    stored = reports.review_of(student_id, subject, "" if term_key is None else term_key)  # type: ignore[attr-defined]
    abilities = build_abilities(stored, by_type)
    review = _review_body(stored)
    weak = _weak_lesson(lessons)
    needs = partial + incorrect + blank
    return {
        "student": _student_body(student, subject),
        "subject_id": subject,
        "subjects": [{"id": code, "label": label} for code, label in SUBJECTS],
        "trajectory": trajectory,
        "incomplete_papers": counted["incomplete_papers"],
        "summary": {
            "latest_score": latest,
            "first_score": first,
            "delta": delta,
            "confirmed_items": confirmed,
            "correct_items": correct,
            "partial_items": partial,
            "incorrect_items": incorrect,
            "blank_items": blank,
            "needs_improvement_items": needs,
            "full_correct_rate": full_rate,
            "avg_paper_rate": avg_paper,
            "complete_paper_count": counted["complete_paper_count"],
            "incomplete_paper_count": counted["incomplete_paper_count"],
            "recheck_paper_count": counted["recheck_paper_count"],
            "record_count": len(trajectory),
            "score_note": SCORE_NOTE,
        },
        "abilities": abilities,
        "review": review,
        "auto_summary": _auto_summary(confirmed, full_rate, delta, weak),
        "scores": manual,
    }


def _auto_summary(
    confirmed: int,
    avg_paper: float | None,
    delta: float | None,
    weak: tuple[str, float] | None,
) -> dict[str, str]:
    strengths = ""
    if confirmed > 0 and avg_paper is not None:
        strengths = f"已确认 {confirmed} 题，完全正确率 {avg_paper:.1f}%。"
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
