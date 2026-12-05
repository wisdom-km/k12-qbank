"""Admin diagnostic export. Whitelist fields, Beijing time, redacted text."""

from __future__ import annotations

import csv
import io
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from backend.identity.application.deps import Deps
from backend.identity.application.notes import note, started
from backend.kernel.result import Err, Ok

SHANGHAI = timezone(timedelta(hours=8))
FORMATS = {"log": "log", "jsonl": "jsonl", "csv": "csv"}
_SECRET_KEY = re.compile(
    r"(?i)^(password|passwd|secret|api[_-]?key|token|csrf[_-]?token|session[_-]?id|authorization|cookie|external[_-]?id|student[_-]?name)$"
)
_SECRET_PAIR = re.compile(
    r"(?i)(password|passwd|secret|api[_-]?key|csrf[_-]?token|session[_-]?id|authorization|cookie)\s*([:=])\s*(\"[^\"]*\"|'[^']*'|[^\s,;]+)"
)
_KEY_LIKE = re.compile(r"(?i)\bsk-[A-Za-z0-9]{6,}\b")
_COLUMNS = (
    "time",
    "timezone",
    "source",
    "actor_username",
    "actor_role",
    "action_label",
    "action",
    "target_kind",
    "target_id",
    "outcome",
    "reason_code",
    "detail",
    "request_id",
    "level",
    "module",
    "event",
    "duration_ms",
)
_LABELS = {
    "login": "登录",
    "logout": "退出登录",
    "admin_read_committed": "查看审计",
    "admin_logs_exported": "导出排查日志",
    "session_revoked": "吊销会话",
    "create_teacher": "创建老师",
    "create_student": "创建学生",
    "disable_user": "停用",
    "enable_user": "启用",
    "reset_teacher_password": "重置密码",
    "change_own_password": "修改密码",
}


def export_diagnostic_logs(
    db: object,
    actor: object,
    deps: Deps,
    request_id: str,
    *,
    export_format: str,
    hours: int,
    log_dir: str,
    ring_events: list[object],
) -> Ok[tuple[bytes, str, str]] | Err:
    refused = _admin(actor)
    if refused is not None:
        return refused
    kind = str(export_format or "").strip().lower()
    if kind not in FORMATS:
        return Err("validation_failed", "validation_failed")
    if hours < 1 or hours > 168:
        return Err("validation_failed", "validation_failed")
    now = deps.clock.now()
    since = now - timedelta(hours=hours)
    note(
        deps,
        request_id,
        started(),
        action="admin_logs_exported",
        actor=actor,
        target_kind="audit",
        target_id="",
        outcome="ok",
        detail=json.dumps({"format": kind, "hours": hours}, ensure_ascii=False),
    )
    banned = student_tokens(db)
    rows = [_audit_row(db, row, banned) for row in _audit_rows(db, since)]
    rows.extend(_runtime_rows(log_dir, ring_events, since, db, banned))
    rows.sort(key=lambda item: str(item.get("time") or ""))
    body = _render(kind, rows, now, hours)
    filename = "k12-diagnostic-" + beijing_text(now).replace("-", "").replace(":", "").replace(" ", "-") + "." + kind
    return Ok((body, _media(kind), filename))


def actor_username(db: object, user_id: str) -> str:
    if not user_id:
        return "system"
    user = db.users.by_id(user_id)  # type: ignore[attr-defined]
    name = "" if user is None else str(getattr(user, "username", "") or "").strip()
    return name or "system"


def student_tokens(db: object) -> tuple[str, ...]:
    found: list[str] = []
    for student in db.students.list_all():  # type: ignore[attr-defined]
        name = str(getattr(student, "name", "") or "").strip()
        external = str(getattr(student, "external_id", "") or "").strip()
        if _keep_token(name):
            found.append(name)
        if _keep_token(external):
            found.append(external)
    found.sort(key=len, reverse=True)
    return tuple(dict.fromkeys(found))


def redact_text(value: object, banned: tuple[str, ...]) -> str:
    text = "" if value is None else str(value)
    if not text or text == "{}":
        return ""
    parsed = _json_or_none(text)
    if parsed is not None:
        text = json.dumps(_walk(parsed, banned), ensure_ascii=False)
    text = _SECRET_PAIR.sub("[redacted]", text)
    text = _KEY_LIKE.sub("[redacted]", text)
    for token in banned:
        if token and token in text:
            text = text.replace(token, "[redacted]")
    return text


def beijing_text(value: datetime) -> str:
    moment = value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
    return moment.astimezone(SHANGHAI).strftime("%Y-%m-%d %H:%M:%S")


def _admin(actor: object) -> Err | None:
    from backend.identity.application.guard import admin_only

    return admin_only(actor)


def _audit_rows(db: object, since: datetime) -> list[object]:
    chosen: list[object] = []
    offset = 0
    while True:
        rows, total = db.audits.list_rows(  # type: ignore[attr-defined]
            limit=200,
            offset=offset,
            action="",
            actor_user_id="",
            since=since,
            until=None,
            outcome="",
        )
        chosen.extend(rows)
        offset += len(rows)
        if not rows or offset >= total:
            return chosen


def _audit_row(db: object, row: object, banned: tuple[str, ...]) -> dict[str, str]:
    action = str(getattr(row, "action", "") or "")
    return _clean(
        {
            "time": beijing_text(row.occurred_at),  # type: ignore[attr-defined]
            "timezone": "+08:00",
            "source": "audit",
            "actor_username": actor_username(db, str(getattr(row, "actor_user_id", "") or "")),
            "actor_role": str(getattr(row, "actor_role", "") or ""),
            "action_label": _LABELS.get(action, "其他操作"),
            "action": action,
            "target_kind": str(getattr(row, "target_kind", "") or ""),
            "target_id": str(getattr(row, "target_id", "") or ""),
            "outcome": str(getattr(row, "outcome", "") or ""),
            "reason_code": str(getattr(row, "reason_code", "") or ""),
            "detail": str(getattr(row, "detail_json", "") or ""),
            "request_id": str(getattr(row, "request_id", "") or ""),
            "level": "",
            "module": "",
            "event": "",
            "duration_ms": "",
        },
        banned,
    )


def _runtime_rows(log_dir: str, ring_events: list[object], since: datetime, db: object, banned: tuple[str, ...]) -> list[dict[str, str]]:
    raw = _file_events(log_dir)
    if not raw:
        raw = [item if isinstance(item, dict) else {} for item in ring_events]
    chosen: list[dict[str, str]] = []
    for item in raw:
        moment = _parse_time(str(item.get("time") or ""))
        if moment is None or moment < since:
            continue
        user_id = str(item.get("actor_user_id") or "")
        action = str(item.get("action") or item.get("event") or "")
        chosen.append(
            _clean(
                {
                    "time": beijing_text(moment),
                    "timezone": "+08:00",
                    "source": "runtime",
                    "actor_username": actor_username(db, user_id),
                    "actor_role": str(item.get("actor_role") or ""),
                    "action_label": _LABELS.get(action, "其他操作"),
                    "action": action,
                    "target_kind": str(item.get("target_kind") or ""),
                    "target_id": str(item.get("target_id") or ""),
                    "outcome": str(item.get("outcome") or ""),
                    "reason_code": str(item.get("reason_code") or ""),
                    "detail": str(item.get("detail") or ""),
                    "request_id": str(item.get("request_id") or ""),
                    "level": str(item.get("level") or ""),
                    "module": str(item.get("module") or ""),
                    "event": str(item.get("event") or ""),
                    "duration_ms": str(item.get("duration_ms") or ""),
                },
                banned,
            )
        )
    return chosen


def _file_events(log_dir: str) -> list[dict[str, object]]:
    directory = Path(log_dir)
    if not directory.is_dir():
        return []
    files = sorted(directory.glob("runtime-*.jsonl"))
    raw: list[dict[str, object]] = []
    for path in files:
        text = path.read_text(encoding="utf-8", errors="replace")
        for line in text.splitlines():
            piece = line.strip()
            if not piece:
                continue
            try:
                item = json.loads(piece)
            except json.JSONDecodeError:
                continue
            if isinstance(item, dict):
                raw.append(item)
    return raw


def _clean(row: dict[str, str], banned: tuple[str, ...]) -> dict[str, str]:
    hidden = {"detail", "target_id", "reason_code", "outcome", "event", "module", "request_id", "level"}
    cleaned = {}
    for key in _COLUMNS:
        value = row.get(key, "")
        cleaned[key] = redact_text(value, banned) if key in hidden else str(value)
    return cleaned


def _render(kind: str, rows: list[dict[str, str]], now: datetime, hours: int) -> bytes:
    if kind == "jsonl":
        lines = [json.dumps({key: row[key] for key in _COLUMNS}, ensure_ascii=False) for row in rows]
        return ("\n".join(lines) + ("\n" if lines else "")).encode("utf-8")
    if kind == "csv":
        buffer = io.StringIO()
        buffer.write("\ufeff")
        writer = csv.DictWriter(buffer, fieldnames=list(_COLUMNS), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        return buffer.getvalue().encode("utf-8")
    header = [
        "# k12 diagnostic log",
        "# timezone: Asia/Shanghai +08:00",
        "# generated_at: " + beijing_text(now),
        "# window_hours: " + str(hours),
    ]
    body = [
        "[{time}] source={source} actor={actor_username} role={actor_role} action={action_label} ({action}) outcome={outcome} reason={reason_code} detail={detail} request_id={request_id} level={level} module={module} event={event} duration_ms={duration_ms}".format(**row)
        for row in rows
    ]
    return ("\n".join(header + body) + "\n").encode("utf-8")


def _media(kind: str) -> str:
    if kind == "csv":
        return "text/csv; charset=utf-8"
    if kind == "jsonl":
        return "application/x-ndjson; charset=utf-8"
    return "text/plain; charset=utf-8"


def _parse_time(value: str) -> datetime | None:
    text = value.strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _json_or_none(text: str) -> object | None:
    stripped = text.strip()
    if not stripped or stripped[0] not in "[{":
        return None
    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        return None


def _walk(value: object, banned: tuple[str, ...]) -> object:
    if isinstance(value, dict):
        kept = {}
        for key, item in value.items():
            if _SECRET_KEY.match(str(key)):
                continue
            kept[str(key)] = _walk(item, banned)
        return kept
    if isinstance(value, list):
        return [_walk(item, banned) for item in value]
    if isinstance(value, str):
        return redact_text(value, banned) if not _json_or_none(value) else value
    return value


def _keep_token(token: str) -> bool:
    if len(token) < 2:
        return False
    if token.isdigit() and len(token) < 6:
        return False
    if token.isascii() and len(token) < 4:
        return False
    return True
