"""AI slot records. This module does not encrypt, store, or call the network."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

KNOWN_SLOTS = (
    ("vision_grading", "多模态识别与批改"),
    ("text_analysis", "学情分析与报告文本"),
    ("question_import", "整书与题目结构化入库"),
    ("tutor_chat", "错题讲解与助教对话"),
)
KNOWN_KEYS = frozenset(key for key, _title in KNOWN_SLOTS)
PROVIDERS = frozenset({"volcengine", "openai_compatible", "dashscope", "deepseek", "custom"})
KEY_MODES = frozenset({"inherit_primary", "independent"})


@dataclass(frozen=True)
class SlotRow:
    """One saved slot. The key columns are ciphertext, never the plaintext."""

    slot_key: str
    enabled: bool
    provider: str
    base_url: str
    model_name: str
    key_mode: str
    api_key_ciphertext: bytes | None
    api_key_nonce: bytes | None
    api_key_hint: str
    timeout_sec: int
    confidence_threshold: float | None
    updated_by: str
    updated_at: datetime


class ConfigFault(Exception):
    """A mapped cipher refusal. The message is the code and nothing else."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


def mask_hint(secret: str) -> str:
    """Last four characters only. Shorter values stay fully masked."""
    tail = secret[-4:] if len(secret) >= 4 else ""
    return "****" + tail


def blank_slot(slot_key: str, moment: datetime) -> SlotRow:
    """The row used when the store has not saved this slot yet."""
    mode = "independent" if slot_key == "vision_grading" else "inherit_primary"
    return SlotRow(
        slot_key=slot_key,
        enabled=False,
        provider="openai_compatible",
        base_url="",
        model_name="",
        key_mode=mode,
        api_key_ciphertext=None,
        api_key_nonce=None,
        api_key_hint="",
        timeout_sec=30,
        confidence_threshold=None,
        updated_by="",
        updated_at=moment,
    )
