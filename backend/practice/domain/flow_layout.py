"""Flow layout. The same questions and parameters always return the same boxes.

Letter boxes sit on the question-number line. Blank boxes sit under the stem.
A full box uses the content height still free on the page. A question that
cannot fit on an empty page is item_too_long. No line is dropped.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from backend.practice.domain.formula import (
    FormulaFault,
    LineBox,
    _column_trials,
    fault_message,
    layout_question,
    needs_structure,
    option_rows,
    place_lines,
    row_extent,
)
from backend.practice.domain.layout_params import LayoutParams
from backend.practice.domain.natural_flow import PlainRow, TextRun, answer_mode, prepare_parts, stem_rows

_BLANKS = re.compile(r"_{2,}")
_QR_MODULES = 29


@dataclass(frozen=True)
class FlowQuestion:
    order_no: int
    question_version_id: str
    stem: str
    options: tuple[str, ...]
    space: str
    blank_count: int
    stem_parts: tuple[tuple[str, str], ...] | None = None
    option_parts: tuple[tuple[str, tuple[tuple[str, str], ...]], ...] | None = None
    option_cols: str = "auto"
    blank_widths: tuple[float, ...] | None = None
    box_height: float | None = None
    answer_style: str | None = None
    answer_text: str = ""


@dataclass(frozen=True)
class PlacedLine:
    text: str
    x: float
    y: float


@dataclass(frozen=True)
class PlacedBox:
    order_no: int
    box_no: int
    page_no: int
    x: float
    y: float
    w: float
    h: float
    kind: str


@dataclass(frozen=True)
class PlacedItem:
    order_no: int
    question_version_id: str
    page_no: int
    lines: tuple[PlacedLine, ...]
    boxes: tuple[PlacedBox, ...]
    draw: tuple[tuple[object, ...], ...] | None = None


@dataclass(frozen=True)
class ItemTooLong:
    order_no: int
    question_version_id: str


@dataclass(frozen=True)
class FormulaStop:
    """The paper is refused. code is one of the formula_* outcomes."""

    order_no: int
    question_version_id: str
    code: str
    command: str = ""


def blank_count(stem: str) -> int:
    """Count underscore blanks. A fill-in stem with none still gets one box."""
    found = len(_BLANKS.findall(stem))
    return found if found else 1


def header_text(external_id: str, page_no: int, page_count: int) -> str:
    """Student number plus the page label. No name, class, or internal id."""
    label = f"第 {page_no} 页 / 共 {page_count} 页"
    if external_id:
        return external_id + "  " + label
    return label


def chrome_of(params: LayoutParams) -> dict[str, object]:
    """Header, marks, and QR origin. Stored on the paper at issue time."""
    code = _QR_MODULES * params.qr_module
    quiet = params.qr_quiet_modules * params.qr_module
    origin_x, origin_y = _qr_origin(params, code, quiet)
    inset = params.mark_inset
    size = params.mark_size
    width = params.page_width
    height = params.page_height
    marks = (
        (inset, inset, size, size),
        (width - inset - size, inset, size, size),
        (inset, height - inset - size, size, size),
        (width - inset - size, height - inset - size, size, size),
    )
    return {
        "marks": [list(mark) for mark in marks],
        "qr": {
            "x": origin_x,
            "y": origin_y,
            "module": params.qr_module,
        },
        "header": {
            "x": params.header_x,
            "y": params.header_y,
            "font_size": params.header_font_size,
        },
        "body_font_size": params.font_size,
    }


def dump_layout(params: LayoutParams, heading: list[list[object]] | None = None) -> str:
    chrome = chrome_of(params)
    if heading:
        chrome["heading"] = heading
    return json.dumps(chrome, ensure_ascii=False, separators=(",", ":"))


def flow_place(
    questions: tuple[FlowQuestion, ...], params: LayoutParams
) -> tuple[PlacedItem, ...] | ItemTooLong | FormulaStop:
    """Place every question. A too-long item returns before any page is kept."""
    area = _content(params)
    if area.top - area.bottom <= 0:
        first = questions[0] if questions else FlowQuestion(1, "", "", (), "medium", 1)
        return ItemTooLong(first.order_no, first.question_version_id)
    placed: list[PlacedItem] = []
    page_no = 1
    cursor = area.top
    for question in questions:
        block, stopped = _formula_block(question, params, area)
        if stopped is not None:
            return stopped
        needed = _needed(question, params, area, cursor, block)
        if isinstance(needed, ItemTooLong):
            return needed
        if needed.start == area.top and cursor < area.top:
            page_no += 1
        item = _draw(question, params, area, needed.start, page_no, needed.answer_h, block)
        placed.append(item)
        cursor = needed.start - needed.used
        if question.space == "full":
            page_no += 1
            cursor = area.top
    return tuple(placed)


@dataclass(frozen=True)
class _Need:
    start: float
    answer_h: float
    used: float


def _needed(
    question: FlowQuestion,
    params: LayoutParams,
    area: _Area,
    cursor: float,
    block: tuple[LineBox, ...] | None = None,
) -> _Need | ItemTooLong:
    text_h = _text_height(question, params, area, block)
    page_h = area.top - area.bottom
    gap = _stem_gap(question, params)
    if question.space == "full":
        if text_h + gap + params.item_gap >= page_h:
            return ItemTooLong(question.order_no, question.question_version_id)
        start = cursor
        reserve = text_h + gap + params.item_gap + params.large_height
        if cursor - area.bottom < reserve and cursor < area.top:
            start = area.top
        answer_h = (start - area.bottom) - text_h - gap
        if answer_h <= 0:
            return ItemTooLong(question.order_no, question.question_version_id)
        return _Need(start, answer_h, text_h + gap + answer_h)
    answer_h = _answer_height(question, params, area)
    used = text_h + gap + answer_h + params.item_gap
    if used > page_h:
        return ItemTooLong(question.order_no, question.question_version_id)
    start = cursor
    if cursor - area.bottom < used and cursor < area.top:
        start = area.top
    return _Need(start, answer_h, used)


def _draw(
    question: FlowQuestion,
    params: LayoutParams,
    area: _Area,
    top: float,
    page_no: int,
    answer_h: float,
    block: tuple[LineBox, ...] | None = None,
) -> PlacedItem:
    mode = answer_mode(question)
    if block is not None:
        return _draw_formula(question, params, area, top, page_no, answer_h, block, mode)
    rows = _plain_rows(question, params, area)
    placed: list[PlacedLine] = []
    boxes: list[PlacedBox] = []
    rule_ops: list[tuple[object, ...]] = []
    cursor = top
    number = 1
    for index, row in enumerate(rows):
        row_h = max(params.line_height, row.min_height)
        if index == 0 and mode == "letter":
            row_h = max(row_h, params.letter_height)
        baseline = cursor - row_h + 4
        for run in row.runs:
            placed.append(PlacedLine(run.text, area.left + run.x, baseline))
        for mark in row.marks:
            box_y = cursor - row_h if mark.kind == "blank_inline" else cursor - mark.h
            boxes.append(
                PlacedBox(
                    question.order_no,
                    number,
                    page_no,
                    area.left + mark.x,
                    box_y,
                    mark.w,
                    mark.h,
                    mark.kind,
                )
            )
            number += 1
        for x1, x2 in row.rules:
            rule_y = cursor - row_h
            rule_ops.append(("r", area.left + x1, rule_y, area.left + x2, rule_y))
        if index == 0 and mode == "letter":
            boxes.append(
                PlacedBox(
                    question.order_no,
                    number,
                    page_no,
                    area.right - params.letter_width,
                    cursor - params.letter_height,
                    params.letter_width,
                    params.letter_height,
                    "letter",
                )
            )
            number += 1
        cursor -= row_h
    boxes.extend(_answer_boxes(question, params, area, cursor, page_no, answer_h, number))
    draw = tuple(rule_ops) or None
    return PlacedItem(
        question.order_no,
        question.question_version_id,
        page_no,
        tuple(placed),
        tuple(boxes),
        draw,
    )


def _blank_width(question: FlowQuestion, index: int, params: LayoutParams) -> float:
    widths = question.blank_widths
    if widths is not None and index < len(widths):
        return float(widths[index])
    return params.blank_width


def _blank_plan(
    question: FlowQuestion, params: LayoutParams, area: _Area
) -> tuple[tuple[float, int, float], ...]:
    """Left-to-right rows. Each item is the x offset, the row, and the width.

    Height and box coordinates both come from this plan.
    A non-empty row wraps when the next box would pass the content edge.
    An empty row still takes its first box, so a wide value cannot loop.
    """
    content_width = area.right - area.left
    gap = params.blank_gap
    cursor = 0.0
    row = 0
    placed: list[tuple[float, int, float]] = []
    for index in range(question.blank_count):
        width = _blank_width(question, index, params)
        if cursor > 0 and cursor + width > content_width:
            row += 1
            cursor = 0.0
        placed.append((cursor, row, width))
        cursor += width + gap
    return tuple(placed)


def _blank_boxes(
    question: FlowQuestion,
    params: LayoutParams,
    area: _Area,
    top: float,
    page_no: int,
) -> tuple[PlacedBox, ...]:
    boxes: list[PlacedBox] = []
    for index, (x_offset, row, width) in enumerate(_blank_plan(question, params, area)):
        boxes.append(
            PlacedBox(
                question.order_no,
                index + 1,
                page_no,
                area.left + x_offset,
                top - (row + 1) * params.blank_height - row * params.blank_gap,
                width,
                params.blank_height,
                "blanks",
            )
        )
    return tuple(boxes)


def _draw_formula(
    question: FlowQuestion,
    params: LayoutParams,
    area: _Area,
    top: float,
    page_no: int,
    answer_h: float,
    block: tuple[LineBox, ...],
    mode: str,
) -> PlacedItem:
    first = params.letter_height if mode == "letter" else 0.0
    ops, text_h = place_lines(block, area.left, top, params.line_height, first_row=first)
    cursor = top - text_h
    boxes = _line_slots(question, params, block, area.left, top, page_no, first)
    number = len(boxes) + 1
    if mode == "letter":
        boxes.append(
            PlacedBox(
                question.order_no,
                number,
                page_no,
                area.right - params.letter_width,
                top - params.letter_height,
                params.letter_width,
                params.letter_height,
                "letter",
            )
        )
        number += 1
    boxes.extend(_answer_boxes(question, params, area, cursor, page_no, answer_h, number))
    return PlacedItem(
        question.order_no,
        question.question_version_id,
        page_no,
        (),
        tuple(boxes),
        ops,
    )


def _line_slots(
    question: FlowQuestion,
    params: LayoutParams,
    lines: tuple[LineBox, ...],
    left: float,
    top: float,
    page_no: int,
    first: float,
) -> list[PlacedBox]:
    found: list[PlacedBox] = []
    cursor = top
    number = 1
    for index, line in enumerate(lines):
        row = row_extent(line, params.line_height, first if index == 0 else 0.0)
        baseline = cursor - row + line.descent
        for slot in line.slots:
            found.append(
                PlacedBox(
                    question.order_no,
                    number,
                    page_no,
                    left + slot.x,
                    baseline + slot.dy,
                    slot.w,
                    slot.h,
                    slot.kind,
                )
            )
            number += 1
        cursor -= row
    return found


def _formula_block(
    question: FlowQuestion, params: LayoutParams, area: _Area
) -> tuple[tuple[LineBox, ...] | None, FormulaStop | None]:
    option_text = "\n".join(question.options)
    if needs_structure(question.stem_parts, question.stem, question.option_parts, option_text):
        return None, FormulaStop(question.order_no, question.question_version_id, "formula_unstructured")
    if question.stem_parts is None:
        return None, None
    width = area.right - area.left
    first = width
    if answer_mode(question) == "letter":
        first = max(params.font_size, width - params.letter_width - 8)
    try:
        lines = layout_question(
            f"{question.order_no}. ",
            prepare_parts(question, params),
            option_rows(question.option_parts, question.options),
            size=float(params.font_size),
            first_width=first,
            width=width,
            option_cols=question.option_cols,
        )
    except FormulaFault as fault:
        code, _message = fault_message(question.question_version_id, fault.code, fault.command)
        return None, FormulaStop(question.order_no, question.question_version_id, code, fault.command)
    return lines, None


def _text_height(
    question: FlowQuestion,
    params: LayoutParams,
    area: _Area,
    block: tuple[LineBox, ...] | None = None,
) -> float:
    mode = answer_mode(question)
    if block is not None:
        first = params.letter_height if mode == "letter" else 0.0
        height = 0.0
        for index, line in enumerate(block):
            height += row_extent(line, params.line_height, first if index == 0 else 0.0)
        return height
    rows = _plain_rows(question, params, area)
    height = 0.0
    for index, plain in enumerate(rows):
        row = max(params.line_height, plain.min_height)
        if index == 0 and mode == "letter":
            row = max(row, params.letter_height)
        height += row
    return height


def _answer_height(question: FlowQuestion, params: LayoutParams, area: _Area) -> float:
    mode = answer_mode(question)
    if mode in {"letter", "letter_inline", "blank_inline"}:
        return 0.0
    if mode == "blanks" or question.space == "blanks":
        plan = _blank_plan(question, params, area)
        if not plan:
            return 0.0
        rows = plan[-1][1] + 1
        return rows * params.blank_height + (rows - 1) * params.blank_gap
    if question.box_height is not None and question.space in {"small", "medium", "large"}:
        return question.box_height
    if question.space == "small":
        return params.small_height
    if question.space == "medium":
        return params.medium_height
    return params.large_height


@dataclass(frozen=True)
class _Area:
    left: float
    right: float
    top: float
    bottom: float


def content_size(params: LayoutParams) -> tuple[float, float]:
    """Usable width and height. Width is the page minus the side margins."""
    area = _content(params)
    return (area.right - area.left, area.top - area.bottom)


def _qr_origin(params: LayoutParams, code: float, quiet: float) -> tuple[float, float]:
    """Module origin. Missing coordinates keep the top-right placement."""
    if params.qr_x is None or params.qr_y is None:
        return (
            params.page_width - params.margin_right - quiet - code,
            params.page_height - params.margin_top - quiet - code,
        )
    return (params.qr_x, params.qr_y)


def _content(params: LayoutParams) -> _Area:
    code = _QR_MODULES * params.qr_module
    quiet = params.qr_quiet_modules * params.qr_module
    header_clear = params.header_y - params.header_font_size - 6
    if params.qr_x is None or params.qr_y is None:
        qr_bottom = params.page_height - params.margin_top - quiet - code
        top = min(qr_bottom - 8, header_clear)
    else:
        block_bottom = params.qr_y - quiet
        block_top = params.qr_y + code + quiet
        top = header_clear
        if block_top > params.page_height / 2:
            top = min(top, block_bottom - 8)
    return _Area(
        left=params.margin_left,
        right=params.page_width - params.margin_right,
        top=top,
        bottom=params.margin_bottom,
    )


_BOX_SPACES = frozenset({"blanks", "small", "medium", "large", "full"})


def _stem_gap(question: FlowQuestion, params: LayoutParams) -> float:
    """Inline slots sit on the stem line and do not take a gap under it."""
    mode = answer_mode(question)
    if mode in _BOX_SPACES or mode in {"small", "medium", "large", "full"}:
        return params.box_top_gap
    return 0.0


def _answer_boxes(
    question: FlowQuestion,
    params: LayoutParams,
    area: _Area,
    cursor: float,
    page_no: int,
    answer_h: float,
    number: int = 1,
) -> tuple[PlacedBox, ...]:
    mode = answer_mode(question)
    if mode in {"letter", "letter_inline", "blank_inline"}:
        return ()
    top = cursor - _stem_gap(question, params)
    if mode == "blanks" or question.space == "blanks":
        boxes = _blank_boxes(question, params, area, top, page_no)
        return tuple(
            PlacedBox(box.order_no, number + index, box.page_no, box.x, box.y, box.w, box.h, box.kind)
            for index, box in enumerate(boxes)
        )
    if question.space in {"small", "medium", "large", "full"}:
        return (
            PlacedBox(
                question.order_no,
                1,
                page_no,
                area.left,
                top - answer_h,
                area.right - area.left,
                answer_h,
                question.space,
            ),
        )
    return ()


def _plain_rows(question: FlowQuestion, params: LayoutParams, area: _Area) -> tuple[PlainRow, ...]:
    """Stem rows may carry an inline slot. Option rows stay ordinary text."""
    width = area.right - area.left
    first = width
    if answer_mode(question) == "letter":
        first = max(params.font_size, width - params.letter_width - 8)
    rows = list(stem_rows(question, params, first, width, float(params.font_size)))
    options = tuple(option for option in question.options if option)
    for option_row in _plain_option_rows(options, width, params.font_size, question.option_cols):
        rows.append(PlainRow(tuple(TextRun(text, x) for text, x in option_row)))
    return tuple(rows)


def _plain_option_rows(
    options: tuple[str, ...], width: float, font_size: float, option_cols: str
) -> list[tuple[tuple[str, float], ...]]:
    spans = [_plain_span(option, font_size) for option in options]
    gap = max(font_size, 12.0)
    for cols in _column_trials(len(options), option_cols):
        if cols == 1:
            rows: list[tuple[tuple[str, float], ...]] = []
            for option in options:
                for line in _wrap(option, width, width, font_size):
                    rows.append(((line, 0.0),))
            return rows
        col_w = (width - (cols - 1) * gap) / cols
        if col_w <= 0 or any(broken or span > col_w for span, broken in spans):
            continue
        rows = []
        step = col_w + gap
        for start in range(0, len(options), cols):
            row = tuple(
                (_normalized(option), index * step)
                for index, option in enumerate(options[start : start + cols])
            )
            rows.append(row)
        return rows
    return []


def _plain_span(text: str, font_size: float) -> tuple[float, bool]:
    cleaned = _normalized(text)
    widest = 0.0
    for paragraph in cleaned.split("\n"):
        used = sum(_char_width(char, font_size) for char in paragraph)
        widest = max(widest, used)
    return widest, "\n" in cleaned


def _normalized(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ")


def _char_width(char: str, font_size: float) -> float:
    return font_size if ord(char) > 0x2E80 else font_size / 2


def _wrap(text: str, first_width: float, width: float, font_size: float) -> tuple[str, ...]:
    cleaned = _normalized(text)
    if cleaned.strip("\n") == "":
        return ("",)
    lines: list[str] = []
    limit = first_width
    for paragraph in cleaned.split("\n"):
        if paragraph == "":
            continue
        current: list[str] = []
        used = 0.0
        for char in paragraph:
            char_width = _char_width(char, font_size)
            if current and used + char_width > limit:
                lines.append("".join(current))
                current = [char]
                used = char_width
                limit = width
            else:
                current.append(char)
                used += char_width
        if current:
            lines.append("".join(current))
            limit = width
    return tuple(lines) or ("",)
