"""Mistake center. The session teacher is the actor. Bodies do not name a teacher."""

from __future__ import annotations

import os

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from backend.bootstrap.http_errors import error_response, run_use
from backend.bootstrap.practice_http import _external_id
from backend.bootstrap.seed import synthetic_attempt_text
from backend.identity.application.academic_admin import issue_stamp
from backend.identity.application.op_digest import digest
from backend.kernel.result import Err, Ok
from backend.practice.api import OpenedPaper
from backend.practice.application.batch_resume import issue_once
from backend.practice.application.mistake_actions import (
    issue_correction,
    issue_verification,
    save_analysis,
    set_mastery,
)
from backend.practice.application.mistake_query import get_mistake, list_mistakes
from backend.practice.application.paper_qr import paper_qr_enabled


class AnalysisBody(BaseModel):
    cause_category: str
    attributed_point_id: str = ""
    attributed_method_id: str = ""
    teacher_analysis: str = ""


class CorrectionBody(BaseModel):
    template_id: str | None = None
    paper_title: str = ""
    operation_key: str = Field(default="", max_length=80)


class VerificationBody(BaseModel):
    question_version_id: str
    template_id: str | None = None
    paper_title: str = ""
    operation_key: str = Field(default="", max_length=80)


class MasteryBody(BaseModel):
    action: str
    note: str = ""


def register_mistakes(app: FastAPI) -> None:
    @app.get("/api/practice/mistakes")
    def index(
        request: Request,
        student_id: str = "",
        class_name: str = "",
        grade: str = "",
        subject_id: str = "",
        date_from: str = "",
        date_to: str = "",
        question_type: str = "",
        point_id: str = "",
        method_id: str = "",
        status: str = "",
        cause_category: str = "",
        q: str = "",
        limit: str = "",
        offset: str = "",
    ) -> JSONResponse:
        filters = {
            "student_id": student_id,
            "class_name": class_name,
            "grade": grade,
            "subject_id": subject_id,
            "date_from": date_from,
            "date_to": date_to,
            "question_type": question_type,
            "point_id": point_id,
            "method_id": method_id,
            "status": status,
            "cause_category": cause_category,
            "q": q,
            "limit": limit,
            "offset": offset,
        }

        def work(db: object) -> Ok[object] | Err:
            loop = request.app.state.loop
            return list_mistakes(
                request.state.actor,
                filters,
                mistakes=loop.mistakes,
                decisions=loop.decisions,
                items=loop.items,
                intake=loop.intake,
                approvals=loop.approvals,
                students=db.students,  # type: ignore[attr-defined]
                grants=db.grants,  # type: ignore[attr-defined]
                auth=loop.auth,
                tagger=loop.knowledge_tagger,
                bank=loop.knowledge_bank,
                logger=loop.logger,
                request_id=request.state.request_id,
            )

        return _json(request, run_use(request, work))

    @app.get("/api/practice/mistakes/{mistake_id}")
    def detail(mistake_id: str, request: Request) -> JSONResponse:
        def work(db: object) -> Ok[object] | Err:
            del db
            loop = request.app.state.loop
            return get_mistake(
                request.state.actor,
                mistake_id,
                mistakes=loop.mistakes,
                decisions=loop.decisions,
                items=loop.items,
                intake=loop.intake,
                approvals=loop.approvals,
                auth=loop.auth,
                tagger=loop.knowledge_tagger,
                bank=loop.knowledge_bank,
                logger=loop.logger,
                request_id=request.state.request_id,
            )

        return _json(request, run_use(request, work))

    @app.put("/api/practice/mistakes/{mistake_id}/analysis")
    def analysis(mistake_id: str, body: AnalysisBody, request: Request) -> JSONResponse:
        def work(db: object) -> Ok[object] | Err:
            del db
            loop = request.app.state.loop
            return save_analysis(
                request.state.actor,
                mistake_id,
                cause_category=body.cause_category,
                attributed_point_id=body.attributed_point_id,
                attributed_method_id=body.attributed_method_id,
                teacher_analysis=body.teacher_analysis,
                mistakes=loop.mistakes,
                decisions=loop.decisions,
                items=loop.items,
                intake=loop.intake,
                approvals=loop.approvals,
                auth=loop.auth,
                tagger=loop.knowledge_tagger,
                bank=loop.knowledge_bank,
                logger=loop.logger,
                request_id=request.state.request_id,
            )

        return _json(request, run_use(request, work))

    @app.post("/api/practice/mistakes/{mistake_id}/issue-correction")
    def correction(mistake_id: str, body: CorrectionBody, request: Request) -> JSONResponse:
        return _issue(request, mistake_id, body, "correction")

    @app.post("/api/practice/mistakes/{mistake_id}/issue-verification")
    def verification(mistake_id: str, body: VerificationBody, request: Request) -> JSONResponse:
        return _issue(request, mistake_id, body, "verification")

    @app.post("/api/practice/mistakes/{mistake_id}/mastery")
    def mastery(mistake_id: str, body: MasteryBody, request: Request) -> JSONResponse:
        def work(db: object) -> Ok[object] | Err:
            del db
            loop = request.app.state.loop
            return set_mastery(
                request.state.actor,
                mistake_id,
                action=body.action,
                note=body.note,
                mistakes=loop.mistakes,
                decisions=loop.decisions,
                items=loop.items,
                intake=loop.intake,
                approvals=loop.approvals,
                auth=loop.auth,
                tagger=loop.knowledge_tagger,
                bank=loop.knowledge_bank,
                logger=loop.logger,
                request_id=request.state.request_id,
            )

        return _json(request, run_use(request, work))


def _issue(request: Request, mistake_id: str, body: CorrectionBody | VerificationBody, kind: str) -> JSONResponse:
    loop = request.app.state.loop
    actor = request.state.actor

    def work(db: object) -> Ok[object] | Err:
        found = get_mistake(
            actor,
            mistake_id,
            mistakes=loop.mistakes,
            decisions=loop.decisions,
            items=loop.items,
            intake=loop.intake,
            approvals=loop.approvals,
            auth=loop.auth,
            tagger=loop.knowledge_tagger,
            bank=loop.knowledge_bank,
            logger=loop.logger,
            request_id=request.state.request_id,
        )
        if isinstance(found, Err):
            return found
        today = request.app.state.deps.clock.now().date()
        face = issue_stamp(db, str(found.value["student_id"]), today)
        shared = dict(
            template_id=(body.template_id or "").strip() or None,
            paper_title=body.paper_title,
            face=face,
            mistakes=loop.mistakes,
            decisions=loop.decisions,
            practice=loop.practice,
            items=loop.items,
            intake=loop.intake,
            approvals=loop.approvals,
            auth=loop.auth,
            publications=loop.publications,
            files=loop.files,
            renderer=loop.renderer,
            layouts=loop.layouts,
            templates=loop.templates,
            tagger=loop.knowledge_tagger,
            bank=loop.knowledge_bank,
            logger=loop.logger,
            request_id=request.state.request_id,
            qr_printed=paper_qr_enabled(),
            printed_external_id=_external_id(db, request, str(found.value["student_id"])),
            attempt_text=_attempt_text(),
            bind_attempt=not _production(),
        )
        version_id = str(getattr(body, "question_version_id", "") or "")

        def issue() -> Ok[dict[str, object]] | Err:
            if kind == "correction":
                return issue_correction(actor, mistake_id, **shared)
            return issue_verification(actor, mistake_id, question_version_id=version_id, **shared)

        key = body.operation_key.strip()
        if not key:
            return issue()
        intent = digest({
            "mistake_id": mistake_id,
            "kind": kind,
            "question_version_id": version_id,
            "template_id": str(shared["template_id"] or ""),
            "paper_title": body.paper_title.strip(),
        })
        return issue_once(
            loop.issue_batches,
            actor_id=str(actor.user_id),
            operation_key=key,
            intent_digest=intent,
            student_id=str(found.value["student_id"]),
            issue=issue,
            replay=lambda paper_id: _replay(loop, actor, mistake_id, paper_id, request.state.request_id),
        )

    result = run_use(request, work)
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    opened = result.value["paper"]
    paper = opened.paper
    return JSONResponse(
        {
            "paper_id": paper.paper_id,
            "source_paper_id": paper.source_paper_id,
            "question_version_id": paper.question_version_id,
            "paper_title": paper.paper_title,
            "subject_id": paper.subject_id,
            "mistake": result.value["mistake"],
        }
    )


def _replay(loop: object, actor: object, mistake_id: str, paper_id: str, request_id: str) -> Ok[dict[str, object]] | Err:
    """The second click gets the paper the first one issued."""
    paper = loop.practice.get_paper(paper_id)  # type: ignore[attr-defined]
    if paper is None:
        return Err("not_found", "not_found")
    found = get_mistake(
        actor,
        mistake_id,
        mistakes=loop.mistakes,  # type: ignore[attr-defined]
        decisions=loop.decisions,  # type: ignore[attr-defined]
        items=loop.items,  # type: ignore[attr-defined]
        intake=loop.intake,  # type: ignore[attr-defined]
        approvals=loop.approvals,  # type: ignore[attr-defined]
        auth=loop.auth,  # type: ignore[attr-defined]
        tagger=loop.knowledge_tagger,  # type: ignore[attr-defined]
        bank=loop.knowledge_bank,  # type: ignore[attr-defined]
        logger=loop.logger,  # type: ignore[attr-defined]
        request_id=request_id,
    )
    if isinstance(found, Err):
        return found
    return Ok({"paper": OpenedPaper(paper, "", None, ""), "mistake": found.value})


def _json(request: Request, result: Ok[object] | Err) -> JSONResponse:
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    return JSONResponse(result.value)  # type: ignore[arg-type]


def _production() -> bool:
    return os.environ.get("K12_ENV", "").strip() == "production"


def _attempt_text() -> str:
    if _production():
        return ""
    return synthetic_attempt_text()
