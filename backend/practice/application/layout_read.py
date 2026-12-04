"""Defaults shown beside a saved override. No writes."""

from __future__ import annotations

from backend.catalog.api import ApprovalPort, ApprovalSnapshot, resolved_space
from backend.kernel.result import Err
from backend.practice.domain.flow_layout import FlowQuestion, blank_count
from backend.practice.domain.layout_override import QuestionLayoutOverride
from backend.practice.domain.natural_flow import effective_style
from backend.practice.domain.layout_params import LayoutError, LayoutParams, load_layout

_BOX = {
    "letter": "letter_height",
    "blanks": "blank_height",
    "small": "small_height",
    "medium": "medium_height",
    "large": "large_height",
}


def read_question_layout(question_version_id: str, *, approvals: ApprovalPort, layouts: object) -> dict[str, object] | Err:
    """Return the view for one question. A missing question is not_found."""
    snapshot = approvals.read_snapshot(question_version_id)
    if snapshot is None:
        return Err("not_found", "the question version does not exist")
    loaded = load_layout()
    if isinstance(loaded, LayoutError):
        return Err("layout_invalid", loaded.message)
    stored = layouts.get(question_version_id)  # type: ignore[attr-defined]
    return question_layout_view(snapshot, stored, loaded)


def question_layout_view(
    snapshot: ApprovalSnapshot,
    stored: QuestionLayoutOverride | None,
    params: LayoutParams,
) -> dict[str, object]:
    """Saved override plus the template defaults for this question."""
    base, _default = resolved_space(snapshot.answer_space, snapshot.type)
    space = stored.answer_space if stored is not None and stored.answer_space is not None else base
    field = _BOX.get(space)
    height = None if field is None else float(getattr(params, field))
    count = blank_count(snapshot.stem) if space == "blanks" else 1
    probe = FlowQuestion(
        1,
        snapshot.question_version_id,
        snapshot.stem,
        snapshot.options,
        space,
        count,
        stem_parts=snapshot.stem_parts,
        blank_widths=None if stored is None else stored.blank_widths,
        box_height=None if stored is None else stored.box_height,
        answer_style=None if stored is None else stored.answer_style,
        answer_text=snapshot.answer_text,
    )
    return {
        "override": None if stored is None else _fields(stored),
        "effective_space": space,
        "effective_style": effective_style(probe),
        "blank_count": blank_count(snapshot.stem),
        "default_blank_width": params.blank_width,
        "default_box_height": height,
        "content_width": params.page_width - params.margin_left - params.margin_right,
        "has_override": stored is not None,
    }


def _fields(stored: QuestionLayoutOverride) -> dict[str, object]:
    return {
        "question_version_id": stored.question_version_id,
        "answer_space": stored.answer_space,
        "option_cols": stored.option_cols,
        "blank_widths": None if stored.blank_widths is None else [float(item) for item in stored.blank_widths],
        "box_height": stored.box_height,
        "answer_style": stored.answer_style,
    }
