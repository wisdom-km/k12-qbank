"""Batch student logins. Passwords go out once, in a response that is never cached or logged."""

from __future__ import annotations

from typing import Literal

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from backend.bootstrap.http_errors import error_response, run_use
from backend.identity.application.student_accounts_batch import (
    list_student_accounts,
    plan_batch,
    prepare,
    write_batch,
)
from backend.kernel.result import Err, Ok


class AccountBatchBody(BaseModel):
    student_ids: list[str]
    mode: Literal["issue", "reset"] = "issue"


def register_student_accounts(app: FastAPI) -> None:
    @app.get("/api/admin/student-accounts")
    def accounts_list(request: Request) -> JSONResponse:
        return _json(request, run_use(request, lambda db: list_student_accounts(db, request.state.actor)))

    @app.post("/api/admin/student-accounts/batch")
    def accounts_batch(body: AccountBatchBody, request: Request) -> JSONResponse:
        actor, deps = request.state.actor, request.app.state.deps
        planned = run_use(request, lambda db: plan_batch(db, actor, body.student_ids, body.mode))
        if isinstance(planned, Err):
            return error_response(request.state.request_id, planned)
        ready = prepare(planned.value, deps)  # type: ignore[arg-type]
        return _json(request, run_use(request, lambda db: write_batch(
            db, actor, body.student_ids, body.mode, ready, deps, request.state.request_id,
        )))


def _json(request: Request, result: Ok[object] | Err) -> JSONResponse:
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    return JSONResponse(result.value)
