"""OCR and AI draft review. Crop bytes stay behind a card version."""

from __future__ import annotations

import hashlib
import json

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

from backend.bootstrap.http_errors import error_response
from backend.identity.application.guard import admin_only, signed_in
from backend.identity.application.roster_sheet import SheetFault, multipart_parts
from backend.kernel.result import Err
from backend.knowledge.models import KnowledgeFault

_LIMIT = 10 * 1024 * 1024
_PNG = b"\x89PNG"
_JPEG = b"\xff\xd8\xff"


class BindingBody(BaseModel):
    point_ids: list[str] = []
    method_id: str = ""


def attach_knowledge_review(app: FastAPI) -> None:
    from backend.bootstrap.routes_knowledge import (
        _audit,
        _bank,
        _call,
        _card_body,
        _detail_saved,
        _version_full,
        _version_summary,
        _who,
    )

    @app.post("/api/knowledge/crop-images")
    async def crop_upload(request: Request) -> JSONResponse:
        refused = admin_only(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        payload, failed = await _crop_bytes(request)
        if failed is not None:
            return error_response(request.state.request_id, failed)
        if not _image_kind(payload):
            return error_response(request.state.request_id, Err("not_image", "not_image"))
        return await run_in_threadpool(keep_crop, payload, request)

    def keep_crop(payload: bytes, request: Request) -> JSONResponse:
        files = getattr(request.app.state.loop, "files", None)
        store = getattr(files, "store_bytes", None)
        if store is None:
            return error_response(request.state.request_id, Err("not_found", "not_found"))
        file_id = "kcrop-" + hashlib.sha256(payload).hexdigest()[:16]
        store(file_id, payload)
        if files.read(file_id) is None:
            return error_response(request.state.request_id, Err("file_missing", "file_missing"))
        _audit(request, "knowledge_crop", file_id, {})
        return JSONResponse({"file_id": file_id})

    @app.get("/api/knowledge/cards/{card_id}/versions/{version_no}/crop-image")
    def crop_image(card_id: str, version_no: int, request: Request) -> Response:
        refused = signed_in(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        bank = _bank(request)
        if bank is None:
            return error_response(request.state.request_id, Err("not_found", "not_found"))
        role, user_id = _who(request)
        try:
            _card, versions = bank.get_card(role, user_id, card_id)
        except KnowledgeFault as exc:
            return error_response(request.state.request_id, Err(exc.code, exc.code, exc.extra or None))
        version = next((item for item in versions if item.version_no == version_no), None)
        file_id = "" if version is None else str(version.ocr_crop_file_id or "").strip()
        if not file_id.startswith("kcrop-"):
            return error_response(request.state.request_id, Err("not_found", "not_found"))
        read = getattr(getattr(request.app.state.loop, "files", None), "read", None)
        data = None if read is None else read(file_id)
        media = _media(data)
        if data is None or media == "":
            return error_response(request.state.request_id, Err("not_found", "not_found"))
        return Response(content=data, media_type=media, headers={"X-Content-Type-Options": "nosniff"})

    @app.get("/api/knowledge/review-queue")
    def review_queue(request: Request, subject_id: str = "") -> JSONResponse:
        refused = admin_only(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        role, _user_id = _who(request)
        return _call(
            request,
            "knowledge_review",
            subject_id,
            lambda bank: {
                "items": [_queue_body(item, _card_body, _version_full, _version_summary) for item in bank.review_queue(role, subject_id)]
            },
            write=False,
        )

    @app.put("/api/knowledge/cards/{card_id}/binding")
    def cards_binding(card_id: str, body: BindingBody, request: Request) -> JSONResponse:
        refused = signed_in(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        role, user_id = _who(request)
        points = tuple(item.strip() for item in body.point_ids if item.strip())
        method_id = body.method_id.strip()
        return _call(
            request,
            "knowledge_card",
            card_id,
            lambda bank: _detail_saved(
                bank,
                role,
                user_id,
                (bank.bind_card(role, user_id, card_id, points, method_id), None),
            ),
            extra={"point_count": len(points)},
        )

    @app.post("/api/knowledge/cards/{card_id}/versions/{version_no}/reject")
    async def cards_reject(card_id: str, version_no: int, request: Request) -> JSONResponse:
        refused = admin_only(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        failed = await _reason(request)
        if failed is not None:
            return error_response(request.state.request_id, failed)
        role, user_id = _who(request)
        return await run_in_threadpool(
            _call,
            request,
            "knowledge_card",
            card_id,
            lambda bank: _detail_saved(
                bank,
                role,
                user_id,
                bank.reject_version(role, user_id, card_id, version_no),
            ),
            extra={"version_no": version_no},
        )


def _queue_body(item: dict, card_body, version_full, version_summary) -> dict[str, object]:
    active = item["active"]
    return {
        "card": card_body(item["card"]),
        "pending_version": version_full(item["pending"]),
        "active_version": None if active is None else version_summary(active),
        "similar_points": list(item["similar_points"]),
    }


async def _crop_bytes(request: Request) -> tuple[bytes, Err | None]:
    raw_length = request.headers.get("content-length")
    if raw_length is not None:
        try:
            if int(raw_length) > _LIMIT + 65536:
                return b"", Err("payload_too_large", "payload_too_large")
        except ValueError:
            return b"", Err("validation_failed", "validation_failed")
    content_type = request.headers.get("content-type", "")
    body = await request.body()
    if "multipart/form-data" in content_type:
        try:
            payload, _name, _fields = multipart_parts(content_type, body)
        except SheetFault as exc:
            return b"", Err("validation_failed", exc.message)
    else:
        payload = body
    if len(payload) > _LIMIT:
        return b"", Err("payload_too_large", "payload_too_large")
    return payload, None


async def _reason(request: Request) -> Err | None:
    raw = await request.body()
    if not raw.strip():
        return None
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return Err("validation_failed", "validation_failed")
    if not isinstance(payload, dict):
        return Err("validation_failed", "validation_failed")
    return None


def _image_kind(data: bytes) -> str:
    if data.startswith(_PNG):
        return "png"
    if data.startswith(_JPEG):
        return "jpeg"
    return ""


def _media(data: bytes | None) -> str:
    if data is None:
        return ""
    if data.startswith(_PNG):
        return "image/png"
    if data.startswith(_JPEG):
        return "image/jpeg"
    return ""
