"""PostgreSQL student login bindings. No foreign keys."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from psycopg.errors import UniqueViolation

from backend.identity.application.conflict import Conflict
from backend.identity.domain.student_link import StudentAccountLink


class PgLinks:
    def __init__(self, conn: Any) -> None:
        self._conn = conn

    def by_student(self, student_id: str) -> StudentAccountLink | None:
        row = self._conn.execute(_SELECT + " WHERE student_id = %s", (student_id,)).fetchone()
        return None if row is None else _link(row)

    def by_user(self, user_id: str) -> StudentAccountLink | None:
        row = self._conn.execute(_SELECT + " WHERE user_id = %s", (user_id,)).fetchone()
        return None if row is None else _link(row)

    def list_all(self) -> tuple[StudentAccountLink, ...]:
        return tuple(_link(row) for row in self._conn.execute(_SELECT).fetchall())

    def insert(self, link: StudentAccountLink) -> None:
        try:
            self._conn.execute(
                """
                INSERT INTO student_account_links (
                    student_id, user_id, status, created_by, created_at, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    link.student_id,
                    link.user_id,
                    link.status,
                    link.created_by,
                    link.created_at,
                    link.updated_at,
                ),
            )
        except UniqueViolation as exc:
            raise Conflict("validation_failed") from exc

    def set_status(self, student_id: str, status: str, at: datetime) -> None:
        self._conn.execute(
            """
            UPDATE student_account_links
            SET status = %s, updated_at = %s
            WHERE student_id = %s
            """,
            (status, at, student_id),
        )


_SELECT = """
    SELECT student_id, user_id, status, created_by, created_at, updated_at
    FROM student_account_links
"""


def _link(row: tuple[object, ...]) -> StudentAccountLink:
    return StudentAccountLink(
        student_id=str(row[0]),
        user_id=str(row[1]),
        status=str(row[2]),
        created_by=str(row[3]),
        created_at=row[4],  # type: ignore[arg-type]
        updated_at=row[5],  # type: ignore[arg-type]
    )
