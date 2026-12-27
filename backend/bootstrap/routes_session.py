"""Login, logout, and the current session. The cookie is HttpOnly."""

from __future__ import annotations

import os

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from backend.bootstrap.http_errors import error_response, run_use
from backend.bootstrap.synthetic import QUESTION_VERSION_ID
from backend.identity.api import LoginCommand
from backend.identity.application.client_hash import client_hashes
from backend.identity.application.login import login, logout
from backend.identity.application.passwords import change_own_password
from backend.identity.application.sessions import list_own_sessions
from backend.identity.application.roster import list_roster_students, student_card
from backend.identity.application.students import get_visible_student, list_visible_students
from backend.identity.application.synthetic_seed import session_students
from backend.kernel.result import Err, Ok


class LoginBody(BaseModel):
    username: str
    secret: str


class PasswordBody(BaseModel):
    old_secret: str
    new_secret: str


def register_session(app: FastAPI) -> None:
    @app.post("/api/login")
    def sign_in(body: LoginBody, request: Request) -> JSONResponse:
        return _sign_in(body, request)

    @app.post("/api/logout")
    def sign_out(request: Request) -> JSONResponse:
        return _sign_out(request)

    @app.get("/api/session")
    def current(request: Request) -> JSONResponse:
        return _current(request)

    @app.post("/api/account/password")
    def password(body: PasswordBody, request: Request) -> JSONResponse:
        return _password(body, request)

    @app.get("/api/account/sessions")
    def own_sessions(request: Request) -> JSONResponse:
        return _own_sessions(request)

    @app.get("/api/students")
    def students_visible(request: Request, status: str = "") -> JSONResponse:
        return _students_visible(request, status)

    @app.get("/api/students/{student_id}")
    def student_visible(student_id: str, request: Request) -> JSONResponse:
        return _student_visible(student_id, request)


def _sign_in(body: LoginBody, request: Request) -> JSONResponse:
    host = request.client.host if request.client is not None else ""
    agent = request.headers.get("user-agent", "")
    user_hash, ip_hash, agent_hash = client_hashes(body.username, host, agent)
    command = LoginCommand(body.username, body.secret, user_hash, ip_hash, agent_hash)
    deps = request.app.state.deps

    def work(db: object) -> Ok[object] | Err:
        signed = login(db, command, deps, request.state.request_id)
        if isinstance(signed, Err):
            return signed
        session = signed.value
        user = db.users.by_id(session.user_id)  # type: ignore[attr-defined]
        students = () if str(getattr(user, "role", "")) == "student" else session_students(db, session.user_id)
        return Ok((user, session, students, *_bound_student(db, user)))

    result = run_use(request, work)
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    user, session, students, student_id, student_name = result.value  # type: ignore[misc]
    response = JSONResponse(_session_body(user, session, students, student_id, student_name))
    _cookie(response, session.session_id)
    return response


def _sign_out(request: Request) -> JSONResponse:
    actor = request.state.actor
    session = request.state.session
    deps = request.app.state.deps
    result = run_use(
        request,
        lambda db: logout(db, actor, session.session_id, deps, request.state.request_id),
    )
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    response = JSONResponse({"ok": True})
    response.delete_cookie("k12_sid", path="/")
    return response


def _current(request: Request) -> JSONResponse:
    actor = request.state.actor
    session = request.state.session

    def work(db: object) -> Ok[object] | Err:
        user = db.users.by_id(actor.user_id)  # type: ignore[attr-defined]
        students = () if str(getattr(user, "role", "")) == "student" else session_students(db, actor.user_id)
        return Ok((user, students, *_bound_student(db, user)))

    result = run_use(request, work)
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    user, students, student_id, student_name = result.value  # type: ignore[misc]
    return JSONResponse(_session_body(user, session, students, student_id, student_name))


def _own_sessions(request: Request) -> JSONResponse:
    actor = request.state.actor
    deps = request.app.state.deps
    result = run_use(request, lambda db: list_own_sessions(db, actor, deps))
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    rows = [_public_session(row) for row in result.value]  # type: ignore[attr-defined]
    return JSONResponse({"sessions": rows})


def _students_visible(request: Request, status: str = "") -> JSONResponse:
    result = run_use(request, lambda db: _visible_cards(db, request, status))
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    return JSONResponse({"students": result.value})


def _student_visible(student_id: str, request: Request) -> JSONResponse:
    result = run_use(request, lambda db: _visible_card(db, request, student_id))
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    return JSONResponse(result.value)


def _public_session(row: object) -> dict[str, str]:
    issued = row.issued_at  # type: ignore[attr-defined]
    seen = row.last_seen_at  # type: ignore[attr-defined]
    return {
        "issued_at": issued.isoformat(),
        "last_seen_at": seen.isoformat(),
        "ip_hash_prefix": _hash_prefix(str(row.ip_hash)),  # type: ignore[attr-defined]
    }


def _hash_prefix(value: str) -> str:
    if len(value) < 8:
        return ""
    return value[:8]


def _password(body: PasswordBody, request: Request) -> JSONResponse:
    actor = request.state.actor
    deps = request.app.state.deps
    result = run_use(
        request,
        lambda db: change_own_password(
            db,
            actor,
            body.old_secret,
            body.new_secret,
            deps,
            request.state.request_id,
            keep_session_id=str(request.state.session.session_id),
        ),
    )
    if isinstance(result, Err) and result.code == "invalid_credentials":
        # The session is valid. A 401 here would send a signed-in teacher back to the login page.
        result = Err("current_password_wrong", "当前密码不正确")
    if isinstance(result, Err):
        return error_response(request.state.request_id, result)
    return JSONResponse({"ok": True})


def _bound_student(db: object, user: object) -> tuple[str, str]:
    """The student behind this account, with the name to greet them by."""
    if str(getattr(user, "role", "")) != "student":
        return "", ""
    links = getattr(db, "links", None)
    if links is None:
        return "", ""
    row = links.by_user(user.user_id)  # type: ignore[attr-defined]
    if row is None or str(getattr(row, "status", "")) != "active":
        return "", ""
    student = db.students.by_id(str(row.student_id))  # type: ignore[attr-defined]
    return str(row.student_id), str(getattr(student, "name", "") or "")


def _session_body(user: object, session: object, students: tuple[str, ...], student_id: str = "", student_name: str = "") -> dict[str, object]:
    role = str(user.role)  # type: ignore[attr-defined]
    body: dict[str, object] = {
        "actor_teacher_id": user.user_id,  # type: ignore[attr-defined]
        "user_id": user.user_id,  # type: ignore[attr-defined]
        "role": role,
        "display_name": user.username,  # type: ignore[attr-defined]
        "csrf_token": session.csrf_token,  # type: ignore[attr-defined]
        "student_ids": [] if role == "student" else list(students),
        "question_version_id": QUESTION_VERSION_ID,
        "legacy_confirm_enabled": not _production(),
        "student_roster_scope": "school" if role == "admin" else str(getattr(user, "student_roster_scope", "none") or "none"),
        "can_view_all_subjects": bool(getattr(user, "can_view_all_subjects", False)),
        "must_change_secret": bool(getattr(user, "must_change_password", False)),
    }
    if role == "student":
        body["student_id"] = student_id
        body["student_name"] = student_name
    return body


def _visible_cards(db: object, request: Request, status: str) -> Ok[object] | Err:
    if status.strip():
        found = list_roster_students(db, request.state.actor, status.strip())
    else:
        found = list_visible_students(db, request.state.actor)
    if isinstance(found, Err):
        return found
    today = request.app.state.deps.clock.now().date()
    return Ok([student_card(db, row, today) for row in found.value])


def _visible_card(db: object, request: Request, student_id: str) -> Ok[object] | Err:
    found = get_visible_student(db, request.state.actor, student_id)
    if isinstance(found, Err):
        return found
    today = request.app.state.deps.clock.now().date()
    return Ok(student_card(db, found.value, today))


def _production() -> bool:
    return os.environ.get("K12_ENV", "").strip() == "production"


def _cookie(response: JSONResponse, session_id: str) -> None:
    response.set_cookie(
        key="k12_sid",
        value=session_id,
        httponly=True,
        samesite="lax",
        secure=os.environ.get("K12_SESSION_SECURE") == "1",
        path="/",
    )
