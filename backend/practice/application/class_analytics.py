"""Class totals from confirmed teacher decisions. Unconfirmed suggestions are ignored."""

from __future__ import annotations

from backend.kernel.result import Err, Ok
from backend.practice.application.analytics_dict import SCORE_NOTE, grading_percent, intake_percent, percent
from backend.practice.application.read_batch import load_views
from backend.practice.application.student_history import (
    _MODULE_VERDICTS,
    _item_rows,
    _lesson_ref,
    _papers_for,
    _visible_students,
)
from backend.practice.domain.intake_page import paper_page_count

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
    batch_id: str = "",
    view: str = "current",
    intake: object | None = None,
) -> Ok[dict[str, object]] | Err:
    """One class snapshot. Only students and papers this actor may see are included."""
    visible = _visible_students(actor, students, grants)
    if isinstance(visible, Err):
        return visible
    views = load_views(
        actor,
        auth,
        practice,
        catalog,
        [str(getattr(student, "student_id", "") or "") for student in visible],
        items,
        decisions,
        books,
        intake,
    )
    auth = views.auth
    practice = views.practice
    items = views.items
    decisions = views.decisions
    catalog = views.catalog
    books = views.books
    intake = views.intake
    chosen = group.strip() or _ALL
    when = issued_on.strip()
    chosen_batch = batch_id.strip()
    mode = "snapshot" if view.strip() == "snapshot" else "current"
    selected = _selected_students(actor, visible, auth, practice, chosen, when, chosen_batch, mode)
    scores: list[float] = []
    focus: list[dict[str, object]] = []
    lessons: dict[tuple[str, str, str], list[int]] = {}
    correct_items = partial_items = incorrect_items = blank_items = 0
    confirmed_items = expected_items = 0
    received_pages = expected_pages = 0
    complete_scores: list[float] = []
    for student in selected:
        tallied = _tally(
            actor,
            student,
            auth,
            practice,
            items,
            decisions,
            catalog,
            books,
            when,
            chosen_batch,
            chosen,
            mode,
            intake,
        )
        confirmed_items += tallied["confirmed"]
        expected_items += tallied["expected"]
        correct_items += tallied["correct"]
        partial_items += tallied["partial"]
        incorrect_items += tallied["incorrect"]
        blank_items += tallied["blank"]
        received_pages += tallied["received_pages"]
        expected_pages += tallied["expected_pages"]
        complete_scores.extend(tallied["complete_scores"])
        _add_lessons(lessons, tallied["lessons"])
        confirmed = tallied["confirmed"]
        if confirmed <= 0:
            continue
        score = round(tallied["correct"] / confirmed * 100, 1)
        scores.append(score)
        title, rate = _weakest(tallied["lessons"])
        focus.append(_focus_row(student, confirmed, score, title, rate))
    focus.sort(key=lambda row: (float(row["score"]), str(row["external_id"]), str(row["student_id"])))
    lesson_rows = _lesson_rows(lessons)
    summary = _summary(len(selected), scores, confirmed_items)
    needs = partial_items + incorrect_items + blank_items
    summary.update(
        {
            "correct_items": correct_items,
            "partial_items": partial_items,
            "incorrect_items": incorrect_items,
            "blank_items": blank_items,
            "expected_items": expected_items,
            "class_avg_correct_rate": summary["avg_score"],
            "overall_correct_rate": percent(correct_items, confirmed_items),
            "needs_improvement_rate": percent(needs, confirmed_items),
            "partial_rate": percent(partial_items, confirmed_items),
            "incorrect_rate": percent(incorrect_items, confirmed_items),
            "blank_rate": percent(blank_items, confirmed_items),
            "grading_completion_rate": grading_percent(confirmed_items, expected_items),
            "participated_students": len(scores),
            "unparticipated_students": len(selected) - len(scores),
            "received_pages": received_pages,
            "expected_pages": expected_pages,
            "received_rate": intake_percent(received_pages, expected_pages),
            "complete_paper_count": len(complete_scores),
            "complete_paper_avg": None if not complete_scores else round(sum(complete_scores) / len(complete_scores), 1),
            "score_note": SCORE_NOTE,
        }
    )
    return Ok(
        {
            "filters": {
                "groups": _groups(visible, _snapshot_groups(actor, visible, auth, practice)),
                "dates": _dates(actor, selected, auth, practice),
                "batches": _batches(actor, selected, auth, practice),
            },
            "selected": {"group": chosen, "issued_on": when, "batch_id": chosen_batch, "view": mode},
            "summary": summary,
            "distribution": _distribution(scores),
            "mastery_overview": _overview(lesson_rows),
            "lessons": lesson_rows,
            "focus_students": focus[:6],
        }
    )


def _selected_students(
    actor: object,
    visible: list[object],
    auth: object,
    practice: object,
    chosen: str,
    issued_on: str,
    batch_id: str,
    mode: str,
) -> list[object]:
    if chosen == _ALL:
        return list(visible)
    if mode == "current":
        return [row for row in visible if _group_key(row) == chosen]
    found = []
    for student in visible:
        for paper in _papers_for(actor, str(student.student_id), auth, practice):
            if not _paper_in_window(paper, issued_on, batch_id):
                continue
            if _paper_group(paper) == chosen:
                found.append(student)
                break
    return found


def _paper_in_window(paper: object, issued_on: str, batch_id: str) -> bool:
    stamp = str(getattr(paper, "issued_on", "") or "")
    if issued_on and stamp != issued_on:
        return False
    if batch_id and _batch_key(paper) != batch_id:
        return False
    return True


def _paper_group(paper: object) -> str:
    grade = str(getattr(paper, "grade_snapshot", "") or "").strip()
    room = str(getattr(paper, "class_name_snapshot", "") or "").strip()
    if not grade and not room:
        return ""
    return grade + "|" + room


def _count_paper(paper: object, student: object, chosen: str, mode: str) -> bool:
    if chosen == _ALL:
        return True
    snap = _paper_group(paper)
    if mode == "snapshot":
        return snap == chosen
    if _group_key(student) != chosen:
        return False
    if not str(getattr(paper, "class_name_snapshot", "") or "").strip():
        return True
    return snap == chosen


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
    batch_id: str,
    chosen: str,
    mode: str,
    intake: object | None,
) -> dict[str, object]:
    confirmed = correct = partial = incorrect = blank = expected = 0
    received_pages = expected_pages = 0
    complete_scores: list[float] = []
    lessons: dict[tuple[str, str, str], list[int]] = {}
    for paper in _papers_for(actor, str(student.student_id), auth, practice):
        if not _paper_in_window(paper, issued_on, batch_id):
            continue
        if not _count_paper(paper, student, chosen, mode):
            continue
        rows = _item_rows(items, paper, catalog)
        page_count = _expected_pages(paper, rows)
        expected_pages += page_count
        received_pages += _received_pages(intake, str(paper.paper_id), page_count)
        current = {row.order_no: row for row in decisions.currents(paper.paper_id)}  # type: ignore[attr-defined]
        page_confirmed = page_correct = page_recheck = 0
        expected += len(rows)
        for item in rows:
            decision = current.get(item.order_no)
            if decision is not None and getattr(decision, "needs_recheck", False):
                page_recheck += 1
                continue
            verdict = "" if decision is None else str(decision.verdict)
            if verdict not in _MODULE_VERDICTS:
                continue
            snapshot = catalog.read_snapshot(item.question_version_id)  # type: ignore[attr-defined]
            book_id, stable, title, _source = _lesson_ref(snapshot, books)
            bucket = lessons.setdefault((book_id, stable, title), [0, 0, 0, 0, 0])
            confirmed += 1
            page_confirmed += 1
            bucket[0] += 1
            if verdict == "correct":
                correct += 1
                page_correct += 1
                bucket[1] += 1
            elif verdict == "partial":
                partial += 1
                bucket[2] += 1
            elif verdict == "blank":
                blank += 1
                bucket[4] += 1
            else:
                incorrect += 1
                bucket[3] += 1
        if len(rows) > 0 and page_confirmed == len(rows) and page_recheck == 0:
            complete_scores.append(round(page_correct / len(rows) * 100, 1))
    return {
        "confirmed": confirmed,
        "expected": expected,
        "correct": correct,
        "partial": partial,
        "incorrect": incorrect,
        "blank": blank,
        "received_pages": received_pages,
        "expected_pages": expected_pages,
        "complete_scores": complete_scores,
        "lessons": lessons,
    }


def _expected_pages(paper: object, rows: list[object]) -> int:
    layout = getattr(paper, "layout_kind", None)
    slots = getattr(paper, "slots_per_page", None)
    numbers = [int(getattr(item, "page_no", 0) or 0) for item in rows if isinstance(getattr(item, "page_no", None), int)]
    if not isinstance(layout, str) or not isinstance(slots, int) or not numbers:
        return len(rows)
    return paper_page_count(layout, slots, tuple(numbers))


def _received_pages(intake: object | None, paper_id: str, expected: int) -> int:
    if intake is None or expected <= 0:
        return 0
    seen: set[int] = set()
    for page in intake.currents(paper_id):  # type: ignore[attr-defined]
        if getattr(page, "archived_at", None):
            continue
        number = int(getattr(page, "page_no", 0) or 0)
        if 1 <= number <= expected:
            seen.add(number)
    return len(seen)


def _add_lessons(
    pool: dict[tuple[str, str, str], list[int]],
    own: object,
) -> None:
    for key, pair in own.items():
        bucket = pool.setdefault(key, [0, 0])
        bucket[0] += int(pair[0])
        bucket[1] += int(pair[1])


def _summary(student_total: int, scores: list[float], confirmed_items: int) -> dict[str, object]:
    body: dict[str, object] = {
        "student_total": student_total,
        "active_students": len(scores),
        "confirmed_items": confirmed_items,
        "avg_score": None,
        "max_score": None,
        "min_score": None,
        "pass_rate": None,
        "score_note": SCORE_NOTE,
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


def _lesson_rows(pool: dict[tuple[str, str, str], list[int]]) -> list[dict[str, object]]:
    ordered = sorted(pool.items(), key=lambda item: (-item[1][0], item[0][2], item[0][0], item[0][1]))
    titles = [key[2] for key, _counts in ordered]
    rows: list[dict[str, object]] = []
    for (book_id, stable, title), counts in ordered:
        confirmed = int(counts[0])
        correct = int(counts[1])
        source = ""
        if titles.count(title) > 1 and (book_id or stable):
            source = (book_id + " " + stable).strip()
        rows.append(
            {
                "group_key": book_id + "|" + stable + "|" + title,
                "book_id": book_id,
                "lesson_title": title,
                "source_label": source,
                "confirmed_count": confirmed,
                "correct_count": correct,
                "mastery_rate": None if confirmed <= 0 else round(correct / confirmed * 100, 1),
            }
        )
    return rows


def _overview(lessons: list[dict[str, object]]) -> dict[str, object]:
    count = len(lessons)
    if count == 0:
        return {
            "avg_mastery": None,
            "mastered_pct": None,
            "basic_pct": None,
            "weak_pct": None,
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


def _weakest(lessons: dict[tuple[str, str, str], list[int]]) -> tuple[str, float]:
    picked: tuple[tuple[float, int, str, str], str, float] | None = None
    for (book_id, _stable, title), counts in lessons.items():
        confirmed = int(counts[0])
        correct = int(counts[1])
        rate = round(correct / confirmed * 100, 1) if confirmed else 0.0
        rank = (rate, -int(confirmed), title, book_id)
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


def _groups(visible: list[object], extras: dict[str, int] | None = None) -> list[dict[str, object]]:
    counts: dict[str, int] = {}
    for student in visible:
        key = _group_key(student)
        counts[key] = counts.get(key, 0) + 1
    rows = [{"key": _ALL, "label": _ALL, "student_count": len(visible)}]
    for key in sorted(counts):
        rows.append({"key": key, "label": _group_label(key), "student_count": counts[key]})
    known = set(counts)
    for key in sorted(extras or {}):
        if not key or key in known:
            continue
        rows.append({"key": key, "label": _group_label(key), "student_count": int((extras or {})[key])})
    return rows


def _snapshot_groups(actor: object, visible: list[object], auth: object, practice: object) -> dict[str, int]:
    counts: dict[str, int] = {}
    for student in visible:
        seen: set[str] = set()
        for paper in _papers_for(actor, str(student.student_id), auth, practice):
            key = _paper_group(paper)
            if key:
                seen.add(key)
        for key in seen:
            counts[key] = counts.get(key, 0) + 1
    return counts


def _batches(actor: object, rows: list[object], auth: object, practice: object) -> list[dict[str, object]]:
    grouped: dict[str, dict[str, object]] = {}
    for student in rows:
        for paper in _papers_for(actor, str(student.student_id), auth, practice):
            key = _batch_key(paper)
            slot = grouped.get(key)
            if slot is None:
                slot = {
                    "batch_id": key,
                    "paper_title": str(getattr(paper, "paper_title", "") or "") or "未命名纸卷",
                    "issued_on": str(getattr(paper, "issued_on", "") or ""),
                    "students": set(),
                }
                grouped[key] = slot
            title = str(getattr(paper, "paper_title", "") or "").strip()
            if title and slot["paper_title"] == "未命名纸卷":
                slot["paper_title"] = title
            stamp = str(getattr(paper, "issued_on", "") or "")
            if stamp and (not slot["issued_on"] or stamp > str(slot["issued_on"])):
                slot["issued_on"] = stamp
            students = slot["students"]
            if isinstance(students, set):
                students.add(str(student.student_id))
    ordered = sorted(grouped.values(), key=lambda row: (str(row["issued_on"]), str(row["batch_id"])), reverse=True)
    return [
        {
            "batch_id": row["batch_id"],
            "paper_title": row["paper_title"],
            "issued_on": row["issued_on"],
            "student_count": len(row["students"]) if isinstance(row["students"], set) else 0,
        }
        for row in ordered
    ]


def _batch_key(paper: object) -> str:
    batch = str(getattr(paper, "batch_id", "") or "").strip()
    if batch:
        return batch
    return "paper:" + str(getattr(paper, "paper_id", "") or "")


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
