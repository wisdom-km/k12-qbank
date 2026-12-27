"""PostgreSQL mistake rows. SQL stays in this file."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import datetime, timezone
from typing import Any, TypeVar

from backend.practice.domain.mistake import MistakeEvent, MistakeRecord

T = TypeVar("T")

_RECORD = """
    mistake_id, student_id, subject_id, source_paper_id, source_order_no,
    source_question_version_id, source_decision_id, first_verdict, lifecycle_status,
    cause_category, attributed_point_id, attributed_method_id, teacher_analysis,
    ai_explanation, correction_paper_id, correction_order_no, verification_paper_id,
    verification_order_no, verification_question_version_id, verification_confirmed_at,
    repeat_error_count, previous_mastery_status, mastered_by, mastered_at,
    created_at, updated_at
"""

_EVENT = """
    event_id, mistake_id, event_type, from_status, to_status, paper_id, order_no,
    question_version_id, decision_id, actor_user_id, note, occurred_at
"""


class PgMistakes:
    def __init__(self, pool: object, conn: Any = None) -> None:
        self._pool = pool
        self._conn = conn

    def on(self, conn: Any) -> PgMistakes:
        """The same rows inside a transaction that is already open. Rows read here stay locked until it ends."""
        return PgMistakes(self._pool, conn)

    def _run(self, work: Callable[[Any], T]) -> T:
        return _run(self._pool, work) if self._conn is None else work(self._conn)

    def _lock(self) -> str:
        return "" if self._conn is None else " FOR UPDATE"

    def get(self, mistake_id: str) -> MistakeRecord | None:
        return self._run(lambda conn: _one(conn, "WHERE mistake_id = %s", (mistake_id,), self._lock()))

    def get_by_source(self, paper_id: str, order_no: int) -> MistakeRecord | None:
        return self._run(
            lambda conn: _one(
                conn,
                "WHERE source_paper_id = %s AND source_order_no = %s",
                (paper_id, order_no),
                self._lock(),
            ),
        )

    def find_by_correction(self, paper_id: str, order_no: int) -> MistakeRecord | None:
        if not paper_id:
            return None
        return self._run(
            lambda conn: _one(
                conn,
                "WHERE correction_paper_id = %s AND correction_order_no = %s",
                (paper_id, order_no),
                self._lock(),
            ),
        )

    def find_by_verification(self, paper_id: str, order_no: int) -> MistakeRecord | None:
        if not paper_id:
            return None
        return self._run(
            lambda conn: _one(
                conn,
                "WHERE verification_paper_id = %s AND verification_order_no = %s",
                (paper_id, order_no),
                self._lock(),
            ),
        )

    def all_records(self) -> tuple[MistakeRecord, ...]:
        return self._run(
            lambda conn: _many(conn, "ORDER BY created_at DESC, mistake_id DESC"),
        )

    def records_of(self, student_ids: Sequence[str] | None, subject_id: str = "") -> tuple[MistakeRecord, ...]:
        """None means every student. The newest mistake comes first."""
        if student_ids is not None and not student_ids:
            return ()
        where, params = [], []
        if student_ids is not None:
            where.append("student_id = ANY(%s)")
            params.append(list(student_ids))
        if subject_id:
            where.append("subject_id = %s")
            params.append(subject_id)
        clause = "WHERE " + " AND ".join(where) + " " if where else ""
        return self._run(lambda conn: _many(conn, clause + "ORDER BY created_at DESC, mistake_id DESC", tuple(params)))

    def linked_to(self, paper_id: str) -> tuple[MistakeRecord, ...]:
        """Mistakes whose correction or verification sits on this paper."""
        if not paper_id:
            return ()
        where = "WHERE correction_paper_id = %s OR verification_paper_id = %s ORDER BY mistake_id"
        return self._run(lambda conn: _many(conn, where, (paper_id, paper_id)))

    def events(self, mistake_id: str) -> tuple[MistakeEvent, ...]:
        return self._run(lambda conn: _events(conn, mistake_id))

    def commit(self, record: MistakeRecord, event: MistakeEvent | None, *, insert: bool, base: MistakeRecord | None = None) -> bool:
        """base is the row this change was planned from. A row that moved on since then is not written."""

        def work(conn: Any) -> bool:
            if insert:
                row = conn.execute(
                    f"""
                    INSERT INTO mistake_records ({_RECORD})
                    VALUES ({", ".join(["%s"] * 26)})
                    ON CONFLICT DO NOTHING
                    RETURNING mistake_id
                    """,
                    _record_values(record),
                ).fetchone()
                if row is None:
                    return False
            else:
                if base is not None and _one(conn, "WHERE mistake_id = %s", (record.mistake_id,), " FOR UPDATE") != base:
                    return False
                updated = conn.execute(
                    """
                    UPDATE mistake_records SET
                        student_id = %s,
                        subject_id = %s,
                        source_paper_id = %s,
                        source_order_no = %s,
                        source_question_version_id = %s,
                        source_decision_id = %s,
                        first_verdict = %s,
                        lifecycle_status = %s,
                        cause_category = %s,
                        attributed_point_id = %s,
                        attributed_method_id = %s,
                        teacher_analysis = %s,
                        ai_explanation = %s,
                        correction_paper_id = %s,
                        correction_order_no = %s,
                        verification_paper_id = %s,
                        verification_order_no = %s,
                        verification_question_version_id = %s,
                        verification_confirmed_at = %s,
                        repeat_error_count = %s,
                        previous_mastery_status = %s,
                        mastered_by = %s,
                        mastered_at = %s,
                        created_at = %s,
                        updated_at = %s
                    WHERE mistake_id = %s
                    """,
                    _record_values(record)[1:] + (record.mistake_id,),
                )
                if updated.rowcount != 1:
                    return False
            if event is not None:
                conn.execute(
                    f"""
                    INSERT INTO mistake_events ({_EVENT})
                    VALUES ({", ".join(["%s"] * 12)})
                    """,
                    _event_values(event),
                )
            return True

        return self._run(work)


def _record_values(record: MistakeRecord) -> tuple[object, ...]:
    return (
        record.mistake_id,
        record.student_id,
        record.subject_id,
        record.source_paper_id,
        record.source_order_no,
        record.source_question_version_id,
        record.source_decision_id,
        record.first_verdict,
        record.lifecycle_status,
        record.cause_category,
        record.attributed_point_id,
        record.attributed_method_id,
        record.teacher_analysis,
        record.ai_explanation,
        record.correction_paper_id,
        record.correction_order_no,
        record.verification_paper_id,
        record.verification_order_no,
        record.verification_question_version_id,
        _clock(record.verification_confirmed_at),
        record.repeat_error_count,
        record.previous_mastery_status,
        record.mastered_by,
        _clock(record.mastered_at),
        _clock(record.created_at),
        _clock(record.updated_at),
    )


def _event_values(event: MistakeEvent) -> tuple[object, ...]:
    return (
        event.event_id,
        event.mistake_id,
        event.event_type,
        event.from_status,
        event.to_status,
        event.paper_id,
        event.order_no,
        event.question_version_id,
        event.decision_id,
        event.actor_user_id,
        event.note,
        _clock(event.occurred_at),
    )


def _one(conn: Any, where: str, params: tuple[object, ...], lock: str = "") -> MistakeRecord | None:
    row = conn.execute(f"SELECT {_RECORD} FROM mistake_records {where} LIMIT 1{lock}", params).fetchone()
    if row is None:
        return None
    return _record(row)


def _many(conn: Any, tail: str, params: tuple[object, ...] = ()) -> tuple[MistakeRecord, ...]:
    rows = conn.execute(f"SELECT {_RECORD} FROM mistake_records {tail}", params).fetchall()
    return tuple(_record(row) for row in rows)


def _events(conn: Any, mistake_id: str) -> tuple[MistakeEvent, ...]:
    rows = conn.execute(
        f"""
        SELECT {_EVENT} FROM mistake_events
        WHERE mistake_id = %s
        ORDER BY occurred_at DESC, event_id DESC
        """,
        (mistake_id,),
    ).fetchall()
    return tuple(_event(row) for row in rows)


def _record(row: tuple[object, ...]) -> MistakeRecord:
    return MistakeRecord(
        mistake_id=str(row[0]),
        student_id=str(row[1]),
        subject_id=str(row[2]),
        source_paper_id=str(row[3]),
        source_order_no=int(row[4]),  # type: ignore[arg-type]
        source_question_version_id=str(row[5]),
        source_decision_id=str(row[6]),
        first_verdict=str(row[7]),
        lifecycle_status=str(row[8]),
        cause_category=str(row[9]),
        attributed_point_id=str(row[10]),
        attributed_method_id=str(row[11]),
        teacher_analysis=str(row[12]),
        ai_explanation=str(row[13]),
        correction_paper_id=str(row[14]),
        correction_order_no=int(row[15]),  # type: ignore[arg-type]
        verification_paper_id=str(row[16]),
        verification_order_no=int(row[17]),  # type: ignore[arg-type]
        verification_question_version_id=str(row[18]),
        verification_confirmed_at=_stamp(row[19]),
        repeat_error_count=int(row[20]),  # type: ignore[arg-type]
        previous_mastery_status=str(row[21]),
        mastered_by=str(row[22]),
        mastered_at=_stamp(row[23]),
        created_at=_stamp(row[24]),
        updated_at=_stamp(row[25]),
    )


def _event(row: tuple[object, ...]) -> MistakeEvent:
    return MistakeEvent(
        event_id=str(row[0]),
        mistake_id=str(row[1]),
        event_type=str(row[2]),
        from_status=str(row[3]),
        to_status=str(row[4]),
        paper_id=str(row[5]),
        order_no=int(row[6]),  # type: ignore[arg-type]
        question_version_id=str(row[7]),
        decision_id=str(row[8]),
        actor_user_id=str(row[9]),
        note=str(row[10]),
        occurred_at=_stamp(row[11]),
    )


def _clock(value: str) -> datetime | None:
    text = value.strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed


def _stamp(value: object) -> str:
    if value is None:
        return ""
    iso = getattr(value, "isoformat", None)
    text = iso() if iso is not None else str(value)
    if text.endswith("+00:00"):
        return text[:-6] + "Z"
    return text


def _run(pool: object, work: Callable[[Any], T]) -> T:
    with pool.connection() as conn:  # type: ignore[attr-defined]
        with conn.transaction():
            return work(conn)
