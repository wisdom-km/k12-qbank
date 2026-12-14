"""Shared rate rules. Partial credit is not full credit. A zero denominator stays unset."""

from __future__ import annotations

ABILITIES = (
    ("concept", "概念基础"),
    ("calculation", "运算准确"),
    ("reasoning", "逻辑思维"),
    ("presentation", "解答规范"),
    ("reading", "读题审题"),
    ("application", "综合应用"),
)
TYPE_DIM = {
    "single_choice": "concept",
    "multiple_choice": "concept",
    "fill_blank": "calculation",
    "solution": "reasoning",
    "composite": "application",
}
SCORE_NOTE = "完全正确率按全对题除以有效已判题，部分对不折半"
RECHECK_NOTICE = "部分试卷正在复核，暂不计入正式成绩"
NO_COMPLETE_PAPER = "暂无有效完整卷成绩"


def percent(numerator: int, denominator: int) -> float | None:
    """Hundred-based rate after the counts are final. Zero denominator is unset."""
    if denominator <= 0:
        return None
    return round(numerator / denominator * 100, 1)


def grading_percent(confirmed: int, expected: int) -> float | None:
    """Judged items over items that should be judged. Nothing judged stays unset."""
    if confirmed <= 0 or expected <= 0:
        return None
    return round(confirmed / expected * 100, 1)


def intake_percent(received: int, expected: int) -> float | None:
    """Owned pages over expected pages. No expected pages, or none received, stays unset."""
    if received <= 0 or expected <= 0:
        return None
    return round(received / expected * 100, 1)
