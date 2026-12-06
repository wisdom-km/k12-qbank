"""Practice HTTP that needs the identity transaction. The pool stays on the loop."""

from __future__ import annotations

import json
import os
import uuid

from fastapi import Request
from fastapi.responses import JSONResponse, Response

from backend.bootstrap.http_errors import error_response, run_use
from backend.bootstrap.seed import synthetic_attempt_text
from backend.identity.application.academic_admin import issue_stamp, term_for_date
from backend.identity.application.notes import note, started
from backend.identity.application.students import get_visible_student
from backend.kernel.result import Err, Ok
from backend.practice.api import IssuePaperCommand, Paper
from backend.practice.application.batch_issue import open_batch_papers
from backend.practice.application.class_analytics import read_class_analytics
from backend.practice.application.follow_up import issue_follow_up
from backend.practice.application.intake_photo import pages_of
from backend.practice.application.growth_archive import read_growth_report
from backend.practice.application.learning_report import (
    list_report_students,
    record_exam_score,
    remove_exam_score,
    save_report_review,
)
from backend.practice.application.open_multi import open_multi_paper
from backend.practice.application.open_paper import open_paper
from backend.practice.application.paper_face import lesson_or_subject, plain_title
from backend.practice.application.paper_qr import paper_qr_enabled
from backend.practice.adapters.report_pdf import render_report_pdf, report_filename
from backend.practice.application.student_history import list_student_summaries, read_student_history


def class_analytics_response(request: Request, group: str, issued_on: str, batch_id: str) -> JSONResponse:
    loop = request.app.state.loop

    def work(db: object) -> Ok[object] | Err:
        return read_class_analytics(
            request.state.actor,
            loop.auth,
            loop.practice,
            loop.approvals,
            students=db.students,  # type: ignore[attr-defined]
            grants=db.grants,  # type: ignore[attr-defined]
            items=loop.items,
            decisions=loop.decisions,
            books=loop.books,
            group=group,
            issued_on=issued_on,
            batch_id=batch_id,
        )

    return _json(request, run_use(request, work))


def report_students_response(request: Request, subject_id: str) -> JSONResponse:
    return _json(request, run_use(request, lambda db: _report_students(request, db, subject_id)))


def student_report_response(
    student_id: str,
    request: Request,
    subject_id: str,
    scope: str = "term",
    term_key: str = "",
) -> JSONResponse:
    return _json(
        request,
        run_use(request, lambda db: _report(request, db, student_id, subject_id, scope, term_key)),
    )


def exam_score_response(student_id: str, body: object, request: Request) -> JSONResponse:
    payload = body.model_dump()  # type: ignore[attr-defined]

    def work(db: object) -> Ok[object] | Err:
        today = request.app.state.deps.clock.now().date()
        stamp = issue_stamp(db, student_id, today)
        payload["grade_snapshot"] = stamp["grade_snapshot"]
        payload["term_key"] = stamp["term_key"]
        return record_exam_score(
            request.state.actor,
            student_id,
            payload,
            students=db.students,  # type: ignore[attr-defined]
            grants=db.grants,  # type: ignore[attr-defined]
            reports=request.app.state.loop.reports,
            logger=request.app.state.loop.logger,
            request_id=request.state.request_id,
        )

    return _json(request, run_use(request, work))


def exam_score_delete_response(student_id: str, score_id: str, request: Request, subject_id: str) -> JSONResponse:
    loop = request.app.state.loop

    def work(db: object) -> Ok[object] | Err:
        return remove_exam_score(
            request.state.actor,
            student_id,
            score_id,
            subject_id,
            students=db.students,  # type: ignore[attr-defined]
            grants=db.grants,  # type: ignore[attr-defined]
            reports=loop.reports,
            logger=loop.logger,
            request_id=request.state.request_id,
        )

    return _json(request, run_use(request, work))


def report_review_response(student_id: str, body: object, request: Request) -> JSONResponse:
    loop = request.app.state.loop

    def work(db: object) -> Ok[object] | Err:
        payload = body.model_dump()  # type: ignore[attr-defined]
        if not str(payload.get("term_key") or "").strip():
            stamp = issue_stamp(db, student_id, request.app.state.deps.clock.now().date())
            payload["term_key"] = stamp["term_key"]
        return save_report_review(
            request.state.actor,
            student_id,
            payload,
            loop.auth,
            loop.practice,
            loop.approvals,
            students=db.students,  # type: ignore[attr-defined]
            grants=db.grants,  # type: ignore[attr-defined]
            items=loop.items,
            decisions=loop.decisions,
            books=loop.books,
            reports=loop.reports,
            logger=loop.logger,
            request_id=request.state.request_id,
        )

    return _json(request, run_use(request, work))


def report_pdf_response(
    student_id: str,
    request: Request,
    subject_id: str,
    *,
    include_name: bool = False,
    scope: str = "term",
    term_key: str = "",
) -> Response:
    def work(db: object) -> Ok[object] | Err:
        found = _report(request, db, student_id, subject_id, scope, term_key)
        if isinstance(found, Err) or not include_name:
            return found
        note(
            request.app.state.deps,
            request.state.request_id,
            started(),
            action="report_pdf_exported_with_name",
            actor=request.state.actor,
            target_kind="student",
            target_id=student_id,
            outcome="ok",
            detail=json.dumps({"student_id": student_id, "subject_id": subject_id}, ensure_ascii=True),
        )
        return found

    result = run_use(request, work)
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    brand = request.app.state.loop.branding.read()
    org_name = str(getattr(brand, "org_name", "") or "")
    drawn = render_report_pdf(result.value, org_name, include_name=include_name)
    if isinstance(drawn, Err):
        return error_response(request.state.request_id, drawn)
    student = result.value["student"]  # type: ignore[index]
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


def student_summaries_response(request: Request) -> JSONResponse:
    loop = request.app.state.loop

    def work(db: object) -> Ok[object] | Err:
        found = list_student_summaries(
            request.state.actor,
            loop.auth,
            loop.practice,
            loop.approvals,
            students=db.students,  # type: ignore[attr-defined]
            grants=db.grants,  # type: ignore[attr-defined]
            items=loop.items,
            decisions=loop.decisions,
            books=loop.books,
        )
        if isinstance(found, Err):
            return found
        return Ok({"students": found.value})

    return _json(request, run_use(request, work))


def student_history_response(student_id: str, request: Request) -> JSONResponse:
    loop = request.app.state.loop

    def work(db: object) -> Ok[object] | Err:
        return read_student_history(
            request.state.actor,
            student_id,
            loop.auth,
            loop.practice,
            loop.approvals,
            students=db.students,  # type: ignore[attr-defined]
            grants=db.grants,  # type: ignore[attr-defined]
            items=loop.items,
            decisions=loop.decisions,
            books=loop.books,
        )

    return _json(request, run_use(request, work))


def issue_response(body: object, request: Request) -> JSONResponse:
    loop = request.app.state.loop
    actor = str(request.state.actor.user_id)

    def work(db: object) -> Ok[object] | Err:
        today = request.app.state.deps.clock.now().date().isoformat()
        copied = _external_id(db, request, str(body.student_id))  # type: ignore[attr-defined]
        versions = [item.question_version_id for item in body.items]  # type: ignore[attr-defined]
        question_id = versions[0] if versions else str(body.question_version_id)  # type: ignore[attr-defined]
        face = _face(db, request, str(body.student_id), str(body.subject_id), question_id, str(getattr(body, "paper_title", "") or ""), "", today)  # type: ignore[attr-defined]
        if len(versions) >= 2:
            return open_multi_paper(
                teacher_id=actor,
                student_id=body.student_id,  # type: ignore[attr-defined]
                subject_id=body.subject_id,  # type: ignore[attr-defined]
                review_version_id=body.review_version_id,  # type: ignore[attr-defined]
                question_version_ids=versions,
                qr_printed=paper_qr_enabled(),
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
                template_id=body.template_id,  # type: ignore[attr-defined]
                templates=loop.templates,
                **face,
            )
        return open_paper(
            IssuePaperCommand(
                teacher_id=actor,
                student_id=body.student_id,  # type: ignore[attr-defined]
                subject_id=body.subject_id,  # type: ignore[attr-defined]
                question_version_id=question_id,
                review_version_id=body.review_version_id,  # type: ignore[attr-defined]
                qr_printed=paper_qr_enabled(),
                printed_external_id=copied,
                slots_per_page=1,
                layout_kind="flow",
                **face,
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
            template_id=body.template_id,  # type: ignore[attr-defined]
            templates=loop.templates,
        )

    result = run_use(request, work)
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    opened = result.value
    return JSONResponse(paper_body(opened.paper, opened.fixture_answer_id, opened.render_code, opened.render_message, request=request))


def issue_batch_response(body: object, request: Request) -> JSONResponse:
    loop = request.app.state.loop
    actor = str(request.state.actor.user_id)
    versions = [item.question_version_id for item in body.items]  # type: ignore[attr-defined]
    if not versions and str(body.question_version_id).strip():  # type: ignore[attr-defined]
        versions = [str(body.question_version_id)]  # type: ignore[attr-defined]
    shared = uuid.uuid4().hex

    def work(db: object) -> Ok[object] | Err:
        today = request.app.state.deps.clock.now().date().isoformat()
        question_id = versions[0] if versions else ""
        title = _title(request, str(body.subject_id), question_id, str(getattr(body, "paper_title", "") or ""), today)  # type: ignore[attr-defined]

        def face_of(student_id: str) -> dict[str, str]:
            stamp = issue_stamp(db, student_id, request.app.state.deps.clock.now().date())
            return {
                "paper_title": title,
                "batch_id": shared,
                "grade_snapshot": stamp["grade_snapshot"],
                "term_key": stamp["term_key"],
                "class_name_snapshot": stamp["class_name_snapshot"],
            }

        return open_batch_papers(
            teacher_id=actor,
            student_ids=body.student_ids,  # type: ignore[attr-defined]
            subject_id=body.subject_id,  # type: ignore[attr-defined]
            review_version_id=body.review_version_id,  # type: ignore[attr-defined]
            question_version_ids=versions,
            qr_printed=paper_qr_enabled(),
            external_id_of=lambda student_id: _external_id(db, request, student_id),
            template_id=body.template_id,  # type: ignore[attr-defined]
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
            face_of=face_of,
        )

    result = run_use(request, work)
    if isinstance(result, Err):
        status = 403 if result.code == "unauthorized" else None
        return error_response(request.state.request_id, result, status=status)
    opened = result.value
    return JSONResponse(
        {
            "count": len(opened),
            "papers": [
                paper_body(row.paper, row.fixture_answer_id, row.render_code, row.render_message, request=request, reveal_external_id=True)
                for row in opened
            ],
        }
    )


def follow_up_response(paper_id: str, body: object, request: Request) -> JSONResponse:
    loop = request.app.state.loop
    actor = str(request.state.actor.user_id)

    def work(db: object) -> Ok[object] | Err:
        today = request.app.state.deps.clock.now().date()
        source = loop.practice.get_paper(paper_id)
        student_id = "" if source is None else str(source.student_id)
        stamp = issue_stamp(db, student_id, today)
        custom = str(getattr(body, "paper_title", "") or "").strip()[:80]
        face = {
            "paper_title": custom,
            "batch_id": "",
            "grade_snapshot": stamp["grade_snapshot"],
            "term_key": stamp["term_key"],
            "class_name_snapshot": stamp["class_name_snapshot"],
        }
        return issue_follow_up(
            paper_id,
            order_nos=body.order_nos,  # type: ignore[attr-defined]
            review_version_id=body.review_version_id,  # type: ignore[attr-defined]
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
            printed_external_id=_external_id(db, request, student_id),
            attempt_text=_attempt_text(),
            bind_attempt=not _production(),
            layouts=loop.layouts,
            template_id=body.template_id,  # type: ignore[attr-defined]
            templates=loop.templates,
            face=face,
        )

    result = run_use(request, work)
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    opened = result.value
    return JSONResponse(paper_body(opened.paper, opened.fixture_answer_id, opened.render_code, opened.render_message, request=request))


def paper_body(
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
        "paper_title": str(getattr(paper, "paper_title", "") or ""),
        "batch_id": str(getattr(paper, "batch_id", "") or ""),
        "grade_snapshot": str(getattr(paper, "grade_snapshot", "") or ""),
        "term_key": str(getattr(paper, "term_key", "") or ""),
        "class_name_snapshot": str(getattr(paper, "class_name_snapshot", "") or ""),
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


def _report_students(request: Request, db: object, subject_id: str) -> Ok[object] | Err:
    loop = request.app.state.loop
    return list_report_students(
        request.state.actor,
        subject_id,
        loop.auth,
        loop.practice,
        loop.approvals,
        students=db.students,  # type: ignore[attr-defined]
        grants=db.grants,  # type: ignore[attr-defined]
        items=loop.items,
        decisions=loop.decisions,
        books=loop.books,
        reports=loop.reports,
    )


def _report(
    request: Request,
    db: object,
    student_id: str,
    subject_id: str,
    scope: str = "term",
    term_key: str = "",
) -> Ok[object] | Err:
    loop = request.app.state.loop
    stamp = issue_stamp(db, student_id, request.app.state.deps.clock.now().date())
    active = term_key.strip() or str(stamp.get("term_key") or "")
    return read_growth_report(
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
        books=loop.books,
        reports=loop.reports,
        scope=scope or "term",
        term_key=active,
        knowledge_points=loop.knowledge_points,
        knowledge_tagger=loop.knowledge_tagger,
        term_of_date=_term_of(db),
    )


def _term_of(db: object):
    def term_of(day: object) -> str:
        return term_for_date(db, day)  # type: ignore[arg-type]

    return term_of


def _face(
    db: object,
    request: Request,
    student_id: str,
    subject_id: str,
    question_id: str,
    paper_title: str,
    batch_id: str,
    issued_on: str,
) -> dict[str, str]:
    stamp = issue_stamp(db, student_id, request.app.state.deps.clock.now().date())
    return {
        "paper_title": _title(request, subject_id, question_id, paper_title, issued_on),
        "batch_id": batch_id,
        "grade_snapshot": stamp["grade_snapshot"],
        "term_key": stamp["term_key"],
        "class_name_snapshot": stamp["class_name_snapshot"],
    }


def _title(request: Request, subject_id: str, question_id: str, paper_title: str, issued_on: str) -> str:
    custom = paper_title.strip()
    if custom:
        return custom[:80]
    snapshot = None
    if question_id:
        snapshot = request.app.state.loop.approvals.read_snapshot(question_id)
    return plain_title(lesson_or_subject(subject_id, snapshot, request.app.state.loop.books), issued_on)[:80]


def _external_id(db: object, request: Request, student_id: str) -> str:
    if not student_id:
        return ""
    found = get_visible_student(db, request.state.actor, student_id)
    if isinstance(found, Err):
        return ""
    return str(getattr(found.value, "external_id", "") or "")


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
