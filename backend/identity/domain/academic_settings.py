"""Institution academic settings. Pure checks. No database types."""

from __future__ import annotations

from dataclasses import dataclass

from backend.identity.domain.rules import subject_ok

KNOWN_SUBJECTS: tuple[tuple[str, str], ...] = (
    ("math", "数学"),
    ("chinese", "语文"),
    ("english", "英语"),
    ("physics", "物理"),
    ("chemistry", "化学"),
    ("biology", "生物"),
    ("geography", "地理"),
)
KNOWN_IDS = frozenset(code for code, _label in KNOWN_SUBJECTS)
DEFAULT_SUBJECTS: tuple[str, ...] = tuple(code for code, _label in KNOWN_SUBJECTS)
MAX_GRADE_CODES = frozenset({6, 9, 12})
SUBJECT_LABELS = {code: label for code, label in KNOWN_SUBJECTS}


@dataclass(frozen=True)
class AcademicSettings:
    enabled_subjects: tuple[str, ...] = DEFAULT_SUBJECTS
    max_grade_code: int = 12
    term_overrides: tuple[tuple[str, str], ...] = ()

    def override_map(self) -> dict[str, str]:
        return {key: value for key, value in self.term_overrides}


def default_settings() -> AcademicSettings:
    return AcademicSettings()


def clean_settings(
    subjects: object,
    max_grade_code: object,
    overrides: object,
) -> AcademicSettings | None:
    """Return a stored row, or None when the payload is out of range."""
    cleaned = _subjects(subjects)
    if cleaned is None:
        return None
    if isinstance(max_grade_code, bool) or not isinstance(max_grade_code, int):
        return None
    if max_grade_code not in MAX_GRADE_CODES:
        return None
    pairs = _overrides(overrides)
    if pairs is None:
        return None
    return AcademicSettings(cleaned, max_grade_code, pairs)


def _subjects(value: object) -> tuple[str, ...] | None:
    if not isinstance(value, list) or not value:
        return None
    chosen: list[str] = []
    for item in value:
        if not isinstance(item, str) or not subject_ok(item) or item not in KNOWN_IDS:
            return None
        if item not in chosen:
            chosen.append(item)
    if not chosen:
        return None
    return tuple(chosen)


def _overrides(value: object) -> tuple[tuple[str, str], ...] | None:
    if value is None:
        return ()
    if not isinstance(value, dict):
        return None
    pairs: list[tuple[str, str]] = []
    for key, raw in value.items():
        if not isinstance(key, str) or not _term_key(key):
            return None
        if raw is None:
            continue
        if not isinstance(raw, str):
            return None
        text = raw.strip()
        if not text:
            continue
        if len(text) < 10 or not _iso_day(text[:10]):
            return None
        pairs.append((key, text[:10]))
    pairs.sort()
    return tuple(pairs)


def _term_key(value: str) -> bool:
    year, _, season = value.partition("-")
    if len(year) != 4 or not year.isdigit() or value[4:5] != "-":
        return False
    return season in {"spring", "fall"}


def _iso_day(value: str) -> bool:
    parts = value.split("-")
    if len(parts) != 3 or len(parts[0]) != 4 or len(parts[1]) != 2 or len(parts[2]) != 2:
        return False
    if not all(part.isdigit() for part in parts):
        return False
    year, month, day = (int(part) for part in parts)
    if year < 2000 or year > 2100 or not 1 <= month <= 12 or not 1 <= day <= 31:
        return False
    return True
