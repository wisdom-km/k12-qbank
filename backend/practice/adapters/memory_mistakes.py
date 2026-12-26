"""In-memory mistake rows. One source answer keeps one record."""

from __future__ import annotations

import threading

from backend.practice.domain.mistake import MistakeEvent, MistakeRecord


class MemoryMistakes:
    def __init__(self) -> None:
        self._rows: dict[str, MistakeRecord] = {}
        self._events: list[MistakeEvent] = []
        self._lock = threading.Lock()

    def get(self, mistake_id: str) -> MistakeRecord | None:
        with self._lock:
            return self._rows.get(mistake_id)

    def get_by_source(self, paper_id: str, order_no: int) -> MistakeRecord | None:
        with self._lock:
            return self._source(paper_id, order_no)

    def find_by_correction(self, paper_id: str, order_no: int) -> MistakeRecord | None:
        with self._lock:
            return self._bound("correction_paper_id", "correction_order_no", paper_id, order_no)

    def find_by_verification(self, paper_id: str, order_no: int) -> MistakeRecord | None:
        with self._lock:
            return self._bound("verification_paper_id", "verification_order_no", paper_id, order_no)

    def all_records(self) -> tuple[MistakeRecord, ...]:
        with self._lock:
            rows = list(self._rows.values())
        rows.sort(key=lambda row: (row.created_at, row.mistake_id), reverse=True)
        return tuple(rows)

    def events(self, mistake_id: str) -> tuple[MistakeEvent, ...]:
        with self._lock:
            found = [row for row in self._events if row.mistake_id == mistake_id]
        found.sort(key=lambda row: (row.occurred_at, row.event_id), reverse=True)
        return tuple(found)

    def commit(self, record: MistakeRecord, event: MistakeEvent | None, *, insert: bool) -> bool:
        with self._lock:
            if insert:
                if self._source(record.source_paper_id, record.source_order_no) is not None:
                    return False
                if record.mistake_id in self._rows:
                    return False
            elif record.mistake_id not in self._rows:
                return False
            self._rows[record.mistake_id] = record
            if event is not None:
                self._events.append(event)
            return True

    def drop_student(self, student_id: str) -> None:
        with self._lock:
            gone = {row.mistake_id for row in self._rows.values() if row.student_id == student_id}
            self._rows = {key: row for key, row in self._rows.items() if key not in gone}
            self._events = [row for row in self._events if row.mistake_id not in gone]

    def _source(self, paper_id: str, order_no: int) -> MistakeRecord | None:
        for row in self._rows.values():
            if row.source_paper_id == paper_id and row.source_order_no == order_no:
                return row
        return None

    def _bound(self, paper_field: str, order_field: str, paper_id: str, order_no: int) -> MistakeRecord | None:
        if not paper_id:
            return None
        for row in self._rows.values():
            if getattr(row, paper_field) == paper_id and int(getattr(row, order_field)) == order_no:
                return row
        return None
