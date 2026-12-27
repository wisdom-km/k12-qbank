"""Roster, academic calendar, and grant handover HTTP."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from backend.bootstrap.http_errors import error_response, run_use
from backend.bootstrap.routes_admin import _user_body
from backend.identity.application.academic_admin import read_academic, save_academic
from backend.identity.application.guard import admin_or_school
from backend.identity.application.roster import (
    archive_roster_student,
    create_roster_student,
    event_card,
    handover_grants,
    list_enrollment_events,
    reactivate_roster_student,
    set_teacher_permissions,
    student_card,
    update_roster_student,
)
from backend.kernel.result import Err, Ok
from backend.practice.application.reassign_papers import move_papers, open_papers


class PermissionBody(BaseModel):
    student_roster_scope: str
    can_view_all_subjects: bool


class AcademicBody(BaseModel):
    enabled_subjects: list[str]
    max_grade_code: int
    term_overrides: dict[str, str | None] = {}


class CreateStudentBody(BaseModel):
    name: str | None = None
    external_id: str = ""
    class_name: str = ""
    subject_ids: list[str] | None = None
    subject_id: str | None = None
    grade_code: int
    enrolled_on: str | None = None
    auto_promote: bool = True
    operation_key: str = ""


class UpdateStudentBody(BaseModel):
    name: str | None = None
    class_name: str | None = None
    subject_ids: list[str] | None = None
    enrolled_on: str | None = None
    auto_promote: bool | None = None
    grade_offset: int | None = None
    target_grade_code: int | None = None
    grade_code: int | None = None


class ReactivateBody(BaseModel):
    class_name: str | None = None
    subject_ids: list[str] | None = None


class HandoverBody(BaseModel):
    from_teacher_id: str
    to_teacher_id: str
    subject_id: str
    student_ids: list[str] | None = None
    move_open_papers: bool = True


class HandoverPreviewBody(BaseModel):
    from_teacher_id: str
    subject_id: str
    student_ids: list[str]


def register_roster(app: FastAPI) -> None:
    @app.get("/api/institution/academic")
    def academic_public(request: Request) -> JSONResponse:
        return _academic_read(request)

    @app.get("/api/admin/institution/academic")
    def academic_admin_read(request: Request) -> JSONResponse:
        return _academic_read(request)

    @app.put("/api/admin/institution/academic")
    def academic_admin_save(body: AcademicBody, request: Request) -> JSONResponse:
        return _academic_save(body, request)

    @app.put("/api/admin/teachers/{user_id}/permissions")
    def teacher_permissions(user_id: str, body: PermissionBody, request: Request) -> JSONResponse:
        return _permissions(user_id, body, request)

    @app.post("/api/students")
    def students_create(body: CreateStudentBody, request: Request) -> JSONResponse:
        return _create(body, request)

    @app.put("/api/students/{student_id}")
    def students_update(student_id: str, body: UpdateStudentBody, request: Request) -> JSONResponse:
        return _update(student_id, body, request)

    @app.post("/api/students/{student_id}/archive")
    def students_archive(student_id: str, request: Request) -> JSONResponse:
        return _archive(student_id, request)

    @app.post("/api/students/{student_id}/reactivate")
    def students_reactivate(student_id: str, body: ReactivateBody, request: Request) -> JSONResponse:
        return _reactivate(student_id, body, request)

    @app.get("/api/students/{student_id}/enrollment-events")
    def students_events(student_id: str, request: Request) -> JSONResponse:
        return _events(student_id, request)

    @app.post("/api/admin/grants/handover")
    def grants_handover(body: HandoverBody, request: Request) -> JSONResponse:
        return _handover(body, request)

    @app.post("/api/admin/grants/handover/preview")
    def grants_handover_preview(body: HandoverPreviewBody, request: Request) -> JSONResponse:
        return _handover_preview(body, request)


def _academic_read(request: Request) -> JSONResponse:
    today = request.app.state.deps.clock.now().date()
    result = run_use(request, lambda db: read_academic(db, request.state.actor, today))
    return _json(request, result)


def _academic_save(body: AcademicBody, request: Request) -> JSONResponse:
    today = request.app.state.deps.clock.now().date()
    payload = body.model_dump()
    result = run_use(
        request,
        lambda db: save_academic(db, request.state.actor, payload, request.app.state.deps, request.state.request_id, today),
    )
    return _json(request, result)


def _permissions(user_id: str, body: PermissionBody, request: Request) -> JSONResponse:
    result = run_use(
        request,
        lambda db: set_teacher_permissions(
            db,
            request.state.actor,
            user_id,
            body.student_roster_scope,
            body.can_view_all_subjects,
            request.app.state.deps,
            request.state.request_id,
        ),
    )
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    return JSONResponse(_user_body(result.value))


def _create(body: CreateStudentBody, request: Request) -> JSONResponse:
    payload = body.model_dump(exclude_unset=True)
    result = run_use(request, lambda db: _created(db, request, payload))
    return _json(request, result)


def _update(student_id: str, body: UpdateStudentBody, request: Request) -> JSONResponse:
    payload = body.model_dump(exclude_unset=True)
    result = run_use(request, lambda db: _saved(db, request, student_id, payload, update_roster_student))
    return _json(request, result)


def _archive(student_id: str, request: Request) -> JSONResponse:
    result = run_use(
        request,
        lambda db: _one(db, request, archive_roster_student(db, request.state.actor, student_id, request.app.state.deps, request.state.request_id)),
    )
    return _json(request, result)


def _reactivate(student_id: str, body: ReactivateBody, request: Request) -> JSONResponse:
    payload = body.model_dump(exclude_unset=True)
    result = run_use(
        request,
        lambda db: _one(
            db,
            request,
            reactivate_roster_student(db, request.state.actor, student_id, payload, request.app.state.deps, request.state.request_id),
        ),
    )
    return _json(request, result)


def _events(student_id: str, request: Request) -> JSONResponse:
    result = run_use(request, lambda db: list_enrollment_events(db, request.state.actor, student_id))
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    return JSONResponse({"events": [event_card(row) for row in result.value]})


def _handover(body: HandoverBody, request: Request) -> JSONResponse:
    payload = body.model_dump(exclude_unset=True)
    if "student_ids" not in payload:
        payload["student_ids"] = None
    move = bool(payload.pop("move_open_papers", True))
    source, target = body.from_teacher_id.strip(), body.to_teacher_id.strip()
    loop, actor = request.app.state.loop, request.state.actor

    def work(db: object) -> Ok[object] | Err:
        """Grants and papers move in one transaction, or neither moves."""
        handed = handover_grants(db, actor, payload, request.app.state.deps, request.state.request_id)
        if isinstance(handed, Err):
            return handed
        waiting = _waiting_papers(loop, source, body.subject_id.strip(), handed.value) if move else ()
        conn = getattr(db, "conn", None)
        moved = move_papers(
            loop.practice if conn is None else loop.practice.on(conn),
            waiting,
            from_teacher_id=source,
            to_teacher_id=target,
            actor_id=str(actor.user_id),
            actor_role=str(actor.role),
            logger=loop.logger,
            request_id=request.state.request_id,
        )
        return Ok({"count": len(handed.value), "papers_moved": moved})

    return _json(request, run_use(request, work))


def _handover_preview(body: HandoverPreviewBody, request: Request) -> JSONResponse:
    refused = admin_or_school(request.state.actor)
    if refused is not None:
        return error_response(request.state.request_id, refused)
    loop = request.app.state.loop
    waiting = _waiting_papers(loop, body.from_teacher_id.strip(), body.subject_id.strip(), body.student_ids)
    return JSONResponse({"open_papers": len(waiting)})


def _waiting_papers(loop: object, teacher_id: str, subject_id: str, student_ids: object) -> tuple[str, ...]:
    return open_papers(
        loop.practice,  # type: ignore[attr-defined]
        loop.items,  # type: ignore[attr-defined]
        loop.decisions,  # type: ignore[attr-defined]
        teacher_id=teacher_id,
        subject_id=subject_id,
        student_ids=[str(item) for item in student_ids],  # type: ignore[attr-defined]
    )


def _created(db: object, request: Request, payload: dict[str, object]) -> Ok[object] | Err:
    saved = create_roster_student(db, request.state.actor, payload, request.app.state.deps, request.state.request_id)
    return _one(db, request, saved)


def _saved(db: object, request: Request, student_id: str, payload: dict[str, object], action: object) -> Ok[object] | Err:
    saved = action(db, request.state.actor, student_id, payload, request.app.state.deps, request.state.request_id)  # type: ignore[operator]
    return _one(db, request, saved)


def _one(db: object, request: Request, saved: Ok[object] | Err) -> Ok[object] | Err:
    if isinstance(saved, Err):
        return saved
    today = request.app.state.deps.clock.now().date()
    return Ok(student_card(db, saved.value, today))


def _json(request: Request, result: Ok[object] | Err) -> JSONResponse:
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    return JSONResponse(result.value)  # type: ignore[arg-type]
