"""Whole-question stem used when a draft is staged or compared on re-import.

An empty subquestion list stays identical to the top-level stem. No I/O.
"""

from __future__ import annotations

from backend.catalog.application.answer_text import plain_parts
from backend.catalog.domain.formula_parts import draft_stem_parts
from backend.catalog.domain.validate import QuestionDraft


def question_stem_parts(question: QuestionDraft) -> tuple[tuple[str, str], ...]:
    """Structured stem. Subquestion math stays a math fragment."""
    if not question.subquestions:
        return draft_stem_parts(question.stem)
    rows: list[tuple[str, str]] = list(draft_stem_parts(question.stem))
    for sub in question.subquestions:
        if rows:
            rows.append(("text", "\n"))
        label = _label(sub.number)
        if label:
            rows.append(("text", label + " "))
        rows.extend(draft_stem_parts(sub.stem))
        for option in sub.options:
            rows.append(("text", "\n" + f"{option.key}. "))
            rows.extend(draft_stem_parts(option.content))
    return tuple(rows)


def question_stem_plain(question: QuestionDraft) -> str:
    """Plain stem in the same order as question_stem_parts."""
    if not question.subquestions:
        return plain_parts(question.stem)
    return "".join(value for _kind, value in question_stem_parts(question))


def _label(number: str) -> str:
    """Match answer sub-question labels. A number already in parentheses stays."""
    num = number.strip()
    if not num:
        return ""
    if (num.startswith("(") and num.endswith(")")) or (num.startswith("（") and num.endswith("）")):
        return num
    return "(" + num + ")"
