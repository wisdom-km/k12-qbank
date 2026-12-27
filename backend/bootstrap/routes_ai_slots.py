"""Admin AI slots. The first line of each route is admin_only. Keys are not logged."""

from __future__ import annotations

import json
import os

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from backend.ai.adapters.config_cipher import AesSlotCipher
from backend.ai.adapters.slot_probe import probe_slot
from backend.ai.application.slots import apply_update, probe_saved, public_document
from backend.bootstrap.http_errors import error_response
from backend.identity.application.guard import admin_only
from backend.kernel.result import Err, Ok


def register_ai_slots(app: FastAPI) -> None:
    app.state.ai_slot_probe = probe_slot

    @app.get("/api/admin/ai/slots")
    def list_slots(request: Request) -> JSONResponse:
        refused = admin_only(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        loop = request.app.state.loop
        moment = request.app.state.deps.clock.now()
        body = public_document(loop.ai_slots, AesSlotCipher(), moment)
        _audit(request, "ai_slot_read", "ok", "", "")
        return JSONResponse(body)

    @app.put("/api/admin/ai/slots/{slot_key}")
    async def update_slot(slot_key: str, request: Request) -> JSONResponse:
        refused = admin_only(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        try:
            payload = await request.json()
        except Exception:
            payload = None
        if not isinstance(payload, dict):
            return error_response(request.state.request_id, Err("validation_failed", "请求格式无效"))
        return await run_in_threadpool(_update, slot_key, payload, request)

    @app.post("/api/admin/ai/slots/{slot_key}/test")
    def test_slot(slot_key: str, request: Request) -> JSONResponse:
        refused = admin_only(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        loop = request.app.state.loop
        moment = request.app.state.deps.clock.now()
        probe = getattr(request.app.state, "ai_slot_probe", probe_slot)
        body = probe_saved(
            loop.ai_slots,
            AesSlotCipher(),
            slot_key,
            probe,
            development=_development(),
            moment=moment,
        )
        if body is None:
            return error_response(request.state.request_id, Err("not_found", "未知槽位"))
        outcome = "ok" if body["ok"] else "err"
        _audit(request, "ai_slot_tested", outcome, str(body["status"]), json.dumps({"slot_key": slot_key}))
        return JSONResponse(body)


def _update(slot_key: str, payload: dict[str, object], request: Request) -> JSONResponse:
    loop = request.app.state.loop
    moment = request.app.state.deps.clock.now()
    saved = apply_update(
        loop.ai_slots,
        AesSlotCipher(),
        slot_key,
        payload,
        str(request.state.actor.user_id),
        moment,
        development=_development(),
    )
    if isinstance(saved, Err):
        _audit(request, "ai_slot_updated", "err", saved.code, _detail(slot_key, {}))
        return error_response(request.state.request_id, saved)
    assert isinstance(saved, Ok)
    flags = saved.value
    _audit(request, "ai_slot_updated", "ok", "", _detail(slot_key, flags))
    return JSONResponse(flags)


def _development() -> bool:
    return os.environ.get("K12_ENV", "").strip() != "production"


def _detail(slot_key: str, flags: dict[str, object]) -> str:
    slot = flags.get("slot") if isinstance(flags.get("slot"), dict) else {}
    public = {
        "slot_key": slot_key,
        "provider": slot.get("provider", ""),
        "key_mode": slot.get("key_mode", ""),
        "enabled": bool(slot.get("enabled")),
        "key_changed": bool(flags.get("key_changed")),
        "key_cleared": bool(flags.get("key_cleared")),
    }
    return json.dumps(public, ensure_ascii=False)


def _audit(request: Request, action: str, outcome: str, reason: str, detail: str) -> None:
    deps = request.app.state.deps
    actor = request.state.actor
    deps.audit.commit(
        request_id=request.state.request_id,
        occurred_at=deps.clock.now(),
        actor_user_id=str(actor.user_id),
        actor_role=str(actor.role),
        action=action,
        target_kind="ai_slot",
        target_id="1",
        outcome=outcome,
        reason_code=reason,
        detail=detail,
    )
