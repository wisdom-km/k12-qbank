"""Public ai types. Other slices import this module and nothing under it."""

from __future__ import annotations

from contextvars import ContextVar, Token

from backend.ai.domain.model import ModelFault, VisionModel

__all__ = [
    "ModelFault",
    "VisionModel",
    "push_slot_threshold",
    "reset_slot_threshold",
    "slot_review_threshold",
]

_SLOT_THRESHOLD: ContextVar[float | None] = ContextVar("k12_slot_threshold", default=None)


def slot_review_threshold() -> float | None:
    """The request's vision-slot cutoff, or None outside that request."""
    return _SLOT_THRESHOLD.get()


def push_slot_threshold(value: float | None) -> Token[float | None]:
    return _SLOT_THRESHOLD.set(value)


def reset_slot_threshold(token: Token[float | None]) -> None:
    _SLOT_THRESHOLD.reset(token)
