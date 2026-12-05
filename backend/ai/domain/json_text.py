"""Pull one JSON value out of model text. This module does not call a network."""

from __future__ import annotations

import json

from backend.ai.domain.model import ModelFault

_MISSING = object()


def extract_json(text: str) -> object:
    """Parse model text, a markdown fence, or the first object in the text."""
    raw = text.strip()
    parsed = _loads(raw)
    if parsed is not _MISSING:
        return parsed
    opened = _unfence(raw)
    if opened is not None:
        parsed = _loads(opened)
        if parsed is not _MISSING:
            return parsed
        raw = opened
    start = raw.find("{")
    end = raw.rfind("}")
    if start >= 0 and end > start:
        parsed = _loads(raw[start : end + 1])
        if parsed is not _MISSING:
            return parsed
    raise ModelFault("model_output_invalid")


def _loads(text: str) -> object:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return _MISSING


def _unfence(text: str) -> str | None:
    if not text.startswith("```"):
        return None
    body = text[3:]
    if body[:1] in "\r\n":
        body = body.lstrip("\r\n")
    elif body.lower().startswith("json"):
        body = body[4:]
    body = body.strip()
    if body.endswith("```"):
        body = body[:-3].strip()
    return body
