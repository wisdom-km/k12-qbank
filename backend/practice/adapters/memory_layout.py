"""In-memory question layout overrides."""

from __future__ import annotations

from collections.abc import Sequence

from backend.practice.domain.layout_override import QuestionLayoutOverride


class MemoryLayoutOverrides:
    def __init__(self) -> None:
        self._rows: dict[str, QuestionLayoutOverride] = {}

    def get(self, question_version_id: str) -> QuestionLayoutOverride | None:
        return self._rows.get(question_version_id)

    def get_many(self, question_version_ids: Sequence[str]) -> dict[str, QuestionLayoutOverride]:
        return {item: self._rows[item] for item in question_version_ids if item in self._rows}

    def save(self, override: QuestionLayoutOverride, updated_by: str) -> None:
        del updated_by
        self._rows[override.question_version_id] = override

    def delete(self, question_version_id: str) -> bool:
        return self._rows.pop(question_version_id, None) is not None

    def ids(self) -> tuple[str, ...]:
        return tuple(sorted(self._rows))
