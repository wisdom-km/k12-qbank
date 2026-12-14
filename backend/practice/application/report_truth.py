"""Paper completeness and ability evidence for one learning report.

Only a fully judged paper with no item waiting for recheck enters the formal trend.
A dimension without a teacher score and without its own question type stays empty.
"""

from __future__ import annotations

from backend.practice.application.analytics_dict import ABILITIES, TYPE_DIM
from backend.practice.application.student_history import (
    _MODULE_VERDICTS,
    _item_rows,
    _place,
    _report_papers,
)
from backend.practice.domain.report import ReportReview


def collect_papers(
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
) -> dict[str, object]:
    """Count judged items and split complete papers from unfinished ones."""
    from backend.practice.application.learning_report import effective_term_key

    papers = _report_papers(actor, student_id, subject, auth, practice)
    if term_key is not None:
        papers = tuple(
            paper
            for paper in papers
            if effective_term_key(getattr(paper, "term_key", ""), getattr(paper, "issued_on", ""), term_of_date) == term_key
        )
    points: list[dict[str, object]] = []
    incomplete: list[dict[str, object]] = []
    confirmed = correct = partial = incorrect = blank = 0
    complete_count = incomplete_count = recheck_count = 0
    by_type: dict[str, list[int]] = {}
    lessons: dict[str, list[int]] = {}
    for paper in papers:
        rows = _item_rows(items, paper, catalog)
        current = {row.order_no: row for row in decisions.currents(paper.paper_id)}  # type: ignore[attr-defined]
        total = len(rows)
        page_confirmed = page_correct = page_recheck = 0
        for item in rows:
            decision = current.get(item.order_no)
            if decision is not None and getattr(decision, "needs_recheck", False):
                page_recheck += 1
                continue
            verdict = "" if decision is None else str(decision.verdict)
            if verdict not in _MODULE_VERDICTS:
                continue
            snapshot = catalog.read_snapshot(item.question_version_id)  # type: ignore[attr-defined]
            kind = "" if snapshot is None else str(getattr(snapshot, "type", "") or "")
            _book, title = _place(snapshot, books)
            confirmed += 1
            page_confirmed += 1
            typed = by_type.setdefault(kind, [0, 0])
            typed[0] += 1
            lesson = lessons.setdefault(title, [0, 0])
            lesson[0] += 1
            if verdict == "correct":
                correct += 1
                page_correct += 1
                typed[1] += 1
                lesson[1] += 1
            elif verdict == "partial":
                partial += 1
            elif verdict == "blank":
                blank += 1
            else:
                incorrect += 1
        issued = str(getattr(paper, "issued_on", "") or "")
        title = "纸卷 " + (issued or str(paper.paper_id)[:8])
        complete = total > 0 and page_confirmed == total and page_recheck == 0
        if complete:
            complete_count += 1
            pct = round(page_correct / total * 100, 1)
            points.append(
                {
                    "id": str(paper.paper_id),
                    "title": title,
                    "date": issued,
                    "score": pct,
                    "max_score": 100.0,
                    "pct_score": pct,
                    "source": "paper",
                    "grade_snapshot": str(getattr(paper, "grade_snapshot", "") or ""),
                    "term_key": effective_term_key(getattr(paper, "term_key", ""), issued, term_of_date),
                }
            )
            continue
        if page_recheck > 0:
            recheck_count += 1
            status = "recheck"
        else:
            incomplete_count += 1
            status = "incomplete"
        incomplete.append(
            {
                "paper_id": str(paper.paper_id),
                "title": title,
                "date": issued,
                "confirmed_items": page_confirmed,
                "total_items": total,
                "recheck_items": page_recheck,
                "status": status,
            }
        )
    return {
        "trajectory": points,
        "incomplete_papers": incomplete,
        "confirmed": confirmed,
        "correct": correct,
        "partial": partial,
        "incorrect": incorrect,
        "blank": blank,
        "by_type": by_type,
        "lessons": lessons,
        "complete_paper_count": complete_count,
        "incomplete_paper_count": incomplete_count,
        "recheck_paper_count": recheck_count,
    }


def build_abilities(stored: ReportReview | None, by_type: dict[str, list[int]]) -> dict[str, object]:
    """Teacher scores stay put. Other axes use only their own question types."""
    saved = {} if stored is None else dict(stored.ability_scores)
    typed: dict[str, list[int]] = {key: [0, 0] for key, _label in ABILITIES}
    for kind, counts in by_type.items():
        dim = TYPE_DIM.get(kind)
        if dim is None:
            continue
        typed[dim][0] += int(counts[0])
        typed[dim][1] += int(counts[1])
    dimensions: list[dict[str, object]] = []
    for key, label in ABILITIES:
        if key in saved:
            dimensions.append(
                {
                    "key": key,
                    "label": label,
                    "score": int(saved[key]),
                    "sample_count": typed[key][0],
                    "source": "teacher",
                    "evidence_status": "teacher_rated",
                }
            )
            continue
        seen, hits = typed[key]
        if seen <= 0:
            dimensions.append(
                {
                    "key": key,
                    "label": label,
                    "score": None,
                    "sample_count": 0,
                    "source": "",
                    "evidence_status": "insufficient",
                }
            )
            continue
        dimensions.append(
            {
                "key": key,
                "label": label,
                "score": int(round(hits / seen * 100)),
                "sample_count": seen,
                "source": "item",
                "evidence_status": "item_evidence",
            }
        )
    rated = sum(1 for row in dimensions if row["score"] is not None)
    if any(row["evidence_status"] == "teacher_rated" for row in dimensions):
        source = "teacher"
    elif rated:
        source = "derived"
    else:
        source = "empty"
    return {
        "source": source,
        "ready_for_radar": rated == len(ABILITIES),
        "rated_count": rated,
        "dimensions": dimensions,
    }


