"""PostgreSQL report editions. Status updates do not touch snapshot_json."""

from __future__ import annotations

import copy
import json
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any, TypeVar

from psycopg.errors import UniqueViolation
from psycopg.types.json import Json

from backend.kernel.result import StoreFault
from backend.practice.domain.report_edition import ReportEdition

T = TypeVar("T")

_COLUMNS = """
    publication_id, student_id, subject_id, period_kind, period_key, edition_no,
    status, supersedes_publication_id, evidence_digest, metrics_version, snapshot_json,
    pause_reason, published_by, published_at, paused_at
"""


class PgEditions:
    def __init__(self, pool: object) -> None:
        self._pool = pool

    def by_id(self, publication_id: str) -> ReportEdition | None:
        def work(conn: Any) -> ReportEdition | None:
            row = conn.execute(
                f"""
                SELECT {_COLUMNS}
                FROM report_publications
                WHERE publication_id = %s
                """,
                (publication_id,),
            ).fetchone()
            return None if row is None else _edition(row)

        return _run(self._pool, work)

    def rows_of(self, student_id: str, subject_id: str) -> tuple[ReportEdition, ...]:
        def work(conn: Any) -> tuple[ReportEdition, ...]:
            rows = conn.execute(
                f"""
                SELECT {_COLUMNS}
                FROM report_publications
                WHERE student_id = %s AND subject_id = %s
                ORDER BY edition_no DESC, published_at DESC
                """,
                (student_id, subject_id),
            ).fetchall()
            return tuple(_edition(row) for row in rows)

        return _run(self._pool, work)

    def count(self) -> int:
        def work(conn: Any) -> int:
            row = conn.execute("SELECT count(*) FROM report_publications").fetchone()
            return int(row[0])

        return _run(self._pool, work)

    def publish_next(self, row: ReportEdition) -> ReportEdition:
        def work(conn: Any) -> ReportEdition:
            locked = conn.execute(
                """
                SELECT publication_id, edition_no, status
                FROM report_publications
                WHERE student_id = %s AND subject_id = %s
                  AND period_kind = %s AND period_key = %s
                FOR UPDATE
                """,
                (row.student_id, row.subject_id, row.period_kind, row.period_key),
            ).fetchall()
            current = [item for item in locked if str(item[2]) in {"published", "paused"}]
            predecessor = max(current, key=lambda item: int(item[1])) if current else None
            actual = "" if predecessor is None else str(predecessor[0])
            wanted = row.supersedes_publication_id
            if wanted and wanted != actual:
                raise StoreFault("invalid_action")
            next_no = 1 + max((int(item[1]) for item in locked), default=0)
            snapshot = copy.deepcopy(row.snapshot)
            snapshot["edition_no"] = next_no
            try:
                conn.execute(
                    f"""
                    INSERT INTO report_publications ({_COLUMNS})
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        row.publication_id,
                        row.student_id,
                        row.subject_id,
                        row.period_kind,
                        row.period_key,
                        next_no,
                        "published",
                        wanted or actual,
                        row.evidence_digest,
                        row.metrics_version,
                        Json(_freeze(snapshot)),
                        "",
                        row.published_by,
                        row.published_at,
                        None,
                    ),
                )
            except UniqueViolation:
                raise StoreFault("invalid_action") from None
            if current:
                conn.execute(
                    """
                    UPDATE report_publications
                    SET status = 'superseded'
                    WHERE student_id = %s AND subject_id = %s
                      AND period_kind = %s AND period_key = %s
                      AND publication_id <> %s
                      AND status IN ('published', 'paused')
                    """,
                    (
                        row.student_id,
                        row.subject_id,
                        row.period_kind,
                        row.period_key,
                        row.publication_id,
                    ),
                )
            loaded = conn.execute(
                f"SELECT {_COLUMNS} FROM report_publications WHERE publication_id = %s",
                (row.publication_id,),
            ).fetchone()
            return _edition(loaded)

        return _run(self._pool, work)

    def pause(self, publication_id: str, reason: str, paused_at: object) -> ReportEdition:
        def work(conn: Any) -> ReportEdition:
            found = conn.execute(
                """
                SELECT status FROM report_publications
                WHERE publication_id = %s
                FOR UPDATE
                """,
                (publication_id,),
            ).fetchone()
            if found is None:
                raise StoreFault("not_found")
            if str(found[0]) != "published":
                raise StoreFault("invalid_action")
            conn.execute(
                """
                UPDATE report_publications
                SET status = 'paused', pause_reason = %s, paused_at = %s
                WHERE publication_id = %s AND status = 'published'
                """,
                (reason, paused_at, publication_id),
            )
            loaded = conn.execute(
                f"SELECT {_COLUMNS} FROM report_publications WHERE publication_id = %s",
                (publication_id,),
            ).fetchone()
            return _edition(loaded)

        return _run(self._pool, work)

    def drop_student(self, student_id: str) -> None:
        def work(conn: Any) -> None:
            conn.execute("DELETE FROM report_publications WHERE student_id = %s", (student_id,))

        _run(self._pool, work)


def _freeze(snapshot: dict[str, object]) -> dict[str, object]:
    encoded = json.dumps(snapshot, ensure_ascii=False, separators=(",", ":"))
    parsed = json.loads(encoded)
    if not isinstance(parsed, dict):
        return {}
    return parsed


def _edition(row: tuple[object, ...]) -> ReportEdition:
    raw = row[10]
    if isinstance(raw, str):
        parsed = json.loads(raw)
    elif isinstance(raw, dict):
        parsed = raw
    else:
        parsed = {}
    snapshot = parsed if isinstance(parsed, dict) else {}
    published = _moment(row[13]) or datetime.now(timezone.utc)
    return ReportEdition(
        publication_id=str(row[0]),
        student_id=str(row[1]),
        subject_id=str(row[2]),
        period_kind=str(row[3]),
        period_key=str(row[4] or ""),
        edition_no=int(row[5]),
        status=str(row[6]),
        supersedes_publication_id=str(row[7] or ""),
        evidence_digest=str(row[8] or ""),
        metrics_version=str(row[9] or ""),
        snapshot=copy.deepcopy(snapshot),
        pause_reason=str(row[11] or ""),
        published_by=str(row[12] or ""),
        published_at=published,
        paused_at=_moment(row[14]),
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
