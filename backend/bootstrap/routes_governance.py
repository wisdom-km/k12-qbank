"""Admin-only health and US-12 purge."""

from __future__ import annotations

import time

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from backend.bootstrap.governance_ops import forget_files, governance_summary, purge_student
from backend.bootstrap.http_errors import error_response, run_use
from backend.kernel.result import Err, Ok
from backend.kernel.use_log import emit


class PurgeBody(BaseModel):
    confirm_external_id: str


def register_governance(app: FastAPI) -> None:
    @app.get("/api/admin/governance/summary")
    def summary(request: Request) -> JSONResponse:
        result = run_use(
            request,
            lambda db: governance_summary(db, request.state.actor, request.app.state.loop),
        )
        return _json(request, result)

    @app.post("/api/admin/students/{student_id}/purge")
    def purge(student_id: str, body: PurgeBody, request: Request) -> JSONResponse:
        started = time.perf_counter()
        freed: list[str] = []
        result = run_use(
            request,
            lambda db: purge_student(
                db,
                request.state.actor,
                student_id,
                body.confirm_external_id,
                request.app.state.loop,
                request.app.state.deps,
                request.state.request_id,
                freed,
            ),
        )
        if isinstance(result, Err) and result.message == "confirm_external_id mismatch":
            return error_response(request.state.request_id, result, status=422)
        if isinstance(result, Ok):
            left = forget_files(request.app.state.loop, freed)
            if left:
                emit(
                    request.app.state.deps.logger,
                    level="ERROR",
                    event="use_case_failed",
                    request_id=request.state.request_id,
                    module="governance",
                    outcome="purge_files_left",
                    started=started,
                )
            result = Ok({**result.value, "files_left": left})  # type: ignore[dict-item]
        return _json(request, result)


def _json(request: Request, result: Ok[object] | Err) -> JSONResponse:
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    return JSONResponse(result.value)  # type: ignore[arg-type]
