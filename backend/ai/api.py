"""Public ai types. Other slices import this module and nothing under it."""

from __future__ import annotations

from collections.abc import Callable
from contextvars import ContextVar, Token

from backend.ai.domain.model import ModelFault, VisionModel

__all__ = [
    "ModelFault",
    "VisionModel",
    "push_slot_threshold",
    "reset_slot_threshold",
    "slot_review_threshold",
]

_SLOT_THRESHOLD: ContextVar[Callable[[], float | None] | None] = ContextVar("k12_slot_threshold", default=None)


def slot_review_threshold() -> float | None:
    """The request's vision-slot cutoff, or None outside that request."""
    read = _SLOT_THRESHOLD.get()
    return None if read is None else read()


def push_slot_threshold(read: Callable[[], float | None]) -> Token[Callable[[], float | None] | None]:
    return _SLOT_THRESHOLD.set(read)


def reset_slot_threshold(token: Token[Callable[[], float | None] | None]) -> None:
    _SLOT_THRESHOLD.reset(token)
