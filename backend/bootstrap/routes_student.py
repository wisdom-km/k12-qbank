"""Student accounts, portal switches, and the student read API."""

from __future__ import annotations

from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from backend.bootstrap.http_errors import error_response, run_use
from backend.identity.application.student_accounts import (
    issue_student_account,
    read_student_account,
    reset_student_password,
    set_student_account_status,
)
from backend.kernel.result import Err, Ok
from backend.practice.adapters.report_pdf import render_edition_pdf
from backend.practice.application.student_portal_desk import (
    activate_review_card,
    read_portal_grant,
    save_portal_grant,
    submit_feedback,
)
from backend.practice.application.student_portal_read import (
    student_mistake_image,
    student_knowledge,
    student_mistakes,
    student_report_pdf,
    student_reports,
    student_review_cards,
    student_today,
)


class AccountBody(BaseModel):
    secret: str
    login_name: str = ""


class PasswordBody(BaseModel):
    secret: str


class StatusBody(BaseModel):
    status: str


class GrantBody(BaseModel):
    subject_id: str
    allow_mistakes: bool = True
    allow_mistake_answers: bool = False
    allow_mistake_images: bool = False
    allow_reports: bool = True
    allow_boards: bool = False
    daily_card_limit: int = 10
    daily_minutes_target: int = 20


class ActivateBody(BaseModel):
    subject_id: str
    card_id: str
    source_kind: str = "teacher_task"


class FeedbackBody(BaseModel):
    rating: str = ""
    operation_key: str = ""
    expected_revision: int = Field(default=0)


def register_student(app: FastAPI) -> None:
    @app.get("/api/admin/students/{student_id}/account")
    def account_read(student_id: str, request: Request) -> JSONResponse:
        return _account(request, lambda db: read_student_account(db, request.state.actor, student_id))

    @app.post("/api/admin/students/{student_id}/account")
    def account_issue(student_id: str, body: AccountBody, request: Request) -> JSONResponse:
        return _account(request, lambda db: issue_student_account(
            db, request.state.actor, student_id, body.login_name, body.secret, request.app.state.deps, request.state.request_id,
        ))

    @app.post("/api/admin/students/{student_id}/account/reset-password")
    def account_reset(student_id: str, body: PasswordBody, request: Request) -> JSONResponse:
        return _account(request, lambda db: reset_student_password(
            db, request.state.actor, student_id, body.secret, request.app.state.deps, request.state.request_id,
        ))

    @app.post("/api/admin/students/{student_id}/account/status")
    def account_status(student_id: str, body: StatusBody, request: Request) -> JSONResponse:
        return _account(request, lambda db: set_student_account_status(
            db, request.state.actor, student_id, body.status, request.app.state.deps, request.state.request_id,
        ))

    @app.get("/api/practice/students/{student_id}/portal-grants")
    def portal_grant_read(student_id: str, request: Request, subject_id: str = Query(default="")) -> JSONResponse:
        loop = request.app.state.loop

        def work(db: object) -> Ok[object] | Err:
            return read_portal_grant(
                request.state.actor,
                student_id,
                subject_id,
                loop.auth,
                loop.student_portal,
                db.students,  # type: ignore[attr-defined]
            )

        return _json(request, run_use(request, work))

    @app.put("/api/practice/students/{student_id}/portal-grants")
    def portal_grants(student_id: str, body: GrantBody, request: Request) -> JSONResponse:
        loop = request.app.state.loop

        def work(db: object) -> Ok[object] | Err:
            return save_portal_grant(
                request.state.actor,
                student_id,
                body.subject_id,
                body.model_dump(),
                loop.auth,
                loop.student_portal,
                db.students,  # type: ignore[attr-defined]
                request.app.state.deps.clock.now(),
            )

        return _json(request, run_use(request, work))

    @app.post("/api/practice/students/{student_id}/review-cards")
    def review_activate(student_id: str, body: ActivateBody, request: Request) -> JSONResponse:
        loop = request.app.state.loop

        def work(db: object) -> Ok[object] | Err:
            return activate_review_card(
                request.state.actor,
                student_id,
                body.subject_id,
                body.card_id,
                body.source_kind,
                loop.auth,
                loop.student_portal,
                db.students,  # type: ignore[attr-defined]
                loop.knowledge_bank,
                request.app.state.deps.clock.now(),
            )

        return _json(request, run_use(request, work))

    @app.get("/api/student/today")
    def today(request: Request, subject_id: str = Query(default="")) -> JSONResponse:
        loop = request.app.state.loop

        def work(db: object) -> Ok[object] | Err:
            return student_today(
                request.state.actor,
                subject_id,
                db,
                loop.student_portal,
                loop.mistakes,
                loop.practice,
                request.app.state.deps.clock.now(),
            )

        return _json(request, run_use(request, work))

    @app.get("/api/student/knowledge")
    def knowledge(request: Request, subject_id: str = Query(default="")) -> JSONResponse:
        loop = request.app.state.loop

        def work(db: object) -> Ok[object] | Err:
            return student_knowledge(request.state.actor, subject_id, db, loop.knowledge_points, loop.knowledge_bank)

        return _json(request, run_use(request, work))

    @app.get("/api/student/mistakes")
    def mistakes(request: Request, subject_id: str = Query(default="")) -> JSONResponse:
        loop = request.app.state.loop

        def work(db: object) -> Ok[object] | Err:
            return student_mistakes(
                request.state.actor,
                subject_id,
                db,
                loop.student_portal,
                loop.mistakes,
                loop.approvals,
                loop.intake,
                loop.items,
            )

        return _json(request, run_use(request, work))

    @app.get("/api/student/mistakes/{mistake_id}/image")
    def mistake_image(mistake_id: str, request: Request) -> Response:
        loop = request.app.state.loop

        def work(db: object) -> Ok[object] | Err:
            return student_mistake_image(
                request.state.actor,
                mistake_id,
                db,
                loop.student_portal,
                loop.mistakes,
                loop.intake,
                loop.items,
                loop.files,
            )

        result = run_use(request, work)
        if isinstance(result, Err):
            return error_response(request.state.request_id, result)
        data, media = result.value  # type: ignore[misc]
        return Response(content=data, media_type=media, headers={"Cache-Control": "no-store"})

    @app.get("/api/student/reports")
    def reports(request: Request, subject_id: str = Query(default="")) -> JSONResponse:
        loop = request.app.state.loop

        def work(db: object) -> Ok[object] | Err:
            return student_reports(request.state.actor, subject_id, db, loop.student_portal, loop.editions)

        return _json(request, run_use(request, work))

    @app.get("/api/student/reports/{publication_id}/pdf")
    def report_pdf(publication_id: str, request: Request) -> Response:
        return _pdf(publication_id, request)

    @app.get("/api/student/review-cards")
    def review_cards(request: Request, subject_id: str = Query(default="")) -> JSONResponse:
        loop = request.app.state.loop

        def work(db: object) -> Ok[object] | Err:
            return student_review_cards(request.state.actor, subject_id, db, loop.student_portal)

        return _json(request, run_use(request, work))

    @app.post("/api/student/review-cards/{record_id}/feedback")
    def review_feedback(record_id: str, body: FeedbackBody, request: Request) -> JSONResponse:
        loop = request.app.state.loop

        def work(db: object) -> Ok[object] | Err:
            return submit_feedback(
                request.state.actor,
                record_id,
                body.rating,
                body.operation_key,
                body.expected_revision,
                db,
                loop.student_portal,
                request.app.state.deps.clock.now(),
            )

        return _json(request, run_use(request, work))


def _account(request: Request, work: object) -> JSONResponse:
    return _json(request, run_use(request, work))


def _json(request: Request, result: Ok[object] | Err) -> JSONResponse:
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    return JSONResponse(result.value)  # type: ignore[arg-type]


def _pdf(publication_id: str, request: Request) -> Response:
    loop = request.app.state.loop

    def work(db: object) -> Ok[object] | Err:
        return student_report_pdf(request.state.actor, publication_id, db, loop.student_portal, loop.editions)

    result = run_use(request, work)
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    body = result.value
    brand = loop.branding.read()
    org_name = str(getattr(brand, "org_name", "") or "")
    drawn = render_edition_pdf(body["snapshot"], str(body.get("status") or ""), org_name)  # type: ignore[index]
    if isinstance(drawn, Err):
        return error_response(request.state.request_id, drawn)
    edition = int(body.get("edition_no") or 0)  # type: ignore[arg-type]
    return Response(
        content=drawn,
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'inline; filename="report-v' + str(edition) + '.pdf"',
            "X-Content-Type-Options": "nosniff",
        },
    )
