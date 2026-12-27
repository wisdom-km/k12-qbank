"""Which questions a group of students got wrong. Reads confirmed verdicts only."""

from __future__ import annotations


def common_mistakes(
    practice: object,
    decisions: object,
    items: object,
    student_ids: set[str],
    subject_id: str,
) -> tuple[list[dict[str, object]], int]:
    wrong, pending = wrong_students(practice, decisions, items, student_ids, subject_id)
    common: list[dict[str, object]] = [
        {"question_version_id": question_id, "student_count": len(found)}
        for question_id, found in sorted(wrong.items())
    ]
    return common, pending


def wrong_students(
    practice: object,
    decisions: object,
    items: object,
    student_ids: set[str],
    subject_id: str,
) -> tuple[dict[str, set[str]], int]:
    """Question version to the students who missed it, plus how many verdicts still wait for a recheck."""
    papers = _class_papers(practice, student_ids, subject_id)
    paper_ids = [str(paper.paper_id) for paper in papers]
    students = {str(paper.paper_id): str(paper.student_id) for paper in papers}
    versions = _question_by_order(items, paper_ids)
    decided = _grouped(decisions, ("currents_for_papers", "currents_of_many"), "currents", paper_ids)
    wrong: dict[str, set[str]] = {}
    pending = 0
    for paper_id in paper_ids:
        for decision in decided.get(paper_id, ()):
            if bool(getattr(decision, "needs_recheck", False)):
                pending += 1
                continue
            if str(getattr(decision, "verdict", "") or "") not in {"incorrect", "partial", "blank"}:
                continue
            question_id = versions.get((paper_id, int(getattr(decision, "order_no", 0) or 0)), "")
            if question_id:
                wrong.setdefault(question_id, set()).add(students[paper_id])
    return wrong, pending


def _class_papers(practice: object, student_ids: set[str], subject_id: str) -> tuple[object, ...]:
    batch = getattr(practice, "list_papers_for_students", None)
    if batch is not None:
        rows = tuple(batch(sorted(student_ids)))
    else:
        rows = tuple(practice.list_papers())  # type: ignore[attr-defined]
    return tuple(
        paper
        for paper in rows
        if str(getattr(paper, "student_id", "") or "") in student_ids
        and str(getattr(paper, "subject_id", "") or "") == subject_id
    )


def _question_by_order(items: object, paper_ids: list[str]) -> dict[tuple[str, int], str]:
    found = _grouped(items, ("items_for_papers", "items_of_many"), "items_of", paper_ids)
    versions: dict[tuple[str, int], str] = {}
    for paper_id, rows in found.items():
        for item in rows:
            question_id = str(getattr(item, "question_version_id", "") or "").strip()
            if question_id:
                versions[(paper_id, int(getattr(item, "order_no", 0) or 0))] = question_id
    return versions


def _grouped(
    store: object,
    batch_names: tuple[str, ...],
    one_name: str,
    paper_ids: list[str],
) -> dict[str, tuple[object, ...]]:
    if store is None or not paper_ids:
        return {}
    batch = None
    for name in batch_names:
        batch = getattr(store, name, None)
        if batch is not None:
            break
    if batch is not None:
        found = dict(batch(paper_ids))
        return {paper_id: tuple(found.get(paper_id, ())) for paper_id in paper_ids}
    one = getattr(store, one_name, None)
    if one is None:
        return {paper_id: () for paper_id in paper_ids}
    return {paper_id: tuple(one(paper_id)) for paper_id in paper_ids}
