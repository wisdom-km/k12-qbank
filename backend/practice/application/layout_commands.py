"""Save or clear one question layout override. Question text is not an argument."""

from __future__ import annotations

import json
from collections.abc import Sequence

from backend.catalog.api import ApprovalPort, resolved_space
from backend.kernel.result import Err, Ok
from backend.practice.domain.layout_override import QuestionLayoutOverride, is_blank, validate_override
from backend.practice.domain.layout_params import LayoutError, load_layout


def build_override(
    question_version_id: str,
    *,
    answer_space: str | None,
    option_cols: str | None,
    blank_widths: list[float] | tuple[float, ...] | None,
    box_height: float | None,
    answer_style: str | None = None,
) -> QuestionLayoutOverride:
    widths = _widths(blank_widths)
    return QuestionLayoutOverride(
        question_version_id=question_version_id,
        answer_space=_text(answer_space),
        option_cols=_text(option_cols),
        blank_widths=widths,
        box_height=box_height,
        answer_style=_text(answer_style),
    )


def apply_saved(
    question_version_id: str,
    fields: QuestionLayoutOverride,
    *,
    approvals: ApprovalPort,
    layouts: object,
    updated_by: str,
) -> Ok[tuple[str, str]] | Err:
    """Save a non-empty override, or delete when every field is empty."""
    snapshot = approvals.read_snapshot(question_version_id)
    if snapshot is None:
        return Err("not_found", "the question version does not exist")
    if is_blank(fields):
        return clear_override(question_version_id, layouts=layouts)
    loaded = load_layout()
    if isinstance(loaded, LayoutError):
        return Err("layout_invalid", loaded.message)
    base, _default = resolved_space(snapshot.answer_space, snapshot.type)
    blocked = validate_override(fields, loaded, effective_space=base)
    if blocked is not None:
        return blocked
    layouts.save(fields, updated_by)  # type: ignore[attr-defined]
    return Ok(("saved", _detail(fields)))


def clear_override(question_version_id: str, *, layouts: object) -> Ok[tuple[str, str]]:
    removed = layouts.delete(question_version_id)  # type: ignore[attr-defined]
    if removed:
        return Ok(("reset", ""))
    return Ok(("absent", ""))


def _widths(blank_widths: list[float] | tuple[float, ...] | None) -> tuple[float, ...] | None:
    if blank_widths is None:
        return None
    if isinstance(blank_widths, (str, bytes)) or not isinstance(blank_widths, Sequence):
        return (float("nan"),)
    values: list[float] = []
    for item in blank_widths:
        if isinstance(item, bool) or not isinstance(item, (int, float)):
            values.append(float("nan"))
        else:
            values.append(float(item))
    return tuple(values)


def _text(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    return text or None


def _detail(override: QuestionLayoutOverride) -> str:
    return json.dumps(
        {
            "answer_space": override.answer_space,
            "option_cols": override.option_cols,
            "blank_widths": None if override.blank_widths is None else list(override.blank_widths),
            "box_height": override.box_height,
            "answer_style": override.answer_style,
        },
        ensure_ascii=True,
        separators=(",", ":"),
    )
