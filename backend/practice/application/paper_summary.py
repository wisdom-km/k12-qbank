"""Paged paper list with intake and recheck counts. One batch read per kind."""

from __future__ import annotations

from backend.kernel.result import Err, Ok
from backend.practice.application.intake_photo import pages_of
from backend.practice.application.visible import visible_papers
from backend.practice.domain.paper import Paper

_VERDICTS = frozenset({"correct", "incorrect", "partial", "blank"})
_FILTERS = frozenset({"", "all", "missing", "received", "recheck", "to_grade"})
_ISSUED = "已发放"


def list_paper_page(
    actor_id: str,
    auth: object,
    practice: object,
    items: object,
    decisions: object,
    intake: object,
    *,
    limit: int | None,
    offset: int,
    status: str,
    intake_filter: str,
) -> Ok[dict[str, object]] | Err:
    """Visible papers, then one items, intake, and decision read. Badges ignore the page."""
    if offset < 0 or (limit is not None and (limit < 1 or limit > 100)):
        return Err("validation_failed", "validation_failed")
    if intake_filter not in _FILTERS:
        return Err("validation_failed", "validation_failed")
    chosen_status = status.strip()
    if len(chosen_status) > 40:
        return Err("validation_failed", "validation_failed")
    visible = visible_papers(actor_id, _AuthCache(auth), practice)
    packed = _pack(visible, items, decisions, intake)
    badges = _badges(packed)
    chosen = [row for row in packed if _keep(row, chosen_status, intake_filter)]
    chosen.sort(key=lambda row: (str(row["issued_on"]), str(row["paper_id"])), reverse=True)
    total = len(chosen)
    if limit is None:
        page = chosen[offset:]
        has_more = False
        limit_out: int | None = None
    else:
        page = chosen[offset : offset + limit]
        has_more = offset + len(page) < total
        limit_out = limit
    return Ok(
        {
            "rows": page,
            "total": total,
            "limit": limit_out,
            "offset": offset,
            "has_more": has_more,
            "nav_badges": badges,
        }
    )


def _pack(
    papers: tuple[Paper, ...],
    items: object,
    decisions: object,
    intake: object,
) -> list[dict[str, object]]:
    paper_ids = [paper.paper_id for paper in papers]
    item_rows = _grouped(items, "items_of_many", "items_of", paper_ids)
    decision_rows = _grouped(decisions, "currents_of_many", "currents", paper_ids)
    intake_rows = _grouped(intake, "currents_of_many", "currents", paper_ids)
    packed: list[dict[str, object]] = []
    for paper in papers:
        found_items = item_rows.get(paper.paper_id, ())
        page_count = pages_of(paper, found_items)
        missing_page_nos, latest_uploaded_at = _intake_gap(intake_rows.get(paper.paper_id, ()), page_count)
        received = page_count - len(missing_page_nos) if page_count > 0 else 0
        total_items, confirmed, recheck = _item_counts(found_items, decision_rows.get(paper.paper_id, ()))
        packed.append(
            {
                "paper": paper,
                "paper_id": paper.paper_id,
                "issued_on": str(paper.issued_on or ""),
                "status": str(paper.status or ""),
                "page_count": page_count,
                "received_pages": received,
                "missing_pages": len(missing_page_nos),
                "missing_page_nos": missing_page_nos,
                "latest_uploaded_at": latest_uploaded_at,
                "has_received": received > 0,
                "confirmed_items": confirmed,
                "total_items": total_items,
                "recheck_count": recheck,
            }
        )
    return packed


def _grouped(store: object, batch_name: str, one_name: str, paper_ids: list[str]) -> dict[str, tuple[object, ...]]:
    if not paper_ids:
        return {}
    batch = getattr(store, batch_name, None)
    if batch is not None:
        found = dict(batch(paper_ids))
        return {paper_id: tuple(found.get(paper_id, ())) for paper_id in paper_ids}
    one = getattr(store, one_name)
    return {paper_id: tuple(one(paper_id)) for paper_id in paper_ids}


def _intake_gap(pages: tuple[object, ...], page_count: int) -> tuple[list[int], str]:
    """Missing page numbers and the newest current upload. Rows are already loaded."""
    if page_count <= 0:
        return [], ""
    stamps: dict[int, str] = {}
    for page in pages:
        number = int(getattr(page, "page_no", 0) or 0)
        if number < 1 or number > page_count:
            continue
        stamp = str(getattr(page, "uploaded_at", "") or "")
        if number not in stamps or stamp > stamps[number]:
            stamps[number] = stamp
    missing = [number for number in range(1, page_count + 1) if number not in stamps]
    latest = max(stamps.values(), default="")
    return missing, latest


def _item_counts(items: tuple[object, ...], decisions: tuple[object, ...]) -> tuple[int, int, int]:
    orders = {int(item.order_no) for item in items}
    current = {int(row.order_no): row for row in decisions}
    confirmed = recheck = 0
    for order in orders:
        decision = current.get(order)
        if decision is None:
            continue
        if getattr(decision, "needs_recheck", False):
            recheck += 1
            continue
        verdict = str(getattr(decision, "verdict", "") or "")
        if verdict in _VERDICTS:
            confirmed += 1
    return len(items), confirmed, recheck


def _open_missing(row: dict[str, object]) -> bool:
    total = int(row["page_count"])
    received = int(row["received_pages"])
    return total > 0 and received < total and (str(row["status"]) == _ISSUED or received > 0)


def _to_grade(row: dict[str, object]) -> bool:
    """A photo is in and at least one answer still waits for the teacher."""
    return int(row["received_pages"]) > 0 and int(row["confirmed_items"]) < int(row["total_items"])


def _badges(rows: list[dict[str, object]]) -> dict[str, int]:
    return {
        "intake_missing_papers": sum(1 for row in rows if _open_missing(row)),
        "grading_ready_papers": sum(1 for row in rows if _to_grade(row)),
        "recheck_papers": sum(1 for row in rows if int(row["recheck_count"]) > 0),
    }


def _keep(row: dict[str, object], status: str, intake_filter: str) -> bool:
    if status and str(row["status"]) != status:
        return False
    if intake_filter in {"", "all"}:
        return True
    if intake_filter == "missing":
        return _open_missing(row)
    if intake_filter == "received":
        return int(row["page_count"]) > 0 and int(row["received_pages"]) >= int(row["page_count"])
    if intake_filter == "to_grade":
        return _to_grade(row)
    return int(row["recheck_count"]) > 0


class _AuthCache:
    """Remember allow() for this list request only."""

    def __init__(self, auth: object) -> None:
        self._auth = auth
        self._cache: dict[tuple[str, str, str], bool] = {}

    def allow(self, teacher_id: str, student_id: str, subject_id: str) -> bool:
        key = (teacher_id, student_id, subject_id)
        if key not in self._cache:
            self._cache[key] = bool(self._auth.allow(teacher_id, student_id, subject_id))  # type: ignore[attr-defined]
        return self._cache[key]
