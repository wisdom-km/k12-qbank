"""Public presentation routes. The page itself stays outside the OpenAPI schema."""

from __future__ import annotations

import json

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict

from backend.bootstrap.http_errors import error_response, run_use
from backend.kernel.result import Err, Ok
from backend.practice.application.teaching_presentation import (
    read_presentation,
    start_presentation,
    stop_presentation,
    update_presentation,
)


class StateBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    current_step_index: int | None = None
    blank_screen: bool | None = None
    safe_cover: bool | None = None
    zoom_percent: int | None = None
    revealed_step_ids: list[str] | None = None
    revealed_substep_counts: dict[str, int] | None = None


def register_teaching_presentation(app: FastAPI) -> None:
    @app.post("/api/practice/teaching/sessions/{session_id}/presentation/start")
    def presentation_start(session_id: str, request: Request) -> JSONResponse:
        loop = request.app.state.loop

        def work(db: object) -> Ok[object] | Err:
            del db
            return start_presentation(
                request.state.actor,
                session_id,
                loop.teaching,
                loop.approvals,
                loop.knowledge_bank,
                logger=loop.logger,
                request_id=request.state.request_id,
            )

        return _json(request, run_use(request, work))

    @app.get("/api/practice/teaching/sessions/{session_id}/presentation")
    def presentation_get(session_id: str, request: Request) -> JSONResponse:
        loop = request.app.state.loop

        def work(db: object) -> Ok[object] | Err:
            del db
            return read_presentation(
                request.state.actor,
                session_id,
                loop.teaching,
                loop.approvals,
                loop.knowledge_bank,
            )

        return _json(request, run_use(request, work))

    @app.put("/api/practice/teaching/sessions/{session_id}/presentation/state")
    def presentation_state(session_id: str, body: StateBody, request: Request) -> JSONResponse:
        loop = request.app.state.loop
        patch = body.model_dump(exclude_unset=True)

        def work(db: object) -> Ok[object] | Err:
            del db
            return update_presentation(
                request.state.actor,
                session_id,
                patch,
                loop.teaching,
                loop.approvals,
                loop.knowledge_bank,
            )

        return _json(request, run_use(request, work))

    @app.post("/api/practice/teaching/sessions/{session_id}/presentation/stop")
    async def presentation_stop(session_id: str, request: Request) -> JSONResponse:
        raw = await request.body()
        if raw:
            try:
                found = json.loads(raw)
            except json.JSONDecodeError:
                return error_response(
                    request.state.request_id,
                    Err("validation_failed", "需要明确确认后才能停止投影"),
                )
            if not isinstance(found, dict):
                return error_response(
                    request.state.request_id,
                    Err("validation_failed", "需要明确确认后才能停止投影"),
                )
        else:
            found = {}
        confirmed = found.get("confirmed")
        loop = request.app.state.loop

        def work(db: object) -> Ok[object] | Err:
            del db
            return stop_presentation(
                request.state.actor,
                session_id,
                confirmed,
                loop.teaching,
                loop.approvals,
                loop.knowledge_bank,
                logger=loop.logger,
                request_id=request.state.request_id,
            )

        return _json(request, await run_in_threadpool(run_use, request, work))


def _json(request: Request, result: Ok[object] | Err) -> JSONResponse:
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    return JSONResponse(result.value)
