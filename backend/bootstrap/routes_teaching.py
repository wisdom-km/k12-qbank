"""Teaching plans, small courses, sessions, and classroom practice."""

from __future__ import annotations

from fastapi import FastAPI, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from backend.bootstrap.http_errors import error_response, run_use
from backend.identity.application.roster_sheet import SheetFault, multipart_parts
from backend.kernel.result import Err, Ok
from backend.practice.application.teaching_activity import read_evidence, save_activity, save_response, store_evidence
from backend.practice.application.teaching_agenda import list_agenda
from backend.practice.application.teaching_desk import (
    list_courses,
    list_plans,
    list_sessions,
    open_session,
    prep_preview,
    save_attendance,
    save_course,
    save_plan,
    save_session,
)

_LIMIT = 10 * 1024 * 1024


class StepBody(BaseModel):
    step_id: str = ""
    step_type: str = "note"
    title: str = ""
    card_id: str = ""
    card_version_no: int = 0
    question_version_id: str = ""
    public_body: str = ""
    teacher_note: str = ""
    reveal_answer: bool = False
    widget: str = ""


class PlanBody(BaseModel):
    subject_id: str = ""
    title: str = ""
    plan_kind: str = "adhoc"
    scope: str = "teacher_private"
    path_mode: str = "textbook"
    textbook_node_ids: list[str] = Field(default_factory=list)
    point_ids: list[str] = Field(default_factory=list)
    method_ids: list[str] = Field(default_factory=list)
    steps: list[StepBody] = Field(default_factory=list)
    status: str = "active"


class CourseBody(BaseModel):
    subject_id: str = ""
    title: str = ""
    student_ids: list[str] = Field(default_factory=list)
    status: str = "active"


class SessionBody(BaseModel):
    course_id: str = ""
    subject_id: str = ""
    source_plan_id: str = ""
    title: str = ""
    scheduled_on: str = ""
    duration_minutes: int = 60
    status: str = ""
    planned_steps: list[StepBody] | None = None
    taught_step_ids: list[str] | None = None
    homework_paper_ids: list[str] = Field(default_factory=list)
    summary: str | None = None


class AttendanceItem(BaseModel):
    student_id: str = ""
    attendance_status: str = "planned"
    observation_note: str = ""


class AttendanceBody(BaseModel):
    items: list[AttendanceItem] = Field(default_factory=list)


class ActivityBody(BaseModel):
    title: str = ""
    delivery_mode: str = "common"
    question_version_id: str = ""
    target_student_ids: list[str] = Field(default_factory=list)


class ResponseBody(BaseModel):
    participation_kind: str = ""
    verdict: str = ""
    teacher_note: str = ""
    evidence_file_id: str | None = None


def register_teaching(app: FastAPI) -> None:
    @app.get("/api/practice/teaching/plans")
    def plans_get(request: Request, subject_id: str = Query(default="")) -> JSONResponse:
        loop = request.app.state.loop

        def work(db: object) -> Ok[object] | Err:
            del db
            return list_plans(request.state.actor, subject_id, loop.teaching)

        return _json(request, run_use(request, work))

    @app.post("/api/practice/teaching/plans")
    def plans_post(body: PlanBody, request: Request) -> JSONResponse:
        return _save_plan(request, "", body)

    @app.put("/api/practice/teaching/plans/{plan_id}")
    def plans_put(plan_id: str, body: PlanBody, request: Request) -> JSONResponse:
        return _save_plan(request, plan_id, body)

    @app.get("/api/practice/teaching/courses")
    def courses_get(request: Request, subject_id: str = Query(default="")) -> JSONResponse:
        loop = request.app.state.loop

        def work(db: object) -> Ok[object] | Err:
            del db
            return list_courses(request.state.actor, subject_id, loop.teaching)

        return _json(request, run_use(request, work))

    @app.post("/api/practice/teaching/courses")
    def courses_post(body: CourseBody, request: Request) -> JSONResponse:
        return _save_course(request, "", body)

    @app.put("/api/practice/teaching/courses/{course_id}")
    def courses_put(course_id: str, body: CourseBody, request: Request) -> JSONResponse:
        return _save_course(request, course_id, body)

    @app.get("/api/practice/teaching/sessions")
    def sessions_get(
        request: Request,
        course_id: str = Query(default=""),
        subject_id: str = Query(default=""),
    ) -> JSONResponse:
        loop = request.app.state.loop

        def work(db: object) -> Ok[object] | Err:
            del db
            return list_sessions(request.state.actor, course_id, subject_id, loop.teaching)

        return _json(request, run_use(request, work))

    @app.get("/api/practice/teaching/agenda")
    def agenda_get(
        request: Request,
        first: str = Query(default="", alias="from"),
        last: str = Query(default="", alias="to"),
    ) -> JSONResponse:
        loop = request.app.state.loop

        def work(db: object) -> Ok[object] | Err:
            del db
            return list_agenda(request.state.actor, first, last, loop.teaching)

        return _json(request, run_use(request, work))

    @app.post("/api/practice/teaching/sessions")
    def sessions_post(body: SessionBody, request: Request) -> JSONResponse:
        return _save_session(request, "", body)

    @app.get("/api/practice/teaching/sessions/{session_id}")
    def sessions_one(session_id: str, request: Request) -> JSONResponse:
        loop = request.app.state.loop

        def work(db: object) -> Ok[object] | Err:
            del db
            return open_session(request.state.actor, session_id, loop.teaching)

        return _json(request, run_use(request, work))

    @app.put("/api/practice/teaching/sessions/{session_id}")
    def sessions_put(session_id: str, body: SessionBody, request: Request) -> JSONResponse:
        return _save_session(request, session_id, body)

    @app.put("/api/practice/teaching/sessions/{session_id}/attendance")
    def attendance_put(session_id: str, body: AttendanceBody, request: Request) -> JSONResponse:
        loop = request.app.state.loop

        def work(db: object) -> Ok[object] | Err:
            del db
            return save_attendance(
                request.state.actor,
                session_id,
                body.model_dump(),
                loop.teaching,
                logger=loop.logger,
                request_id=request.state.request_id,
            )

        return _json(request, run_use(request, work))

    @app.get("/api/practice/teaching/sessions/{session_id}/prep-preview")
    def preview_get(session_id: str, request: Request) -> JSONResponse:
        loop = request.app.state.loop

        def work(db: object) -> Ok[object] | Err:
            del db
            return prep_preview(
                request.state.actor,
                session_id,
                loop.teaching,
                loop.practice,
                loop.decisions,
                items=loop.items,
            )

        return _json(request, run_use(request, work))

    @app.post("/api/practice/teaching/sessions/{session_id}/activities")
    def activities_post(session_id: str, body: ActivityBody, request: Request) -> JSONResponse:
        loop = request.app.state.loop

        def work(db: object) -> Ok[object] | Err:
            del db
            return save_activity(
                request.state.actor,
                session_id,
                body.model_dump(),
                loop.teaching,
                loop.approvals,
                logger=loop.logger,
                request_id=request.state.request_id,
            )

        return _json(request, run_use(request, work))

    @app.post("/api/practice/teaching/activities/{activity_id}/evidence-image")
    async def evidence_post(activity_id: str, request: Request) -> JSONResponse:
        payload, failed = await _image_bytes(request)
        if failed is not None:
            return error_response(request.state.request_id, failed)
        loop = request.app.state.loop

        def work(db: object) -> Ok[object] | Err:
            del db
            return store_evidence(
                request.state.actor,
                activity_id,
                payload,
                loop.teaching,
                loop.files,
                logger=loop.logger,
                request_id=request.state.request_id,
            )

        return _json(request, await run_in_threadpool(run_use, request, work))

    @app.put("/api/practice/teaching/activities/{activity_id}/responses/{student_id}")
    def response_put(activity_id: str, student_id: str, body: ResponseBody, request: Request) -> JSONResponse:
        loop = request.app.state.loop

        def work(db: object) -> Ok[object] | Err:
            del db
            return save_response(
                request.state.actor,
                activity_id,
                student_id,
                body.model_dump(),
                loop.teaching,
                loop.files,
                logger=loop.logger,
                request_id=request.state.request_id,
            )

        return _json(request, run_use(request, work))

    @app.get("/api/practice/teaching/activities/{activity_id}/responses/{student_id}/evidence-image")
    def evidence_get(activity_id: str, student_id: str, request: Request) -> Response:
        loop = request.app.state.loop

        def work(db: object) -> Ok[object] | Err:
            del db
            return read_evidence(request.state.actor, activity_id, student_id, loop.teaching, loop.files)

        result = run_use(request, work)
        if isinstance(result, Err):
            return error_response(request.state.request_id, result)
        data, media = result.value
        return Response(content=data, media_type=media, headers={"X-Content-Type-Options": "nosniff"})


def _save_plan(request: Request, plan_id: str, body: PlanBody) -> JSONResponse:
    loop = request.app.state.loop

    def work(db: object) -> Ok[object] | Err:
        del db
        return save_plan(
            request.state.actor,
            plan_id,
            body.model_dump(),
            loop.teaching,
            points=loop.knowledge_points,
            methods=loop.knowledge_bank,
            approvals=loop.approvals,
            bank=loop.knowledge_bank,
            logger=loop.logger,
            request_id=request.state.request_id,
        )

    return _json(request, run_use(request, work))


def _save_course(request: Request, course_id: str, body: CourseBody) -> JSONResponse:
    loop = request.app.state.loop

    def work(db: object) -> Ok[object] | Err:
        del db
        return save_course(
            request.state.actor,
            course_id,
            body.model_dump(),
            loop.teaching,
            loop.auth,
            logger=loop.logger,
            request_id=request.state.request_id,
        )

    return _json(request, run_use(request, work))


def _save_session(request: Request, session_id: str, body: SessionBody) -> JSONResponse:
    loop = request.app.state.loop
    payload = body.model_dump()
    if body.planned_steps is None:
        payload.pop("planned_steps", None)
    if body.taught_step_ids is None:
        payload.pop("taught_step_ids", None)
    if body.summary is None:
        payload.pop("summary", None)

    def work(db: object) -> Ok[object] | Err:
        del db
        return save_session(
            request.state.actor,
            session_id,
            payload,
            loop.teaching,
            approvals=loop.approvals,
            bank=loop.knowledge_bank,
            logger=loop.logger,
            request_id=request.state.request_id,
        )

    return _json(request, run_use(request, work))


def _json(request: Request, result: Ok[object] | Err) -> JSONResponse:
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    return JSONResponse(result.value)


async def _image_bytes(request: Request) -> tuple[bytes, Err | None]:
    raw_length = request.headers.get("content-length")
    if raw_length is not None:
        try:
            if int(raw_length) > _LIMIT + 65536:
                return b"", Err("payload_too_large", "payload_too_large")
        except ValueError:
            return b"", Err("validation_failed", "validation_failed")
    content_type = request.headers.get("content-type", "")
    body = await request.body()
    if "multipart/form-data" in content_type:
        try:
            payload, _name, _fields = multipart_parts(content_type, body)
        except SheetFault as exc:
            return b"", Err("validation_failed", exc.message)
    else:
        payload = body
    if len(payload) > _LIMIT:
        return b"", Err("payload_too_large", "payload_too_large")
    return payload, None
