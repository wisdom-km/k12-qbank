"""Tie a printed sheet back to the mistakes it answers, so marking it moves them on."""

from __future__ import annotations

import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from backend.kernel.logger import Logger
from backend.kernel.result import Err
from backend.practice.application.consolidation import CHECK, REDO
from backend.practice.application.mistake_commit import audit_write, clock_now, commit_step, new_event_id
from backend.practice.application.mistake_query import _source_paused
from backend.practice.domain.mistake import plan_issue_correction, plan_issue_verification

_TRIES = 3
KINDS = frozenset({"redo", "verify", "practice"})


@dataclass(frozen=True)
class SheetItem:
    question_version_id: str
    kind: str = "practice"
    mistake_id: str = ""


def check_links(mistakes: object, subject_id: str, sheets: Mapping[str, Sequence[SheetItem]]) -> Err | None:
    """The page names the mistakes, so every name is checked against the student before a paper exists."""
    for student_id, items in sheets.items():
        named = [item.mistake_id for item in items if item.mistake_id]
        if len(named) != len(set(named)):
            return Err("validation_failed", "同一道错题在一张卷里出现了两次")
        for item in items:
            if item.kind not in KINDS or (item.kind == "practice") == bool(item.mistake_id):
                return Err("validation_failed", "题目用途不对，请重新预览")
            if not item.mistake_id:
                continue
            record = mistakes.get(item.mistake_id)  # type: ignore[attr-defined]
            if record is None or record.student_id != student_id or record.subject_id != subject_id:
                return Err("validation_failed", "错题和学生对不上，请重新预览")
            if (item.kind == "redo") != (item.question_version_id == record.source_question_version_id):
                return Err("validation_failed", "原题重做和新题验证不能混用，请重新预览")
    return None


def link_sheet(
    mistakes: object,
    decisions: object,
    paper_id: str,
    items: Sequence[SheetItem],
    actor_id: str,
    logger: Logger,
    request_id: str,
) -> int:
    """Safe to repeat: a mistake that already knows this paper is left alone. Returns how many could not be tied."""
    started = time.perf_counter()
    lost = 0
    for order_no, item in enumerate(items, start=1):
        if item.mistake_id and not _link(mistakes, decisions, paper_id, order_no, item, actor_id, logger, request_id, started):
            lost += 1
    return lost


def _link(
    mistakes: object,
    decisions: object,
    paper_id: str,
    order_no: int,
    item: SheetItem,
    actor_id: str,
    logger: Logger,
    request_id: str,
    started: float,
) -> bool:
    for _ in range(_TRIES):
        record = mistakes.get(item.mistake_id)  # type: ignore[attr-defined]
        if record is None:
            return False
        if any(event.paper_id == paper_id for event in mistakes.events(item.mistake_id)):  # type: ignore[attr-defined]
            return True
        if _source_paused(decisions, record) or not _still_open(decisions, record, item.kind):
            return False
        now = clock_now()
        if item.kind == "redo":
            step = plan_issue_correction(record, paper_id, order_no, actor_id, now)
        else:
            step = plan_issue_verification(record, paper_id, order_no, item.question_version_id, actor_id, now)
        if isinstance(step, Err):
            return False
        if commit_step(mistakes, step, new_event_id(), now, record) is not None:
            audit_write(logger, request_id, started, actor_id, step.event_type, item.mistake_id, paper_id, "")
            return True
    return False


def _still_open(decisions: object, record: object, kind: str) -> bool:
    """The preview may be old. A paper that is already out keeps its place."""
    status = record.lifecycle_status  # type: ignore[attr-defined]
    if kind == "verify":
        return status in CHECK
    paper = record.correction_paper_id  # type: ignore[attr-defined]
    if status not in REDO:
        return False
    return not paper or decisions.current(paper, record.correction_order_no) is not None  # type: ignore[attr-defined]
