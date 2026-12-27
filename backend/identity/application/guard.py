"""Admin gate. Teachers do not run admin use cases."""

from __future__ import annotations

from backend.kernel.result import Err


def admin_only(actor: object | None) -> Err | None:
    if actor is None or getattr(actor, "role", "") != "admin":
        return Err("permission_denied", "permission_denied")
    return None


def admin_or_school(actor: object | None) -> Err | None:
    """Admin, or a teacher the admin marked as the school registrar."""
    if actor is not None and getattr(actor, "role", "") == "admin":
        return None
    if actor is not None and getattr(actor, "role", "") == "teacher":
        if getattr(actor, "student_roster_scope", "none") == "school":
            return None
    return Err("permission_denied", "permission_denied")


def account_owner(actor: object | None) -> Err | None:
    """Anyone with an account, students included. For a person's own account only."""
    if actor is None or getattr(actor, "role", "") not in {"admin", "teacher", "student"}:
        return Err("permission_denied", "permission_denied")
    return None


def signed_in(actor: object | None) -> Err | None:
    if actor is None or getattr(actor, "role", "") not in {"admin", "teacher"}:
        return Err("permission_denied", "permission_denied")
    return None
