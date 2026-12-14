"""Read a student's confirmed record. Unconfirmed AI suggestions are not counted."""

from __future__ import annotations

from collections.abc import Sequence

from backend.kernel.result import Err, Ok
from backend.practice.application.analytics_dict import SCORE_NOTE, percent
from backend.practice.application.read_batch import load_views

_MODULE_VERDICTS = frozenset({"correct", "incorrect", "partial", "blank"})
_WRONG = frozenset({"incorrect", "partial", "blank"})
_UNSORTED = "未归类"
_SIMILAR_CAP = 10


def list_student_summaries(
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
) -> Ok[list[dict[str, object]]] | Err:
    """One row per student this actor may see. Counts use confirmed decisions only."""
    visible = _visible_students(actor, students, grants)
    if isinstance(visible, Err):
        return visible
    views = load_views(
        actor,
        auth,
        practice,
        catalog,
        [str(student.student_id) for student in visible],
        items,
        decisions,
        books,
        None,
    )
    rows: list[dict[str, object]] = []
    for student in visible:
        walked = _walk(
            actor,
            student.student_id,
            views.auth,
            views.practice,
            views.items,
            views.decisions,
            views.catalog,
            views.books,
            detail=False,
        )
        body = _student_body(student)
        body.update(
            {
                "confirmed_items": walked["confirmed_items"],
                "wrong_items": walked["wrong_items"],
                "error_rate": walked["error_rate"],
                "paper_count": walked["total_papers"],
            }
        )
        rows.append(body)
    rows.sort(key=lambda row: (str(row["external_id"]), str(row["student_id"])))
    return Ok(rows)


def read_student_history(
    actor: object,
    student_id: str,
    auth: object,
    practice: object,
    catalog: object,
    *,
    students: object,
    grants: object,
    items: object,
    decisions: object,
    books: object,
) -> Ok[dict[str, object]] | Err:
    """Confirmed papers, wrong items, and lesson groups for one visible student."""
    role = _role(actor)
    if role not in {"admin", "teacher"}:
        return Err("permission_denied", "permission_denied")
    student = students.by_id(student_id)  # type: ignore[attr-defined]
    if student is None:
        return Err("not_found", "not_found")
    if role == "teacher" and not _granted(grants, _actor_id(actor), student_id):
        return Err("permission_denied", "permission_denied")
    views = load_views(
        actor,
        auth,
        practice,
        catalog,
        [student_id],
        items,
        decisions,
        books,
        None,
    )
    walked = _walk(
        actor,
        student_id,
        views.auth,
        views.practice,
        views.items,
        views.decisions,
        views.catalog,
        views.books,
        detail=True,
    )
    weak = walked["weak_groups"]
    top = None
    if isinstance(weak, list) and weak:
        top = weak[0]["lesson_title"]
    return Ok(
        {
            "student": _student_body(student),
            "summary": {
                "confirmed_items": walked["confirmed_items"],
                "correct_items": walked["correct_items"],
                "wrong_items": walked["wrong_items"],
                "error_rate": walked["error_rate"],
                "accuracy_rate": walked["accuracy_rate"],
                "full_correct_rate": walked["full_correct_rate"],
                "needs_improvement_rate": walked["needs_improvement_rate"],
                "partial_items": walked["partial_items"],
                "incorrect_items": walked["incorrect_items"],
                "blank_items": walked["blank_items"],
                "score_note": SCORE_NOTE,
                "confirmed_papers": walked["confirmed_papers"],
                "total_papers": walked["total_papers"],
                "top_weak_lesson": top,
            },
            "weak_groups": weak,
            "wrong_questions": walked["wrong_questions"],
            "papers": walked["papers"],
        }
    )


def _walk(
    actor: object,
    student_id: str,
    auth: object,
    practice: object,
    items: object,
    decisions: object,
    catalog: object,
    books: object,
    *,
    detail: bool,
) -> dict[str, object]:
    papers = _sort_papers(_papers_for(actor, student_id, auth, practice))
    confirmed = correct = wrong = partial = incorrect = blank = confirmed_papers = 0
    paper_rows: list[dict[str, object]] = []
    wrong_rows: list[dict[str, object]] = []
    buckets: dict[tuple[str, str], dict[str, object]] = {}
    for paper in papers:
        rows = _item_rows(items, paper, catalog)
        current = {row.order_no: row for row in decisions.currents(paper.paper_id)}  # type: ignore[attr-defined]
        item_count = len(rows)
        confirmed_count = correct_count = wrong_count = recheck_count = 0
        for item in rows:
            decision = current.get(item.order_no)
            if decision is not None and getattr(decision, "needs_recheck", False):
                recheck_count += 1
                continue
            verdict = "" if decision is None else str(decision.verdict)
            if verdict not in _MODULE_VERDICTS:
                continue
            snapshot = catalog.read_snapshot(item.question_version_id)  # type: ignore[attr-defined]
            book_id, stable, title, source = _lesson_ref(snapshot, books)
            bucket = buckets.setdefault((book_id, stable, title), _bucket(book_id, stable, title, source))
            confirmed += 1
            confirmed_count += 1
            bucket["total_confirmed"] = int(bucket["total_confirmed"]) + 1
            if verdict == "correct":
                correct += 1
                correct_count += 1
            else:
                wrong += 1
                wrong_count += 1
                if verdict == "partial":
                    partial += 1
                elif verdict == "blank":
                    blank += 1
                else:
                    incorrect += 1
                bucket["wrong_count"] = int(bucket["wrong_count"]) + 1
                versions = bucket["wrong_ids"]
                if isinstance(versions, list) and item.question_version_id not in versions:
                    versions.append(item.question_version_id)
                if detail:
                    wrong_rows.append(_wrong_body(paper, item, decision, snapshot, book_id, title))
        done = item_count > 0 and confirmed_count == item_count and recheck_count == 0
        if done:
            confirmed_papers += 1
        if detail:
            paper_rows.append(
                {
                    "paper_id": paper.paper_id,
                    "short_code": _short(paper.paper_id),
                    "issued_on": paper.issued_on,
                    "status": paper.status,
                    "item_count": item_count,
                    "confirmed_count": confirmed_count,
                    "correct_count": correct_count,
                    "wrong_count": wrong_count,
                    "done": done,
                    "source_paper_id": paper.source_paper_id,
                    "file_id": paper.file_id,
                }
            )
    weak: list[dict[str, object]] = []
    if detail:
        for bucket in buckets.values():
            wrong_count = int(bucket["wrong_count"])
            if wrong_count <= 0:
                continue
            total = int(bucket["total_confirmed"])
            versions = bucket["wrong_ids"]
            exclude = set(versions) if isinstance(versions, list) else set()
            weak.append(
                {
                    "group_key": str(bucket["book_id"]) + "|" + str(bucket["stable_key"]) + "|" + str(bucket["lesson_title"]),
                    "book_id": bucket["book_id"],
                    "lesson_title": bucket["lesson_title"],
                    "source_label": bucket["source_label"],
                    "total_confirmed": total,
                    "wrong_count": wrong_count,
                    "error_rate": _rate(wrong_count, total),
                    "wrong_question_version_ids": list(versions) if isinstance(versions, list) else [],
                    "similar_question_version_ids": _similar(
                        catalog,
                        books,
                        str(bucket["book_id"]),
                        str(bucket["lesson_title"]),
                        exclude,
                    ),
                }
            )
        weak.sort(key=lambda row: (int(row["wrong_count"]), float(row["error_rate"] or 0)), reverse=True)
        wrong_rows.sort(
            key=lambda row: (str(row["decided_at"]), str(row["issued_on"]), -int(row["order_no"])),
            reverse=True,
        )
    return {
        "confirmed_items": confirmed,
        "correct_items": correct,
        "wrong_items": wrong,
        "error_rate": _rate(wrong, confirmed),
        "accuracy_rate": None if confirmed <= 0 else round(correct / confirmed, 4),
        "full_correct_rate": percent(correct, confirmed),
        "needs_improvement_rate": percent(wrong, confirmed),
        "partial_items": partial,
        "incorrect_items": incorrect,
        "blank_items": blank,
        "confirmed_papers": confirmed_papers,
        "total_papers": len(papers),
        "weak_groups": weak,
        "wrong_questions": wrong_rows,
        "papers": paper_rows,
    }


def _papers_for(actor: object, student_id: str, auth: object, practice: object) -> list[object]:
    role = _role(actor)
    actor_id = _actor_id(actor)
    found: list[object] = []
    for paper in practice.list_papers():  # type: ignore[attr-defined]
        if paper.student_id != student_id:
            continue
        if role == "admin":
            found.append(paper)
            continue
        if paper.teacher_id == actor_id and auth.allow(actor_id, paper.student_id, paper.subject_id):  # type: ignore[attr-defined]
            found.append(paper)
    return found


def _sort_papers(papers: Sequence[object]) -> list[object]:
    indexed = list(enumerate(papers))
    indexed.sort(key=lambda pair: (str(getattr(pair[1], "issued_on", "") or ""), pair[0]), reverse=True)
    return [paper for _, paper in indexed]


def _item_rows(items: object, paper: object, catalog: object) -> list[object]:
    found = list(items.items_of(paper.paper_id))  # type: ignore[attr-defined]
    if found:
        return found
    version = str(getattr(paper, "question_version_id", "") or "").strip()
    if not version:
        return []
    snapshot = catalog.read_snapshot(version)  # type: ignore[attr-defined]
    return [
        _BareItem(
            1,
            version,
            "" if snapshot is None else str(getattr(snapshot, "stem", "") or ""),
            "" if snapshot is None else str(getattr(snapshot, "answer_text", "") or ""),
        )
    ]


def _place(snapshot: object | None, books: object) -> tuple[str, str]:
    book_id, _stable, title, _source = _lesson_ref(snapshot, books)
    return book_id, title


def _lesson_ref(snapshot: object | None, books: object) -> tuple[str, str, str, str]:
    """Book, stable lesson key, title, and a short source label. Same titles stay apart."""
    if snapshot is None:
        return "", "", _UNSORTED, ""
    book_id = str(getattr(snapshot, "book_id", "") or "")
    page = getattr(snapshot, "pdf_page", None)
    lesson = _lesson_row(books, book_id, page)
    title = _lesson_title(books, book_id, page)
    if lesson is None:
        return book_id, "", title, ""
    chapter = int(getattr(lesson, "chapter_order", 0) or 0)
    order = int(getattr(lesson, "lesson_order", 0) or 0)
    start = int(getattr(lesson, "start_page", 0) or 0)
    stable = str(chapter) + ":" + str(order) + ":" + str(start)
    source = book_id + " 第" + str(order) + "课 p" + str(start)
    return book_id, stable, title, source


def _lesson_row(books: object, book_id: str, page: object) -> object | None:
    if not book_id or page is None:
        return None
    try:
        page_no = int(page)
    except (TypeError, ValueError):
        return None
    for lesson in books.lessons_of(book_id):  # type: ignore[attr-defined]
        start = int(getattr(lesson, "start_page", 0))
        end = int(getattr(lesson, "end_page", 0))
        if start <= page_no <= end:
            return lesson
    return None


def _lesson_title(books: object, book_id: str, page: object) -> str:
    if not book_id or page is None:
        return _UNSORTED
    try:
        page_no = int(page)
    except (TypeError, ValueError):
        return _UNSORTED
    for lesson in books.lessons_of(book_id):  # type: ignore[attr-defined]
        start = int(getattr(lesson, "start_page", 0))
        end = int(getattr(lesson, "end_page", 0))
        if start <= page_no <= end:
            title = str(getattr(lesson, "lesson_title", "") or "").strip()
            return title or _UNSORTED
    return _UNSORTED


def _similar(
    catalog: object,
    books: object,
    book_id: str,
    title: str,
    exclude: set[str],
) -> list[str]:
    if not book_id or title == _UNSORTED:
        return []
    found: list[str] = []
    for snapshot in catalog.list_snapshots():  # type: ignore[attr-defined]
        version = str(snapshot.question_version_id)
        if version in exclude:
            continue
        if not snapshot.question_approved or not snapshot.answer_approved or snapshot.retired:
            continue
        if str(snapshot.book_id or "") != book_id:
            continue
        if _lesson_title(books, book_id, snapshot.pdf_page) != title:
            continue
        found.append(version)
        if len(found) >= _SIMILAR_CAP:
            break
    return found


def _wrong_body(
    paper: object,
    item: object,
    decision: object,
    snapshot: object | None,
    book_id: str,
    title: str,
) -> dict[str, object]:
    stem = str(getattr(item, "stem_text", "") or "")
    answer = str(getattr(item, "answer_text", "") or "")
    if snapshot is not None:
        if not stem:
            stem = str(getattr(snapshot, "stem", "") or "")
        if not answer:
            answer = str(getattr(snapshot, "answer_text", "") or "")
    approved = (
        snapshot is not None
        and bool(snapshot.question_approved)
        and bool(snapshot.answer_approved)
        and not bool(snapshot.retired)
    )
    return {
        "paper_id": paper.paper_id,
        "paper_short_code": _short(paper.paper_id),
        "issued_on": paper.issued_on,
        "order_no": item.order_no,
        "question_version_id": item.question_version_id,
        "question_type": "" if snapshot is None else str(getattr(snapshot, "type", "") or ""),
        "book_id": book_id,
        "lesson_title": title,
        "stem": stem,
        "standard_answer": answer,
        "verdict": str(decision.verdict),
        "corrected_transcription": str(getattr(decision, "corrected_transcription", "") or ""),
        "comment": str(getattr(decision, "comment", "") or ""),
        "decided_at": str(getattr(decision, "decided_at", "") or ""),
        "retired": bool(snapshot is not None and snapshot.retired),
        "can_retry": approved,
    }


def _bucket(book_id: str, stable: str, title: str, source: str) -> dict[str, object]:
    return {
        "book_id": book_id,
        "stable_key": stable,
        "lesson_title": title,
        "source_label": source,
        "total_confirmed": 0,
        "wrong_count": 0,
        "wrong_ids": [],
    }


def _student_body(student: object) -> dict[str, object]:
    return {
        "student_id": str(student.student_id),
        "external_id": str(student.external_id or ""),
        "name": str(student.name or ""),
        "grade": str(student.grade or ""),
        "subject_id": str(student.subject_id or ""),
        "status": str(student.status or ""),
    }


def _visible_students(actor: object, students: object, grants: object) -> list[object] | Err:
    role = _role(actor)
    if role == "admin":
        return list(students.list_all())  # type: ignore[attr-defined]
    if role != "teacher":
        return Err("permission_denied", "permission_denied")
    teacher_id = _actor_id(actor)
    active = {
        str(grant.student_id)
        for grant in grants.list_all()  # type: ignore[attr-defined]
        if grant.teacher_id == teacher_id and grant.revoked_at is None
    }
    return [row for row in students.list_all() if str(row.student_id) in active]  # type: ignore[attr-defined]


def _granted(grants: object, teacher_id: str, student_id: str) -> bool:
    for grant in grants.list_all():  # type: ignore[attr-defined]
        if grant.teacher_id == teacher_id and grant.student_id == student_id and grant.revoked_at is None:
            return True
    return False


def _subject_granted(grants: object, teacher_id: str, student_id: str, subject_id: str) -> bool:
    for grant in grants.list_all():  # type: ignore[attr-defined]
        if (
            grant.teacher_id == teacher_id
            and grant.student_id == student_id
            and grant.subject_id == subject_id
            and grant.revoked_at is None
        ):
            return True
    return False


def _can_read_subject(actor: object, grants: object, student_id: str, subject_id: str) -> bool:
    role = _role(actor)
    if role == "admin" or bool(getattr(actor, "can_view_all_subjects", False)):
        return True
    if role != "teacher":
        return False
    return _subject_granted(grants, _actor_id(actor), student_id, subject_id)


def _can_write_subject(actor: object, grants: object, student_id: str, subject_id: str) -> bool:
    role = _role(actor)
    if role == "admin":
        return True
    if role != "teacher":
        return False
    return _subject_granted(grants, _actor_id(actor), student_id, subject_id)


def _report_students(actor: object, subject_id: str, students: object, grants: object) -> list[object] | Err:
    role = _role(actor)
    if role not in {"admin", "teacher"}:
        return Err("permission_denied", "permission_denied")
    rows = list(students.list_all())  # type: ignore[attr-defined]
    if role == "admin" or bool(getattr(actor, "can_view_all_subjects", False)):
        return rows
    teacher_id = _actor_id(actor)
    return [row for row in rows if _subject_granted(grants, teacher_id, row.student_id, subject_id)]


def _report_papers(actor: object, student_id: str, subject_id: str, auth: object, practice: object) -> list[object]:
    """Papers of one subject. A cross-subject reader sees every teacher's papers of that subject."""
    role = _role(actor)
    wide = role == "admin" or bool(getattr(actor, "can_view_all_subjects", False))
    teacher_id = _actor_id(actor)
    found: list[object] = []
    for paper in practice.list_papers():  # type: ignore[attr-defined]
        if paper.student_id != student_id or str(getattr(paper, "subject_id", "") or "") != subject_id:
            continue
        if wide or (paper.teacher_id == teacher_id and auth.allow(teacher_id, student_id, subject_id)):  # type: ignore[attr-defined]
            found.append(paper)
    return found


def _rate(wrong: int, confirmed: int) -> float | None:
    if confirmed <= 0:
        return None
    return round(wrong / confirmed, 4)


def _short(paper_id: str) -> str:
    return paper_id[:8]


def _role(actor: object) -> str:
    return str(getattr(actor, "role", "") or "")


def _actor_id(actor: object) -> str:
    return str(getattr(actor, "user_id", "") or "")


class _BareItem:
    def __init__(self, order_no: int, question_version_id: str, stem_text: str, answer_text: str) -> None:
        self.order_no = order_no
        self.question_version_id = question_version_id
        self.stem_text = stem_text
        self.answer_text = answer_text
