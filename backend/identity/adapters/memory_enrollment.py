"""In-memory academic settings, subject rows, and enrollment events."""

from __future__ import annotations

from datetime import datetime

from backend.identity.domain.academic_settings import AcademicSettings, default_settings
from backend.identity.domain.records import EnrollmentEvent


class MemoryAcademic:
    def __init__(self) -> None:
        self._row = default_settings()

    def read(self) -> AcademicSettings:
        return self._row

    def save(self, row: AcademicSettings) -> AcademicSettings:
        self._row = row
        return row


class MemorySubjects:
    def __init__(self) -> None:
        self._rows: dict[str, list[str]] = {}

    def list_for(self, student_id: str) -> tuple[str, ...]:
        return tuple(self._rows.get(student_id, ()))

    def replace(self, student_id: str, subject_ids: tuple[str, ...] | list[str], at: datetime) -> None:
        del at
        self._rows[student_id] = list(dict.fromkeys(subject_ids))

    def drop_student(self, student_id: str) -> None:
        self._rows.pop(student_id, None)


class MemoryEvents:
    def __init__(self) -> None:
        self._rows: list[EnrollmentEvent] = []

    def add(self, event: EnrollmentEvent) -> None:
        self._rows.append(event)

    def list_for(self, student_id: str) -> tuple[EnrollmentEvent, ...]:
        chosen = [row for row in self._rows if row.student_id == student_id]
        chosen.sort(key=lambda row: (row.occurred_at, row.event_id))
        return tuple(chosen)

    def drop_student(self, student_id: str) -> None:
        self._rows = [row for row in self._rows if row.student_id != student_id]
