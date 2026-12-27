"""From confirmed mistakes to one practice sheet per student. Reads and plans. Stores nothing.

Only three kinds of question go on a sheet: the wrong question again, a new question that checks a
corrected mistake, and plain practice. A question the student has already met is never called new.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from backend.catalog.api import issuable_snapshot
from backend.kernel.result import Err
from backend.practice.application.class_mistakes import _class_papers, _question_by_order
from backend.practice.application.lesson_draft import DraftPoint, DraftQuestion, spread, teaching_order

MAX_POINTS = 12
MAX_ITEMS = 30
MAX_PER_POINT = 5
_LEVELS = ("basic", "medium", "hard")
REDO = frozenset({"pending_correction", "reopened", "needs_consolidation"})
CHECK = frozenset({"corrected", "interval_review"})


@dataclass(frozen=True)
class OpenMistake:
    """need is redo, verify, or wait. wait means its paper is out and not marked yet."""

    mistake_id: str
    student_id: str
    question_version_id: str
    point_ids: tuple[str, ...]
    need: str


def open_mistakes(
    mistakes: object,
    decisions: object,
    tagger: object | None,
    known: Iterable[str],
    students: Sequence[str],
    subject_id: str,
) -> tuple[list[OpenMistake], dict[str, int]]:
    """Mistakes the student has not got over yet, and how many per student still wait for a recheck."""
    if not students:
        return [], {}
    rows = [
        row
        for row in mistakes.records_of(list(students), subject_id)  # type: ignore[attr-defined]
        if row.lifecycle_status in REDO | CHECK
        or (row.lifecycle_status == "pending_verification" and not row.verification_confirmed_at)
    ]
    papers = {row.source_paper_id for row in rows}
    papers |= {paper for row in rows for paper in (row.correction_paper_id, row.verification_paper_id) if paper}
    current = decisions.currents_of_many(sorted(papers)) if papers else {}  # type: ignore[attr-defined]
    judged = {(paper_id, int(one.order_no)): bool(one.needs_recheck) for paper_id, found in current.items() for one in found}
    versions = sorted({row.source_question_version_id for row in rows})
    links = {} if tagger is None or not versions else tagger.points_on_many(versions)  # type: ignore[attr-defined]
    usable = set(known)
    kept: list[OpenMistake] = []
    recheck: dict[str, int] = {}
    for row in rows:
        if judged.get((row.source_paper_id, int(row.source_order_no)), False):
            recheck[row.student_id] = recheck.get(row.student_id, 0) + 1
            continue
        named = [str(link.knowledge_point_id) for link in links.get(row.source_question_version_id, ())]
        points = tuple(item for item in dict.fromkeys([*named, row.attributed_point_id]) if item in usable)
        kept.append(OpenMistake(row.mistake_id, row.student_id, row.source_question_version_id, points, _need(row, judged)))
    return kept, recheck


def _need(row: object, judged: Mapping[tuple[str, int], bool]) -> str:
    status = row.lifecycle_status  # type: ignore[attr-defined]
    if status == "pending_verification":
        return "wait"
    if status in CHECK:
        return "verify"
    paper = row.correction_paper_id  # type: ignore[attr-defined]
    return "wait" if paper and (paper, int(row.correction_order_no)) not in judged else "redo"  # type: ignore[attr-defined]


def weak_rows(
    found: Sequence[OpenMistake], recheck: Mapping[str, int], points: Mapping[str, DraftPoint]
) -> dict[str, object]:
    """One row per student, and one per point across them. Most mistakes first."""
    students: list[dict[str, object]] = []
    across: dict[str, set[str]] = {}
    for student_id in sorted({row.student_id for row in found} | set(recheck)):
        mine = [row for row in found if row.student_id == student_id]
        counts: dict[str, int] = {}
        for row in mine:
            for point_id in row.point_ids:
                counts[point_id] = counts.get(point_id, 0) + 1
                across.setdefault(point_id, set()).add(student_id)
        ranked = sorted(counts, key=lambda item: (-counts[item], points[item].name))
        students.append(
            {
                "student_id": student_id,
                "mistake_count": len(mine),
                "points": [{"point_id": item, "name": points[item].name, "wrong_count": counts[item]} for item in ranked],
                "unlabeled_count": sum(1 for row in mine if not row.point_ids),
                "waiting_count": sum(1 for row in mine if row.need == "wait"),
                "recheck_count": recheck.get(student_id, 0),
            }
        )
    ranked = sorted(across, key=lambda item: (-len(across[item]), points[item].name))
    return {
        "students": students,
        "points": [{"point_id": item, "name": points[item].name, "student_count": len(across[item])} for item in ranked],
    }


def sheet_questions(
    approvals: object, publications: object, tagger: object | None, subject_id: str, wanted: set[str], extra: set[str]
) -> dict[str, DraftQuestion]:
    """Published questions on the wanted points, plus the wrong questions themselves."""
    if tagger is None:
        return {}
    rows = [row for row in approvals.list_snapshots() if row.subject_id == subject_id]  # type: ignore[attr-defined]
    links = tagger.points_on_many([row.question_version_id for row in rows])  # type: ignore[attr-defined]
    found: dict[str, DraftQuestion] = {}
    for row in rows:
        version = row.question_version_id
        points = tuple(str(link.knowledge_point_id) for link in links.get(version, ()))
        if version not in extra and not wanted & set(points):
            continue
        ready = issuable_snapshot(row)
        if isinstance(ready, Err) or not ready.item_order:
            continue
        if publications.active_of(ready.question_version_id, ready.answer_version_id) is None:  # type: ignore[attr-defined]
            continue
        found[version] = DraftQuestion(version, row.stem, row.difficulty, points)
    return found


def met_questions(practice: object, items: object, students: Sequence[str], subject_id: str) -> dict[str, set[str]]:
    """Every question already given to each student, marked or not."""
    papers = _class_papers(practice, set(students), subject_id)
    owner = {str(paper.paper_id): str(paper.student_id) for paper in papers}  # type: ignore[attr-defined]
    met: dict[str, set[str]] = {student_id: set() for student_id in students}
    for (paper_id, _order), version in _question_by_order(items, list(owner)).items():
        met[owner[paper_id]].add(version)
    for paper in papers:
        met[str(paper.student_id)].add(str(paper.question_version_id))  # type: ignore[attr-defined]
    return met


def plan_sheet(
    chosen: Sequence[str],
    points: Mapping[str, DraftPoint],
    mine: Sequence[OpenMistake],
    questions: Mapping[str, DraftQuestion],
    met: set[str],
    per_point: int,
    include_redo: bool,
    only: frozenset[str] = frozenset(),
) -> dict[str, object]:
    """Prerequisites first. For each point the wrong questions again, then new ones from easy to hard.

    only names the mistakes the teacher ticked. Empty means every open mistake on the chosen points.
    """
    order = teaching_order(chosen, points, list(chosen))
    weak = {point_id for row in mine for point_id in row.point_ids}
    mine = [row for row in mine if not only or row.mistake_id in only]
    levels = {level: index for index, level in enumerate(_LEVELS)}
    ranked = sorted(questions.values(), key=lambda row: (levels.get(row.difficulty, 3), row.question_version_id))
    fresh = [row for row in ranked if row.question_version_id not in met]
    used: set[str] = set()
    items: list[dict[str, object]] = []
    gaps: list[dict[str, object]] = []
    checked: set[str] = set()
    withdrawn = 0
    trimmed = False

    def add(row: DraftQuestion, kind: str, point_id: str, mistake_id: str = "", prerequisite_of: str = "") -> bool:
        nonlocal trimmed
        if len(items) >= MAX_ITEMS:
            trimmed = True
            return False
        used.add(row.question_version_id)
        items.append(
            {
                "question_version_id": row.question_version_id,
                "kind": kind,
                "mistake_id": mistake_id,
                "point_id": point_id,
                "point_name": points[point_id].name if point_id else "",
                "prerequisite_of": prerequisite_of,
                "stem": row.stem,
                "difficulty": row.difficulty,
            }
        )
        return True

    for point_id in order:
        here = [row for row in mine if point_id in row.point_ids and row.mistake_id not in checked]
        for row in here if include_redo else ():
            if row.need != "redo" or row.question_version_id in used:
                continue
            question = questions.get(row.question_version_id)
            checked.add(row.mistake_id)
            if question is None:
                withdrawn += 1
            else:
                add(question, "redo", point_id, row.mistake_id)
        own = [row for row in fresh if point_id in row.point_ids and row.question_version_id not in used]
        waiting = [row for row in here if row.need == "verify"]
        picked = spread(own, per_point)
        for question in picked:
            target = waiting.pop(0) if waiting else None
            if add(question, "verify" if target else "practice", point_id, target.mistake_id if target else "") and target:
                checked.add(target.mistake_id)
        missing = per_point - len(picked)
        if missing <= 0:
            continue
        have = {row.difficulty for row in own}
        gaps.append(
            {
                "point_id": point_id,
                "name": points[point_id].name,
                "missing_count": missing,
                # Without a difficulty label nobody can say which level is short.
                "lacks": [] if "" in have else [level for level in _LEVELS[: min(per_point, 3)] if level not in have],
            }
        )
        for need in points[point_id].prerequisite_ids:
            if need not in points or need in order:
                continue
            spare = [row for row in fresh if need in row.point_ids and row.question_version_id not in used]
            for question in spread(spare, missing):
                add(question, "practice", need, prerequisite_of=points[point_id].name)
                missing -= 1
    for row in mine if only and include_redo else ():
        if row.point_ids or row.need != "redo" or row.question_version_id in used:
            continue
        question = questions.get(row.question_version_id)
        if question is None:
            withdrawn += 1
        else:
            add(question, "redo", "", row.mistake_id)
    return {
        "point_ids": list(order),
        "items": items,
        "gaps": gaps,
        "trimmed": trimmed,
        "withdrawn_count": withdrawn,
        "waiting_count": sum(1 for row in mine if row.need == "wait" and (only or set(row.point_ids) & set(order))),
        "prerequisites": [
            {"point_id": need, "name": points[need].name, "weak": need in weak}
            for need in dict.fromkeys(need for item in order for need in points[item].prerequisite_ids)
            if need in points and need not in order
        ],
    }
