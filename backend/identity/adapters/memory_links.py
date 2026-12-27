"""In-memory student login bindings. A username is not a binding."""

from __future__ import annotations

import threading
from datetime import datetime

from backend.identity.application.conflict import Conflict
from backend.identity.domain.student_link import StudentAccountLink


class MemoryLinks:
    def __init__(self) -> None:
        self._rows: dict[str, StudentAccountLink] = {}
        self._by_user: dict[str, str] = {}
        self._lock = threading.Lock()

    def by_student(self, student_id: str) -> StudentAccountLink | None:
        with self._lock:
            return self._rows.get(student_id)

    def by_user(self, user_id: str) -> StudentAccountLink | None:
        with self._lock:
            student_id = self._by_user.get(user_id)
            if student_id is None:
                return None
            return self._rows.get(student_id)

    def list_all(self) -> tuple[StudentAccountLink, ...]:
        with self._lock:
            return tuple(self._rows.values())

    def insert(self, link: StudentAccountLink) -> None:
        with self._lock:
            if link.student_id in self._rows or link.user_id in self._by_user:
                raise Conflict("validation_failed")
            self._rows[link.student_id] = link
            self._by_user[link.user_id] = link.student_id

    def drop_student(self, student_id: str) -> str:
        """Remove the binding and return the login it pointed at."""
        with self._lock:
            row = self._rows.pop(student_id, None)
            if row is None:
                return ""
            self._by_user.pop(row.user_id, None)
            return row.user_id

    def set_status(self, student_id: str, status: str, at: datetime) -> None:
        with self._lock:
            current = self._rows.get(student_id)
            if current is None:
                return
            self._rows[student_id] = StudentAccountLink(
                student_id=current.student_id,
                user_id=current.user_id,
                status=status,
                created_by=current.created_by,
                created_at=current.created_at,
                updated_at=at,
            )
