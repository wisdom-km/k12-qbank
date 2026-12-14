"""Reuse read-only grant, snapshot, and publication answers inside one request.

Personalized papers still apply each student's own permission. The shared
candidate reads are not cached past the request, and nothing is shared across
teachers.
"""

from __future__ import annotations


class SnapshotReuse:
    def __init__(self, inner: object) -> None:
        self._inner = inner
        self._snapshots: dict[str, object] = {}

    def read_snapshot(self, version_id: str) -> object:
        key = str(version_id)
        if key not in self._snapshots:
            self._snapshots[key] = self._inner.read_snapshot(key)  # type: ignore[attr-defined]
        return self._snapshots[key]

    def __getattr__(self, name: str) -> object:
        return getattr(self._inner, name)


class GrantReuse:
    def __init__(self, inner: object) -> None:
        self._inner = inner
        self._allow: dict[tuple[str, str, str], bool] = {}

    def allow(self, teacher_id: str, student_id: str, subject_id: str) -> bool:
        key = (str(teacher_id), str(student_id), str(subject_id))
        if key not in self._allow:
            self._allow[key] = bool(self._inner.allow(teacher_id, student_id, subject_id))  # type: ignore[attr-defined]
        return self._allow[key]

    def __getattr__(self, name: str) -> object:
        return getattr(self._inner, name)


class PublicationReuse:
    def __init__(self, inner: object) -> None:
        self._inner = inner
        self._active: dict[tuple[str, str], object] = {}

    def active_of(self, question_version_id: str, answer_version_id: str) -> object:
        key = (str(question_version_id), str(answer_version_id))
        if key not in self._active:
            self._active[key] = self._inner.active_of(question_version_id, answer_version_id)  # type: ignore[attr-defined]
        return self._active[key]

    def __getattr__(self, name: str) -> object:
        return getattr(self._inner, name)
