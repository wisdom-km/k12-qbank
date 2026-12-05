"""Parent share link. The plaintext token and passcode never sit on this row."""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timezone

_ITERATIONS = 20000
_LOCK_MINUTES = 15


@dataclass(frozen=True)
class ParentShare:
    share_id: str
    token_hash: str
    passcode_hash: str
    student_id: str
    subject_id: str
    scope: str
    term_key: str
    include_name: bool
    created_by: str
    created_at: datetime
    expires_at: datetime
    revoked_at: datetime | None
    failed_attempts: int
    locked_until: datetime | None
    last_viewed_at: datetime | None
    view_count: int


def new_token() -> str:
    return secrets.token_urlsafe(32)


def new_passcode() -> str:
    return f"{secrets.randbelow(10000):04d}"


def new_share_id() -> str:
    return "ps-" + secrets.token_hex(8)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def hash_passcode(code: str, salt: bytes | None = None) -> str:
    raw = salt if salt is not None else secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", code.encode("utf-8"), raw, _ITERATIONS)
    return raw.hex() + "$" + digest.hex()


def passcode_matches(stored: str, code: str) -> bool:
    salt_hex, sep, digest_hex = stored.partition("$")
    if not sep or len(salt_hex) != 32 or len(digest_hex) != 64:
        return False
    try:
        salt = bytes.fromhex(salt_hex)
    except ValueError:
        return False
    fresh = hashlib.pbkdf2_hmac("sha256", code.encode("utf-8"), salt, _ITERATIONS).hex()
    return secrets.compare_digest(fresh, digest_hex)


def link_state(row: ParentShare, now: datetime) -> str:
    if row.revoked_at is not None:
        return "revoked"
    if _aware(row.expires_at) <= _aware(now):
        return "expired"
    if row.locked_until is not None and _aware(row.locked_until) > _aware(now):
        return "locked"
    return "valid"


def status_label(state: str) -> str:
    return {
        "valid": "有效",
        "expired": "已过期",
        "revoked": "已撤销",
        "locked": "已锁定",
    }.get(state, "已过期")


def lock_minutes() -> int:
    return _LOCK_MINUTES


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value
