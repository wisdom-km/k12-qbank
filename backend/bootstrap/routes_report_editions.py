"""Mastery archive and frozen report editions. The actor comes from the session."""

from __future__ import annotations

from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

from backend.bootstrap.http_errors import error_response, run_use
from backend.identity.application.academic_admin import term_for_date
from backend.kernel.result import Err, Ok
from backend.practice.adapters.report_pdf import render_edition_pdf
from backend.practice.application.mastery_archive import confirm_mastery, read_mastery
from backend.practice.application.report_editions import (
    list_publications,
    pause_publication,
    publish_report,
    read_publication,
)


class ConfirmItem(BaseModel):
    target_kind: str
    target_id: str
    confirmed_level: str
    teacher_note: str | None = None


class ConfirmBody(BaseModel):
    subject_id: str
    items: list[ConfirmItem]


class PublishBody(BaseModel):
    subject_id: str
    period_kind: str = "term"
    period_key: str = ""
    ability_v2: dict[str, object] = {}
    habits: dict[str, object] = {}
    family_advice: str = ""
    next_plan: str = ""
    strengths: str = ""
    weaknesses: str = ""
    suggestions: str = ""
    supersedes_publication_id: str = ""


class PauseBody(BaseModel):
    reason: str = ""


def register_report_editions(app: FastAPI) -> None:
    @app.get("/api/practice/students/{student_id}/mastery")
    def mastery_get(student_id: str, request: Request, subject_id: str = Query(default="")) -> JSONResponse:
        loop = request.app.state.loop

        def work(db: object) -> Ok[object] | Err:
            return read_mastery(
                request.state.actor,
                student_id,
                subject_id,
                loop.auth,
                loop.practice,
                loop.approvals,
                students=db.students,  # type: ignore[attr-defined]
                grants=db.grants,  # type: ignore[attr-defined]
                items=loop.items,
                decisions=loop.decisions,
                mistakes=loop.mistakes,
                tagger=loop.knowledge_tagger,
                points=loop.knowledge_points,
                methods=loop.knowledge_bank,
                mastery=loop.mastery,
            )

        return _json(request, run_use(request, work))

    @app.put("/api/practice/students/{student_id}/mastery")
    def mastery_put(student_id: str, body: ConfirmBody, request: Request) -> JSONResponse:
        loop = request.app.state.loop

        def work(db: object) -> Ok[object] | Err:
            return confirm_mastery(
                request.state.actor,
                student_id,
                body.model_dump(),
                loop.auth,
                loop.practice,
                loop.approvals,
                students=db.students,  # type: ignore[attr-defined]
                grants=db.grants,  # type: ignore[attr-defined]
                items=loop.items,
                decisions=loop.decisions,
                mistakes=loop.mistakes,
                tagger=loop.knowledge_tagger,
                points=loop.knowledge_points,
                methods=loop.knowledge_bank,
                mastery=loop.mastery,
                logger=loop.logger,
                request_id=request.state.request_id,
            )

        return _json(request, run_use(request, work))

    @app.post("/api/practice/students/{student_id}/report/publish")
    def publish(student_id: str, body: PublishBody, request: Request) -> JSONResponse:
        loop = request.app.state.loop

        def work(db: object) -> Ok[object] | Err:
            return publish_report(
                request.state.actor,
                student_id,
                body.model_dump(),
                loop.auth,
                loop.practice,
                loop.approvals,
                students=db.students,  # type: ignore[attr-defined]
                grants=db.grants,  # type: ignore[attr-defined]
                items=loop.items,
                decisions=loop.decisions,
                books=loop.books,
                reports=loop.reports,
                mistakes=loop.mistakes,
                tagger=loop.knowledge_tagger,
                points=loop.knowledge_points,
                methods=loop.knowledge_bank,
                mastery=loop.mastery,
                editions=loop.editions,
                logger=loop.logger,
                request_id=request.state.request_id,
                term_of_date=_term_of(db),
            )

        return _json(request, run_use(request, work))

    @app.get("/api/practice/students/{student_id}/report/publications")
    def publications(student_id: str, request: Request, subject_id: str = Query(default="")) -> JSONResponse:
        loop = request.app.state.loop

        def work(db: object) -> Ok[object] | Err:
            return list_publications(
                request.state.actor,
                student_id,
                subject_id,
                loop.auth,
                loop.practice,
                loop.approvals,
                students=db.students,  # type: ignore[attr-defined]
                grants=db.grants,  # type: ignore[attr-defined]
                items=loop.items,
                decisions=loop.decisions,
                reports=loop.reports,
                editions=loop.editions,
                term_of_date=_term_of(db),
            )

        return _json(request, run_use(request, work))

    @app.post("/api/practice/report-publications/{publication_id}/pause")
    def pause(publication_id: str, body: PauseBody, request: Request) -> JSONResponse:
        loop = request.app.state.loop

        def work(db: object) -> Ok[object] | Err:
            return pause_publication(
                request.state.actor,
                publication_id,
                body.model_dump(),
                students=db.students,  # type: ignore[attr-defined]
                grants=db.grants,  # type: ignore[attr-defined]
                editions=loop.editions,
                logger=loop.logger,
                request_id=request.state.request_id,
            )

        return _json(request, run_use(request, work))

    @app.get("/api/practice/report-publications/{publication_id}")
    def publication(publication_id: str, request: Request) -> JSONResponse:
        return _json(request, _load(request, publication_id))

    @app.get("/api/practice/report-publications/{publication_id}/report.pdf")
    def publication_pdf(publication_id: str, request: Request) -> Response:
        result = _load(request, publication_id)
        if isinstance(result, Err):
            return error_response(request.state.request_id, result)
        brand = request.app.state.loop.branding.read()
        org_name = str(getattr(brand, "org_name", "") or "")
        body = result.value
        drawn = render_edition_pdf(body["snapshot"], str(body.get("status") or ""), org_name)  # type: ignore[index]
        if isinstance(drawn, Err):
            return error_response(request.state.request_id, drawn)
        edition = int(body.get("edition_no") or 0)  # type: ignore[arg-type]
        filename = "report-v" + str(edition) + ".pdf"
        return Response(
            content=drawn,
            media_type="application/pdf",
            headers={
                "Content-Disposition": 'inline; filename="' + filename + '"',
                "X-Content-Type-Options": "nosniff",
            },
        )


def _load(request: Request, publication_id: str) -> Ok[object] | Err:
    loop = request.app.state.loop

    def work(db: object) -> Ok[object] | Err:
        return read_publication(
            request.state.actor,
            publication_id,
            loop.auth,
            loop.practice,
            loop.approvals,
            students=db.students,  # type: ignore[attr-defined]
            grants=db.grants,  # type: ignore[attr-defined]
            items=loop.items,
            decisions=loop.decisions,
            reports=loop.reports,
            editions=loop.editions,
            term_of_date=_term_of(db),
        )

    return run_use(request, work)


def _json(request: Request, result: Ok[object] | Err) -> JSONResponse:
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    return JSONResponse(result.value)  # type: ignore[arg-type]


def _term_of(db: object):
    def term_of(day: object) -> str:
        return term_for_date(db, day)  # type: ignore[arg-type]

    return term_of
