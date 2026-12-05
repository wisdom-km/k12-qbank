"""Save and resolve AI slots. Plaintext keys are not copied into return values."""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from datetime import datetime, timezone

from backend.ai.application.slot_url import reject_base_url
from backend.ai.domain.probe import ProbeFault
from backend.ai.domain.slots import (
    KEY_MODES,
    KNOWN_KEYS,
    KNOWN_SLOTS,
    PROVIDERS,
    ConfigFault,
    SlotRow,
    blank_slot,
    mask_hint,
)
from backend.kernel.result import Err, Ok

_URL_MESSAGE = "接口地址只允许公网 https。开发环境可以填写 http://127.0.0.1"
_KEY_MESSAGE = "生产环境未配置 K12_CONFIG_KEY，不能保存 API Key"


@dataclass(frozen=True)
class Resolved:
    """Runtime channel. Callers must not put api_key into a response or a log."""

    source: str
    provider: str
    base_url: str
    model_name: str
    api_key: str
    timeout_sec: int


def public_document(store: object, cipher: object, moment: datetime | None = None) -> dict[str, object]:
    """Four slots, hints, and encryption state. No plaintext key."""
    state = cipher.status()  # type: ignore[attr-defined]
    now = moment or datetime.now(timezone.utc)
    slots = []
    for key, title in KNOWN_SLOTS:
        row = merged(store, key, now)
        resolved = resolve(store, cipher, key, now)
        slots.append(_public(row, title, resolved))
    return {
        "key_encryption_ready": bool(state.ready),
        "key_encryption_mode": state.mode,
        "key_encryption_message": state.message,
        "slots": slots,
    }


def apply_update(
    store: object,
    cipher: object,
    slot_key: str,
    fields: dict[str, object],
    actor_id: str,
    moment: datetime,
    *,
    development: bool,
) -> Ok[dict[str, object]] | Err:
    """Replace one slot. A blank api_key keeps the stored ciphertext."""
    if slot_key not in KNOWN_KEYS:
        return Err("not_found", "未知槽位")
    provider = str(fields.get("provider") or "openai_compatible").strip()
    if provider not in PROVIDERS:
        return Err("validation_failed", "不支持的供应商")
    base_url = str(fields.get("base_url") or "").strip()
    if base_url and reject_base_url(base_url, development=development):
        return Err("base_url_rejected", _URL_MESSAGE)
    model_name = str(fields.get("model_name") or "").strip()
    enabled = bool(fields.get("enabled"))
    if enabled and (not base_url or not model_name):
        return Err("validation_failed", "启用槽位时需要填写接口地址和模型名")
    key_mode = "independent" if slot_key == "vision_grading" else str(fields.get("key_mode") or "inherit_primary")
    if key_mode not in KEY_MODES:
        return Err("validation_failed", "密钥方式无效")
    timeout = _timeout(fields.get("timeout_sec", 30))
    if isinstance(timeout, Err):
        return timeout
    threshold = _threshold(slot_key, fields.get("confidence_threshold"))
    if isinstance(threshold, Err):
        return threshold
    current = store.get(slot_key) or blank_slot(slot_key, moment)  # type: ignore[attr-defined]
    ciphertext = current.api_key_ciphertext
    nonce = current.api_key_nonce
    hint = current.api_key_hint
    changed = False
    cleared = False
    secret = str(fields.get("api_key") or "")
    if bool(fields.get("clear_key")):
        ciphertext, nonce, hint = None, None, ""
        cleared = True
    elif secret.strip():
        if not cipher.status().ready:  # type: ignore[attr-defined]
            return Err("config_key_missing", _KEY_MESSAGE)
        ciphertext, nonce = cipher.encrypt(secret.strip())  # type: ignore[attr-defined]
        hint = mask_hint(secret.strip())
        changed = True
    row = SlotRow(
        slot_key=slot_key,
        enabled=enabled,
        provider=provider,
        base_url=base_url,
        model_name=model_name,
        key_mode=key_mode,
        api_key_ciphertext=ciphertext,
        api_key_nonce=nonce,
        api_key_hint=hint,
        timeout_sec=timeout,
        confidence_threshold=threshold,
        updated_by=actor_id,
        updated_at=moment,
    )
    store.save(row)  # type: ignore[attr-defined]
    resolved = resolve(store, cipher, slot_key, moment)
    return Ok({"key_changed": changed, "key_cleared": cleared, "slot": _public(row, _title(slot_key), resolved)})


def resolve(store: object, cipher: object, slot_key: str, moment: datetime | None = None) -> Resolved | None:
    """Enabled database row wins. The vision slot then falls back to the environment."""
    if slot_key not in KNOWN_KEYS:
        return None
    now = moment or datetime.now(timezone.utc)
    row = merged(store, slot_key, now)
    if row.enabled and row.base_url and row.model_name:
        key = _material_key(store, cipher, row, now)
        if key:
            return Resolved("db", row.provider, row.base_url, row.model_name, key, row.timeout_sec)
    if slot_key == "vision_grading":
        return _env_fallback()
    return None


def active_confidence(store: object, moment: datetime | None = None) -> float | None:
    """The enabled vision slot's threshold, or None so the environment cutoff stays."""
    now = moment or datetime.now(timezone.utc)
    row = merged(store, "vision_grading", now)
    if row.enabled and row.confidence_threshold is not None:
        return float(row.confidence_threshold)
    return None


def probe_saved(
    store: object,
    cipher: object,
    slot_key: str,
    probe: object,
    *,
    development: bool,
    moment: datetime | None = None,
) -> dict[str, object] | None:
    """One short ping. The returned dict has no key and no address."""
    if slot_key not in KNOWN_KEYS:
        return None
    now = moment or datetime.now(timezone.utc)
    resolved = resolve(store, cipher, slot_key, now)
    if resolved is None:
        return _probe_body(False, "unconfigured", None)
    if reject_base_url(resolved.base_url, development=development):
        return _probe_body(False, "base_url_rejected", None)
    started = time.perf_counter()
    status = "ok"
    try:
        probe(resolved.base_url, resolved.model_name, resolved.api_key, resolved.timeout_sec)  # type: ignore[operator]
    except ProbeFault as fault:
        status = fault.status if fault.status in _PROBE else "network_error"
    except Exception:
        status = "network_error"
    latency = int((time.perf_counter() - started) * 1000)
    return _probe_body(status == "ok", status, latency)


def merged(store: object, slot_key: str, moment: datetime) -> SlotRow:
    found = store.get(slot_key)  # type: ignore[attr-defined]
    if found is None:
        return blank_slot(slot_key, moment)
    mode = "independent" if slot_key == "vision_grading" else found.key_mode
    if mode == found.key_mode:
        return found
    return SlotRow(
        slot_key=found.slot_key,
        enabled=found.enabled,
        provider=found.provider,
        base_url=found.base_url,
        model_name=found.model_name,
        key_mode=mode,
        api_key_ciphertext=found.api_key_ciphertext,
        api_key_nonce=found.api_key_nonce,
        api_key_hint=found.api_key_hint,
        timeout_sec=found.timeout_sec,
        confidence_threshold=found.confidence_threshold,
        updated_by=found.updated_by,
        updated_at=found.updated_at,
    )


def _material_key(store: object, cipher: object, row: SlotRow, moment: datetime) -> str | None:
    if row.key_mode == "independent" or row.slot_key == "vision_grading":
        return _decrypt_row(cipher, row)
    primary = merged(store, "vision_grading", moment)
    owned = _decrypt_row(cipher, primary)
    if owned:
        return owned
    return os.environ.get("K12_AI_API_KEY", "").strip() or None


def _decrypt_row(cipher: object, row: SlotRow) -> str | None:
    if row.api_key_ciphertext is None or row.api_key_nonce is None:
        return None
    try:
        return cipher.decrypt(row.api_key_ciphertext, row.api_key_nonce)  # type: ignore[attr-defined]
    except ConfigFault:
        return None


def _env_fallback() -> Resolved | None:
    provider = os.environ.get("K12_AI_PROVIDER", "").strip() or "mock"
    base = os.environ.get("K12_AI_BASE_URL", "").strip()
    model = os.environ.get("K12_AI_MODEL", "").strip()
    key = os.environ.get("K12_AI_API_KEY", "").strip()
    if provider == "mock" or not base or not model or not key:
        return None
    raw = os.environ.get("K12_AI_TIMEOUT_SECONDS", "").strip()
    timeout = 60
    if raw:
        try:
            timeout = int(float(raw))
        except ValueError:
            timeout = 60
    if timeout < 1 or timeout > 120:
        timeout = 60
    label = provider if provider in PROVIDERS else "custom"
    return Resolved("env", label, base, model, key, timeout)


def _public(row: SlotRow, title: str, resolved: Resolved | None) -> dict[str, object]:
    source = "unset"
    ready = False
    if resolved is not None:
        source = resolved.source
        ready = True
    threshold = None if row.confidence_threshold is None else float(row.confidence_threshold)
    return {
        "slot_key": row.slot_key,
        "title": title,
        "enabled": row.enabled,
        "provider": row.provider,
        "base_url": row.base_url,
        "model_name": row.model_name,
        "key_mode": row.key_mode,
        "key_mode_locked": row.slot_key == "vision_grading",
        "api_key_hint": row.api_key_hint,
        "has_key": row.api_key_ciphertext is not None,
        "timeout_sec": row.timeout_sec,
        "confidence_threshold": threshold,
        "source": source,
        "ready": ready,
        "updated_by": row.updated_by,
        "updated_at": _stamp(row.updated_at),
    }


def _title(slot_key: str) -> str:
    for key, title in KNOWN_SLOTS:
        if key == slot_key:
            return title
    return slot_key


def _timeout(value: object) -> int | Err:
    try:
        timeout = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return Err("validation_failed", "超时需要是整数")
    if timeout < 1 or timeout > 120:
        return Err("validation_failed", "超时需要在 1 到 120 秒之间")
    return timeout


def _threshold(slot_key: str, value: object) -> float | None | Err:
    if slot_key != "vision_grading" or value is None or value == "":
        return None
    try:
        number = round(float(value), 2)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return Err("validation_failed", "置信度阈值无效")
    if number < 0.10 or number > 0.99:
        return Err("validation_failed", "置信度阈值需要在 0.10 到 0.99")
    return number


_PROBE = {
    "ok": "连通正常",
    "unconfigured": "该槽位尚未就绪",
    "timeout": "连接超时",
    "auth_failed": "服务端鉴权失败",
    "network_error": "网络异常",
    "base_url_rejected": _URL_MESSAGE,
}


def _probe_body(ok: bool, status: str, latency: int | None) -> dict[str, object]:
    return {
        "ok": ok,
        "status": status,
        "latency_ms": latency,
        "message": _PROBE.get(status, _PROBE["network_error"]),
    }


def _stamp(moment: datetime) -> str:
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
