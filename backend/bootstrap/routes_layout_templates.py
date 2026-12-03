"""Named paper templates. Teachers can read. Only an admin can write."""

from __future__ import annotations

import time
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict

from backend.bootstrap.http_errors import error_response
from backend.identity.application.guard import admin_only
from backend.kernel.result import Err
from backend.kernel.use_log import emit
from backend.practice.application.layout_templates import (
    create_template,
    list_templates,
    make_default,
    remove_template,
    update_template,
)

_MODULE = "practice.layout_template"


class TemplateBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    params: dict[str, Any]
    is_default: bool = False


class TemplateItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    template_id: str
    name: str
    is_default: bool
    params: dict[str, Any]


class TemplateListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    templates: list[TemplateItem]


class TemplateCreated(BaseModel):
    model_config = ConfigDict(extra="forbid")
    template_id: str
    name: str
    is_default: bool


def register_layout_templates(app: FastAPI) -> None:
    @app.get("/api/layout/templates", response_model=TemplateListResponse)
    def teacher_templates(request: Request) -> JSONResponse:
        return _list(request, admin=False)

    @app.get("/api/admin/layout/templates", response_model=TemplateListResponse)
    def admin_templates(request: Request) -> JSONResponse:
        return _list(request, admin=True)

    @app.post("/api/admin/layout/templates", response_model=TemplateCreated, status_code=201)
    def create(body: TemplateBody, request: Request) -> JSONResponse:
        return _create(body, request)

    @app.put("/api/admin/layout/templates/{template_id}", response_model=TemplateCreated)
    def update(template_id: str, body: TemplateBody, request: Request) -> JSONResponse:
        return _update(template_id, body, request)

    @app.post("/api/admin/layout/templates/{template_id}/default", response_model=TemplateCreated)
    def default(template_id: str, request: Request) -> JSONResponse:
        return _default(template_id, request)

    @app.delete("/api/admin/layout/templates/{template_id}", response_model=TemplateCreated)
    def delete(template_id: str, request: Request) -> JSONResponse:
        return _delete(template_id, request)


def _list(request: Request, *, admin: bool) -> JSONResponse:
    if admin:
        refused = admin_only(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
    listed = list_templates(request.app.state.loop.templates)
    if isinstance(listed, Err):
        return error_response(request.state.request_id, listed)
    body = TemplateListResponse.model_validate({"templates": listed.value})
    return JSONResponse(body.model_dump())


def _create(body: TemplateBody, request: Request) -> JSONResponse:
    refused = admin_only(request.state.actor)
    if refused is not None:
        return error_response(request.state.request_id, refused)
    result = create_template(
        body.name,
        body.params,
        body.is_default,
        request.state.actor.user_id,
        request.app.state.loop.templates,
    )
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    _audit(request, "layout_template_created", result.value.template_id, result.value.name)
    return JSONResponse(_created(result.value.template_id, result.value.name, result.value.is_default), status_code=201)


def _update(template_id: str, body: TemplateBody, request: Request) -> JSONResponse:
    refused = admin_only(request.state.actor)
    if refused is not None:
        return error_response(request.state.request_id, refused)
    result = update_template(
        template_id,
        body.name,
        body.params,
        body.is_default,
        request.state.actor.user_id,
        request.app.state.loop.templates,
    )
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    _audit(request, "layout_template_updated", result.value.template_id, result.value.name)
    return JSONResponse(_created(result.value.template_id, result.value.name, result.value.is_default))


def _default(template_id: str, request: Request) -> JSONResponse:
    refused = admin_only(request.state.actor)
    if refused is not None:
        return error_response(request.state.request_id, refused)
    result = make_default(template_id, request.state.actor.user_id, request.app.state.loop.templates)
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    _audit(request, "layout_template_default_set", result.value, "")
    return JSONResponse(TemplateCreated(template_id=result.value, name="", is_default=True).model_dump())


def _delete(template_id: str, request: Request) -> JSONResponse:
    refused = admin_only(request.state.actor)
    if refused is not None:
        return error_response(request.state.request_id, refused)
    result = remove_template(template_id, request.app.state.loop.templates)
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    _audit(request, "layout_template_deleted", result.value, "")
    return JSONResponse(TemplateCreated(template_id=result.value, name="", is_default=False).model_dump())


def _created(template_id: str, name: str, is_default: bool) -> dict[str, object]:
    return TemplateCreated(template_id=template_id, name=name, is_default=is_default).model_dump()


def _audit(request: Request, action: str, template_id: str, detail: str) -> None:
    actor = request.state.actor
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
        target_kind="layout_template",
        target_id=template_id,
        audit=True,
        action=action,
        detail=detail,
    )
