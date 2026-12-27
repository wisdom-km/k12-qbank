"""Fold one saved teacher conclusion into the mistake center."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from backend.kernel.logger import Logger
from backend.kernel.result import StoreFault
from backend.practice.application.mistake_commit import audit_write, clock_now, commit_step, new_event_id, new_mistake_id
from backend.practice.domain.mistake import MistakeRecord, Step, plan_bound, plan_source, plan_withdraw

_TRIES = 3


@dataclass(frozen=True)
class Fold:
    """One mistake change that was saved together with a conclusion. The audit line waits for the commit."""

    action: str
    mistake_id: str
    paper_id: str
    decision_id: str


def fold_decision(
    mistakes: object,
    paper: object,
    items: Iterable[object],
    decision: object,
    actor_id: str,
    *,
    was_wrong: bool = False,
) -> Fold | None:
    """Move the mistake that belongs to this conclusion. Call it inside the transaction that saves the conclusion."""
    if str(getattr(decision, "voided_at", "") or ""):
        return None
    for _ in range(_TRIES):
        base, step = _plan(mistakes, paper, items, decision, actor_id, was_wrong)
        if step is None:
            return None
        saved = commit_step(mistakes, step, new_event_id(), _when(decision), base)
        if saved is not None:
            return Fold(step.event_type, saved.mistake_id, _text(decision, "paper_id"), _text(decision, "decision_id"))
    raise StoreFault("mistake_busy")


def _plan(
    mistakes: object, paper: object, items: Iterable[object], decision: object, actor_id: str, was_wrong: bool
) -> tuple[MistakeRecord | None, Step | None]:
    paper_id = _text(decision, "paper_id")
    order_no = int(getattr(decision, "order_no", 0) or 0)
    version_id = _question_version(items, paper, order_no)
    now = _when(decision)
    bound = mistakes.find_by_verification(paper_id, order_no)  # type: ignore[attr-defined]
    kind = "verification"
    if bound is None:
        bound = mistakes.find_by_correction(paper_id, order_no)  # type: ignore[attr-defined]
        kind = "correction"
    if bound is not None:
        return bound, plan_bound(bound, kind, decision, version_id, actor_id, now, was_wrong=was_wrong)
    existing = mistakes.get_by_source(paper_id, order_no)  # type: ignore[attr-defined]
    return existing, plan_source(
        existing,
        mistake_id=new_mistake_id(),
        student_id=_text(paper, "student_id"),
        subject_id=_text(paper, "subject_id"),
        paper_id=paper_id,
        order_no=order_no,
        question_version_id=version_id,
        decision=decision,
        actor_id=actor_id,
        now=now,
    )


def release_paper(mistakes: object, paper_id: str, actor_id: str) -> list[Fold]:
    """A deleted correction or verification paper must not leave its mistake waiting for an answer that never comes."""
    folds: list[Fold] = []
    for _ in range(_TRIES):
        rows = mistakes.linked_to(paper_id)  # type: ignore[attr-defined]
        if not rows:
            return folds
        for row in rows:
            issued = [
                event
                for event in mistakes.events(row.mistake_id)  # type: ignore[attr-defined]
                if event.event_type == "verification_issued" and event.paper_id == paper_id
            ]
            now = clock_now()
            step = plan_withdraw(row, paper_id, issued[0].from_status if issued else "", actor_id, now)
            if step is not None and commit_step(mistakes, step, new_event_id(), now, row) is not None:
                folds.append(Fold(step.event_type, row.mistake_id, paper_id, ""))
    return folds


def audit_folds(logger: Logger, request_id: str, started: float, actor_id: str, folds: Iterable[Fold]) -> None:
    for fold in folds:
        audit_write(logger, request_id, started, actor_id, fold.action, fold.mistake_id, fold.paper_id, fold.decision_id)


def already_folded(mistakes: object, decision: object) -> bool:
    """Conclusions saved before N02 could lose their mistake change. The teacher's retry finishes it once."""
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


def _question_version(items: Iterable[object], paper: object, order_no: int) -> str:
    for row in items:
        if int(row.order_no) == order_no:  # type: ignore[attr-defined]
            return str(row.question_version_id)  # type: ignore[attr-defined]
    return _text(paper, "question_version_id")


def _when(decision: object) -> str:
    return _text(decision, "decided_at") or clock_now()


def _text(row: object, name: str) -> str:
    return str(getattr(row, name, "") or "")
