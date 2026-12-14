"""Request-local reads for class analytics and student history.

One request loads the authorized papers, items, decisions, intake pages,
snapshots, and lessons once. Nothing here is cached across requests or users.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass
class ReadViews:
    """Stores the use case can call. Each method answers from this request."""

    auth: object
    practice: object
    items: object
    decisions: object
    catalog: object
    books: object
    intake: object


def load_views(
    actor: object,
    auth: object,
    practice: object,
    catalog: object,
    student_ids: Sequence[str],
    items: object,
    decisions: object,
    books: object,
    intake: object | None,
) -> ReadViews:
    """Build the in-request views for these students. Other students are not read."""
    cached_auth = _AuthCache(auth)
    papers = _authorized_papers(actor, cached_auth, practice, student_ids)
    paper_ids = [str(paper.paper_id) for paper in papers]
    item_rows = _load_items(items, paper_ids)
    decision_rows = _load_decisions(decisions, paper_ids)
    intake_rows = _load_intake(intake, paper_ids)
    snapshots = _load_snapshots(catalog, papers, item_rows)
    lessons = _load_lessons(books, snapshots)
    return ReadViews(
        auth=cached_auth,
        practice=_Papers(papers),
        items=_Items(items, item_rows),
        decisions=_Decisions(decisions, decision_rows),
        catalog=_Snapshots(catalog, snapshots),
        books=_Lessons(books, lessons),
        intake=_Intake(intake, intake_rows),
    )


def _authorized_papers(
    actor: object,
    auth: _AuthCache,
    practice: object,
    student_ids: Sequence[str],
) -> tuple[object, ...]:
    wanted = [str(item) for item in student_ids if str(item).strip()]
    if not wanted:
        return ()
    raw = _papers_for_students(practice, wanted)
    role = str(getattr(actor, "role", "") or "")
    actor_id = str(getattr(actor, "user_id", "") or "")
    allowed = set(wanted)
    found: list[object] = []
    for paper in raw:
        if str(getattr(paper, "student_id", "") or "") not in allowed:
            continue
        if role == "admin":
            found.append(paper)
            continue
        teacher_id = str(getattr(paper, "teacher_id", "") or "")
        subject_id = str(getattr(paper, "subject_id", "") or "")
        student_id = str(getattr(paper, "student_id", "") or "")
        if teacher_id == actor_id and auth.allow(actor_id, student_id, subject_id):
            found.append(paper)
    return tuple(found)


def _papers_for_students(practice: object, student_ids: list[str]) -> tuple[object, ...]:
    batch = getattr(practice, "list_papers_for_students", None)
    if batch is not None:
        return tuple(batch(student_ids))
    wanted = set(student_ids)
    return tuple(
        paper
        for paper in practice.list_papers()  # type: ignore[attr-defined]
        if str(getattr(paper, "student_id", "") or "") in wanted
    )


def _load_items(items: object, paper_ids: list[str]) -> dict[str, tuple[object, ...]]:
    if not paper_ids:
        return {}
    batch = getattr(items, "items_of_many", None)
    if batch is None:
        return {paper_id: tuple(items.items_of(paper_id)) for paper_id in paper_ids}  # type: ignore[attr-defined]
    found = dict(batch(paper_ids))
    return {paper_id: tuple(found.get(paper_id, ())) for paper_id in paper_ids}


def _load_decisions(decisions: object, paper_ids: list[str]) -> dict[str, tuple[object, ...]]:
    if not paper_ids:
        return {}
    batch = getattr(decisions, "currents_of_many", None)
    if batch is None:
        return {paper_id: tuple(decisions.currents(paper_id)) for paper_id in paper_ids}  # type: ignore[attr-defined]
    found = dict(batch(paper_ids))
    return {paper_id: tuple(found.get(paper_id, ())) for paper_id in paper_ids}


def _load_intake(intake: object | None, paper_ids: list[str]) -> dict[str, tuple[object, ...]]:
    if intake is None or not paper_ids:
        return {paper_id: () for paper_id in paper_ids}
    batch = getattr(intake, "currents_of_many", None)
    if batch is None:
        return {paper_id: tuple(intake.currents(paper_id)) for paper_id in paper_ids}  # type: ignore[attr-defined]
    found = dict(batch(paper_ids))
    return {paper_id: tuple(found.get(paper_id, ())) for paper_id in paper_ids}


def _load_snapshots(
    catalog: object,
    papers: tuple[object, ...],
    item_rows: dict[str, tuple[object, ...]],
) -> dict[str, object | None]:
    versions: list[str] = []
    seen: set[str] = set()
    for paper in papers:
        rows = item_rows.get(str(paper.paper_id), ())
        candidates = [str(getattr(item, "question_version_id", "") or "") for item in rows]
        if not rows:
            candidates.append(str(getattr(paper, "question_version_id", "") or "").strip())
        for version in candidates:
            if version and version not in seen:
                seen.add(version)
                versions.append(version)
    if not versions:
        return {}
    batch = getattr(catalog, "read_snapshots_many", None)
    if batch is None:
        return {version: catalog.read_snapshot(version) for version in versions}  # type: ignore[attr-defined]
    found = dict(batch(versions))
    return {version: found.get(version) for version in versions}


def _load_lessons(books: object, snapshots: dict[str, object | None]) -> dict[str, tuple[object, ...]]:
    book_ids: list[str] = []
    seen: set[str] = set()
    for snapshot in snapshots.values():
        book_id = str(getattr(snapshot, "book_id", "") or "")
        if book_id and book_id not in seen:
            seen.add(book_id)
            book_ids.append(book_id)
    if not book_ids:
        return {}
    batch = getattr(books, "lessons_of_many", None)
    if batch is None:
        return {book_id: tuple(books.lessons_of(book_id)) for book_id in book_ids}  # type: ignore[attr-defined]
    found = dict(batch(book_ids))
    return {book_id: tuple(found.get(book_id, ())) for book_id in book_ids}


class _AuthCache:
    def __init__(self, auth: object) -> None:
        self._auth = auth
        self._cache: dict[tuple[str, str, str], bool] = {}

    def allow(self, teacher_id: str, student_id: str, subject_id: str) -> bool:
        key = (teacher_id, student_id, subject_id)
        if key not in self._cache:
            self._cache[key] = bool(self._auth.allow(teacher_id, student_id, subject_id))  # type: ignore[attr-defined]
        return self._cache[key]


class _Papers:
    def __init__(self, papers: tuple[object, ...]) -> None:
        self._papers = papers

    def list_papers(self) -> tuple[object, ...]:
        return self._papers


class _Items:
    def __init__(self, items: object, rows: dict[str, tuple[object, ...]]) -> None:
        self._items = items
        self._rows = rows

    def items_of(self, paper_id: str) -> tuple[object, ...]:
        if paper_id in self._rows:
            return self._rows[paper_id]
        return tuple(self._items.items_of(paper_id))  # type: ignore[attr-defined]


class _Decisions:
    def __init__(self, decisions: object, rows: dict[str, tuple[object, ...]]) -> None:
        self._decisions = decisions
        self._rows = rows

    def currents(self, paper_id: str) -> tuple[object, ...]:
        if paper_id in self._rows:
            return self._rows[paper_id]
        return tuple(self._decisions.currents(paper_id))  # type: ignore[attr-defined]


class _Intake:
    def __init__(self, intake: object | None, rows: dict[str, tuple[object, ...]]) -> None:
        self._intake = intake
        self._rows = rows

    def currents(self, paper_id: str) -> tuple[object, ...]:
        if paper_id in self._rows:
            return self._rows[paper_id]
        if self._intake is None:
            return ()
        return tuple(self._intake.currents(paper_id))  # type: ignore[attr-defined]


class _Snapshots:
    def __init__(self, catalog: object, rows: dict[str, object | None]) -> None:
        self._catalog = catalog
        self._rows = rows

    def read_snapshot(self, question_version_id: str) -> object | None:
        if question_version_id in self._rows:
            return self._rows[question_version_id]
        found = self._catalog.read_snapshot(question_version_id)  # type: ignore[attr-defined]
        self._rows[question_version_id] = found
        return found

    def list_snapshots(self) -> tuple[object, ...]:
        return tuple(self._catalog.list_snapshots())  # type: ignore[attr-defined]


class _Lessons:
    def __init__(self, books: object, rows: dict[str, tuple[object, ...]]) -> None:
        self._books = books
        self._rows = rows

    def lessons_of(self, book_id: str) -> tuple[object, ...]:
        if book_id in self._rows:
            return self._rows[book_id]
        found = tuple(self._books.lessons_of(book_id))  # type: ignore[attr-defined]
        self._rows[book_id] = found
        return found
