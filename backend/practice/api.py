"""Public practice types. Other slices import this module and nothing under it.

ConfirmCommand.operation_key follows one rule: the same key with the same
content returns the original confirmation, and the same key with different
content is refused. The review version is checked apart from the key.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from backend.practice.application.paper_access import may_open_paper
from backend.practice.domain.confirm import Confirmation, OperationKey
from backend.practice.domain.decision import review_threshold
from backend.practice.domain.formula import plain_has_command, unsupported_commands
from backend.practice.domain.layout_params import LayoutError, load_layout
from backend.practice.domain.paper import Paper

__all__ = [
    "may_open_paper",
    "AttemptView",
    "ConfirmCommand",
    "Confirmation",
    "IssuePaperCommand",
    "OpenedPaper",
    "OperationKey",
    "Paper",
    "current_review_threshold",
    "paper_layout_problem",
    "plain_has_command",
    "unsupported_commands",
]


def current_review_threshold() -> float:
    """The cutoff adopt-confident already uses. A request may override the environment."""
    from backend.ai.api import slot_review_threshold

    override = slot_review_threshold()
    if override is not None:
        return override
    return review_threshold(os.environ.get("K12_AI_REVIEW_THRESHOLD", ""))


def paper_layout_problem() -> tuple[str, str]:
    """Return (outcome, message). Both are empty when the layout file is valid.

    The outcome is ``layout_invalid:<field>``. The message names that field.
    """
    loaded = load_layout()
    if isinstance(loaded, LayoutError):
        return "layout_invalid:" + loaded.field, loaded.message
    return "", ""


@dataclass(frozen=True)
class IssuePaperCommand:
    teacher_id: str
    student_id: str
    subject_id: str
    question_version_id: str
    review_version_id: str
    qr_printed: bool = False
    printed_external_id: str = ""
    slots_per_page: int = 1
    layout_kind: str = "slots"
    paper_title: str = ""
    heading: str = ""
    batch_id: str = ""
    grade_snapshot: str = ""
    term_key: str = ""
    class_name_snapshot: str = ""


@dataclass(frozen=True)
class AttemptView:
    """The pending row the page may show. The student number stays on the paper."""

    fixture_answer_id: str
    paper_id: str
    sub_question_id: str
    review_version_id: str
    status: str
    answer_text: str = ""


@dataclass(frozen=True)
class OpenedPaper:
    """One issued paper. render_code is set when the PDF was not stored."""

    paper: Paper
    fixture_answer_id: str
    render_code: str | None
    render_message: str = ""


@dataclass(frozen=True)
class ConfirmCommand:
    """operation_key: same key + same content returns the original; same key + different content is refused."""

    operation_key: str
    paper_id: str
    sub_question_id: str
    teacher_id: str
    review_version_id: str
    decision: str
    fixture_answer_id: str
