"""Choose an inline writing slot or a separate light box. The answer is never drawn."""

from __future__ import annotations

import re
from dataclasses import dataclass

_BLANKS = re.compile(r"_{2,}")
_EMPTY_PAREN = re.compile(r"[(（][ \t\u3000]*[)）]")
_CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩"


@dataclass(frozen=True)
class TextRun:
    text: str
    x: float


@dataclass(frozen=True)
class Mark:
    kind: str
    x: float
    w: float
    h: float


@dataclass(frozen=True)
class PlainRow:
    runs: tuple[TextRun, ...]
    marks: tuple[Mark, ...] = ()
    rules: tuple[tuple[float, float], ...] = ()
    min_height: float = 0.0


def answer_mode(question: object) -> str:
    """letter, letter_inline, blanks, blank_inline, or the original space."""
    style = _style(question)
    space = str(getattr(question, "space", ""))
    if space == "letter":
        if style == "box" or not has_empty_paren(question):
            return "letter"
        return "letter_inline"
    if space == "blanks":
        if style == "box":
            return "blanks"
        if style == "inline" or (style == "auto" and _auto_blank(question)):
            return "blank_inline"
        return "blanks"
    return space


def effective_style(question: object) -> str:
    """inline when the writing slot sits in the stem. Otherwise box."""
    if answer_mode(question) in {"letter_inline", "blank_inline"}:
        return "inline"
    return "box"


def has_empty_paren(question: object) -> bool:
    parts = getattr(question, "stem_parts", None)
    if parts is not None:
        return any(kind == "text" and _EMPTY_PAREN.search(str(value)) for kind, value in parts)
    return _EMPTY_PAREN.search(str(getattr(question, "stem", ""))) is not None


def label_blanks(stem: str) -> str:
    """One short cue, or （①）（②）… so a box below is not a second copy of the line."""
    matches = list(_BLANKS.finditer(stem))
    total = len(matches)
    if total == 0:
        return stem
    index = 0

    def repl(_match: re.Match[str]) -> str:
        nonlocal index
        current = index
        index += 1
        if total == 1:
            return "___"
        if current < len(_CIRCLED):
            return "（" + _CIRCLED[current] + "）"
        return "（" + str(current + 1) + "）"

    return _BLANKS.sub(repl, stem)


def prepare_parts(question: object, params: object) -> tuple[tuple[str, str], ...]:
    """Rewrite structured text. Math parts stay untouched."""
    parts = tuple(getattr(question, "stem_parts", ()) or ())
    mode = answer_mode(question)
    if mode == "letter_inline":
        return _gap_last_paren(parts, params)
    if mode == "blank_inline":
        return _gap_blanks(parts, question, params)
    if mode == "blanks":
        return _label_parts(parts)
    return parts


def stem_rows(question: object, params: object, first_width: float, width: float, font_size: float) -> tuple[PlainRow, ...]:
    """Wrap the numbered stem. An inline slot never breaks in the middle."""
    rows = _wrap_tokens(_stem_tokens(question, params), first_width, width, font_size)
    return tuple(rows)


def _style(question: object) -> str:
    raw = getattr(question, "answer_style", None)
    if raw in {None, ""}:
        return "auto"
    text = str(raw).strip()
    if text in {"auto", "inline", "box"}:
        return text
    return "auto"


def _auto_blank(question: object) -> bool:
    stem = str(getattr(question, "stem", ""))
    found = _BLANKS.findall(stem)
    count = int(getattr(question, "blank_count", 0) or 0)
    if not found or len(found) != count:
        return False
    widths = getattr(question, "blank_widths", None)
    if widths and any(float(item) > 120 for item in widths):
        return False
    return _answer_is_short(str(getattr(question, "answer_text", "") or ""), count)


def _answer_is_short(text: str, count: int) -> bool:
    if "\\frac" in text or "\\dfrac" in text or "\n" in text or "\r" in text:
        return False
    if count <= 1:
        separators = text.count(",") + text.count("，") + text.count(";") + text.count("；")
        if separators > 1:
            return False
        return len(_compact(text)) <= 8
    parts = re.split(r"[;；]", text)
    if len(parts) == 1 and ("," in text or "，" in text):
        parts = re.split(r"[,，]", text)
    for part in parts:
        if "\\frac" in part or "\\dfrac" in part:
            return False
        if len(_compact(part)) > 6:
            return False
    return True


def _compact(text: str) -> str:
    return "".join(text.split())


def _inline_width(question: object, index: int, params: object) -> float:
    widths = getattr(question, "blank_widths", None)
    if widths is not None and index < len(widths):
        return float(widths[index])
    blank = float(getattr(params, "blank_width"))
    return max(72.0, min(blank, 110.0))


def _stem_tokens(question: object, params: object) -> list[object]:
    mode = answer_mode(question)
    prefix = str(getattr(question, "order_no", 1)) + ". "
    stem = str(getattr(question, "stem", ""))
    if mode == "blanks":
        return [("text", prefix + label_blanks(stem))]
    if mode == "letter_inline":
        match = _last_paren(stem)
        if match is None:
            return [("text", prefix + stem)]
        tokens: list[object] = []
        before = prefix + stem[: match.start()]
        after = stem[match.end() :]
        if before:
            tokens.append(("text", before))
        tokens.append(("letter", float(getattr(params, "letter_width")), float(getattr(params, "letter_height"))))
        if after:
            tokens.append(("text", after))
        return tokens
    if mode == "blank_inline":
        return _blank_tokens(prefix, stem, question, params)
    return [("text", prefix + stem)]


def _blank_tokens(prefix: str, stem: str, question: object, params: object) -> list[object]:
    tokens: list[object] = [("text", prefix)]
    cursor = 0
    index = 0
    height = float(getattr(params, "blank_height"))
    for match in _BLANKS.finditer(stem):
        if match.start() > cursor:
            tokens.append(("text", stem[cursor : match.start()]))
        tokens.append(("blank", _inline_width(question, index, params), height))
        index += 1
        cursor = match.end()
    if cursor < len(stem):
        tokens.append(("text", stem[cursor:]))
    if index == 0:
        for number in range(max(int(getattr(question, "blank_count", 1) or 1), 1)):
            tokens.append(("text", " "))
            tokens.append(("blank", _inline_width(question, number, params), height))
    return tokens


def _last_paren(text: str) -> re.Match[str] | None:
    found = list(_EMPTY_PAREN.finditer(text))
    if not found:
        return None
    return found[-1]


def _gap_last_paren(parts: tuple[tuple[str, str], ...], params: object) -> tuple[tuple[str, str], ...]:
    hits: list[tuple[int, re.Match[str]]] = []
    for index, (kind, value) in enumerate(parts):
        if kind != "text":
            continue
        for match in _EMPTY_PAREN.finditer(value):
            hits.append((index, match))
    if not hits:
        return parts
    index, match = hits[-1]
    value = parts[index][1]
    gap = "letter_inline:" + _num(getattr(params, "letter_width")) + ":" + _num(getattr(params, "letter_height"))
    rewritten = (
        *parts[:index],
        ("text", value[: match.start()]),
        ("gap", gap),
        ("text", value[match.end() :]),
        *parts[index + 1 :],
    )
    return tuple((kind, text) for kind, text in rewritten if kind != "text" or text)


def _gap_blanks(
    parts: tuple[tuple[str, str], ...], question: object, params: object
) -> tuple[tuple[str, str], ...]:
    height = _num(getattr(params, "blank_height"))
    out: list[tuple[str, str]] = []
    index = 0
    for kind, value in parts:
        if kind != "text":
            out.append((kind, value))
            continue
        cursor = 0
        for match in _BLANKS.finditer(value):
            if match.start() > cursor:
                out.append(("text", value[cursor : match.start()]))
            width = _num(_inline_width(question, index, params))
            out.append(("gap", "blank_inline:" + width + ":" + height))
            index += 1
            cursor = match.end()
        if cursor < len(value):
            out.append(("text", value[cursor:]))
    if index == 0:
        for number in range(max(int(getattr(question, "blank_count", 1) or 1), 1)):
            width = _num(_inline_width(question, number, params))
            out.append(("text", " "))
            out.append(("gap", "blank_inline:" + width + ":" + height))
    return tuple(out)


def _label_parts(parts: tuple[tuple[str, str], ...]) -> tuple[tuple[str, str], ...]:
    texts = [value for kind, value in parts if kind == "text"]
    total = sum(len(_BLANKS.findall(value)) for value in texts)
    if total == 0:
        return parts
    index = 0

    def repl(_match: re.Match[str]) -> str:
        nonlocal index
        current = index
        index += 1
        if total == 1:
            return "___"
        if current < len(_CIRCLED):
            return "（" + _CIRCLED[current] + "）"
        return "（" + str(current + 1) + "）"

    out: list[tuple[str, str]] = []
    for kind, value in parts:
        if kind == "text":
            out.append((kind, _BLANKS.sub(repl, value)))
        else:
            out.append((kind, value))
    return tuple(out)


def _wrap_tokens(tokens: list[object], first: float, width: float, font_size: float) -> list[PlainRow]:
    rows: list[PlainRow] = []
    runs: list[TextRun] = []
    marks: list[Mark] = []
    rules: list[tuple[float, float]] = []
    buf: list[str] = []
    buf_x = 0.0
    used = 0.0
    min_h = 0.0
    limit = first

    def commit() -> None:
        nonlocal buf
        if buf:
            runs.append(TextRun("".join(buf), buf_x))
            buf = []

    def flush() -> None:
        nonlocal runs, marks, rules, buf, used, min_h, limit
        commit()
        if runs or marks or rules:
            rows.append(PlainRow(tuple(runs), tuple(marks), tuple(rules), min_h))
        runs = []
        marks = []
        rules = []
        buf = []
        used = 0.0
        min_h = 0.0
        limit = width

    def add_char(char: str) -> None:
        nonlocal used, buf_x
        advance = _char_width(char, font_size)
        if (runs or marks or rules or buf) and used + advance > limit:
            flush()
        if not buf:
            buf_x = used
        buf.append(char)
        used += advance

    for token in tokens:
        kind = token[0]
        if kind == "text":
            cleaned = str(token[1]).replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ")
            for char in cleaned:
                if char == "\n":
                    if runs or marks or rules or buf:
                        flush()
                    continue
                add_char(char)
            continue
        atom_w = float(token[1])
        atom_h = float(token[2])
        extra = atom_w
        if kind == "letter":
            extra = _char_width("(", font_size) + atom_w + _char_width(")", font_size)
        if (runs or marks or rules or buf) and used + extra > limit:
            flush()
        commit()
        if kind == "letter":
            open_w = _char_width("(", font_size)
            runs.append(TextRun("(", used))
            marks.append(Mark("letter_inline", used + open_w, atom_w, atom_h))
            runs.append(TextRun(")", used + open_w + atom_w))
            min_h = max(min_h, atom_h)
        else:
            marks.append(Mark("blank_inline", used, atom_w, atom_h))
            rules.append((used, used + atom_w))
            min_h = max(min_h, atom_h + 6)
        used += extra
    flush()
    if rows:
        return rows
    return [PlainRow((TextRun("", 0.0),), (), (), 0.0)]


def _char_width(char: str, font_size: float) -> float:
    return font_size if ord(char) > 0x2E80 else font_size / 2


def _num(value: object) -> str:
    number = float(value)  # type: ignore[arg-type]
    if number == int(number):
        return str(int(number))
    return str(number)
