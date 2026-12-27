"""PostgreSQL teaching rows. SQL stays in this file. Snapshots are not rewritten by a later plan edit."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any, TypeVar

from psycopg.types.json import Json

from backend.practice.domain.teaching import (
    AttendanceRow,
    ClassroomActivity,
    ClassroomResponse,
    TeachingCourse,
    TeachingPlan,
    TeachingSession,
    copy_steps,
)

T = TypeVar("T")


class PgTeaching:
    def __init__(self, pool: object) -> None:
        self._pool = pool

    def save_plan(self, plan: TeachingPlan) -> TeachingPlan:
        def work(conn: Any) -> TeachingPlan:
            conn.execute(
                """
                INSERT INTO teaching_plans (
                    plan_id, subject_id, title, plan_kind, scope, owner_user_id, path_mode,
                    textbook_node_ids, point_ids, method_ids, steps_json, status,
                    created_by, created_at, updated_at
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                )
                ON CONFLICT (plan_id) DO UPDATE SET
                    title = EXCLUDED.title,
                    plan_kind = EXCLUDED.plan_kind,
                    scope = EXCLUDED.scope,
                    path_mode = EXCLUDED.path_mode,
                    textbook_node_ids = EXCLUDED.textbook_node_ids,
                    point_ids = EXCLUDED.point_ids,
                    method_ids = EXCLUDED.method_ids,
                    steps_json = EXCLUDED.steps_json,
                    status = EXCLUDED.status,
                    updated_at = EXCLUDED.updated_at
                """,
                _plan_values(plan),
            )
            return plan

        return _run(self._pool, work)

    def plan(self, plan_id: str) -> TeachingPlan | None:
        def work(conn: Any) -> TeachingPlan | None:
            row = conn.execute(
                """
                SELECT plan_id, subject_id, title, plan_kind, scope, owner_user_id, path_mode,
                       textbook_node_ids, point_ids, method_ids, steps_json, status,
                       created_by, created_at, updated_at
                FROM teaching_plans WHERE plan_id = %s
                """,
                (plan_id,),
            ).fetchone()
            return None if row is None else _plan(row)

        return _run(self._pool, work)

    def plans_visible(self, subject_id: str, owner_user_id: str) -> tuple[TeachingPlan, ...]:
        def work(conn: Any) -> tuple[TeachingPlan, ...]:
            rows = conn.execute(
                """
                SELECT plan_id, subject_id, title, plan_kind, scope, owner_user_id, path_mode,
                       textbook_node_ids, point_ids, method_ids, steps_json, status,
                       created_by, created_at, updated_at
                FROM teaching_plans
                WHERE subject_id = %s AND (scope = 'org_standard' OR owner_user_id = %s)
                ORDER BY scope, title, plan_id
                """,
                (subject_id, owner_user_id),
            ).fetchall()
            return tuple(_plan(row) for row in rows)

        return _run(self._pool, work)

    def count_plans(self) -> int:
        def work(conn: Any) -> int:
            row = conn.execute("SELECT count(*) FROM teaching_plans").fetchone()
            return int(row[0])

        return _run(self._pool, work)

    def save_course(self, course: TeachingCourse) -> TeachingCourse:
        def work(conn: Any) -> TeachingCourse:
            conn.execute(
                """
                INSERT INTO teaching_courses (
                    course_id, subject_id, title, teacher_id, student_ids, status, created_at, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (course_id) DO UPDATE SET
                    title = EXCLUDED.title,
                    student_ids = EXCLUDED.student_ids,
                    status = EXCLUDED.status,
                    updated_at = EXCLUDED.updated_at
                """,
                (
                    course.course_id,
                    course.subject_id,
                    course.title,
                    course.teacher_id,
                    list(course.student_ids),
                    course.status,
                    course.created_at,
                    course.updated_at,
                ),
            )
            return course

        return _run(self._pool, work)

    def course(self, course_id: str) -> TeachingCourse | None:
        def work(conn: Any) -> TeachingCourse | None:
            row = conn.execute(
                """
                SELECT course_id, subject_id, title, teacher_id, student_ids, status, created_at, updated_at
                FROM teaching_courses WHERE course_id = %s
                """,
                (course_id,),
            ).fetchone()
            return None if row is None else _course(row)

        return _run(self._pool, work)

    def courses_for(self, subject_id: str, teacher_id: str) -> tuple[TeachingCourse, ...]:
        def work(conn: Any) -> tuple[TeachingCourse, ...]:
            rows = conn.execute(
                """
                SELECT course_id, subject_id, title, teacher_id, student_ids, status, created_at, updated_at
                FROM teaching_courses
                WHERE subject_id = %s AND teacher_id = %s
                ORDER BY title, course_id
                """,
                (subject_id, teacher_id),
            ).fetchall()
            return tuple(_course(row) for row in rows)

        return _run(self._pool, work)

    def count_courses(self) -> int:
        def work(conn: Any) -> int:
            row = conn.execute("SELECT count(*) FROM teaching_courses").fetchone()
            return int(row[0])

        return _run(self._pool, work)

    def save_session(self, session: TeachingSession) -> TeachingSession:
        def work(conn: Any) -> TeachingSession:
            conn.execute(
                """
                INSERT INTO teaching_sessions (
                    session_id, course_id, subject_id, teacher_id, source_plan_id, title,
                    scheduled_on, duration_minutes, status, planned_steps_json, taught_step_ids,
                    homework_paper_ids, summary, created_at, updated_at
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                )
                ON CONFLICT (session_id) DO UPDATE SET
                    title = EXCLUDED.title,
                    scheduled_on = EXCLUDED.scheduled_on,
                    duration_minutes = EXCLUDED.duration_minutes,
                    status = EXCLUDED.status,
                    planned_steps_json = EXCLUDED.planned_steps_json,
                    taught_step_ids = EXCLUDED.taught_step_ids,
                    homework_paper_ids = EXCLUDED.homework_paper_ids,
                    summary = EXCLUDED.summary,
                    updated_at = EXCLUDED.updated_at
                """,
                _session_values(session),
            )
            return session

        return _run(self._pool, work)

    def session(self, session_id: str) -> TeachingSession | None:
        def work(conn: Any) -> TeachingSession | None:
            row = conn.execute(
                """
                SELECT session_id, course_id, subject_id, teacher_id, source_plan_id, title,
                       scheduled_on, duration_minutes, status, planned_steps_json, taught_step_ids,
                       homework_paper_ids, summary, created_at, updated_at
                FROM teaching_sessions WHERE session_id = %s
                """,
                (session_id,),
            ).fetchone()
            return None if row is None else _session(row)

        return _run(self._pool, work)

    def sessions_for(self, course_id: str, subject_id: str) -> tuple[TeachingSession, ...]:
        def work(conn: Any) -> tuple[TeachingSession, ...]:
            rows = conn.execute(
                """
                SELECT session_id, course_id, subject_id, teacher_id, source_plan_id, title,
                       scheduled_on, duration_minutes, status, planned_steps_json, taught_step_ids,
                       homework_paper_ids, summary, created_at, updated_at
                FROM teaching_sessions
                WHERE course_id = %s AND subject_id = %s
                ORDER BY scheduled_on DESC, session_id DESC
                """,
                (course_id, subject_id),
            ).fetchall()
            return tuple(_session(row) for row in rows)

        return _run(self._pool, work)

    def sessions_between(self, teacher_id: str, first: str, last: str) -> tuple[TeachingSession, ...]:
        def work(conn: Any) -> tuple[TeachingSession, ...]:
            rows = conn.execute(
                """
                SELECT session_id, course_id, subject_id, teacher_id, source_plan_id, title,
                       scheduled_on, duration_minutes, status, planned_steps_json, taught_step_ids,
                       homework_paper_ids, summary, created_at, updated_at
                FROM teaching_sessions
                WHERE teacher_id = %s AND scheduled_on BETWEEN %s AND %s
                ORDER BY scheduled_on, session_id
                """,
                (teacher_id, first, last),
            ).fetchall()
            return tuple(_session(row) for row in rows)

        return _run(self._pool, work)

    def save_attendance(self, rows: tuple[AttendanceRow, ...]) -> tuple[AttendanceRow, ...]:
        def work(conn: Any) -> tuple[AttendanceRow, ...]:
            for row in rows:
                conn.execute(
                    """
                    INSERT INTO teaching_attendance (
                        session_id, student_id, attendance_status, observation_note, updated_by, updated_at
                    ) VALUES (%s, %s, %s, %s, %s, %s)
                    ON CONFLICT (session_id, student_id) DO UPDATE SET
                        attendance_status = EXCLUDED.attendance_status,
                        observation_note = EXCLUDED.observation_note,
                        updated_by = EXCLUDED.updated_by,
                        updated_at = EXCLUDED.updated_at
                    """,
                    (
                        row.session_id,
                        row.student_id,
                        row.attendance_status,
                        row.observation_note,
                        row.updated_by,
                        row.updated_at,
                    ),
                )
            return rows

        return _run(self._pool, work)

    def attendance_of(self, session_id: str) -> tuple[AttendanceRow, ...]:
        def work(conn: Any) -> tuple[AttendanceRow, ...]:
            rows = conn.execute(
                """
                SELECT session_id, student_id, attendance_status, observation_note, updated_by, updated_at
                FROM teaching_attendance WHERE session_id = %s ORDER BY student_id
                """,
                (session_id,),
            ).fetchall()
            return tuple(
                AttendanceRow(str(row[0]), str(row[1]), str(row[2]), str(row[3]), str(row[4]), row[5])
                for row in rows
            )

        return _run(self._pool, work)

    def save_activity(self, activity: ClassroomActivity) -> ClassroomActivity:
        def work(conn: Any) -> ClassroomActivity:
            conn.execute(
                """
                INSERT INTO classroom_activities (
                    activity_id, session_id, subject_id, title, delivery_mode,
                    question_version_id, target_student_ids, created_by, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    activity.activity_id,
                    activity.session_id,
                    activity.subject_id,
                    activity.title,
                    activity.delivery_mode,
                    activity.question_version_id,
                    list(activity.target_student_ids),
                    activity.created_by,
                    activity.created_at,
                ),
            )
            return activity

        return _run(self._pool, work)

    def activity(self, activity_id: str) -> ClassroomActivity | None:
        def work(conn: Any) -> ClassroomActivity | None:
            row = conn.execute(
                """
                SELECT activity_id, session_id, subject_id, title, delivery_mode,
                       question_version_id, target_student_ids, created_by, created_at
                FROM classroom_activities WHERE activity_id = %s
                """,
                (activity_id,),
            ).fetchone()
            if row is None:
                return None
            return ClassroomActivity(
                str(row[0]),
                str(row[1]),
                str(row[2]),
                str(row[3]),
                str(row[4]),
                str(row[5]),
                _texts(row[6]),
                str(row[7]),
                row[8],
            )

        return _run(self._pool, work)

    def save_response(self, response: ClassroomResponse) -> ClassroomResponse:
        def work(conn: Any) -> ClassroomResponse:
            row = conn.execute(
                """
                INSERT INTO classroom_responses (
                    response_id, activity_id, session_id, student_id, participation_kind,
                    evidence_file_id, verdict, teacher_note, confirmed_by, confirmed_at, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (activity_id, student_id) DO UPDATE SET
                    participation_kind = EXCLUDED.participation_kind,
                    evidence_file_id = EXCLUDED.evidence_file_id,
                    verdict = EXCLUDED.verdict,
                    teacher_note = EXCLUDED.teacher_note,
                    confirmed_by = EXCLUDED.confirmed_by,
                    confirmed_at = EXCLUDED.confirmed_at
                RETURNING response_id, activity_id, session_id, student_id, participation_kind,
                          evidence_file_id, verdict, teacher_note, confirmed_by, confirmed_at, created_at
                """,
                (
                    response.response_id,
                    response.activity_id,
                    response.session_id,
                    response.student_id,
                    response.participation_kind,
                    response.evidence_file_id,
                    response.verdict,
                    response.teacher_note,
                    response.confirmed_by,
                    response.confirmed_at,
                    response.created_at,
                ),
            ).fetchone()
            return _response(row)

        return _run(self._pool, work)

    def response_of(self, activity_id: str, student_id: str) -> ClassroomResponse | None:
        def work(conn: Any) -> ClassroomResponse | None:
            row = conn.execute(
                """
                SELECT response_id, activity_id, session_id, student_id, participation_kind,
                       evidence_file_id, verdict, teacher_note, confirmed_by, confirmed_at, created_at
                FROM classroom_responses
                WHERE activity_id = %s AND student_id = %s
                """,
                (activity_id, student_id),
            ).fetchone()
            return None if row is None else _response(row)

        return _run(self._pool, work)

    def count_responses(self) -> int:
        def work(conn: Any) -> int:
            row = conn.execute("SELECT count(*) FROM classroom_responses").fetchone()
            return int(row[0])

        return _run(self._pool, work)

    def presentation_state(self, session_id: str) -> dict[str, object] | None:
        def work(conn: Any) -> dict[str, object] | None:
            row = conn.execute(
                """
                SELECT state_json FROM teaching_presentation_states WHERE session_id = %s
                """,
                (session_id,),
            ).fetchone()
            if row is None:
                return None
            return _presentation_dict(row[0])

        return _run(self._pool, work)

    def save_presentation_state(self, session_id: str, state: dict[str, object]) -> dict[str, object]:
        def work(conn: Any) -> dict[str, object]:
            conn.execute(
                """
                INSERT INTO teaching_presentation_states (session_id, state_json, updated_at)
                VALUES (%s, %s, %s)
                ON CONFLICT (session_id) DO UPDATE SET
                    state_json = EXCLUDED.state_json,
                    updated_at = EXCLUDED.updated_at
                """,
                (session_id, Json(dict(state)), state.get("updated_at")),
            )
            return dict(state)

        return _run(self._pool, work)

    def board_draft(self, session_id: str) -> dict[str, object] | None:
        def work(conn: Any) -> dict[str, object] | None:
            row = conn.execute(
                """
                SELECT session_id, status, strokes_json, board_note, target_plan_id, updated_at
                FROM teaching_board_drafts WHERE session_id = %s
                """,
                (session_id,),
            ).fetchone()
            return None if row is None else _board_row(row)

        return _run(self._pool, work)

    def save_board_draft(self, session_id: str, row: dict[str, object]) -> dict[str, object]:
        def work(conn: Any) -> dict[str, object]:
            conn.execute(
                """
                INSERT INTO teaching_board_drafts (
                    session_id, status, strokes_json, board_note, target_plan_id, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (session_id) DO UPDATE SET
                    status = EXCLUDED.status,
                    strokes_json = EXCLUDED.strokes_json,
                    board_note = EXCLUDED.board_note,
                    target_plan_id = EXCLUDED.target_plan_id,
                    updated_at = EXCLUDED.updated_at
                """,
                (
                    session_id,
                    row.get("status"),
                    Json(list(row.get("strokes") or [])),  # type: ignore[arg-type]
                    row.get("board_note") or "",
                    row.get("target_plan_id") or "",
                    row.get("updated_at"),
                ),
            )
            return _board_copy(row)

        return _run(self._pool, work)

    def drop_student(self, student_id: str) -> None:
        def work(conn: Any) -> None:
            conn.execute("DELETE FROM classroom_responses WHERE student_id = %s", (student_id,))
            conn.execute("DELETE FROM teaching_attendance WHERE student_id = %s", (student_id,))

        _run(self._pool, work)


def _run(pool: object, work: Callable[[Any], T]) -> T:
    with pool.connection() as conn:  # type: ignore[attr-defined]
        with conn.transaction():
            return work(conn)


def _presentation_dict(value: object) -> dict[str, object]:
    if isinstance(value, str):
        loaded = json.loads(value)
        return dict(loaded) if isinstance(loaded, dict) else {}
    if isinstance(value, dict):
        return dict(value)
    return {}


def _board_row(row: object) -> dict[str, object]:
    item = tuple(row)  # type: ignore[arg-type]
    updated = item[5]
    if hasattr(updated, "isoformat"):
        updated = updated.isoformat()
    return {
        "session_id": str(item[0]),
        "status": str(item[1]),
        "strokes": _stroke_list(item[2]),
        "board_note": str(item[3] or ""),
        "target_plan_id": str(item[4] or ""),
        "updated_at": str(updated or ""),
    }


def _board_copy(row: dict[str, object]) -> dict[str, object]:
    return {
        "session_id": row.get("session_id"),
        "status": row.get("status"),
        "strokes": _stroke_list(row.get("strokes")),
        "board_note": row.get("board_note") or "",
        "target_plan_id": row.get("target_plan_id") or "",
        "updated_at": row.get("updated_at") or "",
    }


def _stroke_list(value: object) -> list[dict[str, object]]:
    if isinstance(value, str):
        loaded = json.loads(value)
        value = loaded
    if not isinstance(value, list):
        return []
    return [dict(item) for item in value if isinstance(item, dict)]


def _texts(value: object) -> tuple[str, ...]:
    if not value:
        return ()
    return tuple(str(item) for item in value)  # type: ignore[union-attr]


def _steps(value: object) -> tuple[dict[str, object], ...]:
    if not isinstance(value, list):
        return ()
    return copy_steps([item for item in value if isinstance(item, dict)])


def _plan(row: object) -> TeachingPlan:
    item = tuple(row)  # type: ignore[arg-type]
    return TeachingPlan(
        str(item[0]),
        str(item[1]),
        str(item[2]),
        str(item[3]),
        str(item[4]),
        str(item[5]),
        str(item[6]),
        _texts(item[7]),
        _texts(item[8]),
        _texts(item[9]),
        _steps(item[10]),
        str(item[11]),
        str(item[12]),
        item[13],
        item[14],
    )


def _plan_values(plan: TeachingPlan) -> tuple[object, ...]:
    return (
        plan.plan_id,
        plan.subject_id,
        plan.title,
        plan.plan_kind,
        plan.scope,
        plan.owner_user_id,
        plan.path_mode,
        list(plan.textbook_node_ids),
        list(plan.point_ids),
        list(plan.method_ids),
        Json([dict(step) for step in plan.steps]),
        plan.status,
        plan.created_by,
        plan.created_at,
        plan.updated_at,
    )


def _course(row: object) -> TeachingCourse:
    item = tuple(row)  # type: ignore[arg-type]
    return TeachingCourse(
        str(item[0]),
        str(item[1]),
        str(item[2]),
        str(item[3]),
        _texts(item[4]),
        str(item[5]),
        item[6],
        item[7],
    )


def _session(row: object) -> TeachingSession:
    item = tuple(row)  # type: ignore[arg-type]
    return TeachingSession(
        str(item[0]),
        str(item[1]),
        str(item[2]),
        str(item[3]),
        str(item[4]),
        str(item[5]),
        str(item[6]),
        int(item[7]),
        str(item[8]),
        _steps(item[9]),
        _texts(item[10]),
        _texts(item[11]),
        str(item[12]),
        item[13],
        item[14],
    )


def _session_values(session: TeachingSession) -> tuple[object, ...]:
    return (
        session.session_id,
        session.course_id,
        session.subject_id,
        session.teacher_id,
        session.source_plan_id,
        session.title,
        session.scheduled_on,
        session.duration_minutes,
        session.status,
        Json([dict(step) for step in session.planned_steps]),
        list(session.taught_step_ids),
        list(session.homework_paper_ids),
        session.summary,
        session.created_at,
        session.updated_at,
    )


def _response(row: object) -> ClassroomResponse:
    item = tuple(row)  # type: ignore[arg-type]
    return ClassroomResponse(
        str(item[0]),
        str(item[1]),
        str(item[2]),
        str(item[3]),
        str(item[4]),
        str(item[5]),
        str(item[6]),
        str(item[7]),
        str(item[8]),
        item[9],
        item[10],
    )
