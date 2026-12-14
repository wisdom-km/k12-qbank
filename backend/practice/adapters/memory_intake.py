"""In-memory intake pages. One current row per paper and page."""

from __future__ import annotations

import threading
from collections.abc import Sequence
from dataclasses import replace as replace_row

from backend.kernel.result import StoreFault
from backend.practice.domain.intake_page import IntakePage


class MemoryIntake:
    def __init__(self) -> None:
        self._rows: dict[str, IntakePage] = {}
        self._lock = threading.Lock()

    def get(self, intake_id: str) -> IntakePage | None:
        with self._lock:
            return self._rows.get(intake_id)

    def current(self, paper_id: str, page_no: int) -> IntakePage | None:
        with self._lock:
            return self._current(paper_id, page_no)

    def current_unlocked(self, paper_id: str, page_no: int) -> IntakePage | None:
        """Read one live row without the intake lock. Callers already hold the decision lock."""
        return self._current(paper_id, page_no)

    def currents(self, paper_id: str) -> tuple[IntakePage, ...]:
        with self._lock:
            rows = [row for row in self._rows.values() if row.paper_id == paper_id and row.superseded_at is None]
        return tuple(sorted(rows, key=lambda row: row.page_no))

    def currents_of_many(self, paper_ids: Sequence[str]) -> dict[str, tuple[IntakePage, ...]]:
        wanted = [str(item) for item in paper_ids if str(item).strip()]
        with self._lock:
            grouped: dict[str, list[IntakePage]] = {paper_id: [] for paper_id in wanted}
            for row in self._rows.values():
                if row.paper_id in grouped and row.superseded_at is None:
                    grouped[row.paper_id].append(row)
        return {
            paper_id: tuple(sorted(rows, key=lambda row: row.page_no))
            for paper_id, rows in grouped.items()
        }

    def all_pages(self) -> tuple[IntakePage, ...]:
        with self._lock:
            return tuple(self._rows.values())

    def drop_paper(self, paper_id: str) -> tuple[str, ...]:
        with self._lock:
            gone = [row.file_id for row in self._rows.values() if row.paper_id == paper_id]
            self._rows = {key: row for key, row in self._rows.items() if row.paper_id != paper_id}
        return tuple(gone)

    def history(self, paper_id: str) -> tuple[IntakePage, ...]:
        """Every photo for this paper, including replaced ones."""
        with self._lock:
            rows = [row for row in self._rows.values() if row.paper_id == paper_id]
        return tuple(sorted(rows, key=lambda row: (row.page_no, row.uploaded_at, row.intake_id)))

    def file_purpose(self, file_id: str) -> str | None:
        """Memory has no files table. A page row cannot be rewritten here."""
        return None

    def count(self) -> int:
        with self._lock:
            return len(self._rows)

    def unarchived(self) -> tuple[IntakePage, ...]:
        with self._lock:
            rows = [row for row in self._rows.values() if row.archived_at is None]
        return tuple(sorted(rows, key=lambda row: (row.paper_id, row.page_no, row.intake_id)))

    def mark_archived(self, intake_ids: tuple[str, ...], archived_at: str) -> None:
        wanted = set(intake_ids)
        if not wanted:
            return
        with self._lock:
            for intake_id in wanted:
                row = self._rows.get(intake_id)
                if row is not None and row.archived_at is None:
                    self._rows[intake_id] = replace_row(row, archived_at=archived_at)

    def count_open_file(self, file_id: str) -> int:
        with self._lock:
            return sum(
                1
                for row in self._rows.values()
                if row.file_id == file_id and row.archived_at is None
            )

    def find_active_by_checksum(self, checksum: str) -> tuple[IntakePage, ...]:
        with self._lock:
            return self._active_by_checksum(checksum)

    def place(self, row: IntakePage, *, replace: bool) -> IntakePage:
        with self._lock:
            if row.superseded_at is None and self._owned_elsewhere(row):
                raise StoreFault("intake_ownership_conflict")
            current = self._current(row.paper_id, row.page_no)
            if (
                row.superseded_at is None
                and current is not None
                and current.checksum == row.checksum
                and not current.archived_at
            ):
                return current
            if current is not None and not replace:
                raise StoreFault("page_already_received")
            if current is not None:
                self._rows[current.intake_id] = replace_row(current, superseded_at=row.uploaded_at)
            self._rows[row.intake_id] = row
            return row

    def _active_by_checksum(self, checksum: str) -> tuple[IntakePage, ...]:
        return tuple(
            row
            for row in self._rows.values()
            if row.superseded_at is None and row.checksum == checksum
        )

    def _owned_elsewhere(self, row: IntakePage) -> bool:
        for other in self._active_by_checksum(row.checksum):
            if (other.paper_id, other.page_no) != (row.paper_id, row.page_no):
                return True
        return False

    def _current(self, paper_id: str, page_no: int) -> IntakePage | None:
        for row in self._rows.values():
            if row.paper_id == paper_id and row.page_no == page_no and row.superseded_at is None:
                return row
        return None
