"""Knowledge maintenance routes. Cards, textbook tree, and knowledge packs."""

from __future__ import annotations

import json

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

from backend.bootstrap.http_errors import error_response
from backend.bootstrap.routes_maintain import _point_body
from backend.identity.application.guard import admin_only, signed_in
from backend.identity.application.notes import note, started
from backend.identity.application.roster_sheet import SheetFault, multipart_parts
from backend.kernel.result import Err
from backend.knowledge.models import KnowledgeCard, KnowledgeFault, KnowledgePoint, Method, TextbookNode
from backend.knowledge.pack_io import safe_filename

_LIMIT = 10 * 1024 * 1024


class MethodBody(BaseModel):
    method_id: str
    subject_id: str
    display_name: str


class MergeBody(BaseModel):
    target_point_id: str


class NodeBody(BaseModel):
    node_id: str
    subject_id: str
    edition: str = ""
    volume: str = ""
    parent_id: str = ""
    node_type: str
    title: str
    sort_order: int = 0
    status: str = "approved"


class LessonPointsBody(BaseModel):
    point_ids: list[str] = []


class CardBody(BaseModel):
    card_id: str
    card_type: str
    subject_id: str
    title: str
    scope: str = "org_standard"
    point_ids: list[str] = []
    method_id: str = ""
    origin: str = "manual"
    status: str = ""
    sections: list[dict[str, str]] = []
    source_book: str = ""
    source_page: str = ""
    source_ref: str = ""
    ocr_crop_file_id: str = ""
    confidence: float | None = None
    uncertainty_reason: str = ""


class VersionBody(BaseModel):
    title: str
    sections: list[dict[str, str]] = []
    source_book: str = ""
    source_page: str = ""
    is_major_revision: bool = False
    ocr_crop_file_id: str = ""
    confidence: float | None = None
    uncertainty_reason: str = ""


def register_knowledge(app: FastAPI) -> None:
    from backend.bootstrap.routes_knowledge_review import attach_knowledge_review

    attach_knowledge_review(app)

    @app.get("/api/knowledge/points/{point_id}/impact")
    def point_impact(point_id: str, request: Request) -> JSONResponse:
        refused = signed_in(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        return _call(request, "knowledge_point", point_id, lambda bank: bank.impact(point_id), write=False)

    @app.delete("/api/knowledge/points/{point_id}")
    def point_delete(point_id: str, request: Request) -> JSONResponse:
        refused = admin_only(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        role, _user = _who(request)
        return _call(request, "knowledge_point", point_id, lambda bank: bank.delete_point(point_id, role) or {"point_id": point_id, "deleted": True})

    @app.post("/api/knowledge/points/{point_id}/retire")
    def point_retire(point_id: str, request: Request) -> JSONResponse:
        refused = admin_only(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        role, _user = _who(request)
        return _call(request, "knowledge_point", point_id, lambda bank: _point_body(bank.retire_point(point_id, role)))

    @app.post("/api/knowledge/points/{point_id}/merge")
    def point_merge(point_id: str, body: MergeBody, request: Request) -> JSONResponse:
        refused = admin_only(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        role, _user = _who(request)
        return _call(
            request,
            "knowledge_point",
            point_id,
            lambda bank: _point_body(bank.merge_point(point_id, body.target_point_id.strip(), role)),
            extra={"target_point_id": body.target_point_id.strip()},
        )

    @app.get("/api/knowledge/methods")
    def methods_list(request: Request, subject_id: str = "") -> JSONResponse:
        refused = signed_in(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        return _call(request, "knowledge_method", "", lambda bank: {"methods": [_method_body(row) for row in bank.list_methods(subject_id)]}, write=False)

    @app.post("/api/knowledge/methods")
    def methods_create(body: MethodBody, request: Request) -> JSONResponse:
        refused = admin_only(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        role, _user = _who(request)
        method = _method_of(body)
        return _call(request, "knowledge_method", method.method_id, lambda bank: _method_body(bank.create_method(method, role)))

    @app.put("/api/knowledge/methods/{method_id}")
    def methods_update(method_id: str, body: MethodBody, request: Request) -> JSONResponse:
        refused = admin_only(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        role, _user = _who(request)
        return _call(
            request,
            "knowledge_method",
            method_id,
            lambda bank: _method_body(bank.update_method(method_id, body.subject_id.strip(), body.display_name.strip(), role)),
        )

    @app.delete("/api/knowledge/methods/{method_id}")
    def methods_delete(method_id: str, request: Request) -> JSONResponse:
        refused = admin_only(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        role, _user = _who(request)
        return _call(request, "knowledge_method", method_id, lambda bank: bank.delete_method(method_id, role) or {"method_id": method_id, "deleted": True})

    @app.post("/api/knowledge/methods/{method_id}/retire")
    def methods_retire(method_id: str, request: Request) -> JSONResponse:
        refused = admin_only(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        role, _user = _who(request)
        return _call(request, "knowledge_method", method_id, lambda bank: _method_body(bank.retire_method(method_id, role)))

    @app.get("/api/knowledge/textbook/tree")
    def textbook_tree(request: Request, subject_id: str = "", edition: str = "", volume: str = "") -> JSONResponse:
        refused = signed_in(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        if not subject_id.strip():
            return error_response(request.state.request_id, Err("validation_failed", "validation_failed"))
        return _call(
            request,
            "textbook_node",
            subject_id,
            lambda bank: {"nodes": [_node_body(node, points) for node, points in bank.tree(subject_id, edition, volume)]},
            write=False,
        )

    @app.post("/api/knowledge/textbook/nodes")
    def textbook_create(body: NodeBody, request: Request) -> JSONResponse:
        refused = admin_only(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        node = _node_of(body)
        return _call(request, "textbook_node", node.node_id, lambda bank: _node_body(bank.create_node(node, "admin"), ()))

    @app.put("/api/knowledge/textbook/nodes/{node_id}")
    def textbook_update(node_id: str, body: NodeBody, request: Request) -> JSONResponse:
        refused = admin_only(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        body.node_id = node_id
        node = _node_of(body)
        return _call(request, "textbook_node", node_id, lambda bank: _node_body(bank.update_node(node, "admin"), ()))

    @app.delete("/api/knowledge/textbook/nodes/{node_id}")
    def textbook_delete(node_id: str, request: Request) -> JSONResponse:
        refused = admin_only(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        return _call(request, "textbook_node", node_id, lambda bank: bank.delete_node(node_id, "admin") or {"node_id": node_id, "deleted": True})

    @app.put("/api/knowledge/textbook/nodes/{node_id}/points")
    def textbook_points(node_id: str, body: LessonPointsBody, request: Request) -> JSONResponse:
        refused = admin_only(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        cleaned = tuple(item.strip() for item in body.point_ids if item.strip())
        return _call(
            request,
            "textbook_node",
            node_id,
            lambda bank: {"node_id": node_id, "point_ids": list(bank.set_lesson_points(node_id, cleaned, "admin"))},
            extra={"count": len(cleaned)},
        )

    @app.get("/api/knowledge/cards")
    def cards_list(
        request: Request,
        subject_id: str = "",
        point_id: str = "",
        method_id: str = "",
        card_type: str = "",
        scope: str = "",
        status: str = "",
    ) -> JSONResponse:
        refused = signed_in(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        role, user_id = _who(request)
        return _call(
            request,
            "knowledge_card",
            "",
            lambda bank: {
                "cards": [
                    _card_body(row)
                    for row in bank.list_cards(role, user_id, subject_id, point_id, method_id, card_type, scope, status)
                ]
            },
            write=False,
        )

    @app.get("/api/knowledge/cards/{card_id}")
    def cards_get(card_id: str, request: Request) -> JSONResponse:
        refused = signed_in(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        role, user_id = _who(request)
        return _call(request, "knowledge_card", card_id, lambda bank: _card_detail(*bank.get_card(role, user_id, card_id)), write=False)

    @app.get("/api/knowledge/cards/{card_id}/impact")
    def cards_impact(card_id: str, request: Request) -> JSONResponse:
        refused = signed_in(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        role, user_id = _who(request)
        return _call(request, "knowledge_card", card_id, lambda bank: bank.card_impact(role, user_id, card_id), write=False)

    @app.post("/api/knowledge/cards")
    def cards_create(body: CardBody, request: Request) -> JSONResponse:
        refused = signed_in(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        role, user_id = _who(request)
        card = _card_of(body)
        sections = _sections(body.sections)
        return _call(
            request,
            "knowledge_card",
            card.card_id,
            lambda bank: _detail_saved(
                bank,
                role,
                user_id,
                bank.create_card(
                    role,
                    user_id,
                    card,
                    sections,
                    body.source_book,
                    body.source_page,
                    body.ocr_crop_file_id,
                    body.confidence,
                    body.uncertainty_reason,
                ),
            ),
            extra={"version_no": 1},
        )

    @app.post("/api/knowledge/cards/{card_id}/versions")
    def cards_version(card_id: str, body: VersionBody, request: Request) -> JSONResponse:
        refused = signed_in(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        role, user_id = _who(request)
        sections = _sections(body.sections)
        return _call(
            request,
            "knowledge_card",
            card_id,
            lambda bank: _detail_saved(
                bank,
                role,
                user_id,
                bank.add_version(
                    role,
                    user_id,
                    card_id,
                    body.title,
                    sections,
                    body.source_book,
                    body.source_page,
                    body.is_major_revision,
                    body.ocr_crop_file_id,
                    body.confidence,
                    body.uncertainty_reason,
                ),
            ),
        )

    @app.post("/api/knowledge/cards/{card_id}/versions/{version_no}/approve")
    def cards_approve(card_id: str, version_no: int, request: Request) -> JSONResponse:
        refused = signed_in(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        role, user_id = _who(request)
        return _call(
            request,
            "knowledge_card",
            card_id,
            lambda bank: _detail_saved(bank, role, user_id, bank.approve_version(role, user_id, card_id, version_no)),
            extra={"version_no": version_no},
        )

    @app.post("/api/knowledge/cards/{card_id}/retire")
    def cards_retire(card_id: str, request: Request) -> JSONResponse:
        refused = signed_in(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        role, user_id = _who(request)
        return _call(request, "knowledge_card", card_id, lambda bank: _card_body(bank.retire_card(role, user_id, card_id)))

    @app.post("/api/admin/knowledge/pack/import")
    async def pack_import(
        request: Request,
        dry_run: int = 1,
        publish: int = 0,
        preview_token: str = "",
        expected_pack_sha256: str = "",
        expected_knowledge_revision: str = "",
        expected_plan_digest: str = "",
        operation_key: str = "",
    ) -> JSONResponse:
        refused = admin_only(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        raw, fields, failed = await _zip(request)
        if failed is not None:
            return error_response(request.state.request_id, failed)
        binding = {
            "preview_token": fields.get("preview_token") or preview_token,
            "expected_pack_sha256": fields.get("expected_pack_sha256") or expected_pack_sha256,
            "expected_knowledge_revision": fields.get("expected_knowledge_revision") or expected_knowledge_revision,
            "expected_plan_digest": fields.get("expected_plan_digest") or expected_plan_digest,
            "operation_key": fields.get("operation_key") or operation_key,
        }
        dry = _flag(fields.get("dry_run"), dry_run)
        live = _flag(fields.get("publish"), publish)
        role, user_id = _who(request)
        if dry:
            return await run_in_threadpool(
                _call, request, "knowledge_pack", "", lambda bank: bank.preview_pack(role, raw), write=False
            )
        return await run_in_threadpool(
            _call,
            request,
            "knowledge_pack",
            binding["operation_key"],
            lambda bank: bank.apply_pack(role, user_id, raw, binding, live == 1),
            extra={"publish": live},
        )

    @app.get("/api/admin/knowledge/pack/export")
    def pack_export(request: Request, subject_id: str = "", include_retired: int = 0) -> Response:
        refused = admin_only(request.state.actor)
        if refused is not None:
            return error_response(request.state.request_id, refused)
        role, _user = _who(request)
        bank = _bank(request)
        if bank is None:
            return error_response(request.state.request_id, Err("not_found", "not_found"))
        try:
            payload = bank.export_pack(role, subject_id, include_retired == 1)
        except KnowledgeFault as exc:
            return error_response(request.state.request_id, Err(exc.code, exc.code, exc.extra or None))
        name = safe_filename(subject_id)
        return Response(
            content=payload,
            media_type="application/zip",
            headers={"Content-Disposition": 'attachment; filename="' + name + '"'},
        )


def _call(request: Request, kind: str, target: str, work, write: bool = True, extra: dict | None = None) -> JSONResponse:
    bank = _bank(request)
    if bank is None:
        return error_response(request.state.request_id, Err("not_found", "not_found"))
    try:
        body = work(bank)
    except KnowledgeFault as exc:
        return error_response(request.state.request_id, Err(exc.code, exc.code, exc.extra or None))
    if write:
        _audit(request, kind, target, extra or {})
    return JSONResponse({} if body is None else body)


def _bank(request: Request) -> object | None:
    return getattr(request.app.state.loop, "knowledge_bank", None)


def _who(request: Request) -> tuple[str, str]:
    actor = request.state.actor
    return str(getattr(actor, "role", "")), str(getattr(actor, "user_id", ""))


def _audit(request: Request, kind: str, target: str, extra: dict) -> None:
    note(
        request.app.state.deps,
        request.state.request_id,
        started(),
        action=kind + "_changed",
        actor=request.state.actor,
        target_kind=kind,
        target_id=target,
        outcome="ok",
        detail=json.dumps(extra, ensure_ascii=True, sort_keys=True, default=str),
    )


def _method_of(body: MethodBody) -> Method:
    return Method(body.method_id.strip(), body.subject_id.strip(), body.display_name.strip())


def _method_body(method: Method) -> dict[str, object]:
    return {
        "method_id": method.method_id,
        "subject_id": method.subject_id,
        "display_name": method.display_name,
        "status": method.status,
        "current_version": method.current_version,
    }


def _node_of(body: NodeBody) -> TextbookNode:
    return TextbookNode(
        body.node_id.strip(),
        body.subject_id.strip(),
        body.edition.strip(),
        body.volume.strip(),
        body.parent_id.strip(),
        body.node_type.strip(),
        body.title.strip(),
        body.sort_order,
        body.status.strip() or "approved",
    )


def _node_body(node: TextbookNode, point_ids: tuple[str, ...]) -> dict[str, object]:
    return {
        "node_id": node.node_id,
        "subject_id": node.subject_id,
        "edition": node.edition,
        "volume": node.volume,
        "parent_id": node.parent_id,
        "node_type": node.node_type,
        "title": node.title,
        "sort_order": node.sort_order,
        "status": node.status,
        "point_ids": list(point_ids),
    }


def _card_of(body: CardBody) -> KnowledgeCard:
    return KnowledgeCard(
        body.card_id.strip(),
        body.card_type.strip(),
        body.subject_id.strip(),
        body.title.strip(),
        body.scope.strip() or "org_standard",
        "",
        tuple(item.strip() for item in body.point_ids if item.strip()),
        body.method_id.strip(),
        body.status.strip(),
        origin=body.origin.strip() or "manual",
        source_ref=body.source_ref.strip(),
    )


def _card_body(card: KnowledgeCard) -> dict[str, object]:
    return {
        "card_id": card.card_id,
        "card_type": card.card_type,
        "subject_id": card.subject_id,
        "title": card.title,
        "scope": card.scope,
        "owner_user_id": card.owner_user_id,
        "point_ids": list(card.point_ids),
        "method_id": card.method_id,
        "status": card.status,
        "active_version_no": card.active_version_no,
        "latest_version_no": card.latest_version_no,
        "origin": card.origin,
        "source_ref": card.source_ref,
        "created_by": card.created_by,
        "created_at": card.created_at,
    }


def _version_summary(version: object) -> dict[str, object]:
    return {
        "version_no": version.version_no,  # type: ignore[attr-defined]
        "title": version.title,  # type: ignore[attr-defined]
        "review_status": version.review_status,  # type: ignore[attr-defined]
        "is_major_revision": version.is_major_revision,  # type: ignore[attr-defined]
        "created_at": version.created_at,  # type: ignore[attr-defined]
        "approved_by": version.approved_by,  # type: ignore[attr-defined]
        "approved_at": version.approved_at,  # type: ignore[attr-defined]
        "ocr_crop_file_id": version.ocr_crop_file_id,  # type: ignore[attr-defined]
        "confidence": version.confidence,  # type: ignore[attr-defined]
        "uncertainty_reason": version.uncertainty_reason,  # type: ignore[attr-defined]
        "has_crop_image": bool(str(version.ocr_crop_file_id or "").strip()),  # type: ignore[attr-defined]
    }


def _version_full(version: object) -> dict[str, object]:
    body = _version_summary(version)
    body["sections"] = [{"heading": heading, "body": text} for heading, text in version.sections]  # type: ignore[attr-defined]
    body["source_book"] = version.source_book  # type: ignore[attr-defined]
    body["source_page"] = version.source_page  # type: ignore[attr-defined]
    body["created_by"] = version.created_by  # type: ignore[attr-defined]
    return body


def _detail_saved(bank: object, role: str, user_id: str, pair: tuple[object, object]) -> dict[str, object]:
    card, _version = pair
    stored, versions = bank.get_card(role, user_id, card.card_id)  # type: ignore[attr-defined]
    return _card_detail(stored, versions)


def _card_detail(card: KnowledgeCard, versions: tuple[object, ...]) -> dict[str, object]:
    active = next((item for item in versions if item.version_no == card.active_version_no), None)  # type: ignore[attr-defined]
    latest = versions[-1] if versions else None
    return {
        "card": _card_body(card),
        "active_version": None if active is None else _version_full(active),
        "latest_version": None if latest is None else _version_full(latest),
        "versions": [_version_full(item) for item in versions],
    }


def _sections(rows: list[dict[str, str]]) -> tuple[tuple[str, str], ...]:
    return tuple((str(row.get("heading") or ""), str(row.get("body") or "")) for row in rows)


def _flag(raw: str | None, fallback: int) -> int:
    if raw is None or raw == "":
        return 1 if int(fallback) else 0
    return 0 if str(raw) in {"0", "false", "False"} else 1


async def _zip(request: Request) -> tuple[bytes, dict[str, str], Err | None]:
    raw_length = request.headers.get("content-length")
    if raw_length is not None:
        try:
            if int(raw_length) > _LIMIT + 65536:
                return b"", {}, Err("payload_too_large", "payload_too_large")
        except ValueError:
            return b"", {}, Err("validation_failed", "validation_failed")
    content_type = request.headers.get("content-type", "")
    try:
        if "multipart/form-data" in content_type:
            payload, _name, fields = multipart_parts(content_type, await request.body())
        else:
            payload, fields = await request.body(), {}
    except SheetFault as exc:
        return b"", {}, Err("validation_failed", exc.message)
    if len(payload) > _LIMIT:
        return b"", {}, Err("payload_too_large", "payload_too_large")
    return payload, fields, None
