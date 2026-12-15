"""L1–L5 suggestions. A teacher confirmation is never written by this module."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime

LEVELS = ("L1", "L2", "L3", "L4", "L5", "insufficient_evidence")
CONFIRMED_LEVELS = ("", *LEVELS)
KINDS = ("point", "method")
RANK = {"insufficient_evidence": 0, "L1": 1, "L2": 2, "L3": 3, "L4": 4, "L5": 5}
METRICS_VERSION = "2026.12.13"
PERIODS = ("single", "weekly", "monthly", "term")
ABILITY_V2 = (
    ("math_computation", "数学运算"),
    ("conceptual_understanding", "概念理解"),
    ("logical_reasoning", "逻辑推理"),
    ("spatial_intuition", "空间与直观"),
    ("math_modeling", "数学建模"),
    ("transfer_synthesis", "综合迁移"),
)
HABITS = (
    ("homework", "作业"),
    ("correction", "订正"),
    ("review", "复习"),
    ("autonomy", "自主"),
    ("handwriting", "书写"),
    ("careful_reading", "审题"),
)
HABIT_STATUS = ("", "good", "fair", "needs_work", "not_observed")
VERDICTS = frozenset({"correct", "incorrect", "partial", "blank"})


@dataclass(frozen=True)
class MasteryRecord:
    record_id: str
    student_id: str
    subject_id: str
    target_kind: str
    target_id: str
    suggested_level: str
    confirmed_level: str
    evidence_count: int
    verified_count: int
    evidence_digest: str
    teacher_note: str
    confirmed_by: str
    confirmed_at: datetime | None
    updated_at: datetime


def suggest_level(
    evidence_count: int,
    correct_count: int,
    verified_count: int,
    hard_correct: int,
) -> str:
    """Zero confirmed evidence stays insufficient. Higher levels need more proof."""
    if evidence_count <= 0:
        return "insufficient_evidence"
    rate = correct_count / evidence_count
    if evidence_count >= 4 and rate >= 0.9 and verified_count >= 2 and hard_correct >= 1:
        return "L5"
    if evidence_count >= 3 and rate >= 0.8 and verified_count >= 1:
        return "L4"
    if evidence_count >= 2 and rate >= 0.6:
        return "L3"
    if rate >= 0.4:
        return "L2"
    return "L1"


def evidence_digest(lines: list[str]) -> str:
    payload = "\n".join(sorted(lines))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def level_dropped(confirmed: str, suggested: str) -> bool:
    if confirmed not in RANK or confirmed in {"", "insufficient_evidence"}:
        return False
    return RANK[suggested] < RANK[confirmed]
