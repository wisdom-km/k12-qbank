"""Report draft and the parent share portal. Public routes have no session."""

from __future__ import annotations

import json
import os
import time
from types import SimpleNamespace

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from backend.ai.adapters.config_cipher import AesSlotCipher
from backend.ai.adapters.text_complete import TextCompleteError, post_completion
from backend.ai.application.text_channel import choose_text_channel, parse_model_object, unconfigured_message
from backend.bootstrap.http_errors import error_response, run_use
from backend.identity.application.academic_admin import issue_stamp, term_for_date
from backend.identity.application.branding import brand_json
from backend.identity.application.notes import note
from backend.kernel.result import Err, Ok
from backend.practice.application.growth_archive import read_growth_report
from backend.practice.application.parent_share import (
    create_link,
    describe_link,
    list_links,
    parent_document,
    revoke_link,
    unlock_link,
)
from backend.practice.application.report_draft import draft_from_model, mock_draft, prepare_draft, prompt_messages

_URL_MESSAGE = "接口地址只允许公网 https。开发环境可以填写 http://127.0.0.1"
_DRAFT_FAILED = "学情草稿暂时无法生成"
_PARENT = SimpleNamespace(
    user_id="parent-portal",
    role="admin",
    username="parent-portal",
    student_roster_scope="school",
    can_view_all_subjects=True,
)


def register_report_share(app: FastAPI) -> None:
    app.state.draft_complete = send_draft

    @app.post("/api/practice/students/{student_id}/report/ai-draft")
    async def ai_draft(student_id: str, request: Request) -> JSONResponse:
        payload = await _body(request)
        if not isinstance(payload, dict):
            return error_response(request.state.request_id, Err("validation_failed", "validation_failed"))
        # The model may take 30 seconds. On the event loop that would stop every other request.
        return await run_in_threadpool(_draft, student_id, payload, request)

    def _draft(student_id: str, payload: dict[str, object], request: Request) -> JSONResponse:
        def work(db: object) -> Ok[object] | Err:
            scope = str(payload.get("scope") or "").strip()
            subject_id = str(payload.get("subject_id") or "").strip()
            term = _frozen_term(request, db, student_id, scope, str(payload.get("term_key") or ""))

            def load() -> Ok[object] | Err:
                return _growth(request, db, request.state.actor, student_id, subject_id, scope or "term", term)

            return prepare_draft(
                request.state.actor,
                student_id,
                subject_id,
                scope,
                term,
                db.grants,  # type: ignore[attr-defined]
                load,
            )

        prepared = run_use(request, work)
        if isinstance(prepared, Err):
            return error_response(request.state.request_id, prepared)
        envelope = prepared.value
        if not isinstance(envelope, dict) or not isinstance(envelope.get("packet"), dict):
            return error_response(request.state.request_id, Err("validation_failed", "validation_failed"))
        packet = envelope["packet"]
        channel = _channel(request)
        if channel["mode"] == "unconfigured":
            return error_response(
                request.state.request_id,
                Err("text_slot_unconfigured", unconfigured_message()),
            )
        if channel["mode"] == "rejected":
            return error_response(request.state.request_id, Err("base_url_rejected", _URL_MESSAGE))
        if channel["mode"] == "mock":
            body = mock_draft(packet)
        else:
            try:
                text = request.app.state.draft_complete(channel, prompt_messages(packet))
            except TextCompleteError:
                return error_response(request.state.request_id, Err("model_output_invalid", _DRAFT_FAILED))
            parsed = parse_model_object(str(text))
            if isinstance(parsed, Err):
                return error_response(request.state.request_id, parsed)
            body = draft_from_model(parsed.value, str(channel.get("model_name") or ""))
        _note(
            request,
            "report_ai_draft_generated",
            "student",
            student_id,
            {
                "subject_id": envelope["subject_id"],
                "scope": envelope["scope"],
                "term_key": envelope["term_key"],
                "source": body["source"],
            },
        )
        return JSONResponse(body)

    @app.post("/api/practice/students/{student_id}/report/shares")
    async def create_share(student_id: str, request: Request) -> JSONResponse:
        payload = await _body(request)
        return await run_in_threadpool(_create, student_id, payload, request)

    def _create(student_id: str, payload: object, request: Request) -> JSONResponse:
        def work(db: object) -> Ok[object] | Err:
            body = dict(payload) if isinstance(payload, dict) else payload
            if isinstance(body, dict):
                scope = str(body.get("scope") or "").strip()
                body["term_key"] = _frozen_term(request, db, student_id, scope, str(body.get("term_key") or ""))
                body["scope"] = scope
            return create_link(
                request.state.actor,
                student_id,
                body,
                db.grants,  # type: ignore[attr-defined]
                request.app.state.loop.parent_shares,
                request.app.state.deps.clock.now(),
            )

        made = run_use(request, work)
        if isinstance(made, Err):
            return error_response(request.state.request_id, made)
        value = made.value
        if not isinstance(value, dict):
            return error_response(request.state.request_id, Err("validation_failed", "validation_failed"))
        detail = {
            "share_id": value["share_id"],
            "subject_id": value["subject_id"],
            "scope": value["scope"],
            "term_key": value["term_key"],
            "expires_days": value["expires_days"],
        }
        if value.get("include_name") is True:
            detail["include_name"] = True
        _note(request, "parent_share_created", "student", student_id, detail)
        return JSONResponse(
            {
                "share_id": value["share_id"],
                "share_url": value["share_url"],
                "passcode": value["passcode"],
                "expires_at": value["expires_at"],
                "include_name": value["include_name"],
                "scope": value["scope"],
                "term_key": value["term_key"],
            }
        )

    @app.get("/api/practice/students/{student_id}/report/shares")
    def list_shares(student_id: str, request: Request, subject_id: str = "") -> JSONResponse:
        def work(db: object) -> Ok[object] | Err:
            return list_links(
                request.state.actor,
                student_id,
                subject_id,
                db.grants,  # type: ignore[attr-defined]
                request.app.state.loop.parent_shares,
                request.app.state.deps.clock.now(),
            )

        return _json(request, run_use(request, work))

    @app.post("/api/practice/shares/{share_id}/revoke")
    def revoke_share(share_id: str, request: Request) -> JSONResponse:
        def work(db: object) -> Ok[object] | Err:
            return revoke_link(
                request.state.actor,
                share_id,
                db.grants,  # type: ignore[attr-defined]
                request.app.state.loop.parent_shares,
                request.app.state.deps.clock.now(),
            )

        found = run_use(request, work)
        if isinstance(found, Err):
            return error_response(request.state.request_id, found)
        value = found.value
        if isinstance(value, dict) and value.get("changed") is True:
            _note(
                request,
                "parent_share_revoked",
                "student",
                str(value.get("student_id") or ""),
                {"share_id": value.get("share_id"), "subject_id": value.get("subject_id")},
            )
        return JSONResponse({"revoked": True})

    @app.get("/api/public/shares/{token}/meta")
    def share_meta(token: str, request: Request) -> JSONResponse:
        loop = request.app.state.loop
        brand = brand_json(loop.branding)
        described = describe_link(loop.parent_shares, token, request.app.state.deps.clock.now())
        return JSONResponse(
            {
                "org_name": brand.get("org_name"),
                "org_slogan": brand.get("org_slogan"),
                "logo_url": brand.get("logo_url"),
                "status": described["status"],
                "needs_passcode": described["needs_passcode"],
            }
        )

    @app.post("/api/public/shares/{token}/unlock")
    async def share_unlock(token: str, request: Request) -> JSONResponse:
        payload = await _body(request)
        return await run_in_threadpool(_unlock, token, payload, request)

    def _unlock(token: str, payload: object, request: Request) -> JSONResponse:
        code = payload.get("passcode") if isinstance(payload, dict) else None
        loop = request.app.state.loop
        opened = unlock_link(loop.parent_shares, token, code, request.app.state.deps.clock.now())
        if isinstance(opened, Err):
            return error_response(request.state.request_id, opened)
        flags = opened.value

        def work(db: object) -> Ok[object] | Err:
            found = _growth(
                request,
                db,
                _PARENT,
                str(flags["student_id"]),
                str(flags["subject_id"]),
                str(flags["scope"]),
                str(flags["term_key"]),
            )
            if isinstance(found, Err):
                return found
            report = found.value
            if not isinstance(report, dict):
                return Err("not_found", "链接不存在")
            return Ok(parent_document(flags, report, brand_json(loop.branding)))

        return _json(request, run_use(request, work))


def send_draft(channel: dict[str, object], messages: list[dict[str, str]]) -> str:
    return post_completion(
        str(channel.get("base_url") or ""),
        str(channel.get("model_name") or ""),
        str(channel.get("api_key") or ""),
        float(channel.get("timeout_sec") or 30),
        messages,
    )


def _channel(request: Request) -> dict[str, object]:
    loop = request.app.state.loop
    return choose_text_channel(
        loop.ai_slots,
        AesSlotCipher(),
        env=os.environ.get("K12_ENV", ""),
        provider=os.environ.get("K12_AI_PROVIDER", ""),
    )


def _frozen_term(request: Request, db: object, student_id: str, scope: str, term_key: str) -> str:
    if scope == "all":
        return ""
    if scope != "term":
        return term_key.strip()
    chosen = term_key.strip()
    if chosen:
        return chosen
    stamp = issue_stamp(db, student_id, request.app.state.deps.clock.now().date())
    return str(stamp.get("term_key") or "")


def _share_term_of(db: object):
    def term_of(day: object) -> str:
        return term_for_date(db, day)  # type: ignore[arg-type]

    return term_of


def _growth(
    request: Request,
    db: object,
    actor: object,
    student_id: str,
    subject_id: str,
    scope: str,
    term_key: str,
) -> Ok[object] | Err:
    loop = request.app.state.loop
    return read_growth_report(
        actor,
        student_id,
        subject_id,
        loop.auth,
        loop.practice,
        loop.approvals,
        students=db.students,  # type: ignore[attr-defined]
        grants=db.grants,  # type: ignore[attr-defined]
        items=loop.items,
        decisions=loop.decisions,
        books=loop.books,
        reports=loop.reports,
        scope=scope or "term",
        term_key=term_key,
        knowledge_points=loop.knowledge_points,
        knowledge_tagger=loop.knowledge_tagger,
        term_of_date=_share_term_of(db),
    )


def _note(request: Request, action: str, target_kind: str, target_id: str, detail: dict[str, object]) -> None:
    note(
        request.app.state.deps,
        request.state.request_id,
        time.perf_counter(),
        action=action,
        actor=getattr(request.state, "actor", None),
        target_kind=target_kind,
        target_id=target_id,
        outcome="ok",
        detail=json.dumps(detail, ensure_ascii=False, separators=(",", ":")),
    )


async def _body(request: Request) -> object:
    try:
        return await request.json()
    except Exception:
        return None


def _json(request: Request, result: Ok[object] | Err) -> JSONResponse:
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    return JSONResponse(result.value)  # type: ignore[arg-type]
