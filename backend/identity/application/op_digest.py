"""Stable digests for idempotent writes. No names are logged from here."""

from __future__ import annotations

import hashlib
import json
from datetime import date


def digest(payload: dict[str, object]) -> str:
    raw = json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def student_create_digest(
    name: str,
    class_name: str,
    grade_code: int,
    enrolled_on: date,
    subjects: tuple[str, ...] | list[str],
    supplied_external_id: str,
) -> str:
    enrolled = enrolled_on.isoformat() if isinstance(enrolled_on, date) else str(enrolled_on)
    return digest(
        {
            "name": name,
            "class_name": class_name,
            "grade_code": int(grade_code),
            "enrolled_on": enrolled,
            "subjects": list(subjects),
            "external_id": supplied_external_id,
        }
    )
