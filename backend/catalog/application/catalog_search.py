"""Filter an already loaded catalog. This module does not read knowledge tags."""

from __future__ import annotations

from dataclasses import dataclass

from backend.catalog.domain.snapshot import ApprovalSnapshot

DIFFICULTIES = frozenset({"", "basic", "medium", "hard"})
FILTER_DIFFICULTIES = frozenset({"basic", "medium", "hard"})


@dataclass(frozen=True)
class CatalogFilter:
    point_id: str = ""
    chapter: str = ""
    question_type: str = ""
    difficulty: str = ""
    subject_id: str = ""

    @property
    def restricts_point(self) -> bool:
        return bool(self.point_id)


def difficulty_rejected(value: str) -> bool:
    """A non-empty difficulty filter must be basic, medium, or hard."""
    if value == "":
        return False
    return value not in FILTER_DIFFICULTIES


def kept(
    row: ApprovalSnapshot,
    chapter_title: str,
    query: CatalogFilter,
    tagged: frozenset[str] | None,
) -> bool:
    """tagged is None when no point is selected. A set keeps only those approved ids."""
    if query.restricts_point:
        allowed = tagged or frozenset()
        if row.question_version_id not in allowed:
            return False
        if row.retired or not row.question_approved or not row.answer_approved:
            return False
    if query.subject_id and row.subject_id != query.subject_id:
        return False
    if query.question_type and row.type != query.question_type:
        return False
    if query.difficulty and row.difficulty != query.difficulty:
        return False
    needle = query.chapter.strip()
    if needle:
        hay = chapter_title.strip()
        if hay != needle and needle not in hay:
            return False
    return True
