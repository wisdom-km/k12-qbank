"""Admin layout overrides and the unsaved PDF preview. Question text stays unread."""

from __future__ import annotations

import time
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict

from backend.bootstrap.http_errors import error_response
from backend.identity.application.guard import admin_only
from backend.kernel.result import Err, Ok
from backend.kernel.use_log import emit
from backend.practice.application.layout_commands import apply_saved, build_override, clear_override
from backend.practice.application.layout_read import read_question_layout
from backend.practice.application.preview_layout import preview_layout

_MODULE = "practice.layout"


class OverrideBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answer_space: str | None = None
    option_cols: str | None = None
    blank_widths: list[float] | None = None
    box_height: float | None = None
    answer_style: str | None = None


class PreviewBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question_version_ids: list[str]
    draft_overrides: dict[str, OverrideBody] = {}
    template_id: str | None = None
    draft_params: dict[str, object] | None = None


class LayoutOverrideFields(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question_version_id: str
    answer_space: str | None = None
    option_cols: str | None = None
    blank_widths: list[float] | None = None
    box_height: float | None = None
    answer_style: str | None = None


class LayoutQuestionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    override: LayoutOverrideFields | None
    effective_space: str
    blank_count: int
    default_blank_width: float
    default_box_height: float | None
    content_width: float
    has_override: bool
    effective_style: str


class LayoutOverrideListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question_version_ids: list[str]


class LayoutWriteResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    outcome: Literal["saved", "reset", "absent"]


def register_layout(app: FastAPI) -> None:
    @app.get("/api/admin/layout/overrides", response_model=LayoutOverrideListResponse)
    def layout_ids(request: Request) -> JSONResponse:
        return _ids(request)

    @app.get("/api/admin/layout/questions/{question_version_id}", response_model=LayoutQuestionResponse)
    def layout_get(question_version_id: str, request: Request) -> JSONResponse:
        return _get(question_version_id, request)

    @app.put("/api/admin/layout/questions/{question_version_id}", response_model=LayoutWriteResponse)
    def layout_put(question_version_id: str, body: OverrideBody, request: Request) -> JSONResponse:
        return _put(question_version_id, body, request)

    @app.delete("/api/admin/layout/questions/{question_version_id}", response_model=LayoutWriteResponse)
    def layout_delete(question_version_id: str, request: Request) -> JSONResponse:
        return _delete(question_version_id, request)

    @app.post(
        "/api/admin/layout/preview",
        response_model=None,
        response_class=Response,
        responses={
            200: {
                "description": "Unsaved preview PDF. Nothing is stored.",
                "content": {"application/pdf": {"schema": {"type": "string", "format": "binary"}}},
            }
        },
    )
    def layout_preview(body: PreviewBody, request: Request) -> Response:
        return _preview(body, request)


def _ids(request: Request) -> JSONResponse:
    refused = admin_only(request.state.actor)
    if refused is not None:
        return error_response(request.state.request_id, refused)
    found = request.app.state.loop.layouts.ids()
    return JSONResponse(LayoutOverrideListResponse(question_version_ids=list(found)).model_dump())


def _get(question_version_id: str, request: Request) -> JSONResponse:
    refused = admin_only(request.state.actor)
    if refused is not None:
        return error_response(request.state.request_id, refused)
    loop = request.app.state.loop
    view = read_question_layout(question_version_id, approvals=loop.approvals, layouts=loop.layouts)
    if isinstance(view, Err):
        return error_response(request.state.request_id, view)
    body = LayoutQuestionResponse.model_validate(view)
    return JSONResponse(body.model_dump())


def _put(question_version_id: str, body: OverrideBody, request: Request) -> JSONResponse:
    refused = admin_only(request.state.actor)
    if refused is not None:
        return error_response(request.state.request_id, refused)
    loop = request.app.state.loop
    result = apply_saved(
        question_version_id,
        build_override(
            question_version_id,
            answer_space=body.answer_space,
            option_cols=body.option_cols,
            blank_widths=body.blank_widths,
            box_height=body.box_height,
            answer_style=body.answer_style,
        ),
        approvals=loop.approvals,
        layouts=loop.layouts,
        updated_by=request.state.actor.user_id,
    )
    return _written(question_version_id, request, result)


def _delete(question_version_id: str, request: Request) -> JSONResponse:
    refused = admin_only(request.state.actor)
    if refused is not None:
        return error_response(request.state.request_id, refused)
    result = clear_override(question_version_id, layouts=request.app.state.loop.layouts)
    return _written(question_version_id, request, result)


def _written(question_version_id: str, request: Request, result: Ok[tuple[str, str]] | Err) -> JSONResponse:
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    outcome, detail = result.value
    if outcome == "saved":
        _audit(request, request.state.actor, "question_layout_updated", question_version_id, detail)
    elif outcome == "reset":
        _audit(request, request.state.actor, "question_layout_reset", question_version_id, "")
    return JSONResponse(LayoutWriteResponse(outcome=outcome).model_dump())  # type: ignore[arg-type]


def _preview(body: PreviewBody, request: Request) -> Response:
    refused = admin_only(request.state.actor)
    if refused is not None:
        return error_response(request.state.request_id, refused)
    drafts = {key: item.model_dump() for key, item in body.draft_overrides.items()}
    loop = request.app.state.loop
    drawn = preview_layout(
        body.question_version_ids,
        drafts,
        approvals=loop.approvals,
        layouts=loop.layouts,
        renderer=loop.renderer,
        logger=loop.logger,
        request_id=request.state.request_id,
        template_id=body.template_id,
        draft_params=body.draft_params,
        templates=loop.templates,
    )
    if isinstance(drawn, Err):
        return error_response(request.state.request_id, drawn)
    return Response(content=drawn, media_type="application/pdf")


def _audit(request: Request, actor: object, action: str, question_version_id: str, detail: str) -> None:
    emit(
        request.app.state.loop.logger,
        level="INFO",
        event=action,
        request_id=request.state.request_id,
        module=_MODULE,
        outcome="ok",
        started=time.perf_counter(),
        actor_user_id=getattr(actor, "user_id", ""),
        actor_role=getattr(actor, "role", ""),
        target_kind="question_version",
        target_id=question_version_id,
        audit=True,
        action=action,
        detail=detail,
    )
