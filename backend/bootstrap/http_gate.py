"""Session and CSRF gate. Health and login stay open. Static files stay open."""

from __future__ import annotations

import re
import secrets

from fastapi import Request
from fastapi.responses import JSONResponse

from backend.bootstrap.http_errors import error_response, run_use
from backend.identity.api import Actor
from backend.identity.application.login import load_session
from backend.kernel.result import Err, Ok

_WRITE = {"POST", "PUT", "PATCH", "DELETE"}
_STUDENT_SELF = {
    ("GET", "/api/session"),
    ("POST", "/api/logout"),
    ("POST", "/api/account/password"),
    ("GET", "/api/account/sessions"),
}
_MAX_BODY = 1_048_576
_WHILE_CHANGING = {
    ("GET", "/api/session"),
    ("POST", "/api/logout"),
    ("POST", "/api/account/password"),
}


def gate(request: Request) -> JSONResponse | None:
    if _too_big(request):
        return error_response(request.state.request_id, Err("payload_too_large", "payload_too_large"))
    if _public(request):
        request.state.actor = None
        request.state.session = None
        return None
    user, session, failed = _session(request)
    if failed:
        return error_response(request.state.request_id, Err("store_failed", "the store failed"), status=500)
    if user is None or session is None or _student_closed(request, user):
        return error_response(request.state.request_id, Err("unauthenticated", "sign in"))
    if _student_forbidden(request, user):
        return error_response(request.state.request_id, Err("permission_denied", "permission_denied"))
    if _password_blocked(request, user):
        return error_response(request.state.request_id, Err("password_change_required", "password_change_required"))
    if request.method in _WRITE and not _csrf_ok(request, session.csrf_token):
        return error_response(request.state.request_id, Err("csrf", "csrf"))
    request.state.actor = Actor(
        user.user_id,
        user.role,
        user.username,
        student_roster_scope=str(getattr(user, "student_roster_scope", "none") or "none"),
        can_view_all_subjects=bool(getattr(user, "can_view_all_subjects", False)),
    )
    request.state.session = session
    return None


def _student_closed(request: Request, user: object) -> bool:
    if str(getattr(user, "role", "")) != "student":
        return False
    if str(getattr(user, "status", "")) != "active":
        return True
    found: dict[str, object] = {}

    def work(db: object) -> Ok[object] | Err:
        links = getattr(db, "links", None)
        found["link"] = None if links is None else links.by_user(user.user_id)  # type: ignore[attr-defined]
        return Ok(None)

    result = run_use(request, work)
    if isinstance(result, Err):
        return True
    link = found.get("link")
    return link is None or str(getattr(link, "status", "")) != "active"


def _student_forbidden(request: Request, user: object) -> bool:
    if str(getattr(user, "role", "")) != "student":
        return False
    path = request.url.path
    if path == "/api/student" or path.startswith("/api/student/"):
        return False
    return (request.method, path) not in _STUDENT_SELF


def _password_blocked(request: Request, user: object) -> bool:
    if not getattr(user, "must_change_password", False):
        return False
    return (request.method, request.url.path) not in _WHILE_CHANGING


def _intake_put(request: Request) -> bool:
    """The intake route enforces K12_INTAKE_MAX_BYTES. Other writes stay at 1 MiB."""
    if request.method != "PUT":
        return False
    path = request.url.path
    marker = "/pages/"
    return path.startswith("/api/practice/papers/") and marker in path and path.endswith("/intake")


def _public(request: Request) -> bool:
    path = request.url.path
    if path == "/health" and request.method == "GET":
        return True
    if path == "/api/login" and request.method == "POST":
        return True
    if request.method == "GET" and path in {"/api/branding", "/api/branding/logo"}:
        return True
    if path.startswith("/api/public/shares/") and request.method in {"GET", "POST"}:
        return True
    return not path.startswith("/api/")


def _roster_import(request: Request) -> bool:
    return request.method == "POST" and request.url.path == "/api/students/import"


def _pack_import(request: Request) -> bool:
    return request.method == "POST" and request.url.path == "/api/admin/knowledge/pack/import"


def _crop_upload(request: Request) -> bool:
    return request.method == "POST" and request.url.path == "/api/knowledge/crop-images"


def _evidence_upload(request: Request) -> bool:
    return request.method == "POST" and _EVIDENCE.fullmatch(request.url.path) is not None


_EVIDENCE = re.compile(r"^/api/practice/teaching/activities/[^/]+/evidence-image\Z")


def _too_big(request: Request) -> bool:
    limit = _body_limit(request)
    raw = request.headers.get("content-length")
    if limit is None or raw is None:
        return False
    try:
        return int(raw) > limit
    except ValueError:
        return True


def _body_limit(request: Request) -> int | None:
    """None means the route counts its own bytes."""
    if _intake_put(request):
        return None
    if _pack_import(request) or _crop_upload(request) or _evidence_upload(request):
        return 10 * 1024 * 1024 + 65536
    if _roster_import(request):
        return 2_200_000
    return _MAX_BODY


async def unsized_body(request: Request) -> JSONResponse | None:
    """A chunked body has no declared size, so count it here. The route then reads the same bytes."""
    limit = _body_limit(request)
    if limit is None or request.method not in _WRITE or "content-length" in request.headers:
        return None
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > limit:
            return error_response(request.state.request_id, Err("payload_too_large", "payload_too_large"))
    request._body = bytes(body)  # Starlette replays this to the route.
    return None


def _csrf_ok(request: Request, token: str) -> bool:
    header = request.headers.get("x-k12-csrf") or ""
    if len(header) != len(token):
        return False
    return secrets.compare_digest(header, token)


def _session(request: Request) -> tuple[object | None, object | None, bool]:
    sid = request.cookies.get("k12_sid", "")
    if not sid:
        return None, None, False
    found: dict[str, object] = {}

    def work(db: object) -> Ok[object] | Err:
        row = load_session(db, sid, request.app.state.deps)
        if row is None:
            return Ok(None)
        found["session"] = row
        found["user"] = db.users.by_id(row.user_id)  # type: ignore[attr-defined]
        return Ok(row)

    result = run_use(request, work)
    if isinstance(result, Err):
        return None, None, True
    user = found.get("user")
    session = found.get("session")
    if user is None or session is None:
        return None, None, False
    return user, session, False
