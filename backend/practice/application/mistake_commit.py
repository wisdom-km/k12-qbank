"""Apply one mistake step and write an id-only audit line."""

from __future__ import annotations

import json
import time
import uuid

from backend.kernel.logger import Logger
from backend.kernel.result import Err
from backend.kernel.use_log import emit
from backend.practice.domain.mistake import MistakeEvent, MistakeRecord, Step

_MODULE = "practice.mistake"


def new_mistake_id() -> str:
    return "mistake-" + uuid.uuid4().hex


def new_event_id() -> str:
    return "mevt-" + uuid.uuid4().hex


def commit_step(mistakes: object, step: Step, event_id: str, now: str) -> MistakeRecord | None:
    event = None
    if step.event_type:
        event = MistakeEvent(
            event_id=event_id,
            mistake_id=step.record.mistake_id,
            event_type=step.event_type,
            from_status=step.from_status,
            to_status=step.record.lifecycle_status,
            paper_id=step.paper_id,
            order_no=step.order_no,
            question_version_id=step.question_version_id,
            decision_id=step.decision_id,
            actor_user_id=step.actor_user_id,
            note=step.note,
            occurred_at=now,
        )
    saved = mistakes.commit(step.record, event, insert=step.insert)  # type: ignore[attr-defined]
    if saved:
        return step.record
    if step.insert:
        return mistakes.get_by_source(step.record.source_paper_id, step.record.source_order_no)  # type: ignore[attr-defined]
    return None


def audit_write(
    logger: Logger,
    request_id: str,
    started: float,
    actor_id: str,
    action: str,
    mistake_id: str,
    paper_id: str,
    decision_id: str,
) -> None:
    detail = json.dumps(
        {"mistake_id": mistake_id, "paper_id": paper_id, "decision_id": decision_id},
        ensure_ascii=True,
        separators=(",", ":"),
    )
    emit(
        logger,
        level="INFO",
        event=action or "mistake_updated",
        request_id=request_id,
        module=_MODULE,
        outcome="ok",
        started=started,
        actor_user_id=actor_id,
        target_kind="mistake",
        target_id=mistake_id,
        audit=True,
        detail=detail,
        action=action or "mistake_updated",
    )


def refuse(logger: Logger, request_id: str, started: float, code: str, message: str) -> Err:
    emit(
        logger,
        level="WARN",
        event="use_case_refused",
        request_id=request_id,
        module=_MODULE,
        outcome=code,
        started=started,
    )
    return Err(code, message)


def clock_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
