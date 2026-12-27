"""Batch issue HTTP. Precheck writes nothing. A later student failure keeps earlier papers."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass

from fastapi import Request
from fastapi.responses import JSONResponse

from backend.bootstrap.http_errors import error_response, run_use
from backend.identity.application.academic_admin import issue_stamp
from backend.identity.application.op_digest import digest
from backend.kernel.result import Err, Ok
from backend.practice.api import OpenedPaper
from backend.practice.application.batch_issue import open_prepared_student, prepare_batch, prepare_varied_batch
from backend.practice.application.batch_resume import read_saved_batch, resume_batch
from backend.practice.application.paper_qr import paper_qr_enabled


@dataclass(frozen=True)
class SheetPlan:
    """What a practice sheet adds to a batch: its heading, its part of the intent, and the work after the papers exist."""

    headings: dict[str, tuple[str, ...]]
    intent: dict[str, object]
    finish: Callable[[dict[str, object]], dict[str, object]]


def respond_batch(body: object, request: Request) -> JSONResponse:
    loop = request.app.state.loop
    actor = str(request.state.actor.user_id)
    raw_key = str(getattr(body, "operation_key", "") or "").strip()
    if len(raw_key) > 80:
        return error_response(request.state.request_id, Err("validation_failed", "operation_key 过长"), status=400)
    operation_key = raw_key or uuid.uuid4().hex
    varied = list(getattr(body, "student_items", None) or [])
    if varied:
        return respond_varied(body, request, actor, operation_key, varied)
    versions = [item.question_version_id for item in body.items]  # type: ignore[attr-defined]
    if not versions and str(body.question_version_id).strip():  # type: ignore[attr-defined]
        versions = [str(body.question_version_id)]  # type: ignore[attr-defined]

    def work(db: object) -> Ok[object] | Err:
        prepared = prepare_batch(
            teacher_id=actor,
            student_ids=body.student_ids,  # type: ignore[attr-defined]
            subject_id=body.subject_id,  # type: ignore[attr-defined]
            question_version_ids=versions,
            template_id=body.template_id,  # type: ignore[attr-defined]
            approvals=loop.approvals,
            auth=loop.auth,
            publications=loop.publications,
            logger=loop.logger,
            request_id=request.state.request_id,
            templates=loop.templates,
        )
        if isinstance(prepared, Err):
            return prepared
        students, question_versions = prepared.value
        client_title = str(getattr(body, "paper_title", "") or "").strip()[:80]
        intent = digest(
            {
                "teacher_id": actor,
                "student_ids": list(students),
                "subject_id": str(body.subject_id),  # type: ignore[attr-defined]
                "question_version_ids": list(question_versions),
                "review_version_id": str(body.review_version_id).strip(),  # type: ignore[attr-defined]
                "template_id": str(body.template_id or ""),  # type: ignore[attr-defined]
                "paper_title": client_title,
            }
        )
        today = request.app.state.deps.clock.now().date().isoformat()
        question_id = question_versions[0] if question_versions else ""
        from backend.bootstrap.practice_http import _attempt_text, _external_id, _production, _title

        title = _title(request, str(body.subject_id), question_id, client_title, today)  # type: ignore[attr-defined]

        def open_student(student_id: str, batch_id: str) -> Ok[object] | Err:
            stamp = issue_stamp(db, student_id, request.app.state.deps.clock.now().date())
            return open_prepared_student(
                teacher_id=actor,
                student_id=student_id,
                subject_id=body.subject_id,  # type: ignore[attr-defined]
                review_version_id=body.review_version_id,  # type: ignore[attr-defined]
                question_version_ids=question_versions,
                qr_printed=paper_qr_enabled(),
                printed_external_id=_external_id(db, request, student_id),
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
                face={
                    "paper_title": title,
                    "batch_id": batch_id,
                    "grade_snapshot": stamp["grade_snapshot"],
                    "term_key": stamp["term_key"],
                    "class_name_snapshot": stamp["class_name_snapshot"],
                },
            )

        return resume_batch(
            store=loop.issue_batches,
            teacher_id=actor,
            operation_key=operation_key,
            intent_digest=intent,
            student_ids=students,
            open_student=open_student,
            load_opened=lambda paper_id: _load(loop.practice, paper_id),
            find_issued=lambda student_id, batch_id: _issued(loop.practice, student_id, batch_id),
        )

    result = run_use(request, work)
    if isinstance(result, Err):
        status = 403 if result.code == "unauthorized" else None
        return error_response(request.state.request_id, result, status=status)
    return JSONResponse(_public(result.value, request))  # type: ignore[arg-type]


def respond_varied(
    body: object, request: Request, actor: str, operation_key: str, varied: list[object], plan: SheetPlan | None = None
) -> JSONResponse:
    loop = request.app.state.loop
    lists = [
        (str(row.student_id), [str(item.question_version_id) for item in row.items])  # type: ignore[attr-defined]
        for row in varied
    ]

    def work(db: object) -> Ok[object] | Err:
        prepared = prepare_varied_batch(
            teacher_id=actor,
            student_ids=body.student_ids,  # type: ignore[attr-defined]
            subject_id=body.subject_id,  # type: ignore[attr-defined]
            student_lists=lists,
            template_id=body.template_id,  # type: ignore[attr-defined]
            approvals=loop.approvals,
            auth=loop.auth,
            publications=loop.publications,
            logger=loop.logger,
            request_id=request.state.request_id,
            templates=loop.templates,
        )
        if isinstance(prepared, Err):
            return prepared
        students, by_student = prepared.value
        client_title = str(getattr(body, "paper_title", "") or "").strip()[:80]
        intent = digest(
            {
                "teacher_id": actor,
                "student_ids": sorted(students),
                "subject_id": str(body.subject_id),  # type: ignore[attr-defined]
                "student_items": [
                    {"student_id": student_id, "question_version_ids": list(by_student[student_id])}
                    for student_id in sorted(by_student)
                ],
                "review_version_id": str(body.review_version_id).strip(),  # type: ignore[attr-defined]
                "template_id": str(body.template_id or ""),  # type: ignore[attr-defined]
                "paper_title": client_title,
                **({} if plan is None else plan.intent),
            }
        )
        today = request.app.state.deps.clock.now().date().isoformat()
        first = students[0]
        question_id = by_student[first][0] if by_student[first] else ""
        from backend.bootstrap.practice_http import _attempt_text, _external_id, _production, _title

        title = _title(request, str(body.subject_id), question_id, client_title, today)  # type: ignore[attr-defined]

        def open_student(student_id: str, batch_id: str) -> Ok[object] | Err:
            stamp = issue_stamp(db, student_id, request.app.state.deps.clock.now().date())
            return open_prepared_student(
                teacher_id=actor,
                student_id=student_id,
                subject_id=body.subject_id,  # type: ignore[attr-defined]
                review_version_id=body.review_version_id,  # type: ignore[attr-defined]
                question_version_ids=by_student[student_id],
                qr_printed=paper_qr_enabled(),
                printed_external_id=_external_id(db, request, student_id),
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
                face={
                    "paper_title": title,
                    "batch_id": batch_id,
                    "grade_snapshot": stamp["grade_snapshot"],
                    "term_key": stamp["term_key"],
                    "class_name_snapshot": stamp["class_name_snapshot"],
                    "heading": "" if plan is None else "\n".join(plan.headings.get(student_id, ())),
                },
            )

        return resume_batch(
            store=loop.issue_batches,
            teacher_id=actor,
            operation_key=operation_key,
            intent_digest=intent,
            student_ids=students,
            open_student=open_student,
            load_opened=lambda paper_id: _load(loop.practice, paper_id),
            find_issued=lambda student_id, batch_id: _issued(loop.practice, student_id, batch_id),
        )

    result = run_use(request, work)
    if isinstance(result, Err):
        status = 403 if result.code == "unauthorized" else None
        return error_response(request.state.request_id, result, status=status)
    extra = {} if plan is None else plan.finish(result.value)  # type: ignore[arg-type]
    return JSONResponse({**_public(result.value, request), **extra})  # type: ignore[arg-type]


def respond_batch_lookup(operation_key: str, request: Request) -> JSONResponse:
    key = operation_key.strip()
    if not key or len(key) > 80:
        return error_response(request.state.request_id, Err("not_found", "not_found"), status=404)
    actor = request.state.actor
    store = request.app.state.loop.issue_batches
    if str(getattr(actor, "role", "") or "") == "admin":
        owners = store.list_owners(key)
        if len(owners) != 1:
            return error_response(request.state.request_id, Err("not_found", "not_found"), status=404)
        teacher_id = owners[0]
    else:
        teacher_id = str(actor.user_id)
    found = read_saved_batch(
        store,
        teacher_id,
        key,
        lambda paper_id: _load(request.app.state.loop.practice, paper_id),
    )
    if found is None:
        return error_response(request.state.request_id, Err("not_found", "not_found"), status=404)
    return JSONResponse(_public(found, request))


def _issued(practice: object, student_id: str, batch_id: str) -> str:
    for paper in practice.list_papers_for_students([student_id]):  # type: ignore[attr-defined]
        if str(paper.student_id) == student_id and str(paper.batch_id) == batch_id:
            return str(paper.paper_id)
    return ""


def _load(practice: object, paper_id: str) -> OpenedPaper | None:
    paper = practice.get_paper(paper_id)  # type: ignore[attr-defined]
    if paper is None:
        return None
    answer = practice.find_answer_for_paper(paper_id)  # type: ignore[attr-defined]
    fixture = "" if answer is None else str(answer.fixture_answer_id)
    return OpenedPaper(paper, fixture, None, "")


def _public(payload: dict[str, object], request: Request) -> dict[str, object]:
    from backend.bootstrap.practice_http import paper_body

    papers: list[dict[str, object]] = []
    results: list[dict[str, object]] = []
    for row in payload["results"]:  # type: ignore[index]
        opened = row.get("opened")  # type: ignore[union-attr]
        if opened is not None:
            papers.append(
                paper_body(
                    opened.paper,  # type: ignore[attr-defined]
                    opened.fixture_answer_id,  # type: ignore[attr-defined]
                    opened.render_code,  # type: ignore[attr-defined]
                    opened.render_message,  # type: ignore[attr-defined]
                    request=request,
                    reveal_external_id=True,
                )
            )
        results.append(
            {
                "student_id": row["student_id"],  # type: ignore[index]
                "status": row["status"],  # type: ignore[index]
                "paper_id": row["paper_id"],  # type: ignore[index]
                "error_code": row["error_code"],  # type: ignore[index]
                "error_message": row["error_message"],  # type: ignore[index]
            }
        )
    succeeded = sum(1 for row in results if row["status"] == "succeeded")
    failed = sum(1 for row in results if row["status"] != "succeeded")
    return {
        "count": succeeded,
        "papers": papers,
        "batch_id": payload["batch_id"],
        "operation_key": payload["operation_key"],
        "status": payload["status"],
        "succeeded_count": succeeded,
        "failed_count": failed,
        "retryable_student_ids": [row["student_id"] for row in results if row["status"] != "succeeded"],
        "results": results,
    }
