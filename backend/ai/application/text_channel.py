"""Choose the text_analysis slot. The key stays in the returned dict and out of logs."""

from __future__ import annotations

from backend.ai.application.slot_url import reject_base_url
from backend.ai.application.slots import resolve
from backend.ai.domain.json_text import extract_json
from backend.ai.domain.model import ModelFault
from backend.kernel.result import Err, Ok

_UNCONFIGURED = "请机构管理员在『设置 → 机构共享 AI 接口』中启用并配置『学情分析与报告文本』槽位"
_DRAFT_FAILED = "学情草稿暂时无法生成"


def choose_text_channel(store: object, cipher: object, *, env: str, provider: str) -> dict[str, object]:
    mode = env.strip() or "development"
    raw = provider.strip()
    if raw == "mock" or (mode == "development" and raw == ""):
        return {"mode": "mock"}
    resolved = resolve(store, cipher, "text_analysis")
    if resolved is None:
        if mode == "development":
            return {"mode": "mock"}
        return {"mode": "unconfigured", "message": _UNCONFIGURED}
    rejected = reject_base_url(resolved.base_url, development=mode == "development")
    if rejected:
        return {"mode": "rejected", "code": rejected}
    return {
        "mode": "ready",
        "provider": resolved.provider,
        "base_url": resolved.base_url,
        "model_name": resolved.model_name,
        "api_key": resolved.api_key,
        "timeout_sec": resolved.timeout_sec,
    }


def parse_model_object(text: str) -> Ok[dict[str, object]] | Err:
    try:
        found = extract_json(text)
    except ModelFault:
        return Err("model_output_invalid", _DRAFT_FAILED)
    if not isinstance(found, dict):
        return Err("model_output_invalid", _DRAFT_FAILED)
    return Ok(found)


def unconfigured_message() -> str:
    return _UNCONFIGURED
