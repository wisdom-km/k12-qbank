"""PostgreSQL parent share links. SQL stays in this file."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any, TypeVar

from backend.practice.domain.parent_share import ParentShare

T = TypeVar("T")

_COLUMNS = """
    share_id, token_hash, passcode_hash, student_id, subject_id, scope, term_key,
    include_name, created_by, created_at, expires_at, revoked_at, failed_attempts,
    locked_until, last_viewed_at, view_count
"""


class PgParentShares:
    def __init__(self, pool: object) -> None:
        self._pool = pool

    def add(self, row: ParentShare) -> None:
        def work(conn: Any) -> None:
            conn.execute(
                f"""
                INSERT INTO parent_share_links ({_COLUMNS})
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                _values(row),
            )

        _run(self._pool, work)

    def save(self, row: ParentShare) -> None:
        _run(self._pool, lambda conn: _update(conn, row))

    def change(self, share_id: str, work: Callable[[ParentShare | None], tuple[ParentShare | None, T]]) -> T:
        """Read and write one link under its row lock. A None row writes nothing."""

        def locked(conn: Any) -> T:
            found = conn.execute(
                f"SELECT {_COLUMNS} FROM parent_share_links WHERE share_id = %s FOR UPDATE",
                (share_id,),
            ).fetchone()
            row, result = work(None if found is None else _share(found))
            if row is not None:
                _update(conn, row)
            return result

        return _run(self._pool, locked)

    def find_token(self, token_hash: str) -> ParentShare | None:
        def work(conn: Any) -> ParentShare | None:
            row = conn.execute(
                f"SELECT {_COLUMNS} FROM parent_share_links WHERE token_hash = %s",
                (token_hash,),
            ).fetchone()
            if row is None:
                return None
            return _share(row)

        return _run(self._pool, work)

    def find_id(self, share_id: str) -> ParentShare | None:
        def work(conn: Any) -> ParentShare | None:
            row = conn.execute(
                f"SELECT {_COLUMNS} FROM parent_share_links WHERE share_id = %s",
                (share_id,),
            ).fetchone()
            if row is None:
                return None
            return _share(row)

        return _run(self._pool, work)

    def list_student(self, student_id: str, subject_id: str) -> tuple[ParentShare, ...]:
        def work(conn: Any) -> tuple[ParentShare, ...]:
            rows = conn.execute(
                f"""
                SELECT {_COLUMNS}
                FROM parent_share_links
                WHERE student_id = %s AND subject_id = %s
                ORDER BY created_at DESC, share_id DESC
                """,
                (student_id, subject_id),
            ).fetchall()
            return tuple(_share(row) for row in rows)

        return _run(self._pool, work)

    def drop_student(self, student_id: str) -> None:
        def work(conn: Any) -> None:
            conn.execute("DELETE FROM parent_share_links WHERE student_id = %s", (student_id,))

        _run(self._pool, work)


def _update(conn: Any, row: ParentShare) -> None:
    conn.execute(
        """
        UPDATE parent_share_links
        SET token_hash = %s,
            passcode_hash = %s,
            student_id = %s,
            subject_id = %s,
            scope = %s,
            term_key = %s,
            include_name = %s,
            created_by = %s,
            created_at = %s,
            expires_at = %s,
            revoked_at = %s,
            failed_attempts = %s,
            locked_until = %s,
            last_viewed_at = %s,
            view_count = %s
        WHERE share_id = %s
        """,
        (
            row.token_hash,
            row.passcode_hash,
            row.student_id,
            row.subject_id,
            row.scope,
            row.term_key,
            row.include_name,
            row.created_by,
            row.created_at,
            row.expires_at,
            row.revoked_at,
            row.failed_attempts,
            row.locked_until,
            row.last_viewed_at,
            row.view_count,
            row.share_id,
        ),
    )


def _values(row: ParentShare) -> tuple[object, ...]:
    return (
        row.share_id,
        row.token_hash,
        row.passcode_hash,
        row.student_id,
        row.subject_id,
        row.scope,
        row.term_key,
        row.include_name,
        row.created_by,
        row.created_at,
        row.expires_at,
        row.revoked_at,
        row.failed_attempts,
        row.locked_until,
        row.last_viewed_at,
        row.view_count,
    )


def _share(row: tuple[object, ...]) -> ParentShare:
    return ParentShare(
        share_id=str(row[0]),
        token_hash=str(row[1]),
        passcode_hash=str(row[2]),
        student_id=str(row[3]),
        subject_id=str(row[4]),
        scope=str(row[5]),
        term_key="" if row[6] is None else str(row[6]),
        include_name=bool(row[7]),
        created_by=str(row[8]),
        created_at=_moment(row[9]),
        expires_at=_moment(row[10]),
        revoked_at=None if row[11] is None else _moment(row[11]),
        failed_attempts=int(row[12]),
        locked_until=None if row[13] is None else _moment(row[13]),
        last_viewed_at=None if row[14] is None else _moment(row[14]),
        view_count=int(row[15]),
    )


def _moment(value: object) -> datetime:
    if isinstance(value, datetime):
        return value
    raise TypeError("timestamp")


def _run(pool: object, work: Callable[[Any], T]) -> T:
    with pool.connection() as conn:  # type: ignore[attr-defined]
        with conn.transaction():
            return work(conn)
