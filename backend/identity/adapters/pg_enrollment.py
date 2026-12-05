"""PostgreSQL academic settings, subject rows, and enrollment events."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from psycopg.types.json import Json

from backend.identity.domain.academic_settings import AcademicSettings, default_settings
from backend.identity.domain.records import EnrollmentEvent


class PgAcademic:
    def __init__(self, conn: Any) -> None:
        self._conn = conn

    def read(self) -> AcademicSettings:
        row = self._conn.execute(
            """
            SELECT enabled_subjects, max_grade_code, term_overrides_json
            FROM institution_settings
            WHERE id = 1
            """
        ).fetchone()
        if row is None:
            return default_settings()
        subjects = tuple(str(item) for item in (row[0] or ()))
        overrides = row[2] if isinstance(row[2], dict) else {}
        pairs = tuple(sorted((str(key), str(value)) for key, value in overrides.items()))
        return AcademicSettings(subjects or default_settings().enabled_subjects, int(row[1]), pairs)

    def save(self, row: AcademicSettings) -> AcademicSettings:
        self._conn.execute(
            """
            UPDATE institution_settings
            SET enabled_subjects = %s, max_grade_code = %s, term_overrides_json = %s
            WHERE id = 1
            """,
            (list(row.enabled_subjects), row.max_grade_code, Json(row.override_map())),
        )
        return row


class PgSubjects:
    def __init__(self, conn: Any) -> None:
        self._conn = conn

    def list_for(self, student_id: str) -> tuple[str, ...]:
        rows = self._conn.execute(
            """
            SELECT subject_id FROM student_subjects
            WHERE student_id = %s
            ORDER BY created_at, subject_id
            """,
            (student_id,),
        ).fetchall()
        return tuple(str(row[0]) for row in rows)

    def replace(self, student_id: str, subject_ids: tuple[str, ...] | list[str], at: datetime) -> None:
        self._conn.execute("DELETE FROM student_subjects WHERE student_id = %s", (student_id,))
        for subject_id in dict.fromkeys(subject_ids):
            self._conn.execute(
                """
                INSERT INTO student_subjects (student_id, subject_id, created_at)
                VALUES (%s, %s, %s)
                """,
                (student_id, subject_id, at),
            )


class PgEvents:
    def __init__(self, conn: Any) -> None:
        self._conn = conn

    def add(self, event: EnrollmentEvent) -> None:
        self._conn.execute(
            """
            INSERT INTO student_enrollment_events (
                event_id, student_id, event_type, grade_label, class_name,
                grade_offset, actor_user_id, note, occurred_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                event.event_id,
                event.student_id,
                event.event_type,
                event.grade_label,
                event.class_name,
                event.grade_offset,
                event.actor_user_id,
                event.note,
                event.occurred_at,
            ),
        )

    def list_for(self, student_id: str) -> tuple[EnrollmentEvent, ...]:
        rows = self._conn.execute(
            """
            SELECT event_id, student_id, event_type, grade_label, class_name,
                   grade_offset, actor_user_id, note, occurred_at
            FROM student_enrollment_events
            WHERE student_id = %s
            ORDER BY occurred_at, event_id
            """,
            (student_id,),
        ).fetchall()
        return tuple(_event(row) for row in rows)


def _event(row: tuple[object, ...]) -> EnrollmentEvent:
    return EnrollmentEvent(
        event_id=str(row[0]),
        student_id=str(row[1]),
        event_type=str(row[2]),
        grade_label=str(row[3] or ""),
        class_name=str(row[4] or ""),
        grade_offset=int(row[5]),  # type: ignore[arg-type]
        actor_user_id=str(row[6] or ""),
        note=str(row[7] or ""),
        occurred_at=row[8],  # type: ignore[arg-type]
    )
