"""What is still missing before the first paper. Counts only, no names and no student numbers."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from backend.bootstrap.http_errors import error_response, run_use
from backend.identity.application.students import list_visible_students
from backend.kernel.result import Err, Ok


def register_setup(app: FastAPI) -> None:
    @app.get("/api/setup")
    def setup(request: Request) -> JSONResponse:
        actor, loop = request.state.actor, request.app.state.loop
        found = run_use(request, lambda db: _people(db, actor))
        if isinstance(found, Err):
            return error_response(request.state.request_id, found)
        people, subjects = found.value  # type: ignore[misc]
        counts = loop.approvals.count_by_subject()
        chosen = [row for subject, row in counts.items() if subjects is None or subject in subjects]
        return JSONResponse({
            **people,
            "questions": sum(total for total, _ready in chosen),
            "ready_questions": sum(ready for _total, ready in chosen),
            "has_paper": loop.practice.has_papers("" if actor.role == "admin" else actor.user_id),
        })


def _people(db: object, actor: object) -> Ok[object] | Err:
    """An admin sees the whole institution. A teacher sees what was given to them."""
    grants = [row for row in db.grants.list_all() if row.revoked_at is None]  # type: ignore[attr-defined]
    if actor.role != "admin":  # type: ignore[attr-defined]
        seen = list_visible_students(db, actor)
        if isinstance(seen, Err):
            return seen
        mine = {row.subject_id for row in grants if row.teacher_id == actor.user_id}  # type: ignore[attr-defined]
        return Ok(({"students": len(seen.value)}, mine))  # type: ignore[arg-type]
    active = {row.student_id for row in db.students.list_all() if row.status == "active"}  # type: ignore[attr-defined]
    return Ok(({
        "teachers": sum(1 for row in db.users.list_role("teacher") if row.status == "active"),  # type: ignore[attr-defined]
        "students": len(active),
        "students_with_teacher": len(active & {row.student_id for row in grants}),
    }, None))
