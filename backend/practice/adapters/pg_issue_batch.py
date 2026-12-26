"""PostgreSQL batch intent. Each student is saved at once, so a restart keeps what was already issued."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, TypeVar

T = TypeVar("T")


class PgIssueBatches:
    def __init__(self, pool: object) -> None:
        self._pool = pool

    def run(self, teacher_id: str, operation_key: str, work: Callable[[object], T]) -> T:
        """A session lock outlives each small commit. A dropped connection releases it."""
        name = ("k12.issue.batch", teacher_id + "\n" + operation_key)
        with _own_connection(self._pool) as conn:
            conn.execute("SELECT pg_advisory_lock(hashtext(%s), hashtext(%s))", name)
            conn.commit()
            try:
                return work(_PgSession(conn, teacher_id, operation_key))
            finally:
                conn.rollback()
                conn.execute("SELECT pg_advisory_unlock(hashtext(%s), hashtext(%s))", name)
                conn.commit()

    def list_owners(self, operation_key: str) -> list[str]:
        def body(conn: Any) -> list[str]:
            rows = conn.execute(
                "SELECT teacher_id FROM paper_issue_batch WHERE operation_key = %s ORDER BY teacher_id",
                (operation_key,),
            ).fetchall()
            return [str(row[0]) for row in rows]

        return _run(self._pool, body)


class _PgSession:
    def __init__(self, conn: Any, teacher_id: str, operation_key: str) -> None:
        self._conn = conn
        self._teacher_id = teacher_id
        self._operation_key = operation_key

    def header(self) -> dict[str, str] | None:
        row = self._conn.execute(
            """
            SELECT intent_digest, batch_id, status
            FROM paper_issue_batch
            WHERE teacher_id = %s AND operation_key = %s
            """,
            (self._teacher_id, self._operation_key),
        ).fetchone()
        if row is None:
            return None
        return {"intent_digest": str(row[0]), "batch_id": str(row[1]), "status": str(row[2])}

    def save_header(self, intent_digest: str, batch_id: str, status: str) -> None:
        self._conn.execute(
            """
            INSERT INTO paper_issue_batch (
                teacher_id, operation_key, intent_digest, batch_id, status, created_at, updated_at
            )
            VALUES (%s, %s, %s, %s, %s, NOW(), NOW())
            ON CONFLICT (teacher_id, operation_key) DO UPDATE
            SET status = EXCLUDED.status, updated_at = NOW()
            """,
            (self._teacher_id, self._operation_key, intent_digest, batch_id, status),
        )
        self._conn.commit()

    def items(self) -> list[dict[str, str]]:
        rows = self._conn.execute(
            """
            SELECT student_id, status, paper_id, error_code, error_message
            FROM paper_issue_batch_item
            WHERE teacher_id = %s AND operation_key = %s
            ORDER BY student_id
            """,
            (self._teacher_id, self._operation_key),
        ).fetchall()
        return [
            {
                "student_id": str(row[0]),
                "status": str(row[1]),
                "paper_id": str(row[2] or ""),
                "error_code": str(row[3] or ""),
                "error_message": str(row[4] or ""),
            }
            for row in rows
        ]

    def save_item(
        self,
        student_id: str,
        status: str,
        paper_id: str,
        error_code: str,
        error_message: str,
    ) -> None:
        self._conn.execute(
            """
            INSERT INTO paper_issue_batch_item (
                teacher_id, operation_key, student_id, status, paper_id, error_code, error_message
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (teacher_id, operation_key, student_id) DO UPDATE
            SET status = EXCLUDED.status,
                paper_id = EXCLUDED.paper_id,
                error_code = EXCLUDED.error_code,
                error_message = EXCLUDED.error_message
            """,
            (
                self._teacher_id,
                self._operation_key,
                student_id,
                status,
                paper_id,
                error_code,
                error_message,
            ),
        )
        self._conn.commit()


def _own_connection(pool: object) -> Any:
    """Issuing holds this for as long as it draws. Taken from the pool, a few batches could starve every other request."""
    return pool.connection_class.connect(pool.conninfo, **dict(pool.kwargs or {}))  # type: ignore[attr-defined]


def _run(pool: object, work: Callable[[Any], T]) -> T:
    with pool.connection() as conn:  # type: ignore[attr-defined]
        with conn.transaction():
            return work(conn)
