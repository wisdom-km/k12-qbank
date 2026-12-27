"""Institution brand HTTP. The public reads omit logo bytes."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, Response

from backend.bootstrap.http_errors import error_response
from backend.identity.application.branding import (
    brand_json,
    brand_logo,
    clear_brand_logo,
    save_brand_logo,
    save_brand_text,
)
from backend.identity.application.guard import admin_only
from backend.kernel.result import Err


def register_branding(app: FastAPI) -> None:
    @app.get("/api/branding")
    def read_brand(request: Request) -> JSONResponse:
        return JSONResponse(brand_json(request.app.state.loop.branding))

    @app.get("/api/branding/logo")
    def read_logo(request: Request) -> Response:
        found = brand_logo(request.app.state.loop.branding)
        if found is None:
            return error_response(request.state.request_id, Err("not_found", "not_found"))
        data, mime = found
        return Response(content=data, media_type=mime, headers={"X-Content-Type-Options": "nosniff"})

    @app.put("/api/admin/branding")
    async def write_brand(request: Request) -> JSONResponse:
        refused = admin_only(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        try:
            payload = await request.json()
        except Exception:
            payload = None
        saved = await run_in_threadpool(
            save_brand_text,
            request.app.state.loop.branding,
            payload,
            str(request.state.actor.user_id),
            request.app.state.deps.clock.now(),
        )
        if saved is None:
            return error_response(request.state.request_id, Err("validation_failed", "validation_failed"))
        await run_in_threadpool(_audit, request, "branding_updated", "ok", "")
        return JSONResponse(saved)

    @app.put("/api/admin/branding/logo")
    async def write_logo(request: Request) -> JSONResponse:
        refused = admin_only(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        declared = request.headers.get("content-type") or ""
        data = await request.body()
        saved = await run_in_threadpool(
            save_brand_logo,
            request.app.state.loop.branding,
            data,
            declared,
            str(request.state.actor.user_id),
            request.app.state.deps.clock.now(),
        )
        if saved is None:
            return error_response(request.state.request_id, Err("validation_failed", "validation_failed"))
        await run_in_threadpool(_audit, request, "branding_logo_updated", "ok", "")
        return JSONResponse(saved)

    @app.delete("/api/admin/branding/logo")
    def clear_logo(request: Request) -> JSONResponse:
        refused = admin_only(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        saved = clear_brand_logo(
            request.app.state.loop.branding,
            str(request.state.actor.user_id),
            request.app.state.deps.clock.now(),
        )
        _audit(request, "branding_logo_cleared", "ok", "")
        return JSONResponse(saved)


def _audit(request: Request, action: str, outcome: str, reason: str) -> None:
    deps = request.app.state.deps
    actor = request.state.actor
    deps.audit.commit(
        request_id=request.state.request_id,
        occurred_at=deps.clock.now(),
        actor_user_id=str(actor.user_id),
        actor_role=str(actor.role),
        action=action,
        target_kind="institution",
        target_id="1",
        outcome=outcome,
        reason_code=reason,
        detail="",
    )
