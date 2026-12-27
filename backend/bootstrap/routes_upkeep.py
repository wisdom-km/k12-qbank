"""When the last backup was made and whether the computer runs out of space. Admin only.

The backup runs on the computer, outside this process. It leaves a small note in the log directory.
Docker Desktop shows a container a virtual disk, so the note also carries the real free space.
"""

from __future__ import annotations

import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from backend.bootstrap.http_errors import error_response, run_use
from backend.identity.application.guard import admin_only
from backend.kernel.result import Err, Ok

NOTE_NAME = "last-backup.json"
REMIND_AFTER_DAYS = 7
LOW_BYTES = 10 * 1024**3


def register_upkeep(app: FastAPI) -> None:
    @app.get("/api/admin/upkeep")
    def upkeep(request: Request) -> JSONResponse:
        found = run_use(request, lambda db: _allowed(db, request.state.actor))
        if isinstance(found, Err):
            return error_response(request.state.request_id, found)
        # A process without a database keeps nothing, so there is nothing to back up.
        matters = bool(found.value) and request.app.state.loop.practice.has_papers()
        note = read_note(Path(os.environ.get("K12_LOG_DIR", "./var/log/k12")))
        return JSONResponse(upkeep_view(note, _free_here(), request.app.state.deps.clock.now(), matters))


def _allowed(db: object, actor: object) -> Ok[object] | Err:
    refused = admin_only(actor)
    return refused if refused is not None else Ok(getattr(db, "conn", None) is not None)


def read_note(directory: Path) -> tuple[datetime, int | None] | None:
    """The time and the free bytes of the last backup. A missing or broken note reads as no backup."""
    try:
        row = json.loads((directory / NOTE_NAME).read_text(encoding="utf-8"))
        made = datetime.fromisoformat(str(row["finished_at"]).replace("Z", "+00:00"))
        free = row.get("free_bytes")
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    if made.tzinfo is None:
        return None
    return made, free if isinstance(free, int) and not isinstance(free, bool) and free >= 0 else None


def upkeep_view(
    note: tuple[datetime, int | None] | None, here: int | None, now: datetime, matters: bool
) -> dict[str, object]:
    made, measured = note if note is not None else (None, None)
    days = None if made is None else max(0, (now - made).days)
    late = days is None or days >= REMIND_AFTER_DAYS
    seen = [value for value in (measured, here) if value is not None]
    return {
        "last_backup_at": None if made is None else made.astimezone(timezone.utc).isoformat(),
        "days_since_backup": days,
        "remind_backup": matters and late,
        "free_bytes": measured,
        "low_space": bool(seen) and min(seen) < LOW_BYTES,
        "low_free_bytes": min(seen) if seen and min(seen) < LOW_BYTES else None,
    }


def _free_here() -> int | None:
    try:
        return shutil.disk_usage(os.environ.get("K12_FILE_DIR", "").strip() or ".").free
    except OSError:
        return None
