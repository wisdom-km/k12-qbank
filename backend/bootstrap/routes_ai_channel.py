"""AI channel status and the admin connectivity probe. No key leaves this module."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from backend.ai.adapters.connection_probe import live_probe
from backend.ai.application.channel import channel_status, probe_channel
from backend.bootstrap.http_errors import error_response
from backend.identity.application.guard import admin_only, signed_in


def register_ai_channel(app: FastAPI) -> None:
    app.state.ai_probe = live_probe

    @app.get("/api/ai/status")
    def ai_status(request: Request) -> JSONResponse:
        refused = signed_in(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        loop = request.app.state.loop
        moment = request.app.state.deps.clock.now()
        body = channel_status(loop.ai_runs, moment)
        kind = getattr(loop.model, "channel_kind", None)
        body["live_channel"] = kind() if callable(kind) else "unconfigured"
        return JSONResponse(body)

    @app.post("/api/admin/ai/test-connection")
    def test_connection(request: Request) -> JSONResponse:
        refused = admin_only(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        probe = getattr(request.app.state, "ai_probe", live_probe)
        body = probe_channel(probe)
        outcome = "ok" if body["ok"] else "err"
        _audit(request, outcome, str(body["status"]))
        return JSONResponse(body)


def _audit(request: Request, outcome: str, reason: str) -> None:
    deps = request.app.state.deps
    actor = request.state.actor
    deps.audit.commit(
        request_id=request.state.request_id,
        occurred_at=deps.clock.now(),
        actor_user_id=str(actor.user_id),
        actor_role=str(actor.role),
        action="ai_connection_tested",
        target_kind="institution",
        target_id="1",
        outcome=outcome,
        reason_code=reason,
        detail="",
    )
