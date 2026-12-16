"""PostgreSQL portal grants and personal review cards. No foreign keys."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, TypeVar

from psycopg.errors import UniqueViolation

from backend.kernel.result import StoreFault
from backend.practice.domain.student_portal import PortalGrant, ReviewCard, ReviewEvent

T = TypeVar("T")


class PgStudentPortal:
    def __init__(self, pool: object) -> None:
        self._pool = pool

    def grant(self, student_id: str, subject_id: str) -> PortalGrant | None:
        def work(conn: Any) -> PortalGrant | None:
            row = conn.execute(
                """
                SELECT student_id, subject_id, allow_mistakes, allow_mistake_answers,
                       allow_mistake_images, allow_reports, allow_boards,
                       daily_card_limit, daily_minutes_target, updated_by, updated_at
                FROM student_portal_grants
                WHERE student_id = %s AND subject_id = %s
                """,
                (student_id, subject_id),
            ).fetchone()
            return None if row is None else _grant(row)

        return _run(self._pool, work)

    def save_grant(self, grant: PortalGrant) -> PortalGrant:
        def work(conn: Any) -> PortalGrant:
            conn.execute(
                """
                INSERT INTO student_portal_grants (
                    student_id, subject_id, allow_mistakes, allow_mistake_answers,
                    allow_mistake_images, allow_reports, allow_boards,
                    daily_card_limit, daily_minutes_target, updated_by, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (student_id, subject_id) DO UPDATE SET
                    allow_mistakes = EXCLUDED.allow_mistakes,
                    allow_mistake_answers = EXCLUDED.allow_mistake_answers,
                    allow_mistake_images = EXCLUDED.allow_mistake_images,
                    allow_reports = EXCLUDED.allow_reports,
                    allow_boards = EXCLUDED.allow_boards,
                    daily_card_limit = EXCLUDED.daily_card_limit,
                    daily_minutes_target = EXCLUDED.daily_minutes_target,
                    updated_by = EXCLUDED.updated_by,
                    updated_at = EXCLUDED.updated_at
                """,
                (
                    grant.student_id,
                    grant.subject_id,
                    grant.allow_mistakes,
                    grant.allow_mistake_answers,
                    grant.allow_mistake_images,
                    grant.allow_reports,
                    grant.allow_boards,
                    grant.daily_card_limit,
                    grant.daily_minutes_target,
                    grant.updated_by,
                    grant.updated_at,
                ),
            )
            return grant

        return _run(self._pool, work)

    def cards_for(self, student_id: str, subject_id: str) -> tuple[ReviewCard, ...]:
        def work(conn: Any) -> tuple[ReviewCard, ...]:
            rows = conn.execute(_CARD_SQL + " WHERE student_id = %s AND subject_id = %s ORDER BY due_at, record_id", (student_id, subject_id)).fetchall()
            return tuple(_card(row) for row in rows)

        return _run(self._pool, work)

    def card(self, record_id: str) -> ReviewCard | None:
        def work(conn: Any) -> ReviewCard | None:
            row = conn.execute(_CARD_SQL + " WHERE record_id = %s", (record_id,)).fetchone()
            return None if row is None else _card(row)

        return _run(self._pool, work)

    def find_card(self, student_id: str, card_id: str, version_no: int) -> ReviewCard | None:
        def work(conn: Any) -> ReviewCard | None:
            row = conn.execute(
                _CARD_SQL + " WHERE student_id = %s AND card_id = %s AND card_version_no = %s",
                (student_id, card_id, version_no),
            ).fetchone()
            return None if row is None else _card(row)

        return _run(self._pool, work)

    def insert_card(self, card: ReviewCard) -> ReviewCard:
        def work(conn: Any) -> ReviewCard:
            try:
                conn.execute(
                    """
                    INSERT INTO student_review_cards (
                        record_id, student_id, subject_id, card_id, card_version_no, source_kind,
                        state, interval_days, consecutive_easy, due_at, last_reviewed_at,
                        revision, created_at, updated_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    _card_params(card),
                )
            except UniqueViolation as exc:
                raise StoreFault("duplicate") from exc
            return card

        return _run(self._pool, work)

    def events_for(self, record_id: str) -> tuple[ReviewEvent, ...]:
        def work(conn: Any) -> tuple[ReviewEvent, ...]:
            rows = conn.execute(
                _EVENT_SQL + " WHERE record_id = %s ORDER BY created_at",
                (record_id,),
            ).fetchall()
            return tuple(_event(row) for row in rows)

        return _run(self._pool, work)

    def apply_feedback(self, card: ReviewCard, event: ReviewEvent, expected_revision: int) -> tuple[ReviewEvent, bool]:
        def work(conn: Any) -> tuple[ReviewEvent, bool]:
            existing = conn.execute(
                _EVENT_SQL + " WHERE record_id = %s AND operation_key = %s",
                (event.record_id, event.operation_key),
            ).fetchone()
            if existing is not None:
                return _event(existing), True
            current = conn.execute(
                "SELECT revision FROM student_review_cards WHERE record_id = %s",
                (card.record_id,),
            ).fetchone()
            if current is None:
                raise StoreFault("not_found")
            if int(current[0]) != expected_revision:
                raise StoreFault("conflict", {"revision": int(current[0])})
            try:
                conn.execute(
                    """
                    INSERT INTO student_review_events (
                        event_id, record_id, student_id, operation_key, rating,
                        prev_interval_days, next_interval_days, result_state,
                        result_revision, result_due_at, created_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        event.event_id,
                        event.record_id,
                        event.student_id,
                        event.operation_key,
                        event.rating,
                        event.prev_interval_days,
                        event.next_interval_days,
                        event.result_state,
                        event.result_revision,
                        event.result_due_at,
                        event.created_at,
                    ),
                )
            except UniqueViolation as exc:
                raise StoreFault("conflict", {"revision": int(current[0])}) from exc
            updated = conn.execute(
                """
                UPDATE student_review_cards
                SET state = %s, interval_days = %s, consecutive_easy = %s, due_at = %s,
                    last_reviewed_at = %s, revision = %s, updated_at = %s
                WHERE record_id = %s AND revision = %s
                """,
                (
                    card.state,
                    card.interval_days,
                    card.consecutive_easy,
                    card.due_at,
                    card.last_reviewed_at,
                    card.revision,
                    card.updated_at,
                    card.record_id,
                    expected_revision,
                ),
            )
            if updated.rowcount != 1:
                raise StoreFault("conflict", {"revision": int(current[0])})
            return event, False

        return _run(self._pool, work)


_CARD_SQL = """
    SELECT record_id, student_id, subject_id, card_id, card_version_no, source_kind,
           state, interval_days, consecutive_easy, due_at, last_reviewed_at,
           revision, created_at, updated_at
    FROM student_review_cards
"""

_EVENT_SQL = """
    SELECT event_id, record_id, student_id, operation_key, rating,
           prev_interval_days, next_interval_days, result_state, result_revision,
           result_due_at, created_at
    FROM student_review_events
"""


def _run(pool: object, work: Callable[[Any], T]) -> T:
    with pool.connection() as conn:  # type: ignore[attr-defined]
        with conn.transaction():
            return work(conn)


def _grant(row: tuple[object, ...]) -> PortalGrant:
    return PortalGrant(
        student_id=str(row[0]),
        subject_id=str(row[1]),
        allow_mistakes=bool(row[2]),
        allow_mistake_answers=bool(row[3]),
        allow_mistake_images=bool(row[4]),
        allow_reports=bool(row[5]),
        allow_boards=bool(row[6]),
        daily_card_limit=int(row[7]),
        daily_minutes_target=int(row[8]),
        updated_by=str(row[9]),
        updated_at=row[10],  # type: ignore[arg-type]
    )


def _card(row: tuple[object, ...]) -> ReviewCard:
    return ReviewCard(
        record_id=str(row[0]),
        student_id=str(row[1]),
        subject_id=str(row[2]),
        card_id=str(row[3]),
        card_version_no=int(row[4]),
        source_kind=str(row[5]),
        state=str(row[6]),
        interval_days=int(row[7]),
        consecutive_easy=int(row[8]),
        due_at=row[9],  # type: ignore[arg-type]
        last_reviewed_at=row[10],  # type: ignore[arg-type]
        revision=int(row[11]),
        created_at=row[12],  # type: ignore[arg-type]
        updated_at=row[13],  # type: ignore[arg-type]
    )


def _card_params(card: ReviewCard) -> tuple[object, ...]:
    return (
        card.record_id,
        card.student_id,
        card.subject_id,
        card.card_id,
        card.card_version_no,
        card.source_kind,
        card.state,
        card.interval_days,
        card.consecutive_easy,
        card.due_at,
        card.last_reviewed_at,
        card.revision,
        card.created_at,
        card.updated_at,
    )


def _event(row: tuple[object, ...]) -> ReviewEvent:
    return ReviewEvent(
        event_id=str(row[0]),
        record_id=str(row[1]),
        student_id=str(row[2]),
        operation_key=str(row[3]),
        rating=str(row[4]),
        prev_interval_days=int(row[5]),
        next_interval_days=int(row[6]),
        result_state=str(row[7]),
        result_revision=int(row[8]),
        result_due_at=row[9],  # type: ignore[arg-type]
        created_at=row[10],  # type: ignore[arg-type]
    )
