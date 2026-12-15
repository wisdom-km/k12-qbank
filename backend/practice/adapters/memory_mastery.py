"""In-memory mastery rows. A confirmation stores the digest from that moment."""

from __future__ import annotations

import threading

from backend.practice.domain.mastery import MasteryRecord


class MemoryMastery:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._rows: dict[str, MasteryRecord] = {}

    def rows_of(self, student_id: str, subject_id: str) -> tuple[MasteryRecord, ...]:
        with self._lock:
            found = [
                row
                for row in self._rows.values()
                if row.student_id == student_id and row.subject_id == subject_id
            ]
        found.sort(key=lambda row: (row.target_kind, row.target_id))
        return tuple(found)

    def count(self) -> int:
        with self._lock:
            return len(self._rows)

    def save_many(self, rows: tuple[MasteryRecord, ...]) -> tuple[MasteryRecord, ...]:
        saved: list[MasteryRecord] = []
        with self._lock:
            for row in rows:
                saved.append(self._put(row))
        return tuple(saved)

    def drop_student(self, student_id: str) -> None:
        with self._lock:
            self._rows = {
                key: row for key, row in self._rows.items() if row.student_id != student_id
            }

    def _put(self, row: MasteryRecord) -> MasteryRecord:
        for existing in self._rows.values():
            if _same_target(existing, row):
                kept = MasteryRecord(
                    record_id=existing.record_id,
                    student_id=row.student_id,
                    subject_id=row.subject_id,
                    target_kind=row.target_kind,
                    target_id=row.target_id,
                    suggested_level=row.suggested_level,
                    confirmed_level=row.confirmed_level,
                    evidence_count=row.evidence_count,
                    verified_count=row.verified_count,
                    evidence_digest=row.evidence_digest,
                    teacher_note=row.teacher_note,
                    confirmed_by=row.confirmed_by,
                    confirmed_at=row.confirmed_at,
                    updated_at=row.updated_at,
                )
                self._rows[existing.record_id] = kept
                return kept
        self._rows[row.record_id] = row
        return row


def _same_target(left: MasteryRecord, right: MasteryRecord) -> bool:
    return (
        left.student_id == right.student_id
        and left.subject_id == right.subject_id
        and left.target_kind == right.target_kind
        and left.target_id == right.target_id
    )
