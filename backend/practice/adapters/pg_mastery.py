"""PostgreSQL mastery rows. SQL stays in this file."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any, TypeVar

from backend.practice.domain.mastery import MasteryRecord

T = TypeVar("T")

_COLUMNS = """
    record_id, student_id, subject_id, target_kind, target_id, suggested_level,
    confirmed_level, evidence_count, verified_count, evidence_digest, teacher_note,
    confirmed_by, confirmed_at, updated_at
"""


class PgMastery:
    def __init__(self, pool: object) -> None:
        self._pool = pool

    def rows_of(self, student_id: str, subject_id: str) -> tuple[MasteryRecord, ...]:
        def work(conn: Any) -> tuple[MasteryRecord, ...]:
            rows = conn.execute(
                f"""
                SELECT {_COLUMNS}
                FROM student_mastery_records
                WHERE student_id = %s AND subject_id = %s
                ORDER BY target_kind, target_id
                """,
                (student_id, subject_id),
            ).fetchall()
            return tuple(_record(row) for row in rows)

        return _run(self._pool, work)

    def count(self) -> int:
        def work(conn: Any) -> int:
            row = conn.execute("SELECT count(*) FROM student_mastery_records").fetchone()
            return int(row[0])

        return _run(self._pool, work)

    def save_many(self, rows: tuple[MasteryRecord, ...]) -> tuple[MasteryRecord, ...]:
        def work(conn: Any) -> tuple[MasteryRecord, ...]:
            saved: list[MasteryRecord] = []
            for row in rows:
                saved.append(_upsert(conn, row))
            return tuple(saved)

        return _run(self._pool, work)

    def drop_student(self, student_id: str) -> None:
        def work(conn: Any) -> None:
            conn.execute(
                "DELETE FROM student_mastery_records WHERE student_id = %s",
                (student_id,),
            )

        _run(self._pool, work)


def _upsert(conn: Any, row: MasteryRecord) -> MasteryRecord:
    found = conn.execute(
        f"""
        INSERT INTO student_mastery_records ({_COLUMNS})
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (student_id, subject_id, target_kind, target_id) DO UPDATE SET
            suggested_level = EXCLUDED.suggested_level,
            confirmed_level = EXCLUDED.confirmed_level,
            evidence_count = EXCLUDED.evidence_count,
            verified_count = EXCLUDED.verified_count,
            evidence_digest = EXCLUDED.evidence_digest,
            teacher_note = EXCLUDED.teacher_note,
            confirmed_by = EXCLUDED.confirmed_by,
            confirmed_at = EXCLUDED.confirmed_at,
            updated_at = EXCLUDED.updated_at
        RETURNING {_COLUMNS}
        """,
        (
            row.record_id,
            row.student_id,
            row.subject_id,
            row.target_kind,
            row.target_id,
            row.suggested_level,
            row.confirmed_level,
            row.evidence_count,
            row.verified_count,
            row.evidence_digest,
            row.teacher_note,
            row.confirmed_by,
            row.confirmed_at,
            row.updated_at,
        ),
    ).fetchone()
    return _record(found)


def _record(row: tuple[object, ...]) -> MasteryRecord:
    return MasteryRecord(
        record_id=str(row[0]),
        student_id=str(row[1]),
        subject_id=str(row[2]),
        target_kind=str(row[3]),
        target_id=str(row[4]),
        suggested_level=str(row[5]),
        confirmed_level=str(row[6] or ""),
        evidence_count=int(row[7]),
        verified_count=int(row[8]),
        evidence_digest=str(row[9] or ""),
        teacher_note=str(row[10] or ""),
        confirmed_by=str(row[11] or ""),
        confirmed_at=_moment(row[12]),
        updated_at=_moment(row[13]) or datetime.now(timezone.utc),
    )


def _moment(value: object) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value
    text = str(value).strip()
    if not text:
        return None
    parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed


def _run(pool: object, work: Callable[[Any], T]) -> T:
    with pool.connection() as conn:  # type: ignore[attr-defined]
        with conn.transaction():
            return work(conn)
