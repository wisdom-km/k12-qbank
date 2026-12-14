"""In-memory batch intent. One lock per teacher and operation key."""

from __future__ import annotations

import threading
from typing import Callable, TypeVar

T = TypeVar("T")


class MemoryIssueBatches:
    def __init__(self) -> None:
        self._guard = threading.Lock()
        self._locks: dict[tuple[str, str], threading.Lock] = {}
        self.headers: dict[tuple[str, str], dict[str, str]] = {}
        self.items: dict[tuple[str, str], list[dict[str, str]]] = {}

    def run(self, teacher_id: str, operation_key: str, work: Callable[[object], T]) -> T:
        with self._guard:
            lock = self._locks.setdefault((teacher_id, operation_key), threading.Lock())
        with lock:
            return work(_MemorySession(self, teacher_id, operation_key))

    def list_owners(self, operation_key: str) -> list[str]:
        return [teacher for teacher, key in self.headers if key == operation_key]


class _MemorySession:
    def __init__(self, store: MemoryIssueBatches, teacher_id: str, operation_key: str) -> None:
        self._store = store
        self._teacher_id = teacher_id
        self._key = (teacher_id, operation_key)

    def header(self) -> dict[str, str] | None:
        found = self._store.headers.get(self._key)
        if found is None:
            return None
        return dict(found)

    def save_header(self, intent_digest: str, batch_id: str, status: str) -> None:
        current = self._store.headers.get(self._key)
        if current is None:
            self._store.headers[self._key] = {
                "intent_digest": intent_digest,
                "batch_id": batch_id,
                "status": status,
            }
            self._store.items.setdefault(self._key, [])
            return
        current["status"] = status

    def items(self) -> list[dict[str, str]]:
        return [dict(row) for row in self._store.items.get(self._key, [])]

    def save_item(
        self,
        student_id: str,
        status: str,
        paper_id: str,
        error_code: str,
        error_message: str,
    ) -> None:
        rows = self._store.items.setdefault(self._key, [])
        for row in rows:
            if row["student_id"] == student_id:
                row["status"] = status
                row["paper_id"] = paper_id
                row["error_code"] = error_code
                row["error_message"] = error_message
                return
        rows.append(
            {
                "student_id": student_id,
                "status": status,
                "paper_id": paper_id,
                "error_code": error_code,
                "error_message": error_message,
            }
        )
