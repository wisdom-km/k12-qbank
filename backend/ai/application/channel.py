"""Read-only AI channel status and one short connectivity probe.

The API key is never copied into these dictionaries.
"""

from __future__ import annotations

import os
import time
from datetime import datetime, timezone

from backend.ai.domain.day import school_day
from backend.ai.domain.probe import ProbeFault
from backend.practice.api import current_review_threshold

_MESSAGES = {
    "ok": "连通正常",
    "unconfigured": "服务端尚未配置 AI 通道环境变量",
    "timeout": "连接超时",
    "auth_failed": "服务端鉴权失败",
    "network_error": "网络异常",
}


def channel_status(runs: object, moment: datetime) -> dict[str, object]:
    """Non-sensitive summary. key_managed_by is a label, not a secret."""
    provider, model, configured = _channel()
    day = _day(moment)
    used = int(runs.count_started_on(day))  # type: ignore[attr-defined]
    return {
        "configured": configured,
        "provider": provider,
        "model": model if configured else "",
        "daily_limit": _daily_limit(),
        "used_today": used,
        "confidence_threshold": current_review_threshold(),
        "key_managed_by": "server_env" if configured else "unconfigured",
    }


def probe_channel(probe: object) -> dict[str, object]:
    """Call probe only when the server env is complete. The result is not a secret."""
    provider, model, configured = _channel()
    if not configured:
        return _result(False, "unconfigured", None, provider, "")
    started = time.perf_counter()
    status = "ok"
    try:
        probe()  # type: ignore[operator]
    except ProbeFault as fault:
        status = fault.status if fault.status in _MESSAGES else "network_error"
    except Exception:
        status = "network_error"
    latency = int((time.perf_counter() - started) * 1000)
    if status == "ok":
        return _result(True, "ok", latency, provider, model)
    return _result(False, status, latency, provider, model)


def _result(ok: bool, status: str, latency: int | None, provider: str, model: str) -> dict[str, object]:
    return {
        "ok": ok,
        "status": status,
        "latency_ms": latency,
        "provider": provider,
        "model": model,
        "message": _MESSAGES.get(status, _MESSAGES["network_error"]),
    }


def _channel() -> tuple[str, str, bool]:
    provider = _env("K12_AI_PROVIDER") or "mock"
    model = _env("K12_AI_MODEL")
    base = _env("K12_AI_BASE_URL")
    key = _env("K12_AI_API_KEY")
    configured = provider == "volcengine" and bool(base) and bool(model) and bool(key)
    return provider, model, configured


def _daily_limit() -> int:
    raw = _env("K12_AI_DAILY_LIMIT")
    if not raw:
        return 500
    try:
        value = int(raw)
    except ValueError:
        return 500
    if value < 0:
        return 500
    return value


def _day(moment: datetime) -> str:
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return school_day(moment)


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()
