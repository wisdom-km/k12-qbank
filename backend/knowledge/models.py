"""Knowledge catalog records. Plain data. No database types.

Columns follow ADR 0015 and ADR 0016. A display name is a teacher-confirmed
label. This module has no suggestion field and no model-origin field.
"""

from __future__ import annotations

from dataclasses import dataclass

PRIMARY = "primary"
SUPPORT = "support"
ROLES = frozenset({PRIMARY, SUPPORT})
COMPOSITE = "composite"
FAULT_CODES = frozenset({
    "invalid",
    "duplicate",
    "not_found",
    "referenced",
    "not_approved",
    "invalid_role",
    "primary_taken",
    "support_only",
    "subject_mismatch",
    "knowledge_cycle_detected",
    "permission_denied",
    "pack_preview_required",
    "pack_preview_changed",
    "validation_failed",
})


GRADE_BANDS = frozenset({"primary", "junior", "senior"})


POINT_STATUSES = frozenset({"draft", "approved", "retired"})
CARD_STATUSES = frozenset({"draft", "pending_review", "approved", "retired"})
CARD_TYPES = frozenset({"concept", "formula", "method", "confusion", "example"})
SCOPES = frozenset({"org_standard", "teacher_private"})
ORIGINS = frozenset({"manual", "import", "ocr", "ai_draft"})
NODE_TYPES = frozenset({"edition", "volume", "chapter", "section", "lesson"})


@dataclass(frozen=True)
class KnowledgePoint:
    knowledge_point_id: str
    subject_id: str
    display_name: str
    chapter_name: str
    grade_band: str = "junior"
    parent_id: str = ""
    prerequisite_ids: tuple[str, ...] = ()
    status: str = "approved"
    current_version: int = 1
    merged_into_id: str = ""


@dataclass(frozen=True)
class Method:
    method_id: str
    subject_id: str
    display_name: str
    status: str = "approved"
    current_version: int = 1


@dataclass(frozen=True)
class TextbookNode:
    node_id: str
    subject_id: str
    edition: str
    volume: str
    parent_id: str
    node_type: str
    title: str
    sort_order: int = 0
    status: str = "approved"


@dataclass(frozen=True)
class KnowledgeCard:
    card_id: str
    card_type: str
    subject_id: str
    title: str
    scope: str = "org_standard"
    owner_user_id: str = ""
    point_ids: tuple[str, ...] = ()
    method_id: str = ""
    status: str = "draft"
    active_version_no: int = 0
    latest_version_no: int = 1
    origin: str = "manual"
    source_ref: str = ""
    created_by: str = ""
    created_at: str = ""


@dataclass(frozen=True)
class CardVersion:
    card_id: str
    version_no: int
    title: str
    sections: tuple[tuple[str, str], ...]
    source_book: str = ""
    source_page: str = ""
    ocr_crop_file_id: str = ""
    confidence: float | None = None
    uncertainty_reason: str = ""
    is_major_revision: bool = False
    review_status: str = "draft"
    created_by: str = ""
    created_at: str = ""
    approved_by: str = ""
    approved_at: str = ""


@dataclass(frozen=True)
class QuestionKnowledge:
    question_version_id: str
    knowledge_point_id: str
    role: str


@dataclass(frozen=True)
class QuestionMethod:
    question_version_id: str
    method_id: str


@dataclass(frozen=True)
class ApprovedQuestion:
    """One approved catalog question a tag may cite.

    structure is how the tagger tells a composite version from any other.
    It is not a column of question_knowledge.
    """

    question_version_id: str
    subject_id: str
    structure: str


class KnowledgeFault(Exception):
    """Business refusal, same shape as identity's Conflict.

    Callers match .code. The exception text is that code.
    .message is optional log text and is not an API body.
    """

    def __init__(self, code: str, message: str = "", extra: dict[str, object] | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.message = message
        self.extra = {} if extra is None else extra
