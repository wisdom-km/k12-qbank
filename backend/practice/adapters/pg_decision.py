"""PostgreSQL teacher decisions. SQL stays in this file."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any, TypeVar

from backend.practice.domain.decision import TeacherDecision

T = TypeVar("T")

_COLUMNS = """
    decision_id, paper_id, order_no, verdict, source, decided_by, decided_at,
    voided_at, ai_run_id, ai_verdict, ai_confidence, corrected_transcription, comment,
    operation_key, evidence_intake_id, needs_recheck, recheck_reason, recheck_marked_at
"""


class PgDecisions:
    def __init__(self, pool: object) -> None:
        self._pool = pool

    def current(self, paper_id: str, order_no: int) -> TeacherDecision | None:
        return _run(
            self._pool,
            lambda conn: _one(
                conn,
                "WHERE paper_id = %s AND order_no = %s AND voided_at IS NULL",
                (paper_id, order_no),
            ),
        )

    def currents(self, paper_id: str) -> tuple[TeacherDecision, ...]:
        return _run(
            self._pool,
            lambda conn: _many(
                conn,
                "WHERE paper_id = %s AND voided_at IS NULL ORDER BY order_no",
                (paper_id,),
            ),
        )

    def currents_of_many(self, paper_ids: Sequence[str]) -> dict[str, tuple[TeacherDecision, ...]]:
        """Current decisions for these papers. Each tuple is ordered by order_no."""
        ids = [str(item) for item in paper_ids if str(item).strip()]
        if not ids:
            return {}
        rows = _run(
            self._pool,
            lambda conn: _many(
                conn,
                "WHERE paper_id = ANY(%s) AND voided_at IS NULL ORDER BY paper_id, order_no",
                (ids,),
            ),
        )
        grouped: dict[str, list[TeacherDecision]] = {paper_id: [] for paper_id in ids}
        for row in rows:
            grouped.setdefault(row.paper_id, []).append(row)
        return {paper_id: tuple(items) for paper_id, items in grouped.items()}

    def history(self, paper_id: str) -> tuple[TeacherDecision, ...]:
        return _run(
            self._pool,
            lambda conn: _many(
                conn,
                "WHERE paper_id = %s ORDER BY order_no, decided_at, decision_id",
                (paper_id,),
            ),
        )

    def all_current(self) -> tuple[TeacherDecision, ...]:
        return _run(
            self._pool,
            lambda conn: _many(
                conn,
                "WHERE voided_at IS NULL ORDER BY decided_at, paper_id, order_no",
                (),
            ),
        )

    def replace(self, row: TeacherDecision) -> None:
        _run(self._pool, lambda conn: _void_and_insert(conn, row))

    def locked_paper(self, paper_id: str, work: Callable[[_PgView], T]) -> T:
        """Serialize every conclusion write for one paper. The key space is not the migration lock."""

        def run(conn: Any) -> T:
            conn.execute(
                "SELECT pg_advisory_xact_lock(hashtext('k12.decision.paper'), hashtext(%s))",
                (paper_id,),
            )
            return work(_PgView(conn))

        return _run(self._pool, run)


class _PgView:
    def __init__(self, conn: Any) -> None:
        self._conn = conn

    def mistakes(self, port: object) -> object:
        """The mistake rows, read and written inside this same transaction."""
        return port.on(self._conn)  # type: ignore[attr-defined]

    def current(self, paper_id: str, order_no: int) -> TeacherDecision | None:
        return _one(
            self._conn,
            "WHERE paper_id = %s AND order_no = %s AND voided_at IS NULL",
            (paper_id, order_no),
        )

    def currents(self, paper_id: str) -> tuple[TeacherDecision, ...]:
        return _many(
            self._conn,
            "WHERE paper_id = %s AND voided_at IS NULL ORDER BY order_no",
            (paper_id,),
        )

    def item_rows(self, paper_id: str, order_no: int) -> tuple[TeacherDecision, ...]:
        return _many(
            self._conn,
            "WHERE paper_id = %s AND order_no = %s ORDER BY decided_at, decision_id",
            (paper_id, order_no),
        )

    def insert(self, row: TeacherDecision) -> None:
        _void_and_insert(self._conn, row)

    def mark(self, paper_id: str, order_nos: tuple[int, ...], reason: str, marked_at: str) -> tuple[int, ...]:
        if not order_nos:
            return ()
        rows = self._conn.execute(
            """
            UPDATE teacher_decision
            SET needs_recheck = TRUE, recheck_reason = %s, recheck_marked_at = %s
            WHERE paper_id = %s AND order_no = ANY(%s) AND voided_at IS NULL
            RETURNING order_no
            """,
            (reason, marked_at, paper_id, list(order_nos)),
        ).fetchall()
        return tuple(sorted(int(row[0]) for row in rows))

    def live_intake_id(self, paper_id: str, page_no: int) -> str:
        row = self._conn.execute(
            """
            SELECT intake_id FROM intake_page
            WHERE paper_id = %s AND page_no = %s
              AND superseded_at IS NULL AND archived_at IS NULL
            """,
            (paper_id, page_no),
        ).fetchone()
        if row is None:
            return ""
        return str(row[0])


def _void_and_insert(conn: Any, row: TeacherDecision) -> None:
    conn.execute(
        """
        UPDATE teacher_decision
        SET voided_at = %s
        WHERE paper_id = %s AND order_no = %s AND voided_at IS NULL
        """,
        (row.decided_at, row.paper_id, row.order_no),
    )
    conn.execute(
        f"""
        INSERT INTO teacher_decision ({_COLUMNS})
        VALUES (%s, %s, %s, %s, %s, %s, %s, NULL, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            row.decision_id,
            row.paper_id,
            row.order_no,
            row.verdict,
            row.source,
            row.decided_by,
            row.decided_at,
            _empty(row.ai_run_id),
            _empty(row.ai_verdict),
            row.ai_confidence,
            _empty(row.corrected_transcription),
            _empty(row.comment),
            row.operation_key,
            row.evidence_intake_id,
            row.needs_recheck,
            row.recheck_reason,
            _empty(row.recheck_marked_at),
        ),
    )


def _one(conn: Any, where: str, params: tuple[object, ...]) -> TeacherDecision | None:
    found = conn.execute(f"SELECT {_COLUMNS} FROM teacher_decision {where}", params).fetchone()
    if found is None:
        return None
    return _row(found)


def _many(conn: Any, where: str, params: tuple[object, ...]) -> tuple[TeacherDecision, ...]:
    rows = conn.execute(f"SELECT {_COLUMNS} FROM teacher_decision {where}", params).fetchall()
    return tuple(_row(row) for row in rows)


def _row(row: tuple[object, ...]) -> TeacherDecision:
    return TeacherDecision(
        decision_id=str(row[0]),
        paper_id=str(row[1]),
        order_no=int(row[2]),  # type: ignore[arg-type]
        verdict=str(row[3]),
        source=str(row[4]),
        decided_by=str(row[5]),
        decided_at=_stamp(row[6]),
        voided_at="" if row[7] is None else _stamp(row[7]),
        ai_run_id="" if row[8] is None else str(row[8]),
        ai_verdict="" if row[9] is None else str(row[9]),
        ai_confidence=None if row[10] is None else float(row[10]),  # type: ignore[arg-type]
        corrected_transcription="" if row[11] is None else str(row[11]),
        comment="" if row[12] is None else str(row[12]),
        operation_key="" if row[13] is None else str(row[13]),
        evidence_intake_id="" if row[14] is None else str(row[14]),
        needs_recheck=bool(row[15]),
        recheck_reason="" if row[16] is None else str(row[16]),
        recheck_marked_at="" if row[17] is None else _stamp(row[17]),
    )


def _empty(value: str) -> str | None:
    text = value.strip()
    return text or None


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
