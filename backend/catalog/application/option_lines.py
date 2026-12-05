"""Turn plain option lines into structured parts. Paired $...$ stays math."""

from __future__ import annotations

from backend.catalog.domain.formula_parts import parse_inline_math
from backend.kernel.result import Err, Ok


def option_parts_from_lines(
    lines: list[str],
) -> Ok[tuple[tuple[str, tuple[tuple[str, str], ...]], ...]] | Err:
    if len(lines) > 12:
        return Err("validation_failed", "validation_failed")
    built: list[tuple[str, tuple[tuple[str, str], ...]]] = []
    for index, raw in enumerate(lines):
        text = str(raw).strip()
        if not text:
            return Err("validation_failed", "validation_failed")
        parsed = parse_inline_math(text)
        if parsed is None:
            return Err("validation_failed", "validation_failed")
        built.append((chr(ord("A") + index), parsed))
    return Ok(tuple(built))
