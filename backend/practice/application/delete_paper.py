"""Delete one empty paper. A received page or a saved grade stays."""

from __future__ import annotations

import time
from typing import Protocol

from backend.kernel.logger import Logger
from backend.kernel.result import Err, Ok
from backend.kernel.use_log import emit, read_store
from backend.practice.application.mistake_sync import audit_folds, release_paper
from backend.practice.application.ports import Authorizer, PracticeItems, PracticeStore

_MODULE = "practice.delete"
_IN_USE = "已收卷或已有批改记录的卷不能删除"


class _Intake(Protocol):
    def currents(self, paper_id: str) -> tuple[object, ...]:
        """Current received pages for this paper."""

    def history(self, paper_id: str) -> tuple[object, ...]:
        """Every received page, including ones that were replaced."""


class _Decisions(Protocol):
    def history(self, paper_id: str) -> tuple[object, ...]:
        """Every teacher conclusion for this paper, including voided rows."""


def delete_unused_paper(
    actor: str,
    paper_id: str,
    auth: Authorizer,
    store: PracticeStore,
    items: PracticeItems,
    intake: _Intake,
    decisions: _Decisions,
    logger: Logger,
    request_id: str,
    mistakes: object | None = None,
) -> Ok[dict[str, object]] | Err:
    paper = store.get_paper(paper_id)
    if paper is None:
        return Err("not_found", "not_found")
    if paper.teacher_id != actor or not auth.allow(actor, paper.student_id, paper.subject_id):
        return Err("unauthorized", "unauthorized")
    if _busy(paper_id, store, intake, decisions):
        return Err("paper_in_use", _IN_USE)
    started = time.perf_counter()
    removed = read_store(lambda: store.remove_unused(paper_id), logger, request_id, _MODULE, started)
    if isinstance(removed, Err):
        return _stored(removed)
    cleared = read_store(lambda: items.set_items(paper_id, ()), logger, request_id, _MODULE, started)
    if isinstance(cleared, Err):
        return cleared
    if mistakes is not None:
        released = read_store(lambda: release_paper(mistakes, paper_id, actor), logger, request_id, _MODULE, started)
        if isinstance(released, Err):
            return released
        audit_folds(logger, request_id, started, actor, released.value)
    emit(
        logger,
        level="INFO",
        event="paper_deleted",
        request_id=request_id,
        module=_MODULE,
        outcome=paper_id,
        started=started,
        actor_user_id=actor,
        target_kind="paper",
        target_id=paper_id,
        audit=True,
        detail=paper_id,
        action="paper_deleted",
    )
    return Ok({"paper_id": paper_id, "deleted": True})


def _busy(paper_id: str, store: PracticeStore, intake: _Intake, decisions: _Decisions) -> bool:
    if intake.currents(paper_id) or intake.history(paper_id):
        return True
    if decisions.history(paper_id):
        return True
    return any(row.paper_id == paper_id for row in store.list_confirmations())


def _stored(removed: Err) -> Err:
    if removed.code == "paper_in_use":
        return Err("paper_in_use", _IN_USE)
    if removed.code == "paper_not_found":
        return Err("not_found", "not_found")
    return removed
