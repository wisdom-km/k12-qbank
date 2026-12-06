"""Load stored runs and decisions, then count. This module does not write."""

from __future__ import annotations

from collections.abc import Callable

from backend.ai.domain.accuracy import measure
from backend.ai.domain.grade import question_type
from backend.practice.api import current_review_threshold


def accuracy_report(
    runs: object,
    decisions: object,
    *,
    provider: str = "",
    model: str = "",
    items: object | None = None,
    approvals: object | None = None,
) -> dict[str, object]:
    """Read both stores. The cutoff is the same value adopt-confident uses."""
    return measure(
        runs.all_runs(),  # type: ignore[attr-defined]
        decisions.all_current(),  # type: ignore[attr-defined]
        provider=provider,
        model=model,
        current_threshold=current_review_threshold(),
        type_of=_types(items, approvals),
    )


def _types(items: object | None, approvals: object | None) -> Callable[[str, int], str] | None:
    if items is None:
        return None
    cache: dict[tuple[str, int], str] = {}

    def lookup(paper_id: str, order_no: int) -> str:
        key = (paper_id, int(order_no))
        if key in cache:
            return cache[key]
        found = ""
        for item in items.items_of(paper_id):  # type: ignore[attr-defined]
            if int(item.order_no) != key[1]:
                continue
            snapshot = None
            reader = getattr(approvals, "read_snapshot", None) if approvals is not None else None
            if reader is not None:
                snapshot = reader(getattr(item, "question_version_id", ""))
            snap_type = "" if snapshot is None else str(getattr(snapshot, "type", "") or "")
            kinds = tuple(
                str(getattr(box, "kind", "") or "") for box in (getattr(item, "boxes", ()) or ())
            )
            found = question_type(
                snap_type,
                str(getattr(item, "option_text", "") or ""),
                str(getattr(item, "stem_text", "") or ""),
                kinds,
            )
            break
        cache[key] = found
        return found

    return lookup
