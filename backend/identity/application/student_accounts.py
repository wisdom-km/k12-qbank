"""Admin issues one login for one student. The password never enters the audit row."""

from __future__ import annotations

import uuid
from datetime import datetime

from backend.identity.application.conflict import Conflict
from backend.identity.application.deps import Deps
from backend.identity.application.guard import admin_only
from backend.identity.application.notes import note, started
from backend.identity.application.sessions import revoke_all_sessions_for
from backend.identity.domain.records import User
from backend.identity.domain.rules import password_ok, username_ok
from backend.identity.domain.student_link import StudentAccountLink
from backend.kernel.result import Err, Ok

_STATUSES = frozenset({"active", "disabled"})


def issue_student_account(
    db: object,
    actor: object,
    student_id: str,
    login_name: str,
    secret: str,
    deps: Deps,
    request_id: str,
) -> Ok[dict[str, str]] | Err:
    mark = started()
    refused = admin_only(actor)
    if refused is not None:
        _note(deps, request_id, mark, actor, "", "issue_student_account", "permission_denied")
        return refused
    student = db.students.by_id(student_id)  # type: ignore[attr-defined]
    if student is None:
        _note(deps, request_id, mark, actor, "", "issue_student_account", "not_found")
        return Err("not_found", "not_found")
    if db.links.by_student(student_id) is not None:  # type: ignore[attr-defined]
        _note(deps, request_id, mark, actor, "", "issue_student_account", "validation_failed")
        return Err("validation_failed", "validation_failed")
    username = login_name_for(login_name, str(getattr(student, "external_id", "") or ""))
    if username is None:
        _note(deps, request_id, mark, actor, "", "issue_student_account", "validation_failed")
        return Err("validation_failed", "validation_failed")
    if not password_ok(secret):
        _note(deps, request_id, mark, actor, "", "issue_student_account", "weak_password")
        return Err("weak_password", "weak_password")
    if db.users.by_username(username) is not None:  # type: ignore[attr-defined]
        _note(deps, request_id, mark, actor, "", "issue_student_account", "username_taken")
        return Err("username_taken", "username_taken")
    return _insert_account(db, actor, student_id, username, deps.hasher.hash(secret), deps, request_id, mark)


def issue_with_hash(
    db: object, actor: object, student_id: str, password_hash: str, deps: Deps, request_id: str
) -> Ok[dict[str, str]] | Err:
    """One login of a batch. The caller has checked the student and hashed the password."""
    student = db.students.by_id(student_id)  # type: ignore[attr-defined]
    username = login_name_for("", str(getattr(student, "external_id", "") or ""))
    if username is None:
        return Err("validation_failed", "validation_failed")
    return _insert_account(db, actor, student_id, username, password_hash, deps, request_id, started())


def _insert_account(
    db: object,
    actor: object,
    student_id: str,
    username: str,
    password_hash: str,
    deps: Deps,
    request_id: str,
    mark: float,
) -> Ok[dict[str, str]] | Err:
    now = deps.clock.now()
    user = User(
        user_id=str(uuid.uuid4()),
        username=username,
        role="student",
        status="active",
        password_hash=password_hash,
        password_algo="argon2id",
        created_at=now,
        updated_at=now,
    )
    link = StudentAccountLink(
        student_id=student_id,
        user_id=user.user_id,
        status="active",
        created_by=str(getattr(actor, "user_id", "") or ""),
        created_at=now,
    )
    try:
        db.users.insert(user)  # type: ignore[attr-defined]
        db.links.insert(link)  # type: ignore[attr-defined]
    except Conflict as exc:
        _note(deps, request_id, mark, actor, user.user_id, "issue_student_account", exc.code)
        raise
    _note(deps, request_id, mark, actor, user.user_id, "issue_student_account", "")
    return Ok(_public(user.user_id, username, student_id, "active"))


def reset_student_password(
    db: object,
    actor: object,
    student_id: str,
    secret: str,
    deps: Deps,
    request_id: str,
) -> Ok[dict[str, str]] | Err:
    mark = started()
    refused = admin_only(actor)
    if refused is not None:
        _note(deps, request_id, mark, actor, "", "reset_student_password", "permission_denied")
        return refused
    link = db.links.by_student(student_id)  # type: ignore[attr-defined]
    if link is None:
        _note(deps, request_id, mark, actor, "", "reset_student_password", "not_found")
        return Err("not_found", "not_found")
    if not password_ok(secret):
        _note(deps, request_id, mark, actor, link.user_id, "reset_student_password", "weak_password")
        return Err("weak_password", "weak_password")
    return reset_with_hash(db, actor, student_id, deps.hasher.hash(secret), deps, request_id)


def reset_with_hash(
    db: object, actor: object, student_id: str, password_hash: str, deps: Deps, request_id: str
) -> Ok[dict[str, str]] | Err:
    """Write a new password and close every open session of this student."""
    mark = started()
    link = db.links.by_student(student_id)  # type: ignore[attr-defined]
    if link is None:
        return Err("not_found", "not_found")
    now = deps.clock.now()
    db.users.update_password(link.user_id, password_hash, "argon2id", now)  # type: ignore[attr-defined]
    revoked = revoke_all_sessions_for(db, actor, link.user_id, deps, request_id)
    if isinstance(revoked, Err):
        return revoked
    _note(deps, request_id, mark, actor, link.user_id, "reset_student_password", "")
    user = db.users.by_id(link.user_id)  # type: ignore[attr-defined]
    return Ok(_public(link.user_id, str(user.username), student_id, str(link.status)))


def set_student_account_status(
    db: object,
    actor: object,
    student_id: str,
    status: str,
    deps: Deps,
    request_id: str,
) -> Ok[dict[str, str]] | Err:
    mark = started()
    refused = admin_only(actor)
    if refused is not None:
        _note(deps, request_id, mark, actor, "", "set_student_account_status", "permission_denied")
        return refused
    if status not in _STATUSES:
        _note(deps, request_id, mark, actor, "", "set_student_account_status", "validation_failed")
        return Err("validation_failed", "validation_failed")
    link = db.links.by_student(student_id)  # type: ignore[attr-defined]
    if link is None:
        _note(deps, request_id, mark, actor, "", "set_student_account_status", "not_found")
        return Err("not_found", "not_found")
    now = deps.clock.now()
    disabled_at = now if status == "disabled" else None
    db.users.set_status(link.user_id, status, now, disabled_at)  # type: ignore[attr-defined]
    db.links.set_status(student_id, status, now)  # type: ignore[attr-defined]
    if status == "disabled":
        revoked = revoke_all_sessions_for(db, actor, link.user_id, deps, request_id)
        if isinstance(revoked, Err):
            return revoked
    _note(deps, request_id, mark, actor, link.user_id, "set_student_account_status", "")
    user = db.users.by_id(link.user_id)  # type: ignore[attr-defined]
    return Ok(_public(link.user_id, str(user.username), student_id, status))


def suspend_student_login(db: object, student_id: str, at: datetime) -> None:
    """Close the login of a student who left the roster. An admin opens it again by hand."""
    links = getattr(db, "links", None)
    link = None if links is None else links.by_student(student_id)
    if link is None or link.status != "active":
        return
    db.users.set_status(link.user_id, "disabled", at, at)  # type: ignore[attr-defined]
    links.set_status(student_id, "disabled", at)
    db.sessions.revoke_user(link.user_id, at)  # type: ignore[attr-defined]


def read_student_account(db: object, actor: object, student_id: str) -> Ok[dict[str, object]] | Err:
    """Admin reads whether a login exists. The body never carries a password."""
    refused = admin_only(actor)
    if refused is not None:
        return refused
    student = db.students.by_id(student_id)  # type: ignore[attr-defined]
    if student is None:
        return Err("not_found", "not_found")
    link = db.links.by_student(student_id)  # type: ignore[attr-defined]
    if link is None:
        return Ok(_account_view(student_id, False, "", "", ""))
    user = db.users.by_id(link.user_id)  # type: ignore[attr-defined]
    if user is None:
        return Err("not_found", "not_found")
    return Ok(_account_view(student_id, True, str(user.user_id), str(user.username), str(link.status)))


def bound_student_id(db: object, user_id: str) -> str:
    link = db.links.by_user(user_id)  # type: ignore[attr-defined]
    if link is None or link.status != "active":
        return ""
    return link.student_id


def login_name_for(login_name: str, external_id: str) -> str | None:
    chosen = login_name.strip() or external_id.strip().lower()
    if not username_ok(chosen):
        return None
    return chosen


def _account_view(student_id: str, issued: bool, user_id: str, username: str, status: str) -> dict[str, object]:
    return {
        "student_id": student_id,
        "issued": issued,
        "user_id": user_id,
        "username": username,
        "status": status,
    }


def _public(user_id: str, username: str, student_id: str, status: str) -> dict[str, str]:
    return {
        "user_id": user_id,
        "username": username,
        "student_id": student_id,
        "role": "student",
        "status": status,
    }


def _note(
    deps: Deps,
    request_id: str,
    mark: float,
    actor: object,
    user_id: str,
    action: str,
    reason: str,
) -> None:
    note(
        deps,
        request_id,
        mark,
        action=action,
        actor=actor,
        target_kind="user",
        target_id=user_id,
        outcome="err" if reason else "ok",
        reason_code=reason,
    )
