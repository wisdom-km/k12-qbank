"""Turn approved questions into a flow placement. Stores nothing."""

from __future__ import annotations

from dataclasses import replace

from backend.catalog.api import ApprovalSnapshot, resolved_space
from backend.kernel.result import Err
from backend.practice.domain.flow_layout import (
    FlowQuestion,
    FormulaStop,
    ItemTooLong,
    PlacedItem,
    blank_count,
    dump_layout,
    flow_place,
)
from backend.practice.domain.layout_override import QuestionLayoutOverride
from backend.practice.domain.formula import fault_message
from backend.practice.domain.item import ItemBox, PracticeItem
from backend.practice.domain.layout_params import LayoutError, LayoutParams, load_layout
from backend.practice.domain.paper_heading import heading_rows


def place_flow(
    items: tuple[PracticeItem, ...],
    snapshots: tuple[ApprovalSnapshot, ...],
    overrides: dict[str, QuestionLayoutOverride] | None = None,
    params: LayoutParams | None = None,
    heading: str = "",
) -> tuple[tuple[PracticeItem, ...], str] | Err:
    """Place items. The JSON is the chrome stored on the paper.

    An override replaces the snapshot size and the automatic option columns.
    Missing keys keep the previous behavior. params replaces the layout file.
    heading holds one point name per line and never moves a question.
    """
    loaded = params if params is not None else load_layout()
    if isinstance(loaded, LayoutError):
        return Err("layout_invalid", loaded.message)
    chosen = overrides or {}
    questions: list[FlowQuestion] = []
    for item, snapshot in zip(items, snapshots, strict=True):
        questions.append(_question(item, snapshot, chosen.get(item.question_version_id)))
    placed = flow_place(tuple(questions), loaded)
    if isinstance(placed, ItemTooLong):
        return Err(
            "item_too_long",
            f"第 {placed.order_no} 题放不下一整页（{placed.question_version_id}）",
        )
    if isinstance(placed, FormulaStop):
        code, message = fault_message(placed.question_version_id, placed.code, placed.command)
        return Err(code, message)
    by_order = {item.order_no: item for item in placed}
    stored = tuple(_copy(item, by_order[item.order_no]) for item in items)
    return stored, dump_layout(loaded, heading_rows(tuple(heading.splitlines()), loaded))


def _question(
    item: PracticeItem,
    snapshot: ApprovalSnapshot,
    override: QuestionLayoutOverride | None,
) -> FlowQuestion:
    space, _default = resolved_space(snapshot.answer_space, snapshot.type)
    option_cols = "auto"
    blank_widths = None
    box_height = None
    answer_style = None
    if override is not None:
        if override.answer_space is not None:
            space = override.answer_space
        if override.option_cols is not None:
            option_cols = override.option_cols
        blank_widths = None if override.blank_widths is None else tuple(override.blank_widths)
        if space in {"small", "medium", "large"}:
            box_height = override.box_height
        answer_style = override.answer_style
    count = blank_count(item.stem_text) if space == "blanks" else 1
    return FlowQuestion(
        order_no=item.order_no,
        question_version_id=item.question_version_id,
        stem=item.stem_text,
        options=tuple(line for line in item.option_text.split("\n") if line),
        space=space,
        blank_count=count,
        stem_parts=item.stem_parts,
        option_parts=item.option_parts,
        option_cols=option_cols,
        blank_widths=blank_widths,
        box_height=box_height,
        answer_style=answer_style,
        answer_text=snapshot.answer_text,
    )


def _copy(item: PracticeItem, placed: PlacedItem) -> PracticeItem:
    draw = placed.draw
    rules_only = draw is not None and all(op and op[0] == "r" for op in draw)
    lines = tuple((line.text, line.x, line.y) for line in placed.lines)
    return replace(
        item,
        page_no=placed.page_no,
        placed_lines=lines if draw is None or rules_only else (),
        formula_draw=draw,
        boxes=tuple(
            ItemBox(box.box_no, box.page_no, box.x, box.y, box.w, box.h, box.kind) for box in placed.boxes
        ),
    )
