"""Papers that still wait for a grade follow the student to the next teacher."""

from __future__ import annotations

import json
import time
from collections.abc import Sequence

from backend.kernel.logger import Logger
from backend.kernel.use_log import emit

_MODULE = "practice.reassign"


def open_papers(
    practice: object,
    items: object,
    decisions: object,
    *,
    teacher_id: str,
    subject_id: str,
    student_ids: Sequence[str],
) -> tuple[str, ...]:
    """This teacher's papers with at least one question that has no settled conclusion. Finished papers stay."""
    mine = [
        str(paper.paper_id)
        for paper in practice.list_papers_for_students(list(student_ids))  # type: ignore[attr-defined]
        if paper.teacher_id == teacher_id and paper.subject_id == subject_id
    ]
    if not mine:
        return ()
    questions = items.items_of_many(mine)  # type: ignore[attr-defined]
    current = decisions.currents_of_many(mine)  # type: ignore[attr-defined]
    waiting = []
    for paper_id in mine:
        settled = {int(row.order_no) for row in current.get(paper_id, ()) if not row.needs_recheck}
        asked = {int(row.order_no) for row in questions.get(paper_id, ())}
        if not asked or asked - settled:
            waiting.append(paper_id)
    return tuple(sorted(waiting))


def move_papers(
    practice: object,
    paper_ids: Sequence[str],
    *,
    from_teacher_id: str,
    to_teacher_id: str,
    actor_id: str,
    actor_role: str,
    logger: Logger,
    request_id: str,
) -> int:
    started = time.perf_counter()
    if not paper_ids:
        return 0
    moved = practice.reassign(paper_ids, from_teacher_id, to_teacher_id)  # type: ignore[attr-defined]
    emit(
        logger,
        level="INFO",
        event="papers_reassigned",
        request_id=request_id,
        module=_MODULE,
        outcome="ok",
        started=started,
        actor_user_id=actor_id,
        actor_role=actor_role,
        target_kind="teacher",
        target_id=to_teacher_id,
        audit=True,
        detail=json.dumps(
            {"from_teacher_id": from_teacher_id, "to_teacher_id": to_teacher_id, "paper_ids": list(moved)},
            ensure_ascii=True,
            separators=(",", ":"),
        ),
        action="papers_reassigned",
    )
    return len(moved)
