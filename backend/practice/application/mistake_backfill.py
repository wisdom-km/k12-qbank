"""Give wrong conclusions saved before the mistake center existed their mistake. Safe to run at every start."""

from __future__ import annotations

from backend.practice.application.mistake_commit import clock_now, commit_step, new_event_id, new_mistake_id
from backend.practice.domain.mistake import admits, plan_source


def backfill_mistakes(mistakes: object, decisions: object, practice: object, items: object, intake: object) -> int:
    """Return how many were added. The teacher who judged the answer stays the actor."""
    wrong = [row for row in decisions.all_current() if admits(str(row.verdict), bool(row.needs_recheck))]  # type: ignore[attr-defined]
    if not wrong:
        return 0
    known: set[tuple[str, int]] = set()
    for row in mistakes.records_of(None):  # type: ignore[attr-defined]
        known.add((row.source_paper_id, row.source_order_no))
        known.add((row.correction_paper_id, row.correction_order_no))
        known.add((row.verification_paper_id, row.verification_order_no))
    added = 0
    for decision in wrong:
        key = (str(decision.paper_id), int(decision.order_no))
        if key in known:
            continue
        paper = practice.get_paper(key[0])  # type: ignore[attr-defined]
        item = next((row for row in items.items_of(key[0]) if int(row.order_no) == key[1]), None)  # type: ignore[attr-defined]
        if paper is None or item is None or intake.current(key[0], int(item.page_no)) is None:  # type: ignore[attr-defined]
            continue
        now = str(decision.decided_at or "") or clock_now()
        step = plan_source(
            None,
            mistake_id=new_mistake_id(),
            student_id=str(paper.student_id),
            subject_id=str(paper.subject_id),
            paper_id=key[0],
            order_no=key[1],
            question_version_id=str(item.question_version_id),
            decision=decision,
            actor_id=str(decision.decided_by),
            now=now,
        )
        if step is not None and commit_step(mistakes, step, new_event_id(), now) is not None:
            added += 1
    return added
