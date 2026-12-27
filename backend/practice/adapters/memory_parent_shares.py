"""In-memory parent share links. Tests and the empty-DSN process use this."""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import TypeVar

from backend.practice.domain.parent_share import ParentShare

T = TypeVar("T")


class MemoryParentShares:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._rows: dict[str, ParentShare] = {}
        self._by_token: dict[str, str] = {}

    def add(self, row: ParentShare) -> None:
        self.save(row)

    def save(self, row: ParentShare) -> None:
        with self._lock:
            self._rows[row.share_id] = row
            self._by_token[row.token_hash] = row.share_id

    def change(self, share_id: str, work: Callable[[ParentShare | None], tuple[ParentShare | None, T]]) -> T:
        """Read and write one link under the lock. A None row writes nothing."""
        with self._lock:
            row, result = work(self._rows.get(share_id))
            if row is not None:
                self._rows[row.share_id] = row
            return result

    def find_token(self, token_hash: str) -> ParentShare | None:
        with self._lock:
            share_id = self._by_token.get(token_hash)
            if share_id is None:
                return None
            return self._rows.get(share_id)

    def find_id(self, share_id: str) -> ParentShare | None:
        with self._lock:
            return self._rows.get(share_id)

    def list_student(self, student_id: str, subject_id: str) -> tuple[ParentShare, ...]:
        with self._lock:
            rows = [
                row
                for row in self._rows.values()
                if row.student_id == student_id and row.subject_id == subject_id
            ]
        rows.sort(key=lambda row: (row.created_at, row.share_id), reverse=True)
        return tuple(rows)

    def drop_student(self, student_id: str) -> None:
        with self._lock:
            gone = [row for row in self._rows.values() if row.student_id == student_id]
            for row in gone:
                self._rows.pop(row.share_id, None)
                self._by_token.pop(row.token_hash, None)
