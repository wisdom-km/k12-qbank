"""Public classroom projection. Private prep notes never leave this module."""

from __future__ import annotations

from backend.kernel.logger import Logger
from backend.kernel.result import Err, Ok
from backend.practice.application.teaching_desk import _actor_id, _audit, _now, _session_course

_NOTICE = "课堂演示准备中 / 安全封面"
_PRIVATE_HEADINGS = frozenset(
    {"教师笔记", "教师私有", "私有笔记", "teacher_note", "observation_note"}
)
_ROOT_KEYS = (
    "session_id",
    "title",
    "subject_id",
    "status",
    "active",
    "safe_cover",
    "blank_screen",
    "current_step_index",
    "step_count",
    "zoom_percent",
    "revealed_step_ids",
    "revealed_substep_counts",
    "safe_cover_notice",
    "steps",
)


def start_presentation(
    actor: object,
    session_id: str,
    teaching: object,
    approvals: object,
    bank: object,
    *,
    logger: Logger | None = None,
    request_id: str = "",
) -> Ok[dict[str, object]] | Err:
    session, refused = _own(actor, session_id, teaching)
    if refused is not None:
        return refused
    state = _stored(teaching, session_id)
    state["active"] = True
    state["blank_screen"] = False
    state["safe_cover"] = True
    state["zoom_percent"] = _zoom(state.get("zoom_percent"))
    _fit(state, session)
    _save(teaching, session_id, state)
    _audit(
        logger,
        request_id,
        actor,
        "teaching_presentation_started",
        "teaching_session",
        session_id,
        str(session.subject_id),  # type: ignore[union-attr]
    )
    return Ok(_project(session, state, actor, approvals, bank))


def read_presentation(
    actor: object,
    session_id: str,
    teaching: object,
    approvals: object,
    bank: object,
) -> Ok[dict[str, object]] | Err:
    session, refused = _own(actor, session_id, teaching)
    if refused is not None:
        return refused
    state = _stored(teaching, session_id)
    _fit(state, session)
    return Ok(_project(session, state, actor, approvals, bank))


def update_presentation(
    actor: object,
    session_id: str,
    patch: dict[str, object],
    teaching: object,
    approvals: object,
    bank: object,
) -> Ok[dict[str, object]] | Err:
    session, refused = _own(actor, session_id, teaching)
    if refused is not None:
        return refused
    state = _stored(teaching, session_id)
    refused_patch = _apply(state, patch, session)
    if refused_patch is not None:
        return refused_patch
    _save(teaching, session_id, state)
    return Ok(_project(session, state, actor, approvals, bank))


def stop_presentation(
    actor: object,
    session_id: str,
    confirmed: object,
    teaching: object,
    approvals: object,
    bank: object,
    *,
    logger: Logger | None = None,
    request_id: str = "",
) -> Ok[dict[str, object]] | Err:
    session, refused = _own(actor, session_id, teaching)
    if refused is not None:
        return refused
    if confirmed is not True:
        return Err("validation_failed", "需要明确确认后才能停止投影")
    state = _stored(teaching, session_id)
    state["active"] = False
    state["safe_cover"] = True
    state["blank_screen"] = False
    _fit(state, session)
    _save(teaching, session_id, state)
    _audit(
        logger,
        request_id,
        actor,
        "teaching_presentation_stopped",
        "teaching_session",
        session_id,
        str(session.subject_id),  # type: ignore[union-attr]
    )
    return Ok(_project(session, state, actor, approvals, bank))


def _own(actor: object, session_id: str, teaching: object) -> tuple[object | None, Err | None]:
    session, _course, refused = _session_course(actor, session_id, teaching)
    return session, refused


def _stored(teaching: object, session_id: str) -> dict[str, object]:
    loader = getattr(teaching, "presentation_state", None)
    raw = None if loader is None else loader(session_id)
    return _normalize(raw if isinstance(raw, dict) else None)


def _save(teaching: object, session_id: str, state: dict[str, object]) -> None:
    state["updated_at"] = _now().isoformat()
    teaching.save_presentation_state(session_id, _normalize(state))  # type: ignore[attr-defined]


def _apply(state: dict[str, object], patch: dict[str, object], session: object) -> Err | None:
    step_ids = _step_ids(session)
    count = len(step_ids)
    if "current_step_index" in patch:
        index = _whole(patch.get("current_step_index"))
        limit = 0 if count == 0 else count - 1
        if index is None or index < 0 or index > limit:
            return Err("validation_failed", "演示页码超出范围")
        state["current_step_index"] = index
    if "blank_screen" in patch:
        if not isinstance(patch.get("blank_screen"), bool):
            return Err("validation_failed", "演示状态不合法")
        state["blank_screen"] = patch["blank_screen"]
    if "safe_cover" in patch:
        if not isinstance(patch.get("safe_cover"), bool):
            return Err("validation_failed", "演示状态不合法")
        state["safe_cover"] = patch["safe_cover"]
    if "zoom_percent" in patch:
        zoom = _whole(patch.get("zoom_percent"))
        if zoom is None or zoom < 75 or zoom > 200:
            return Err("validation_failed", "演示缩放不合法")
        state["zoom_percent"] = zoom
    if "revealed_step_ids" in patch:
        raw_ids = patch.get("revealed_step_ids")
        if not isinstance(raw_ids, list) or any(not isinstance(item, str) for item in raw_ids):
            return Err("validation_failed", "演示状态不合法")
        if any(item not in step_ids for item in raw_ids):
            return Err("validation_failed", "演示步骤不存在")
        seen: list[str] = []
        for item in raw_ids:
            if item not in seen:
                seen.append(item)
        state["revealed_step_ids"] = seen
    if "revealed_substep_counts" in patch:
        raw_counts = patch.get("revealed_substep_counts")
        if not isinstance(raw_counts, dict):
            return Err("validation_failed", "演示状态不合法")
        cleaned: dict[str, int] = {}
        for key, value in raw_counts.items():
            if not isinstance(key, str) or key not in step_ids:
                return Err("validation_failed", "演示步骤不存在")
            count_value = _whole(value)
            if count_value is None or count_value < 0:
                return Err("validation_failed", "演示分步不合法")
            cleaned[key] = count_value
        state["revealed_substep_counts"] = cleaned
    _fit(state, session)
    return None


def _fit(state: dict[str, object], session: object) -> None:
    step_ids = _step_ids(session)
    state["current_step_index"] = _clamp_index(state.get("current_step_index"), len(step_ids))
    state["zoom_percent"] = _zoom(state.get("zoom_percent"))
    raw_ids = state.get("revealed_step_ids")
    kept: list[str] = []
    if isinstance(raw_ids, list):
        for item in raw_ids:
            if isinstance(item, str) and item in step_ids and item not in kept:
                kept.append(item)
    state["revealed_step_ids"] = kept
    raw_counts = state.get("revealed_substep_counts")
    counts: dict[str, int] = {}
    if isinstance(raw_counts, dict):
        for key, value in raw_counts.items():
            number = _whole(value)
            if isinstance(key, str) and key in step_ids and number is not None and number >= 0:
                counts[key] = number
    state["revealed_substep_counts"] = counts
    state["active"] = state.get("active") is True
    state["safe_cover"] = state.get("safe_cover") is not False
    state["blank_screen"] = state.get("blank_screen") is True


def _project(
    session: object,
    state: dict[str, object],
    actor: object,
    approvals: object,
    bank: object,
) -> dict[str, object]:
    steps = tuple(getattr(session, "planned_steps", ()) or ())
    revealed = set(state["revealed_step_ids"])  # type: ignore[arg-type]
    counts = state["revealed_substep_counts"]  # type: ignore[assignment]
    built: list[dict[str, object]] = []
    for step in steps:
        built.append(_step_public(step, revealed, counts, actor, approvals, bank))  # type: ignore[arg-type]
    payload = {
        "session_id": str(getattr(session, "session_id", "") or ""),
        "title": str(getattr(session, "title", "") or ""),
        "subject_id": str(getattr(session, "subject_id", "") or ""),
        "status": str(getattr(session, "status", "") or ""),
        "active": state["active"] is True,
        "safe_cover": state["safe_cover"] is not False,
        "blank_screen": state["blank_screen"] is True,
        "current_step_index": int(state["current_step_index"]),  # type: ignore[arg-type]
        "step_count": len(built),
        "zoom_percent": int(state["zoom_percent"]),  # type: ignore[arg-type]
        "revealed_step_ids": list(state["revealed_step_ids"]),  # type: ignore[arg-type]
        "revealed_substep_counts": dict(state["revealed_substep_counts"]),  # type: ignore[arg-type]
        "safe_cover_notice": _NOTICE,
        "steps": built,
    }
    return {key: payload[key] for key in _ROOT_KEYS}


def _step_public(
    step: dict[str, object],
    revealed: set[str],
    counts: dict[str, int],
    actor: object,
    approvals: object,
    bank: object,
) -> dict[str, object]:
    step_id = str(step.get("step_id") or "")
    kind = str(step.get("step_type") or "")
    title = str(step.get("title") or "")
    public_body = str(step.get("public_body") or "")
    texts: list[str] = []
    answer = ""
    if kind == "card":
        lead, texts = _card_text(bank, actor, step)
        public = lead or public_body
    elif kind == "question":
        public, texts, answer = _question_text(approvals, step, public_body)
    else:
        public = public_body
    shown = _prefix(texts, counts.get(step_id, 0))
    show_answer = kind == "question" and step_id in revealed and bool(answer)
    return {
        "step_id": step_id,
        "step_type": kind,
        "title": title,
        "public_content": public,
        "substeps": {"items": shown, "total_substeps": len(texts)},
        "answer_revealed": show_answer,
        "answer_text": answer if show_answer else "",
        "widget": str(step.get("widget") or "") if kind == "interactive" else "",
    }


def _card_text(bank: object, actor: object, step: dict[str, object]) -> tuple[str, list[str]]:
    getter = getattr(bank, "get_card", None)
    if getter is None:
        return "", []
    try:
        found = getter(_role(actor), _actor_id(actor), str(step.get("card_id") or ""))
    except Exception:
        return "", []
    versions = found[1] if isinstance(found, tuple) and len(found) > 1 else ()
    wanted = step.get("card_version_no") or 0
    chosen = None
    for version in versions:
        if getattr(version, "version_no", None) == wanted:
            chosen = version
            break
    if chosen is None:
        return "", []
    bodies = [
        body
        for heading, body in _pairs(getattr(chosen, "sections", ()))
        if not _private_heading(heading)
    ]
    if not bodies:
        return "", []
    return bodies[0], bodies[1:]


def _question_text(
    approvals: object,
    step: dict[str, object],
    public_body: str,
) -> tuple[str, list[str], str]:
    reader = getattr(approvals, "read_snapshot", None)
    snapshot = None if reader is None else reader(str(step.get("question_version_id") or ""))
    stem = str(getattr(snapshot, "stem", "") or "") or public_body
    answer = str(getattr(snapshot, "answer_text", "") or "")
    parts = [body for _heading, body in _pairs(getattr(snapshot, "stem_parts", None))]
    return stem, parts, answer


def _pairs(raw: object) -> list[tuple[str, str]]:
    if not raw:
        return []
    found: list[tuple[str, str]] = []
    try:
        items = list(raw)  # type: ignore[arg-type]
    except TypeError:
        return []
    for item in items:
        if isinstance(item, (tuple, list)) and len(item) >= 2:
            found.append((str(item[0] or ""), str(item[1] or "")))
    return found


def _private_heading(heading: str) -> bool:
    folded = heading.strip().casefold()
    return folded in {item.casefold() for item in _PRIVATE_HEADINGS}


def _prefix(texts: list[str], count: int) -> list[str]:
    if count <= 0:
        return []
    return list(texts[:count])


def _step_ids(session: object) -> set[str]:
    return {
        str(step.get("step_id") or "")
        for step in tuple(getattr(session, "planned_steps", ()) or ())
        if isinstance(step, dict)
    }


def _default() -> dict[str, object]:
    return {
        "active": False,
        "safe_cover": True,
        "blank_screen": False,
        "current_step_index": 0,
        "zoom_percent": 100,
        "revealed_step_ids": [],
        "revealed_substep_counts": {},
        "updated_at": "",
    }


def _normalize(raw: dict[str, object] | None) -> dict[str, object]:
    base = _default()
    if not raw:
        return base
    base["active"] = raw.get("active") is True
    base["safe_cover"] = raw.get("safe_cover") is not False
    base["blank_screen"] = raw.get("blank_screen") is True
    index = _whole(raw.get("current_step_index"))
    base["current_step_index"] = 0 if index is None or index < 0 else index
    base["zoom_percent"] = _zoom(raw.get("zoom_percent"))
    ids = raw.get("revealed_step_ids")
    if isinstance(ids, list):
        base["revealed_step_ids"] = [str(item) for item in ids if isinstance(item, str)]
    counts = raw.get("revealed_substep_counts")
    if isinstance(counts, dict):
        cleaned: dict[str, int] = {}
        for key, value in counts.items():
            number = _whole(value)
            if isinstance(key, str) and number is not None and number >= 0:
                cleaned[key] = number
        base["revealed_substep_counts"] = cleaned
    updated = raw.get("updated_at")
    base["updated_at"] = updated if isinstance(updated, str) else ""
    return base


def _zoom(value: object) -> int:
    number = _whole(value)
    if number is None or number < 75 or number > 200:
        return 100
    return number


def _clamp_index(value: object, count: int) -> int:
    number = _whole(value)
    if number is None or number < 0 or count <= 0:
        return 0
    if number >= count:
        return 0
    return number


def _whole(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def _role(actor: object) -> str:
    return str(getattr(actor, "role", "") or "")
