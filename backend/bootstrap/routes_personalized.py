"""Personalized compose preview. The handler reads. It does not open a paper."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from backend.bootstrap.http_errors import error_response, run_use
from backend.kernel.result import Err, Ok
from backend.practice.application.personalized_compose import preview_personalized


class PreviewBody(BaseModel):
    student_ids: list[str]
    subject_id: str
    mode: str
    total_per_student: int
    common_count: int | None = None
    common_ratio: float | None = None
    point_ids: list[str] = []
    method_ids: list[str] = []
    difficulties: list[str] = []
    question_types: list[str] = []
    locked_common_ids: list[str] = []
    locked_student_items: dict[str, list[str]] = {}
    exclude_question_ids: list[str] = []


def register_personalized(app: FastAPI) -> None:
    @app.post("/api/practice/papers/personalized-preview")
    def preview(body: PreviewBody, request: Request) -> JSONResponse:
        loop = request.app.state.loop
        actor = str(request.state.actor.user_id)

        def work(db: object) -> Ok[object] | Err:
            del db
            return preview_personalized(
                actor_id=actor,
                auth=loop.auth,
                approvals=loop.approvals,
                publications=loop.publications,
                mistakes=loop.mistakes,
                decisions=loop.decisions,
                tagger=loop.knowledge_tagger,
                points=loop.knowledge_points,
                methods=loop.knowledge_bank,
                student_ids=body.student_ids,
                subject_id=body.subject_id,
                mode=body.mode,
                total_per_student=body.total_per_student,
                common_count=body.common_count,
                common_ratio=body.common_ratio,
                point_ids=body.point_ids,
                method_ids=body.method_ids,
                difficulties=body.difficulties,
                question_types=body.question_types,
                locked_common_ids=body.locked_common_ids,
                locked_student_items=body.locked_student_items,
                exclude_question_ids=body.exclude_question_ids,
                logger=loop.logger,
                request_id=request.state.request_id,
            )

        result = run_use(request, work)
        if isinstance(result, Err):
            status = 403 if result.code == "unauthorized" else None
            return error_response(request.state.request_id, result, status=status)
        return JSONResponse(result.value)  # type: ignore[arg-type]
