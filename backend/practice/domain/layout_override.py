"""Per-question layout override. It never carries stem, options, or answers."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from backend.kernel.result import Err
from backend.practice.domain.flow_layout import content_size
from backend.practice.domain.layout_params import LayoutParams

_SPACES = frozenset({"letter", "blanks", "small", "medium", "large", "full"})
_COLS = frozenset({"auto", "4", "2", "1"})
_STYLES = frozenset({"auto", "inline", "box"})
_NO_BOX = frozenset({"letter", "blanks", "full"})


@dataclass(frozen=True)
class QuestionLayoutOverride:
    question_version_id: str
    answer_space: str | None = None
    option_cols: str | None = None
    blank_widths: tuple[float, ...] | None = None
    box_height: float | None = None
    answer_style: str | None = None


def is_blank(override: QuestionLayoutOverride) -> bool:
    """True when every override field is empty. That row should not be stored."""
    return (
        override.answer_space is None
        and override.option_cols is None
        and override.blank_widths is None
        and override.box_height is None
        and override.answer_style is None
    )


def validate_override(
    override: QuestionLayoutOverride,
    params: LayoutParams,
    *,
    effective_space: str | None = None,
) -> Err | None:
    """Reject a shape the layout engine must not draw.

    effective_space is the question default used when answer_space is empty.
    box_height is only allowed for small, medium, or large.
    """
    if override.answer_style is not None and override.answer_style not in _STYLES:
        return Err("validation_failed", "answer_style is not auto, inline, or box")
    if override.answer_space is not None and override.answer_space not in _SPACES:
        return Err("validation_failed", "answer_space is not one of the allowed sizes")
    if override.option_cols is not None and override.option_cols not in _COLS:
        return Err("validation_failed", "option_cols is not auto, 4, 2, or 1")
    content_width = params.page_width - params.margin_left - params.margin_right
    widths = override.blank_widths
    if widths is not None:
        checked = _widths(widths, content_width)
        if isinstance(checked, Err):
            return checked
    if override.box_height is not None:
        return _height(override, params, effective_space, content_height=content_size(params)[1])
    return None


def _widths(widths: object, content_width: float) -> Err | None:
    if isinstance(widths, (str, bytes)) or not isinstance(widths, Sequence):
        return Err("validation_failed", "blank_widths must be 1 to 20 finite numbers from 36 to the content width")
    if len(widths) < 1 or len(widths) > 20:
        return Err("validation_failed", "blank_widths must be 1 to 20 finite numbers from 36 to the content width")
    for item in widths:
        if not _finite(item) or float(item) < 36 or float(item) > content_width:
            return Err(
                "validation_failed",
                "blank_widths must be 1 to 20 finite numbers from 36 to the content width",
            )
    return None


def _height(
    override: QuestionLayoutOverride,
    params: LayoutParams,
    effective_space: str | None,
    *,
    content_height: float,
) -> Err | None:
    if not _finite(override.box_height):
        return Err("validation_failed", "box_height must be a finite number in range")
    space = override.answer_space if override.answer_space is not None else effective_space
    if space in _NO_BOX:
        return Err("validation_failed", "box_height is only allowed for small, medium, or large")
    limit = content_height - params.line_height - params.box_top_gap
    height = float(override.box_height)  # type: ignore[arg-type]
    if height < 24 or height > limit:
        return Err("validation_failed", "box_height must be a finite number in range")
    return None


def _finite(value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(float(value))
