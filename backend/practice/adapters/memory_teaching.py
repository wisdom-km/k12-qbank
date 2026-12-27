"""In-memory teaching rows. A session stores its own copy of the steps."""

from __future__ import annotations

import threading
from dataclasses import replace

from backend.practice.domain.teaching import (
    AttendanceRow,
    ClassroomActivity,
    ClassroomResponse,
    TeachingCourse,
    TeachingPlan,
    TeachingSession,
    copy_steps,
)


class MemoryTeaching:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._plans: dict[str, TeachingPlan] = {}
        self._courses: dict[str, TeachingCourse] = {}
        self._sessions: dict[str, TeachingSession] = {}
        self._attendance: dict[tuple[str, str], AttendanceRow] = {}
        self._activities: dict[str, ClassroomActivity] = {}
        self._responses: dict[str, ClassroomResponse] = {}
        self._presentation: dict[str, dict[str, object]] = {}
        self._boards: dict[str, dict[str, object]] = {}

    def save_plan(self, plan: TeachingPlan) -> TeachingPlan:
        stored = _plan_copy(plan)
        with self._lock:
            self._plans[stored.plan_id] = stored
        return _plan_copy(stored)

    def plan(self, plan_id: str) -> TeachingPlan | None:
        with self._lock:
            found = self._plans.get(plan_id)
        return None if found is None else _plan_copy(found)

    def plans_visible(self, subject_id: str, owner_user_id: str) -> tuple[TeachingPlan, ...]:
        with self._lock:
            rows = [
                _plan_copy(row)
                for row in self._plans.values()
                if row.subject_id == subject_id
                and (row.scope == "org_standard" or row.owner_user_id == owner_user_id)
            ]
        rows.sort(key=lambda row: (row.scope, row.title, row.plan_id))
        return tuple(rows)

    def count_plans(self) -> int:
        with self._lock:
            return len(self._plans)

    def save_course(self, course: TeachingCourse) -> TeachingCourse:
        with self._lock:
            self._courses[course.course_id] = course
            return course

    def course(self, course_id: str) -> TeachingCourse | None:
        with self._lock:
            return self._courses.get(course_id)

    def courses_for(self, subject_id: str, teacher_id: str) -> tuple[TeachingCourse, ...]:
        with self._lock:
            rows = [
                row
                for row in self._courses.values()
                if row.subject_id == subject_id and row.teacher_id == teacher_id
            ]
        rows.sort(key=lambda row: (row.title, row.course_id))
        return tuple(rows)

    def count_courses(self) -> int:
        with self._lock:
            return len(self._courses)

    def save_session(self, session: TeachingSession) -> TeachingSession:
        stored = _session_copy(session)
        with self._lock:
            self._sessions[stored.session_id] = stored
        return _session_copy(stored)

    def session(self, session_id: str) -> TeachingSession | None:
        with self._lock:
            found = self._sessions.get(session_id)
        return None if found is None else _session_copy(found)

    def sessions_for(self, course_id: str, subject_id: str) -> tuple[TeachingSession, ...]:
        with self._lock:
            rows = [
                _session_copy(row)
                for row in self._sessions.values()
                if row.course_id == course_id and row.subject_id == subject_id
            ]
        rows.sort(key=lambda row: (row.scheduled_on, row.session_id), reverse=True)
        return tuple(rows)

    def sessions_between(self, teacher_id: str, first: str, last: str) -> tuple[TeachingSession, ...]:
        with self._lock:
            rows = [
                _session_copy(row)
                for row in self._sessions.values()
                if row.teacher_id == teacher_id and first <= row.scheduled_on <= last
            ]
        rows.sort(key=lambda row: (row.scheduled_on, row.session_id))
        return tuple(rows)

    def save_attendance(self, rows: tuple[AttendanceRow, ...]) -> tuple[AttendanceRow, ...]:
        with self._lock:
            for row in rows:
                self._attendance[(row.session_id, row.student_id)] = row
        return rows

    def attendance_of(self, session_id: str) -> tuple[AttendanceRow, ...]:
        with self._lock:
            found = [row for key, row in self._attendance.items() if key[0] == session_id]
        found.sort(key=lambda row: row.student_id)
        return tuple(found)

    def save_activity(self, activity: ClassroomActivity) -> ClassroomActivity:
        with self._lock:
            self._activities[activity.activity_id] = activity
            return activity

    def activity(self, activity_id: str) -> ClassroomActivity | None:
        with self._lock:
            return self._activities.get(activity_id)

    def save_response(self, response: ClassroomResponse) -> ClassroomResponse:
        with self._lock:
            for key, row in list(self._responses.items()):
                if row.activity_id == response.activity_id and row.student_id == response.student_id:
                    kept = ClassroomResponse(
                        response_id=row.response_id,
                        activity_id=response.activity_id,
                        session_id=response.session_id,
                        student_id=response.student_id,
                        participation_kind=response.participation_kind,
                        evidence_file_id=response.evidence_file_id,
                        verdict=response.verdict,
                        teacher_note=response.teacher_note,
                        confirmed_by=response.confirmed_by,
                        confirmed_at=response.confirmed_at,
                        created_at=row.created_at,
                    )
                    self._responses[key] = kept
                    return kept
            self._responses[response.response_id] = response
            return response

    def response_of(self, activity_id: str, student_id: str) -> ClassroomResponse | None:
        with self._lock:
            for row in self._responses.values():
                if row.activity_id == activity_id and row.student_id == student_id:
                    return row
        return None

    def count_responses(self) -> int:
        with self._lock:
            return len(self._responses)

    def presentation_state(self, session_id: str) -> dict[str, object] | None:
        with self._lock:
            found = self._presentation.get(session_id)
        return None if found is None else _presentation_copy(found)

    def save_presentation_state(self, session_id: str, state: dict[str, object]) -> dict[str, object]:
        stored = _presentation_copy(state)
        with self._lock:
            self._presentation[session_id] = stored
        return _presentation_copy(stored)

    def board_draft(self, session_id: str) -> dict[str, object] | None:
        with self._lock:
            found = self._boards.get(session_id)
        return None if found is None else _board_copy(found)

    def save_board_draft(self, session_id: str, row: dict[str, object]) -> dict[str, object]:
        stored = _board_copy(row)
        with self._lock:
            self._boards[session_id] = stored
        return _board_copy(stored)

    def drop_student(self, student_id: str) -> tuple[str, ...]:
        """Forget the student and return the classroom photo ids that lost their owner."""
        with self._lock:
            photos = tuple(
                row.evidence_file_id
                for row in self._responses.values()
                if row.student_id == student_id and row.evidence_file_id
            )
            self._courses = {
                key: replace(row, student_ids=tuple(item for item in row.student_ids if item != student_id))
                for key, row in self._courses.items()
            }
            self._activities = {
                key: replace(row, target_student_ids=tuple(item for item in row.target_student_ids if item != student_id))
                for key, row in self._activities.items()
            }
            self._attendance = {
                key: row for key, row in self._attendance.items() if key[1] != student_id
            }
            self._responses = {
                key: row for key, row in self._responses.items() if row.student_id != student_id
            }
        return photos


def _plan_copy(plan: TeachingPlan) -> TeachingPlan:
    return TeachingPlan(
        plan_id=plan.plan_id,
        subject_id=plan.subject_id,
        title=plan.title,
        plan_kind=plan.plan_kind,
        scope=plan.scope,
        owner_user_id=plan.owner_user_id,
        path_mode=plan.path_mode,
        textbook_node_ids=plan.textbook_node_ids,
        point_ids=plan.point_ids,
        method_ids=plan.method_ids,
        steps=copy_steps(plan.steps),
        status=plan.status,
        created_by=plan.created_by,
        created_at=plan.created_at,
        updated_at=plan.updated_at,
    )


def _presentation_copy(state: dict[str, object]) -> dict[str, object]:
    counts = state.get("revealed_substep_counts")
    copied_counts = dict(counts) if isinstance(counts, dict) else {}
    ids = state.get("revealed_step_ids")
    copied_ids = list(ids) if isinstance(ids, list) else []
    return {
        "active": state.get("active"),
        "safe_cover": state.get("safe_cover"),
        "blank_screen": state.get("blank_screen"),
        "current_step_index": state.get("current_step_index"),
        "zoom_percent": state.get("zoom_percent"),
        "revealed_step_ids": copied_ids,
        "revealed_substep_counts": copied_counts,
        "updated_at": state.get("updated_at"),
    }


def _board_copy(row: dict[str, object]) -> dict[str, object]:
    strokes = row.get("strokes")
    copied: list[dict[str, object]] = []
    if isinstance(strokes, list):
        for item in strokes:
            if not isinstance(item, dict):
                continue
            points = item.get("points")
            copied_points = [dict(point) for point in points if isinstance(point, dict)] if isinstance(points, list) else []
            copied.append(
                {
                    "tool": item.get("tool"),
                    "color": item.get("color"),
                    "width": item.get("width"),
                    "points": copied_points,
                }
            )
    return {
        "session_id": row.get("session_id"),
        "status": row.get("status"),
        "strokes": copied,
        "board_note": row.get("board_note"),
        "target_plan_id": row.get("target_plan_id"),
        "updated_at": row.get("updated_at"),
    }


def _session_copy(session: TeachingSession) -> TeachingSession:
    return TeachingSession(
        session_id=session.session_id,
        course_id=session.course_id,
        subject_id=session.subject_id,
        teacher_id=session.teacher_id,
        source_plan_id=session.source_plan_id,
        title=session.title,
        scheduled_on=session.scheduled_on,
        duration_minutes=session.duration_minutes,
        status=session.status,
        planned_steps=copy_steps(session.planned_steps),
        taught_step_ids=session.taught_step_ids,
        homework_paper_ids=session.homework_paper_ids,
        summary=session.summary,
        created_at=session.created_at,
        updated_at=session.updated_at,
    )
