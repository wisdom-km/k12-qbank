"""Session board drafts. Ink stays with the teaching teacher and never enters org_standard."""

from __future__ import annotations

import math

from backend.kernel.logger import Logger
from backend.kernel.result import Err, Ok
from backend.practice.application.teaching_desk import _actor_id, _audit, _new, _now, _session_course
from backend.practice.domain.teaching import TeachingPlan, TeachingSession, clean_steps, copy_steps

_NOTICE = "板书默认不进入机构共享库，预览确认后方可自行分享"
_ACTIONS = frozenset({"keep", "clear", "share_preview", "add_to_plan"})
_TOOLS = frozenset({"pen", "eraser"})
_MAX_STROKES = 200
_MAX_POINTS = 500
_MAX_NOTE = 1000
_MAX_COLOR = 32
_MAX_WIDTH = 64


def read_board(actor: object, session_id: str, teaching: object) -> Ok[dict[str, object]] | Err:
    _session, refused = _own(actor, session_id, teaching)
    if refused is not None:
        return refused
    return Ok(_public(session_id, _stored(teaching, session_id)))


def save_board(
    actor: object,
    session_id: str,
    body: dict[str, object],
    teaching: object,
    *,
    logger: Logger | None = None,
    request_id: str = "",
) -> Ok[dict[str, object]] | Err:
    session, refused = _own(actor, session_id, teaching)
    if refused is not None:
        return refused
    strokes, note, problem = _ink(body)
    if problem is not None:
        return problem
    current = _stored(teaching, session_id)
    row = {
        "session_id": session_id,
        "status": "draft",
        "strokes": strokes,
        "board_note": note,
        "target_plan_id": str(current.get("target_plan_id") or ""),
        "updated_at": _now().isoformat(),
    }
    stored = teaching.save_board_draft(session_id, row)  # type: ignore[attr-defined]
    _audit(
        logger,
        request_id,
        actor,
        "teaching_board_drafted",
        "teaching_session",
        session_id,
        str(session.subject_id),  # type: ignore[union-attr]
    )
    return Ok(_public(session_id, stored))


def resolve_board(
    actor: object,
    session_id: str,
    body: dict[str, object],
    teaching: object,
    *,
    logger: Logger | None = None,
    request_id: str = "",
) -> Ok[dict[str, object]] | Err:
    session, refused = _own(actor, session_id, teaching)
    if refused is not None:
        return refused
    action = body.get("action")
    if action not in _ACTIONS:
        return Err("validation_failed", "板书处置不合法")
    current = _stored(teaching, session_id)
    if action == "share_preview":
        payload = _public(session_id, current)
        payload["action"] = action
        payload["preview"] = _preview(current)
        payload["notice"] = _NOTICE
        payload["shared_org_plan_unchanged"] = True
        return Ok(payload)
    if action == "keep":
        row = _row(session_id, "kept", current.get("strokes"), current.get("board_note"), current.get("target_plan_id"))
        event = "teaching_board_kept"
    elif action == "clear":
        row = _row(session_id, "cleared", [], "", "")
        event = "teaching_board_cleared"
    else:
        added = _add_to_plan(actor, session, current, teaching)  # type: ignore[arg-type]
        if isinstance(added, Err):
            return added
        row = _row(session_id, "added_to_plan", current.get("strokes"), current.get("board_note"), added)
        event = "teaching_board_added_to_plan"
    stored = teaching.save_board_draft(session_id, row)  # type: ignore[attr-defined]
    _audit(
        logger,
        request_id,
        actor,
        event,
        "teaching_session",
        session_id,
        str(session.subject_id),  # type: ignore[union-attr]
    )
    payload = _public(session_id, stored)
    payload["action"] = action
    payload["shared_org_plan_unchanged"] = True
    return Ok(payload)


def _add_to_plan(
    actor: object,
    session: TeachingSession,
    current: dict[str, object],
    teaching: object,
) -> str | Err:
    strokes = current.get("strokes")
    note = str(current.get("board_note") or "").strip()
    has_ink = isinstance(strokes, list) and len(strokes) > 0
    if not note and not has_ink:
        return Err("validation_failed", "没有可加入的板书")
    public = note or "课堂板书"
    step = {
        "step_id": _new("stp-"),
        "step_type": "note",
        "title": "课后板书",
        "card_id": "",
        "card_version_no": 0,
        "question_version_id": "",
        "public_body": public,
        "teacher_note": "",
        "reveal_answer": False,
    }
    session_steps = list(copy_steps(session.planned_steps))
    session_steps.append(dict(step))
    cleaned, problem = clean_steps(session_steps)
    if problem or cleaned is None:
        return Err("validation_failed", problem or "步骤不合法")
    plan, plan_steps = _private_plan(actor, session, step, teaching)
    if isinstance(plan_steps, Err):
        return plan_steps
    teaching.save_session(  # type: ignore[attr-defined]
        TeachingSession(
            session_id=session.session_id,
            course_id=session.course_id,
            subject_id=session.subject_id,
            teacher_id=session.teacher_id,
            source_plan_id=session.source_plan_id,
            title=session.title,
            scheduled_on=session.scheduled_on,
            duration_minutes=session.duration_minutes,
            status=session.status,
            planned_steps=cleaned,
            taught_step_ids=session.taught_step_ids,
            homework_paper_ids=session.homework_paper_ids,
            summary=session.summary,
            created_at=session.created_at,
            updated_at=_now(),
        )
    )
    if plan is None or plan_steps is None:
        return ""
    teaching.save_plan(  # type: ignore[attr-defined]
        TeachingPlan(
            plan_id=plan.plan_id,
            subject_id=plan.subject_id,
            title=plan.title,
            plan_kind=plan.plan_kind,
            scope=plan.scope,
            owner_user_id=plan.owner_user_id,
            path_mode=plan.path_mode,
            textbook_node_ids=plan.textbook_node_ids,
            point_ids=plan.point_ids,
            method_ids=plan.method_ids,
            steps=plan_steps,
            status=plan.status,
            created_by=plan.created_by,
            created_at=plan.created_at,
            updated_at=_now(),
        )
    )
    return plan.plan_id


def _private_plan(
    actor: object,
    session: TeachingSession,
    step: dict[str, object],
    teaching: object,
) -> tuple[TeachingPlan | None, tuple[dict[str, object], ...] | None | Err]:
    plan_id = str(session.source_plan_id or "")
    if not plan_id:
        return None, None
    plan = teaching.plan(plan_id)  # type: ignore[attr-defined]
    if plan is None or plan.scope != "teacher_private" or plan.owner_user_id != _actor_id(actor):
        return None, None
    rows = list(copy_steps(plan.steps))
    rows.append(dict(step))
    cleaned, problem = clean_steps(rows)
    if problem or cleaned is None:
        return None, Err("validation_failed", problem or "步骤不合法")
    return plan, cleaned


def _own(actor: object, session_id: str, teaching: object) -> tuple[object | None, Err | None]:
    session, _course, refused = _session_course(actor, session_id, teaching)
    return session, refused


def _stored(teaching: object, session_id: str) -> dict[str, object]:
    loader = getattr(teaching, "board_draft", None)
    raw = None if loader is None else loader(session_id)
    if not isinstance(raw, dict):
        return _empty(session_id)
    return raw


def _ink(body: dict[str, object]) -> tuple[list[dict[str, object]], str, Err | None]:
    if "strokes" not in body or "board_note" not in body:
        return [], "", Err("validation_failed", "板书不合法")
    note = body.get("board_note")
    if not isinstance(note, str) or len(note) > _MAX_NOTE:
        code = "板书超出限制" if isinstance(note, str) else "板书不合法"
        return [], "", Err("validation_failed", code)
    raw = body.get("strokes")
    if not isinstance(raw, list):
        return [], "", Err("validation_failed", "板书不合法")
    if len(raw) > _MAX_STROKES:
        return [], "", Err("validation_failed", "板书超出限制")
    strokes: list[dict[str, object]] = []
    for item in raw:
        stroke, problem = _stroke(item)
        if problem is not None:
            return [], "", problem
        strokes.append(stroke)
    return strokes, note, None


def _stroke(item: object) -> tuple[dict[str, object], Err | None]:
    if not isinstance(item, dict):
        return {}, Err("validation_failed", "板书不合法")
    tool = item.get("tool")
    if tool not in _TOOLS:
        return {}, Err("validation_failed", "板书不合法")
    color = item.get("color")
    if not isinstance(color, str) or not color.strip() or len(color.strip()) > _MAX_COLOR:
        return {}, Err("validation_failed", "板书不合法")
    width = _finite(item.get("width"))
    if width is None or width <= 0 or width > _MAX_WIDTH:
        return {}, Err("validation_failed", "板书不合法")
    points = item.get("points")
    if not isinstance(points, list):
        return {}, Err("validation_failed", "板书不合法")
    if len(points) > _MAX_POINTS:
        return {}, Err("validation_failed", "板书超出限制")
    if not points:
        return {}, Err("validation_failed", "板书不合法")
    cleaned: list[dict[str, object]] = []
    for point in points:
        if not isinstance(point, dict):
            return {}, Err("validation_failed", "板书不合法")
        x = _finite(point.get("x"))
        y = _finite(point.get("y"))
        if x is None or y is None:
            return {}, Err("validation_failed", "板书不合法")
        cleaned.append({"x": _plain(x), "y": _plain(y)})
    return {"tool": tool, "color": color.strip(), "width": _plain(width), "points": cleaned}, None


def _public(session_id: str, row: dict[str, object]) -> dict[str, object]:
    strokes = row.get("strokes")
    ink = list(strokes) if isinstance(strokes, list) else []
    note = str(row.get("board_note") or "")
    status = str(row.get("status") or "cleared")
    if status not in {"draft", "kept", "added_to_plan", "cleared"}:
        status = "cleared"
    return {
        "session_id": session_id,
        "status": status,
        "strokes": ink,
        "board_note": note,
        "target_plan_id": str(row.get("target_plan_id") or ""),
        "shared_to_org_standard": False,
        "stroke_count": len(ink),
        "updated_at": str(row.get("updated_at") or ""),
    }


def _preview(row: dict[str, object]) -> str:
    note = str(row.get("board_note") or "").strip()
    if note:
        return note[:200]
    strokes = row.get("strokes")
    if isinstance(strokes, list) and strokes:
        return "课堂板书"
    return "（无板书文字）"


def _empty(session_id: str) -> dict[str, object]:
    return {
        "session_id": session_id,
        "status": "cleared",
        "strokes": [],
        "board_note": "",
        "target_plan_id": "",
        "updated_at": "",
    }


def _row(
    session_id: str,
    status: str,
    strokes: object,
    note: object,
    target_plan_id: object,
) -> dict[str, object]:
    ink = list(strokes) if isinstance(strokes, list) else []
    return {
        "session_id": session_id,
        "status": status,
        "strokes": ink,
        "board_note": str(note or ""),
        "target_plan_id": str(target_plan_id or ""),
        "updated_at": _now().isoformat(),
    }


def _finite(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    if not math.isfinite(number):
        return None
    return number


def _plain(number: float) -> int | float:
    if number == int(number):
        return int(number)
    return number
