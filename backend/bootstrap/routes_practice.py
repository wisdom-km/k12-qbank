"""Practice HTTP. The body teacher id is ignored. The actor is the session user."""

from __future__ import annotations

import os

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

from backend.bootstrap.http_errors import error_response, run_use
from backend.bootstrap.seed import synthetic_attempt_text
from backend.identity.application.students import get_visible_student
from backend.kernel.result import Err
from backend.practice.api import ConfirmCommand, IssuePaperCommand, Paper
from backend.practice.application.batch_issue import open_batch_papers, render_print_bundle
from backend.practice.application.confirm_attempt import confirm_attempt
from backend.practice.application.delete_paper import delete_unused_paper
from backend.practice.application.follow_up import issue_follow_up
from backend.practice.application.open_multi import open_multi_paper
from backend.practice.application.open_paper import open_paper, read_attempt
from backend.practice.application.paper_qr import paper_qr_enabled
from backend.practice.application.render_paper import hand_out_paper, read_file
from backend.practice.application.intake_photo import pages_of
from backend.practice.adapters.report_pdf import render_report_pdf, report_filename
from backend.practice.application.class_analytics import read_class_analytics
from backend.practice.application.learning_report import (
    list_report_students,
    read_learning_report,
    record_exam_score,
    remove_exam_score,
    save_report_review,
)
from backend.practice.application.student_history import list_student_summaries, read_student_history
from backend.practice.application.visible import visible_confirmation_count, visible_papers


class IssueItem(BaseModel):
    question_version_id: str


class IssueBody(BaseModel):
    student_id: str
    subject_id: str
    question_version_id: str = ""
    review_version_id: str
    teacher_id: str = ""
    items: list[IssueItem] = []
    template_id: str | None = None


class BatchIssueBody(BaseModel):
    student_ids: list[str]
    subject_id: str
    question_version_id: str = ""
    items: list[IssueItem] = []
    review_version_id: str
    template_id: str | None = None
    teacher_id: str = ""


class PrintBundleBody(BaseModel):
    paper_ids: list[str]


class FollowUpBody(BaseModel):
    order_nos: list[int] = []
    review_version_id: str = ""
    template_id: str | None = None


class ExamScoreBody(BaseModel):
    subject_id: str
    source: str
    title: str
    score: float
    max_score: float = 100
    taken_on: str


class ReviewBody(BaseModel):
    subject_id: str
    teacher_rating: int | None = None
    ability_scores: dict[str, int] = {}
    strengths: str = ""
    weaknesses: str = ""
    suggestions: str = ""


class ConfirmBody(BaseModel):
    operation_key: str
    paper_id: str
    sub_question_id: str
    review_version_id: str
    decision: str
    fixture_answer_id: str
    teacher_id: str = ""


def register_practice(app: FastAPI) -> None:
    @app.get("/api/practice/analytics/class")
    def class_analytics(request: Request, group: str = "", issued_on: str = "") -> JSONResponse:
        return _class_analytics(request, group, issued_on)

    @app.get("/api/practice/reports/students")
    def report_students(request: Request, subject_id: str = "math") -> JSONResponse:
        return _report_students(request, subject_id)

    @app.get("/api/practice/students/{student_id}/report.pdf")
    def report_pdf(student_id: str, request: Request, subject_id: str = "math") -> Response:
        return _report_pdf(student_id, request, subject_id)

    @app.get("/api/practice/students/{student_id}/report")
    def student_report(student_id: str, request: Request, subject_id: str = "math") -> JSONResponse:
        return _student_report(student_id, request, subject_id)

    @app.post("/api/practice/students/{student_id}/exam-scores")
    def exam_score(student_id: str, body: ExamScoreBody, request: Request) -> JSONResponse:
        return _exam_score(student_id, body, request)

    @app.delete("/api/practice/students/{student_id}/exam-scores/{score_id}")
    def exam_score_delete(student_id: str, score_id: str, request: Request, subject_id: str = "math") -> JSONResponse:
        return _exam_score_delete(student_id, score_id, request, subject_id)

    @app.put("/api/practice/students/{student_id}/report-review")
    def report_review(student_id: str, body: ReviewBody, request: Request) -> JSONResponse:
        return _report_review(student_id, body, request)

    @app.get("/api/practice/students/summary")
    def student_summaries(request: Request) -> JSONResponse:
        return _student_summaries(request)

    @app.get("/api/practice/students/{student_id}/history")
    def student_history(student_id: str, request: Request) -> JSONResponse:
        return _student_history(student_id, request)

    @app.get("/api/practice/papers")
    def papers(request: Request) -> dict[str, object]:
        actor = _actor(request)
        rows = visible_papers(actor, request.app.state.loop.auth, request.app.state.loop.practice)
        return {
            "count": len(rows),
            "papers": [_paper_body(row, request=request, reveal_external_id=True) for row in rows],
        }

    @app.get("/api/practice/confirmations/count")
    def confirmation_count(request: Request) -> dict[str, int]:
        actor = _actor(request)
        count = visible_confirmation_count(actor, request.app.state.loop.auth, request.app.state.loop.practice)
        return {"count": count}

    @app.post("/api/practice/papers")
    def issue(body: IssueBody, request: Request) -> JSONResponse:
        return _issue(body, request)

    @app.delete("/api/practice/papers/{paper_id}")
    def remove_paper(paper_id: str, request: Request) -> JSONResponse:
        return _remove_paper(paper_id, request)

    @app.post("/api/practice/papers/batch")
    def issue_batch(body: BatchIssueBody, request: Request) -> JSONResponse:
        return _issue_batch(body, request)

    @app.post("/api/practice/papers/print-bundle")
    def print_bundle(body: PrintBundleBody, request: Request) -> Response:
        return _print_bundle(body, request)

    @app.post("/api/practice/papers/{paper_id}/handout")
    def handout(paper_id: str, request: Request) -> JSONResponse:
        return _handout(paper_id, request)

    @app.post("/api/practice/papers/{paper_id}/follow-up")
    def follow_up(paper_id: str, request: Request, body: FollowUpBody | None = None) -> JSONResponse:
        return _follow_up(paper_id, body or FollowUpBody(), request)

    @app.get("/api/practice/papers/{paper_id}/attempt")
    def attempt(paper_id: str, request: Request) -> JSONResponse:
        return _attempt(paper_id, request)

    @app.get("/api/practice/files/{file_id}")
    def file_bytes(file_id: str, request: Request) -> Response:
        return _file(file_id, request)

    @app.post("/api/practice/confirmations")
    def confirm(body: ConfirmBody, request: Request) -> JSONResponse:
        return _confirm(body, request)


def _class_analytics(request: Request, group: str, issued_on: str) -> JSONResponse:
    loop = request.app.state.loop
    result = read_class_analytics(
        request.state.actor,
        loop.auth,
        loop.practice,
        loop.approvals,
        students=loop.identity.students,
        grants=loop.identity.grants,
        items=loop.items,
        decisions=loop.decisions,
        books=loop.books,
        group=group,
        issued_on=issued_on,
    )
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    return JSONResponse(result.value)


def _report_students(request: Request, subject_id: str) -> JSONResponse:
    loop = request.app.state.loop
    result = list_report_students(
        request.state.actor,
        subject_id,
        loop.auth,
        loop.practice,
        loop.approvals,
        students=loop.identity.students,
        grants=loop.identity.grants,
        items=loop.items,
        decisions=loop.decisions,
        books=loop.books,
        reports=loop.reports,
    )
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    return JSONResponse(result.value)


def _student_report(student_id: str, request: Request, subject_id: str) -> JSONResponse:
    loop = request.app.state.loop
    result = read_learning_report(
        request.state.actor,
        student_id,
        subject_id,
        loop.auth,
        loop.practice,
        loop.approvals,
        students=loop.identity.students,
        grants=loop.identity.grants,
        items=loop.items,
        decisions=loop.decisions,
        books=loop.books,
        reports=loop.reports,
    )
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    return JSONResponse(result.value)


def _exam_score(student_id: str, body: ExamScoreBody, request: Request) -> JSONResponse:
    loop = request.app.state.loop
    result = record_exam_score(
        request.state.actor,
        student_id,
        body.model_dump(),
        students=loop.identity.students,
        grants=loop.identity.grants,
        reports=loop.reports,
        logger=loop.logger,
        request_id=request.state.request_id,
    )
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    return JSONResponse(result.value)


def _exam_score_delete(student_id: str, score_id: str, request: Request, subject_id: str) -> JSONResponse:
    loop = request.app.state.loop
    result = remove_exam_score(
        request.state.actor,
        student_id,
        score_id,
        subject_id,
        students=loop.identity.students,
        grants=loop.identity.grants,
        reports=loop.reports,
        logger=loop.logger,
        request_id=request.state.request_id,
    )
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    return JSONResponse(result.value)


def _report_review(student_id: str, body: ReviewBody, request: Request) -> JSONResponse:
    loop = request.app.state.loop
    result = save_report_review(
        request.state.actor,
        student_id,
        body.model_dump(),
        loop.auth,
        loop.practice,
        loop.approvals,
        students=loop.identity.students,
        grants=loop.identity.grants,
        items=loop.items,
        decisions=loop.decisions,
        books=loop.books,
        reports=loop.reports,
        logger=loop.logger,
        request_id=request.state.request_id,
    )
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    return JSONResponse(result.value)


def _report_pdf(student_id: str, request: Request, subject_id: str) -> Response:
    loop = request.app.state.loop
    result = read_learning_report(
        request.state.actor,
        student_id,
        subject_id,
        loop.auth,
        loop.practice,
        loop.approvals,
        students=loop.identity.students,
        grants=loop.identity.grants,
        items=loop.items,
        decisions=loop.decisions,
        books=loop.books,
        reports=loop.reports,
    )
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    brand = loop.branding.read()
    org_name = str(getattr(brand, "org_name", "") or "")
    drawn = render_report_pdf(result.value, org_name)
    if isinstance(drawn, Err):
        return error_response(request.state.request_id, drawn)
    student = result.value["student"]
    external = "" if not isinstance(student, dict) else str(student.get("external_id") or "")
    filename = report_filename(external, subject_id)
    return Response(
        content=drawn,
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'inline; filename="' + filename + '"',
            "X-Content-Type-Options": "nosniff",
        },
    )


def _student_summaries(request: Request) -> JSONResponse:
    loop = request.app.state.loop
    result = list_student_summaries(
        request.state.actor,
        loop.auth,
        loop.practice,
        loop.approvals,
        students=loop.identity.students,
        grants=loop.identity.grants,
        items=loop.items,
        decisions=loop.decisions,
        books=loop.books,
    )
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    return JSONResponse({"students": result.value})


def _student_history(student_id: str, request: Request) -> JSONResponse:
    loop = request.app.state.loop
    result = read_student_history(
        request.state.actor,
        student_id,
        loop.auth,
        loop.practice,
        loop.approvals,
        students=loop.identity.students,
        grants=loop.identity.grants,
        items=loop.items,
        decisions=loop.decisions,
        books=loop.books,
    )
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    return JSONResponse(result.value)


def _issue(body: IssueBody, request: Request) -> JSONResponse:
    loop = request.app.state.loop
    actor = _actor(request)
    copied = _copied_external_id(request, body.student_id)
    qr_printed = paper_qr_enabled()
    versions = [item.question_version_id for item in body.items]
    if len(versions) >= 2:
        result = open_multi_paper(
            teacher_id=actor,
            student_id=body.student_id,
            subject_id=body.subject_id,
            review_version_id=body.review_version_id,
            question_version_ids=versions,
            qr_printed=qr_printed,
            printed_external_id=copied,
            approvals=loop.approvals,
            auth=loop.auth,
            store=loop.practice,
            items=loop.items,
            writer=loop.composed,
            files=loop.files,
            renderer=loop.renderer,
            logger=loop.logger,
            request_id=request.state.request_id,
            attempt_text=_attempt_text(),
            publications=loop.publications,
            slots_per_page=1,
            layout_kind="flow",
            bind_attempt=not _production(),
            layouts=loop.layouts,
            template_id=body.template_id,
            templates=loop.templates,
        )
    else:
        question_version_id = versions[0] if versions else body.question_version_id
        result = open_paper(
            IssuePaperCommand(
                teacher_id=actor,
                student_id=body.student_id,
                subject_id=body.subject_id,
                question_version_id=question_version_id,
                review_version_id=body.review_version_id,
                qr_printed=qr_printed,
                printed_external_id=copied,
                slots_per_page=1,
                layout_kind="flow",
            ),
            loop.approvals,
            loop.auth,
            loop.practice,
            loop.files,
            loop.renderer,
            loop.logger,
            request.state.request_id,
            actor_teacher_id=actor,
            attempt_text=_attempt_text(),
            publications=loop.publications,
            items=loop.items,
            bind_attempt=not _production(),
            layouts=loop.layouts,
            template_id=body.template_id,
            templates=loop.templates,
        )
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    opened = result.value
    return JSONResponse(
        _paper_body(
            opened.paper,
            opened.fixture_answer_id,
            opened.render_code,
            opened.render_message,
            request=request,
        )
    )


def _issue_batch(body: BatchIssueBody, request: Request) -> JSONResponse:
    loop = request.app.state.loop
    actor = _actor(request)
    versions = [item.question_version_id for item in body.items]
    if not versions and body.question_version_id.strip():
        versions = [body.question_version_id]
    result = open_batch_papers(
        teacher_id=actor,
        student_ids=body.student_ids,
        subject_id=body.subject_id,
        review_version_id=body.review_version_id,
        question_version_ids=versions,
        qr_printed=paper_qr_enabled(),
        external_id_of=lambda student_id: _copied_external_id(request, student_id),
        template_id=body.template_id,
        approvals=loop.approvals,
        auth=loop.auth,
        store=loop.practice,
        items=loop.items,
        writer=loop.composed,
        files=loop.files,
        renderer=loop.renderer,
        logger=loop.logger,
        request_id=request.state.request_id,
        attempt_text=_attempt_text(),
        publications=loop.publications,
        bind_attempt=not _production(),
        layouts=loop.layouts,
        templates=loop.templates,
    )
    if isinstance(result, Err):
        return _batch_error(request, result)
    opened = result.value
    return JSONResponse(
        {
            "count": len(opened),
            "papers": [
                _paper_body(
                    row.paper,
                    row.fixture_answer_id,
                    row.render_code,
                    row.render_message,
                    request=request,
                    reveal_external_id=True,
                )
                for row in opened
            ],
        }
    )


def _print_bundle(body: PrintBundleBody, request: Request) -> Response:
    loop = request.app.state.loop
    actor = _actor(request)
    result = render_print_bundle(
        paper_ids=body.paper_ids,
        actor_teacher_id=actor,
        auth=loop.auth,
        store=loop.practice,
        items=loop.items,
        renderer=loop.renderer,
        logger=loop.logger,
        request_id=request.state.request_id,
    )
    if isinstance(result, Err):
        return _batch_error(request, result)
    return Response(
        content=result.value,
        media_type="application/pdf",
        headers={"Content-Disposition": 'inline; filename="papers-bundle.pdf"'},
    )


def _batch_error(request: Request, result: Err) -> JSONResponse:
    status = 403 if result.code == "unauthorized" else None
    return error_response(request.state.request_id, result, status=status)


def _follow_up(paper_id: str, body: FollowUpBody, request: Request) -> JSONResponse:
    loop = request.app.state.loop
    actor = _actor(request)
    result = issue_follow_up(
        paper_id,
        order_nos=body.order_nos,
        review_version_id=body.review_version_id,
        actor_teacher_id=actor,
        approvals=loop.approvals,
        auth=loop.auth,
        store=loop.practice,
        items=loop.items,
        decisions=loop.decisions,
        writer=loop.composed,
        files=loop.files,
        renderer=loop.renderer,
        publications=loop.publications,
        logger=loop.logger,
        request_id=request.state.request_id,
        qr_printed=paper_qr_enabled(),
        printed_external_id=_copied_external_id(request, _student_id(loop, paper_id)),
        attempt_text=_attempt_text(),
        bind_attempt=not _production(),
        layouts=loop.layouts,
        template_id=body.template_id,
        templates=loop.templates,
    )
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    opened = result.value
    return JSONResponse(
        _paper_body(
            opened.paper,
            opened.fixture_answer_id,
            opened.render_code,
            opened.render_message,
            request=request,
        )
    )


def _student_id(loop: object, paper_id: str) -> str:
    """Copy the student number only after the paper is known. Do not log it."""
    paper = loop.practice.get_paper(paper_id)  # type: ignore[attr-defined]
    if paper is None:
        return ""
    return str(paper.student_id)


def _handout(paper_id: str, request: Request) -> JSONResponse:
    loop = request.app.state.loop
    actor = _actor(request)
    result = hand_out_paper(paper_id, loop.approvals, loop.auth, loop.practice, loop.logger, request.state.request_id, actor_teacher_id=actor)
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    return JSONResponse(_paper_body(result.value, request=request))


def _attempt(paper_id: str, request: Request) -> JSONResponse:
    loop = request.app.state.loop
    actor = _actor(request)
    result = read_attempt(paper_id, loop.auth, loop.practice, loop.logger, request.state.request_id, actor_teacher_id=actor)
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    view = result.value
    return JSONResponse(
        {
            "fixture_answer_id": view.fixture_answer_id,
            "paper_id": view.paper_id,
            "sub_question_id": view.sub_question_id,
            "review_version_id": view.review_version_id,
            "status": view.status,
            "answer_text": view.answer_text,
        }
    )


def _file(file_id: str, request: Request) -> Response:
    loop = request.app.state.loop
    actor = _actor(request)
    result = read_file(file_id, loop.auth, loop.practice, loop.files, loop.logger, request.state.request_id, actor_teacher_id=actor)
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    return Response(content=result.value, media_type="application/pdf")


def _confirm(body: ConfirmBody, request: Request) -> JSONResponse:
    if _production():
        return JSONResponse(
            status_code=410,
            content={
                "code": "confirmations_retired",
                "message": "use PUT /api/practice/papers/{paper_id}/items/{order_no}/decision",
                "request_id": request.state.request_id,
            },
        )
    loop = request.app.state.loop
    actor = _actor(request)
    result = confirm_attempt(
        ConfirmCommand(
            operation_key=body.operation_key,
            paper_id=body.paper_id,
            sub_question_id=body.sub_question_id,
            teacher_id=actor,
            review_version_id=body.review_version_id,
            decision=body.decision,
            fixture_answer_id=body.fixture_answer_id,
        ),
        loop.auth,
        loop.practice,
        loop.logger,
        request.state.request_id,
        actor_teacher_id=actor,
    )
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    record = result.value
    count = visible_confirmation_count(actor, loop.auth, loop.practice)
    return JSONResponse(
        {
            "confirmation_id": record.confirmation_id,
            "paper_id": record.paper_id,
            "sub_question_id": record.sub_question_id,
            "decision": record.decision,
            "count": count,
        }
    )


def _remove_paper(paper_id: str, request: Request) -> JSONResponse:
    loop = request.app.state.loop
    result = delete_unused_paper(
        _actor(request),
        paper_id,
        loop.auth,
        loop.practice,
        loop.items,
        loop.intake,
        loop.decisions,
        loop.logger,
        request.state.request_id,
    )
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    return JSONResponse(result.value)


def _production() -> bool:
    return os.environ.get("K12_ENV", "").strip() == "production"


def _attempt_text() -> str:
    if _production():
        return ""
    return synthetic_attempt_text()


def _actor(request: Request) -> str:
    return str(request.state.actor.user_id)


def _copied_external_id(request: Request, student_id: str) -> str:
    """Copy the visible student number onto the paper. Do not log it."""
    if getattr(request.app.state, "opener", None) is None:
        return ""
    result = run_use(request, lambda db: get_visible_student(db, request.state.actor, student_id))
    if isinstance(result, Err):
        return ""
    return str(getattr(result.value, "external_id", "") or "")


def _paper_body(
    paper: Paper,
    fixture_answer_id: str | None = None,
    render_code: str | None = None,
    render_message: str = "",
    request: Request | None = None,
    *,
    reveal_external_id: bool = False,
) -> dict[str, object]:
    page_count = 1
    if request is not None:
        found = request.app.state.loop.items.items_of(paper.paper_id)
        page_count = pages_of(paper, found)
    body: dict[str, object] = {
        "paper_id": paper.paper_id,
        "source_paper_id": paper.source_paper_id,
        "status": paper.status,
        "student_id": paper.student_id,
        "subject_id": paper.subject_id,
        "teacher_id": paper.teacher_id,
        "question_version_id": paper.question_version_id,
        "answer_version_id": paper.answer_version_id,
        "review_version_id": paper.review_version_id,
        "file_id": paper.file_id,
        "file_checksum": paper.file_checksum,
        "item_order": list(paper.item_order),
        "asset_ids": list(paper.asset_ids),
        "layout_template_id": paper.layout_template_id,
        "qr_printed": paper.qr_printed,
        "issued_on": paper.issued_on,
        "page_count": page_count,
        "fixture_answer_id": fixture_answer_id,
        "render_code": render_code,
        "render_message": render_message,
    }
    if reveal_external_id:
        body["printed_external_id"] = paper.printed_external_id
    return body
