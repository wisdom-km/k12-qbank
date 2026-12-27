"""Admin issues logins for many students. Each password leaves once, in the answer to the admin."""

from __future__ import annotations

import secrets
from dataclasses import dataclass

from backend.identity.application.deps import Deps
from backend.identity.application.guard import admin_only
from backend.identity.application.student_accounts import issue_with_hash, login_name_for, reset_with_hash
from backend.kernel.result import Err, Ok

MAX_BATCH = 50
MODES = frozenset({"issue", "reset"})
# No i, l, o, 0 or 1. The slip is read from paper and typed by hand.
_LETTERS = "abcdefghjkmnpqrstuvwxyz"
_DIGITS = "23456789"


@dataclass(frozen=True, slots=True)
class Prepared:
    secret: str
    password_hash: str


def list_student_accounts(db: object, actor: object) -> Ok[dict[str, object]] | Err:
    """Which students have a login. The body never carries a password."""
    refused = admin_only(actor)
    if refused is not None:
        return refused
    names = {str(user.user_id): str(user.username) for user in db.users.list_role("student")}  # type: ignore[attr-defined]
    return Ok({
        "accounts": [
            {"student_id": link.student_id, "username": names.get(link.user_id, ""), "status": link.status}
            for link in db.links.list_all()  # type: ignore[attr-defined]
        ]
    })


def plan_batch(db: object, actor: object, student_ids: list[str], mode: str) -> Ok[list[str]] | Err:
    """The students that will get a password. Hashing happens after this, outside the transaction."""
    refused = admin_only(actor)
    if refused is not None:
        return refused
    if mode not in MODES or not 1 <= len(student_ids) <= MAX_BATCH or len(set(student_ids)) != len(student_ids):
        return Err("validation_failed", "validation_failed")
    return Ok([student_id for student_id in student_ids if not _skip_reason(db, student_id, mode)])


def prepare(student_ids: list[str], deps: Deps) -> dict[str, Prepared]:
    ready: dict[str, Prepared] = {}
    for student_id in student_ids:
        secret = new_password()
        ready[student_id] = Prepared(secret, deps.hasher.hash(secret))
    return ready


def write_batch(
    db: object,
    actor: object,
    student_ids: list[str],
    mode: str,
    prepared: dict[str, Prepared],
    deps: Deps,
    request_id: str,
) -> Ok[dict[str, object]] | Err:
    refused = admin_only(actor)
    if refused is not None:
        return refused
    rows: list[dict[str, str]] = []
    for student_id in student_ids:
        # Read again. Another admin may have issued this login since the plan.
        reason = _skip_reason(db, student_id, mode)
        ready = prepared.get(student_id)
        if not reason and ready is None:
            reason = "changed"
        if reason or ready is None:
            rows.append({"student_id": student_id, "result": "skipped", "reason": reason})
            continue
        write = issue_with_hash if mode == "issue" else reset_with_hash
        done = write(db, actor, student_id, ready.password_hash, deps, request_id)
        if isinstance(done, Err):
            return done
        rows.append({
            "student_id": student_id,
            "result": "issued" if mode == "issue" else "reset",
            "username": done.value["username"],
            "password": ready.secret,
        })
    return Ok({"rows": rows})


def new_password() -> str:
    """Ten characters, such as kmtr4829wx. Meets the same rule as a password typed by hand."""
    head = "".join(secrets.choice(_LETTERS) for _ in range(4))
    middle = "".join(secrets.choice(_DIGITS) for _ in range(4))
    tail = "".join(secrets.choice(_LETTERS) for _ in range(2))
    return head + middle + tail


def _skip_reason(db: object, student_id: str, mode: str) -> str:
    student = db.students.by_id(student_id)  # type: ignore[attr-defined]
    if student is None:
        return "not_found"
    if str(getattr(student, "status", "")) != "active":
        return "archived"
    link = db.links.by_student(student_id)  # type: ignore[attr-defined]
    if mode == "reset":
        if link is None:
            return "not_issued"
        return "" if link.status == "active" else "disabled"
    if link is not None:
        return "already_issued"
    username = login_name_for("", str(getattr(student, "external_id", "") or ""))
    if username is None:
        return "username_invalid"
    if db.users.by_username(username) is not None:  # type: ignore[attr-defined]
        return "username_taken"
    return ""
