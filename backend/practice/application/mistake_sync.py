"""Fold one saved teacher conclusion into the mistake center."""

from __future__ import annotations

import time

from backend.kernel.logger import Logger
from backend.practice.application.mistake_commit import audit_write, clock_now, commit_step, new_event_id, new_mistake_id
from backend.practice.domain.mistake import plan_bound, plan_source


def sync_written_decision(
    mistakes: object,
    store: object,
    items: object,
    decision: object,
    actor_id: str,
    logger: Logger,
    request_id: str,
) -> None:
    """Call once per decision. A retry asks already_folded first."""
    if str(getattr(decision, "voided_at", "") or ""):
        return
    started = time.perf_counter()
    paper_id = str(getattr(decision, "paper_id", "") or "")
    order_no = int(getattr(decision, "order_no", 0) or 0)
    paper = store.get_paper(paper_id)  # type: ignore[attr-defined]
    if paper is None:
        return
    question_version_id = _question_version(items, paper, paper_id, order_no)
    now = str(getattr(decision, "decided_at", "") or "") or clock_now()
    verification = mistakes.find_by_verification(paper_id, order_no)  # type: ignore[attr-defined]
    correction = None if verification is not None else mistakes.find_by_correction(paper_id, order_no)  # type: ignore[attr-defined]
    if verification is not None:
        step = plan_bound(verification, "verification", decision, question_version_id, actor_id, now)
    elif correction is not None:
        step = plan_bound(correction, "correction", decision, question_version_id, actor_id, now)
    else:
        existing = mistakes.get_by_source(paper_id, order_no)  # type: ignore[attr-defined]
        step = plan_source(
            existing,
            mistake_id=new_mistake_id(),
            student_id=str(paper.student_id),
            subject_id=str(paper.subject_id),
            paper_id=paper_id,
            order_no=order_no,
            question_version_id=question_version_id,
            decision=decision,
            actor_id=actor_id,
            now=now,
        )
    if step is None:
        return
    saved = commit_step(mistakes, step, new_event_id(), now)
    if saved is None:
        return
    audit_write(
        logger,
        request_id,
        started,
        actor_id,
        step.event_type,
        saved.mistake_id,
        paper_id,
        str(getattr(decision, "decision_id", "") or ""),
    )


def already_folded(mistakes: object, decision: object) -> bool:
    """The conclusion commits first. When the mistake write then failed, the teacher's retry must finish it."""
    paper_id = str(getattr(decision, "paper_id", "") or "")
    order_no = int(getattr(decision, "order_no", 0) or 0)
    decision_id = str(getattr(decision, "decision_id", "") or "")
    record = (
        mistakes.find_by_verification(paper_id, order_no)  # type: ignore[attr-defined]
        or mistakes.find_by_correction(paper_id, order_no)  # type: ignore[attr-defined]
        or mistakes.get_by_source(paper_id, order_no)  # type: ignore[attr-defined]
    )
    if record is None:
        return False
    if record.source_decision_id == decision_id:
        return True
    return any(row.decision_id == decision_id for row in mistakes.events(record.mistake_id))  # type: ignore[attr-defined]


def _question_version(items: object, paper: object, paper_id: str, order_no: int) -> str:
    for row in items.items_of(paper_id):  # type: ignore[attr-defined]
        if int(row.order_no) == order_no:
            return str(row.question_version_id)
    return str(getattr(paper, "question_version_id", "") or "")
