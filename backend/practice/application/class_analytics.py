"""Class totals from confirmed teacher decisions. Unconfirmed suggestions are ignored."""

from __future__ import annotations

from backend.kernel.result import Err, Ok
from backend.practice.application.student_history import (
    _MODULE_VERDICTS,
    _item_rows,
    _papers_for,
    _place,
    _visible_students,
)

_ALL = "全部"
_BIN_LABELS = ("<60", "60-70", "70-80", "80-90", "90-95", "≥95")


def read_class_analytics(
    actor: object,
    auth: object,
    practice: object,
    catalog: object,
    *,
    students: object,
    grants: object,
    items: object,
    decisions: object,
    books: object,
    group: str = "",
    issued_on: str = "",
) -> Ok[dict[str, object]] | Err:
    """One class snapshot. Only students and papers this actor may see are included."""
    visible = _visible_students(actor, students, grants)
    if isinstance(visible, Err):
        return visible
    chosen = group.strip() or _ALL
    when = issued_on.strip()
    selected = visible if chosen == _ALL else [row for row in visible if _group_key(row) == chosen]
    scores: list[float] = []
    focus: list[dict[str, object]] = []
    lessons: dict[tuple[str, str], list[int]] = {}
    confirmed_items = 0
    for student in selected:
        confirmed, correct, own = _tally(
            actor, student, auth, practice, items, decisions, catalog, books, when
        )
        confirmed_items += confirmed
        _add_lessons(lessons, own)
        if confirmed <= 0:
            continue
        score = round(correct / confirmed * 100, 1)
        scores.append(score)
        title, rate = _weakest(own)
        focus.append(_focus_row(student, confirmed, score, title, rate))
    focus.sort(key=lambda row: (float(row["score"]), str(row["external_id"]), str(row["student_id"])))
    lesson_rows = _lesson_rows(lessons)
    return Ok(
        {
            "filters": {
                "groups": _groups(visible),
                "dates": _dates(actor, selected, auth, practice),
            },
            "selected": {"group": chosen, "issued_on": when},
            "summary": _summary(len(selected), scores, confirmed_items),
            "distribution": _distribution(scores),
            "mastery_overview": _overview(lesson_rows),
            "lessons": lesson_rows,
            "focus_students": focus[:6],
        }
    )


def _tally(
    actor: object,
    student: object,
    auth: object,
    practice: object,
    items: object,
    decisions: object,
    catalog: object,
    books: object,
    issued_on: str,
) -> tuple[int, int, dict[tuple[str, str], list[int]]]:
    confirmed = correct = 0
    lessons: dict[tuple[str, str], list[int]] = {}
    for paper in _papers_for(actor, str(student.student_id), auth, practice):
        stamp = str(getattr(paper, "issued_on", "") or "")
        if issued_on and stamp != issued_on:
            continue
        current = {row.order_no: row for row in decisions.currents(paper.paper_id)}  # type: ignore[attr-defined]
        for item in _item_rows(items, paper, catalog):
            decision = current.get(item.order_no)
            verdict = "" if decision is None else str(decision.verdict)
            if verdict not in _MODULE_VERDICTS:
                continue
            snapshot = catalog.read_snapshot(item.question_version_id)  # type: ignore[attr-defined]
            book_id, title = _place(snapshot, books)
            bucket = lessons.setdefault((book_id, title), [0, 0])
            confirmed += 1
            bucket[0] += 1
            if verdict == "correct":
                correct += 1
                bucket[1] += 1
    return confirmed, correct, lessons


def _add_lessons(pool: dict[tuple[str, str], list[int]], own: dict[tuple[str, str], list[int]]) -> None:
    for key, pair in own.items():
        bucket = pool.setdefault(key, [0, 0])
        bucket[0] += pair[0]
        bucket[1] += pair[1]


def _summary(student_total: int, scores: list[float], confirmed_items: int) -> dict[str, object]:
    body: dict[str, object] = {
        "student_total": student_total,
        "active_students": len(scores),
        "confirmed_items": confirmed_items,
        "avg_score": None,
        "max_score": None,
        "min_score": None,
        "pass_rate": None,
    }
    if not scores:
        return body
    passed = sum(1 for score in scores if score >= 60.0)
    body["avg_score"] = round(sum(scores) / len(scores), 1)
    body["max_score"] = max(scores)
    body["min_score"] = min(scores)
    body["pass_rate"] = round(passed / len(scores) * 100, 1)
    return body


def _distribution(scores: list[float]) -> list[dict[str, object]]:
    counts = [0, 0, 0, 0, 0, 0]
    for score in scores:
        counts[_bin(score)] += 1
    return [{"label": label, "count": counts[index]} for index, label in enumerate(_BIN_LABELS)]


def _bin(score: float) -> int:
    if score < 60:
        return 0
    if score < 70:
        return 1
    if score < 80:
        return 2
    if score < 90:
        return 3
    if score < 95:
        return 4
    return 5


def _lesson_rows(pool: dict[tuple[str, str], list[int]]) -> list[dict[str, object]]:
    ordered = sorted(pool.items(), key=lambda item: (-item[1][0], item[0][1], item[0][0]))
    rows: list[dict[str, object]] = []
    for (book_id, title), (confirmed, correct) in ordered:
        rows.append(
            {
                "group_key": book_id + "|" + title,
                "book_id": book_id,
                "lesson_title": title,
                "confirmed_count": confirmed,
                "correct_count": correct,
                "mastery_rate": round(correct / confirmed * 100, 1) if confirmed else 0.0,
            }
        )
    return rows


def _overview(lessons: list[dict[str, object]]) -> dict[str, object]:
    count = len(lessons)
    if count == 0:
        return {
            "avg_mastery": None,
            "mastered_pct": 0.0,
            "basic_pct": 0.0,
            "weak_pct": 0.0,
            "lesson_count": 0,
        }
    rates = [float(row["mastery_rate"]) for row in lessons]
    mastered = sum(1 for rate in rates if rate >= 85)
    basic = sum(1 for rate in rates if 70 <= rate < 85)
    weak = count - mastered - basic
    return {
        "avg_mastery": round(sum(rates) / count, 1),
        "mastered_pct": round(mastered / count * 100, 1),
        "basic_pct": round(basic / count * 100, 1),
        "weak_pct": round(weak / count * 100, 1),
        "lesson_count": count,
    }


def _weakest(lessons: dict[tuple[str, str], list[int]]) -> tuple[str, float]:
    picked: tuple[tuple[float, int, str, str], str, float] | None = None
    for (book_id, title), (confirmed, correct) in lessons.items():
        rate = round(correct / confirmed * 100, 1) if confirmed else 0.0
        rank = (rate, -confirmed, title, book_id)
        if picked is None or rank < picked[0]:
            picked = (rank, title, rate)
    if picked is None:
        return "", 0.0
    return picked[1], picked[2]


def _focus_row(student: object, confirmed: int, score: float, title: str, rate: float) -> dict[str, object]:
    return {
        "student_id": str(student.student_id),
        "external_id": str(getattr(student, "external_id", "") or ""),
        "name": str(getattr(student, "name", "") or ""),
        "grade": str(getattr(student, "grade", "") or ""),
        "class_name": str(getattr(student, "class_name", "") or ""),
        "confirmed_items": confirmed,
        "score": score,
        "top_weak_lesson": title,
        "top_weak_rate": rate,
    }


def _groups(visible: list[object]) -> list[dict[str, object]]:
    counts: dict[str, int] = {}
    for student in visible:
        key = _group_key(student)
        counts[key] = counts.get(key, 0) + 1
    rows = [{"key": _ALL, "label": _ALL, "student_count": len(visible)}]
    for key in sorted(counts):
        rows.append({"key": key, "label": _group_label(key), "student_count": counts[key]})
    return rows


def _dates(actor: object, rows: list[object], auth: object, practice: object) -> list[str]:
    found: set[str] = set()
    for student in rows:
        for paper in _papers_for(actor, str(student.student_id), auth, practice):
            stamp = str(getattr(paper, "issued_on", "") or "").strip()
            if stamp:
                found.add(stamp)
    return sorted(found, reverse=True)


def _group_key(student: object) -> str:
    grade = str(getattr(student, "grade", "") or "").strip()
    room = str(getattr(student, "class_name", "") or "").strip()
    return grade + "|" + room


def _group_label(key: str) -> str:
    grade, _, room = key.partition("|")
    if grade and room:
        return grade + " " + room
    if grade:
        return grade
    if room:
        return room
    return "未分班"
