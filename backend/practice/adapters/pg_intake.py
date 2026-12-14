"""PostgreSQL intake pages. SQL stays in this file."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any, TypeVar

from psycopg.errors import UniqueViolation

from backend.kernel.result import StoreFault
from backend.practice.domain.intake_page import IntakePage

T = TypeVar("T")


class PgIntake:
    def __init__(self, pool: object) -> None:
        self._pool = pool

    def get(self, intake_id: str) -> IntakePage | None:
        return _run(self._pool, lambda conn: _one(conn, "WHERE intake_id = %s", (intake_id,)))

    def current(self, paper_id: str, page_no: int) -> IntakePage | None:
        return _run(
            self._pool,
            lambda conn: _one(
                conn,
                "WHERE paper_id = %s AND page_no = %s AND superseded_at IS NULL",
                (paper_id, page_no),
            ),
        )

    def currents(self, paper_id: str) -> tuple[IntakePage, ...]:
        return _run(self._pool, lambda conn: _many(conn, paper_id, current_only=True))

    def currents_of_many(self, paper_ids: Sequence[str]) -> dict[str, tuple[IntakePage, ...]]:
        """Current pages for these papers. Same order as currents() within one paper."""
        ids = [str(item) for item in paper_ids if str(item).strip()]
        if not ids:
            return {}
        rows = _run(
            self._pool,
            lambda conn: _many_where(
                conn,
                "WHERE intake.paper_id = ANY(%s) AND intake.superseded_at IS NULL",
                (ids,),
            ),
        )
        grouped: dict[str, list[IntakePage]] = {paper_id: [] for paper_id in ids}
        for row in rows:
            grouped.setdefault(row.paper_id, []).append(row)
        return {paper_id: tuple(items) for paper_id, items in grouped.items()}

    def history(self, paper_id: str) -> tuple[IntakePage, ...]:
        """Every photo for this paper, including replaced ones."""
        return _run(self._pool, lambda conn: _many(conn, paper_id, current_only=False))

    def file_purpose(self, file_id: str) -> str | None:
        row = _run(
            self._pool,
            lambda conn: conn.execute(
                "SELECT purpose FROM files WHERE file_id = %s",
                (file_id,),
            ).fetchone(),
        )
        if row is None:
            return None
        return str(row[0])

    def count(self) -> int:
        row = _run(self._pool, lambda conn: conn.execute("SELECT count(*) FROM intake_page").fetchone())
        return int(row[0]) if row is not None else 0

    def unarchived(self) -> tuple[IntakePage, ...]:
        return _run(self._pool, lambda conn: _many_where(conn, "WHERE intake.archived_at IS NULL"))

    def mark_archived(self, intake_ids: tuple[str, ...], archived_at: str) -> None:
        if not intake_ids:
            return

        def work(conn: Any) -> None:
            conn.execute(
                """
                UPDATE intake_page
                SET archived_at = %s
                WHERE intake_id = ANY(%s) AND archived_at IS NULL
                """,
                (archived_at, list(intake_ids)),
            )

        _run(self._pool, work)

    def count_open_file(self, file_id: str) -> int:
        row = _run(
            self._pool,
            lambda conn: conn.execute(
                """
                SELECT count(*) FROM intake_page
                WHERE file_id = %s AND archived_at IS NULL
                """,
                (file_id,),
            ).fetchone(),
        )
        return int(row[0]) if row is not None else 0

    def find_active_by_checksum(self, checksum: str) -> tuple[IntakePage, ...]:
        return _run(self._pool, lambda conn: _active_by_checksum(conn, checksum))

    def place(self, row: IntakePage, *, replace: bool) -> IntakePage:
        def work(conn: Any) -> IntakePage:
            # Two int4 keys. The migration lock is a different bigint key space.
            conn.execute(
                "SELECT pg_advisory_xact_lock(hashtext('k12.intake.checksum'), hashtext(%s))",
                (row.checksum,),
            )
            if row.superseded_at is None and _owned_elsewhere(conn, row):
                raise StoreFault("intake_ownership_conflict")
            current = _one(
                conn,
                "WHERE paper_id = %s AND page_no = %s AND superseded_at IS NULL",
                (row.paper_id, row.page_no),
            )
            if (
                row.superseded_at is None
                and current is not None
                and current.checksum == row.checksum
                and not current.archived_at
            ):
                return current
            if current is not None and not replace:
                raise StoreFault("page_already_received")
            _insert_file(conn, row)
            if current is not None:
                conn.execute(
                    """
                    UPDATE intake_page
                    SET superseded_at = %s
                    WHERE intake_id = %s AND superseded_at IS NULL
                    """,
                    (row.uploaded_at, current.intake_id),
                )
            try:
                conn.execute(
                    """
                    INSERT INTO intake_page (
                        intake_id, paper_id, page_no, file_id, uploaded_by, uploaded_at, located_by
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        row.intake_id,
                        row.paper_id,
                        row.page_no,
                        row.file_id,
                        row.uploaded_by,
                        row.uploaded_at,
                        row.located_by,
                    ),
                )
            except UniqueViolation as exc:
                if (exc.diag.constraint_name or "") == "intake_page_current":
                    raise StoreFault("page_already_received") from None
                raise
            return row

        return _run(self._pool, work)


def _active_by_checksum(conn: Any, checksum: str) -> tuple[IntakePage, ...]:
    return _many_where(
        conn,
        "WHERE intake.superseded_at IS NULL AND files.checksum = %s",
        (checksum,),
    )


def _owned_elsewhere(conn: Any, row: IntakePage) -> bool:
    for other in _active_by_checksum(conn, row.checksum):
        if (other.paper_id, other.page_no) != (row.paper_id, row.page_no):
            return True
    return False


def _insert_file(conn: Any, row: IntakePage) -> None:
    """Insert purpose=intake. An existing row with another purpose is left unchanged."""
    conn.execute(
        """
        INSERT INTO files (file_id, purpose, checksum) VALUES (%s, 'intake', %s)
        ON CONFLICT (file_id) DO NOTHING
        """,
        (row.file_id, row.checksum),
    )
    found = conn.execute("SELECT purpose FROM files WHERE file_id = %s", (row.file_id,)).fetchone()
    if found is None or str(found[0]) != "intake":
        raise StoreFault("file_purpose_conflict")


def _one(conn: Any, where: str, params: tuple[object, ...]) -> IntakePage | None:
    found = conn.execute(
        f"""
        SELECT intake_id, paper_id, page_no, file_id, uploaded_by, uploaded_at,
               located_by, superseded_at, archived_at
        FROM intake_page
        {where}
        """,
        params,
    ).fetchone()
    if found is None:
        return None
    checksum = conn.execute("SELECT checksum FROM files WHERE file_id = %s", (found[3],)).fetchone()
    return _row(found, "" if checksum is None else str(checksum[0]))


def _many(conn: Any, paper_id: str, *, current_only: bool) -> tuple[IntakePage, ...]:
    where = "WHERE intake.paper_id = %s"
    if current_only:
        where += " AND intake.superseded_at IS NULL"
    return _many_where(conn, where, (paper_id,))


def _many_where(conn: Any, where: str, params: tuple[object, ...] = ()) -> tuple[IntakePage, ...]:
    rows = conn.execute(
        f"""
        SELECT intake.intake_id, intake.paper_id, intake.page_no, intake.file_id,
               intake.uploaded_by, intake.uploaded_at, intake.located_by, intake.superseded_at,
               intake.archived_at, files.checksum
        FROM intake_page AS intake
        JOIN files ON files.file_id = intake.file_id
        {where}
        ORDER BY intake.page_no, intake.uploaded_at, intake.intake_id
        """,
        params,
    ).fetchall()
    return tuple(_row(row[:9], str(row[9])) for row in rows)


def _row(row: tuple[object, ...], checksum: str) -> IntakePage:
    return IntakePage(
        intake_id=str(row[0]),
        paper_id=str(row[1]),
        page_no=int(row[2]),  # type: ignore[arg-type]
        file_id=str(row[3]),
        checksum=checksum,
        uploaded_by=str(row[4]),
        uploaded_at=_stamp(row[5]),
        located_by=str(row[6]),
        superseded_at=None if row[7] is None else _stamp(row[7]),
        archived_at=None if row[8] is None else _stamp(row[8]),
    )


def _stamp(value: object) -> str:
    iso = getattr(value, "isoformat", None)
    text = iso() if iso is not None else str(value)
    if text.endswith("+00:00"):
        return text[:-6] + "Z"
    return text


def _run(pool: object, work: Callable[[Any], T]) -> T:
    with pool.connection() as conn:  # type: ignore[attr-defined]
        with conn.transaction():
            return work(conn)
