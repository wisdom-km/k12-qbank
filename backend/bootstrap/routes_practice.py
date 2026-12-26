"""Practice HTTP. The body teacher id is ignored. The actor is the session user."""

from __future__ import annotations

import os

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

from backend.bootstrap.http_errors import error_response
from backend.bootstrap.practice_http import (
    class_analytics_response,
    exam_score_delete_response,
    exam_score_response,
    follow_up_response,
    issue_batch_response,
    issue_response,
    paper_body,
    report_pdf_response,
    report_review_response,
    report_students_response,
    student_history_response,
    student_report_response,
    student_summaries_response,
)
from backend.kernel.result import Err
from backend.practice.api import ConfirmCommand, Paper
from backend.practice.application.batch_issue import render_print_bundle
from backend.practice.application.confirm_attempt import confirm_attempt
from backend.practice.application.delete_paper import delete_unused_paper
from backend.practice.application.open_paper import read_attempt
from backend.practice.application.render_paper import hand_out_paper, read_file
from backend.practice.application.paper_summary import list_paper_page
from backend.practice.application.visible import visible_confirmation_count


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
    paper_title: str = ""


class StudentIssueItems(BaseModel):
    student_id: str
    items: list[IssueItem] = []


class BatchIssueBody(BaseModel):
    student_ids: list[str]
    subject_id: str
    question_version_id: str = ""
    items: list[IssueItem] = []
    student_items: list[StudentIssueItems] = []
    review_version_id: str
    template_id: str | None = None
    teacher_id: str = ""
    paper_title: str = ""
    operation_key: str = ""


class PrintBundleBody(BaseModel):
    paper_ids: list[str]


class FollowUpBody(BaseModel):
    order_nos: list[int] = []
    review_version_id: str = ""
    template_id: str | None = None
    paper_title: str = ""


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
    term_key: str = ""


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
    def class_analytics(
        request: Request,
        group: str = "",
        issued_on: str = "",
        batch_id: str = "",
        view: str = "current",
    ) -> JSONResponse:
        return class_analytics_response(request, group, issued_on, batch_id, view)

    @app.get("/api/practice/reports/students")
    def report_students(request: Request, subject_id: str = "math") -> JSONResponse:
        return report_students_response(request, subject_id)

    @app.get("/api/practice/students/{student_id}/report.pdf")
    def report_pdf(
        student_id: str,
        request: Request,
        subject_id: str = "math",
        include_name: str = "",
        scope: str = "term",
        term_key: str = "",
    ) -> Response:
        return report_pdf_response(
            student_id,
            request,
            subject_id,
            include_name=include_name == "1",
            scope=scope,
            term_key=term_key,
        )

    @app.get("/api/practice/students/{student_id}/report")
    def student_report(
        student_id: str,
        request: Request,
        subject_id: str = "math",
        scope: str = "term",
        term_key: str = "",
    ) -> JSONResponse:
        return student_report_response(student_id, request, subject_id, scope, term_key)

    @app.post("/api/practice/students/{student_id}/exam-scores")
    def exam_score(student_id: str, body: ExamScoreBody, request: Request) -> JSONResponse:
        return exam_score_response(student_id, body, request)

    @app.delete("/api/practice/students/{student_id}/exam-scores/{score_id}")
    def exam_score_delete(student_id: str, score_id: str, request: Request, subject_id: str = "math") -> JSONResponse:
        return exam_score_delete_response(student_id, score_id, request, subject_id)

    @app.put("/api/practice/students/{student_id}/report-review")
    def report_review(student_id: str, body: ReviewBody, request: Request) -> JSONResponse:
        return report_review_response(student_id, body, request)

    @app.get("/api/practice/students/summary")
    def student_summaries(request: Request) -> JSONResponse:
        return student_summaries_response(request)

    @app.get("/api/practice/students/{student_id}/history")
    def student_history(student_id: str, request: Request) -> JSONResponse:
        return student_history_response(student_id, request)

    @app.get("/api/practice/papers", response_model=None)
    def papers(
        request: Request,
        limit: int | None = None,
        offset: int = 0,
        status: str = "",
        intake_filter: str = "",
    ) -> JSONResponse | dict[str, object]:
        loop = request.app.state.loop
        result = list_paper_page(
            _actor(request),
            loop.auth,
            loop.practice,
            loop.items,
            loop.decisions,
            loop.intake,
            limit=limit,
            offset=offset,
            status=status,
            intake_filter=intake_filter,
        )
        if isinstance(result, Err):
            status_code = 400 if result.code == "validation_failed" else None
            return error_response(request.state.request_id, result, status=status_code)
        body = result.value
        listed = []
        for row in body["rows"]:  # type: ignore[index]
            paper = row["paper"]  # type: ignore[index]
            item = paper_body(paper, request=None, reveal_external_id=True)
            item["page_count"] = row["page_count"]  # type: ignore[index]
            item["received_pages"] = row["received_pages"]  # type: ignore[index]
            item["missing_pages"] = row["missing_pages"]  # type: ignore[index]
            item["missing_page_nos"] = row["missing_page_nos"]  # type: ignore[index]
            item["latest_uploaded_at"] = row["latest_uploaded_at"]  # type: ignore[index]
            item["has_received"] = row["has_received"]  # type: ignore[index]
            item["confirmed_items"] = row["confirmed_items"]  # type: ignore[index]
            item["total_items"] = row["total_items"]  # type: ignore[index]
            item["recheck_count"] = row["recheck_count"]  # type: ignore[index]
            listed.append(item)
        return {
            "count": len(listed),
            "papers": listed,
            "total": body["total"],
            "limit": body["limit"],
            "offset": body["offset"],
            "has_more": body["has_more"],
            "nav_badges": body["nav_badges"],
        }

    @app.get("/api/practice/confirmations/count")
    def confirmation_count(request: Request) -> dict[str, int]:
        actor = _actor(request)
        count = visible_confirmation_count(actor, request.app.state.loop.auth, request.app.state.loop.practice)
        return {"count": count}

    @app.post("/api/practice/papers")
    def issue(body: IssueBody, request: Request) -> JSONResponse:
        return issue_response(body, request)

    @app.delete("/api/practice/papers/{paper_id}")
    def remove_paper(paper_id: str, request: Request) -> JSONResponse:
        return _remove_paper(paper_id, request)

    @app.post("/api/practice/papers/batch")
    def issue_batch(body: BatchIssueBody, request: Request) -> JSONResponse:
        return issue_batch_response(body, request)

    @app.get("/api/practice/papers/batch/{operation_key}")
    def issue_batch_status(operation_key: str, request: Request) -> JSONResponse:
        from backend.bootstrap.batch_http import respond_batch_lookup

        return respond_batch_lookup(operation_key, request)

    @app.post("/api/practice/papers/print-bundle")
    def print_bundle(body: PrintBundleBody, request: Request) -> Response:
        return _print_bundle(body, request)

    @app.post("/api/practice/papers/{paper_id}/handout")
    def handout(paper_id: str, request: Request) -> JSONResponse:
        return _handout(paper_id, request)

    @app.post("/api/practice/papers/{paper_id}/follow-up")
    def follow_up(paper_id: str, request: Request, body: FollowUpBody | None = None) -> JSONResponse:
        return follow_up_response(paper_id, body or FollowUpBody(), request)

    @app.get("/api/practice/papers/{paper_id}/attempt")
    def attempt(paper_id: str, request: Request) -> JSONResponse:
        return _attempt(paper_id, request)

    @app.get("/api/practice/files/{file_id}")
    def file_bytes(file_id: str, request: Request) -> Response:
        return _file(file_id, request)

    @app.post("/api/practice/confirmations")
    def confirm(body: ConfirmBody, request: Request) -> JSONResponse:
        return _confirm(body, request)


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
        loop.mistakes,
    )
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    return JSONResponse(result.value)


def _production() -> bool:
    return os.environ.get("K12_ENV", "").strip() == "production"


def _actor(request: Request) -> str:
    return str(request.state.actor.user_id)


def _paper_body(
    paper: Paper,
    fixture_answer_id: str | None = None,
    render_code: str | None = None,
    render_message: str = "",
    request: Request | None = None,
    *,
    reveal_external_id: bool = False,
) -> dict[str, object]:
    return paper_body(
        paper,
        fixture_answer_id,
        render_code,
        render_message,
        request,
        reveal_external_id=reveal_external_id,
    )
