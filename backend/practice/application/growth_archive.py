"""Longitudinal report. One term stays one archive. All terms share one timeline."""

from __future__ import annotations

from backend.kernel.result import Err, Ok
from backend.practice.application.learning_report import effective_term_key, read_learning_report

_WRONG = frozenset({"incorrect", "partial", "blank"})
_COUNTED = frozenset({"correct", "incorrect", "partial", "blank"})


def read_growth_report(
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
    scope: str,
    term_key: str,
    knowledge_points: object | None,
    knowledge_tagger: object | None,
    term_of_date: object | None = None,
) -> Ok[dict[str, object]] | Err:
    chosen = scope.strip() or "term"
    if chosen not in {"term", "all"}:
        return Err("validation_failed", "validation_failed")
    active = term_key.strip()
    filtered: str | None = None if chosen == "all" else active
    found = read_learning_report(
        actor,
        student_id,
        subject_id,
        auth,
        practice,
        catalog,
        students=students,
        grants=grants,
        items=items,
        decisions=decisions,
        books=books,
        reports=reports,
        term_key=filtered,
        term_of_date=term_of_date,
    )
    if isinstance(found, Err):
        return found
    body = dict(found.value)
    papers = _papers(practice, student_id, subject_id)
    body["scope"] = chosen
    body["term_key"] = "" if chosen == "all" else active
    body["available_terms"] = _available(student_id, subject_id, reports, papers, active, term_of_date)
    body["weak_points"] = []
    body["prerequisites"] = []
    if chosen == "all":
        review = _review_of(reports, student_id, subject_id, active)
        if review is not None:
            body["review"] = review
        body["weak_points"] = _weak_points(papers, items, decisions, knowledge_points, knowledge_tagger)
        body["prerequisites"] = _prerequisites(papers, items, decisions, knowledge_points, knowledge_tagger)
    return Ok(body)


def term_label(term_key: str) -> str:
    if term_key.endswith("-spring") and len(term_key) >= 11 and term_key[:4].isdigit():
        year = int(term_key[:4])
        return f"{year - 1}-{year} 下"
    if term_key.endswith("-fall") and len(term_key) >= 9 and term_key[:4].isdigit():
        year = int(term_key[:4])
        return f"{year}-{year + 1} 上"
    if term_key == "":
        return "未分学期"
    return term_key


def _papers(practice: object, student_id: str, subject_id: str) -> tuple[object, ...]:
    listed = getattr(practice, "list_papers", None)
    if listed is None:
        return ()
    rows = [
        paper
        for paper in listed()
        if str(getattr(paper, "student_id", "")) == student_id and str(getattr(paper, "subject_id", "")) == subject_id
    ]
    rows.sort(key=lambda paper: (str(getattr(paper, "issued_on", "") or ""), str(getattr(paper, "paper_id", ""))))
    return tuple(rows)


def _available(student_id: str, subject_id: str, reports: object, papers: tuple[object, ...], active: str, term_of_date: object | None = None) -> list[dict[str, str]]:
    keys: list[str] = []

    def add(value: object) -> None:
        text = str(value or "")
        if text not in keys:
            keys.append(text)

    for row in reports.scores_of(student_id, subject_id):  # type: ignore[attr-defined]
        add(effective_term_key(row.term_key, row.taken_on, term_of_date))
    listed = getattr(reports, "reviews_for", None)
    if listed is not None:
        for row in listed(student_id, subject_id):
            add(row.term_key)
    for paper in papers:
        add(effective_term_key(getattr(paper, "term_key", ""), getattr(paper, "issued_on", ""), term_of_date))
    if active and active not in keys:
        keys.append(active)
    keys.sort()
    return [{"term_key": key, "label": term_label(key)} for key in keys]


def _review_of(reports: object, student_id: str, subject_id: str, term_key: str) -> dict[str, object] | None:
    stored = reports.review_of(student_id, subject_id, term_key)  # type: ignore[attr-defined]
    if stored is None:
        return None
    return {
        "teacher_rating": stored.teacher_rating,
        "strengths": stored.strengths,
        "weaknesses": stored.weaknesses,
        "suggestions": stored.suggestions,
        "updated_at": stored.updated_at.isoformat(),
        "term_key": stored.term_key,
    }


def _weak_points(
    papers: tuple[object, ...],
    items: object,
    decisions: object,
    points: object | None,
    tagger: object | None,
) -> list[dict[str, object]]:
    if points is None or tagger is None:
        return []
    counts: dict[str, int] = {}
    for version in _wrong_versions(papers[-8:], items, decisions):
        for link in tagger.points_on(version):  # type: ignore[attr-defined]
            counts[link.knowledge_point_id] = counts.get(link.knowledge_point_id, 0) + 1
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    chosen = [point_id for point_id, count in ranked if count >= 2] or [point_id for point_id, _count in ranked[:1]]
    rows = []
    for point_id in chosen:
        point = points.by_id(point_id)  # type: ignore[attr-defined]
        if point is None:
            continue
        rows.append(
            {
                "point_id": point_id,
                "name": point.display_name,
                "grade_band": point.grade_band,
                "misses": counts.get(point_id, 0),
            }
        )
    return rows


def _prerequisites(
    papers: tuple[object, ...],
    items: object,
    decisions: object,
    points: object | None,
    tagger: object | None,
) -> list[dict[str, object]]:
    if points is None or tagger is None:
        return []
    suggestions = []
    seen: set[tuple[str, str]] = set()
    for version in _wrong_versions(papers[-8:], items, decisions):
        for link in tagger.points_on(version):  # type: ignore[attr-defined]
            point = points.by_id(link.knowledge_point_id)  # type: ignore[attr-defined]
            if point is None:
                continue
            for prior_id in point.prerequisite_ids:
                key = (point.knowledge_point_id, prior_id)
                if key in seen:
                    continue
                seen.add(key)
                prior = points.by_id(prior_id)  # type: ignore[attr-defined]
                versions = tagger.versions_for_point(prior_id)  # type: ignore[attr-defined]
                mastery, wrong = _mastery(papers, items, decisions, set(versions))
                name = prior_id if prior is None else prior.display_name
                suggestions.append(
                    {
                        "point_id": point.knowledge_point_id,
                        "point_name": point.display_name,
                        "prerequisite_id": prior_id,
                        "prerequisite_name": name,
                        "mastery": mastery,
                        "wrong_question_ids": wrong,
                        "hint": f"近期「{point.display_name}」失分。前置「{name}」历史掌握率 {mastery}%。建议先补基础再练。",
                    }
                )
    return suggestions


def _wrong_versions(papers: tuple[object, ...], items: object, decisions: object) -> list[str]:
    found: list[str] = []
    for paper in papers:
        for version, verdict in _pairs(paper, items, decisions):
            if verdict in _WRONG and version not in found:
                found.append(version)
    return found


def _mastery(
    papers: tuple[object, ...],
    items: object,
    decisions: object,
    versions: set[str],
) -> tuple[float, list[str]]:
    seen = 0
    correct = 0
    wrong: list[str] = []
    for paper in papers:
        for version, verdict in _pairs(paper, items, decisions):
            if version not in versions or verdict not in _COUNTED:
                continue
            seen += 1
            if verdict == "correct":
                correct += 1
            elif version not in wrong:
                wrong.append(version)
    if seen <= 0:
        return 0.0, wrong
    return round(correct / seen * 100, 1), wrong


def _pairs(paper: object, items: object, decisions: object) -> list[tuple[str, str]]:
    current = {
        row.order_no: str(row.verdict)
        for row in decisions.currents(paper.paper_id)  # type: ignore[attr-defined]
    }
    listed = items.items_of(paper.paper_id) if items is not None else ()  # type: ignore[attr-defined]
    pairs: list[tuple[str, str]] = []
    if listed:
        for item in listed:
            pairs.append((str(item.question_version_id), current.get(item.order_no, "")))
        return pairs
    version = str(getattr(paper, "question_version_id", "") or "")
    if version:
        pairs.append((version, current.get(1, "")))
    return pairs
