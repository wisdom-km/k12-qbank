"""Board draft routes. The page itself stays outside the OpenAPI schema."""

from __future__ import annotations

import json

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from backend.bootstrap.http_errors import error_response, run_use
from backend.kernel.result import Err, Ok
from backend.practice.application.teaching_board import read_board, resolve_board, save_board


def register_teaching_board(app: FastAPI) -> None:
    @app.get("/api/practice/teaching/sessions/{session_id}/board")
    def board_get(session_id: str, request: Request) -> JSONResponse:
        loop = request.app.state.loop

        def work(db: object) -> Ok[object] | Err:
            del db
            return read_board(request.state.actor, session_id, loop.teaching)

        return _json(request, run_use(request, work))

    @app.put("/api/practice/teaching/sessions/{session_id}/board")
    async def board_put(session_id: str, request: Request) -> JSONResponse:
        body = await _object(request)
        if isinstance(body, JSONResponse):
            return body
        loop = request.app.state.loop

        def work(db: object) -> Ok[object] | Err:
            del db
            return save_board(
                request.state.actor,
                session_id,
                body,
                loop.teaching,
                logger=loop.logger,
                request_id=request.state.request_id,
            )

        return _json(request, await run_in_threadpool(run_use, request, work))

    @app.post("/api/practice/teaching/sessions/{session_id}/board/resolve")
    async def board_resolve(session_id: str, request: Request) -> JSONResponse:
        body = await _object(request)
        if isinstance(body, JSONResponse):
            return body
        loop = request.app.state.loop

        def work(db: object) -> Ok[object] | Err:
            del db
            return resolve_board(
                request.state.actor,
                session_id,
                body,
                loop.teaching,
                logger=loop.logger,
                request_id=request.state.request_id,
            )

        return _json(request, await run_in_threadpool(run_use, request, work))


async def _object(request: Request) -> dict[str, object] | JSONResponse:
    raw = await request.body()
    if not raw:
        return {}
    try:
        found = json.loads(raw)
    except json.JSONDecodeError:
        return error_response(request.state.request_id, Err("validation_failed", "板书不合法"))
    if not isinstance(found, dict):
        return error_response(request.state.request_id, Err("validation_failed", "板书不合法"))
    return found


def _json(request: Request, result: Ok[object] | Err) -> JSONResponse:
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    return JSONResponse(result.value)
