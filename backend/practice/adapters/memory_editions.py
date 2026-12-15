"""In-memory report editions. Status changes never rewrite the snapshot."""

from __future__ import annotations

import copy
import threading
from dataclasses import replace

from backend.kernel.result import StoreFault
from backend.practice.domain.report_edition import ReportEdition


class MemoryEditions:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._rows: dict[str, ReportEdition] = {}

    def by_id(self, publication_id: str) -> ReportEdition | None:
        with self._lock:
            row = self._rows.get(publication_id)
            return None if row is None else _copy(row)

    def rows_of(self, student_id: str, subject_id: str) -> tuple[ReportEdition, ...]:
        with self._lock:
            found = [
                _copy(row)
                for row in self._rows.values()
                if row.student_id == student_id and row.subject_id == subject_id
            ]
        found.sort(key=lambda row: (row.edition_no, row.published_at), reverse=True)
        return tuple(found)

    def count(self) -> int:
        with self._lock:
            return len(self._rows)

    def publish_next(self, row: ReportEdition) -> ReportEdition:
        with self._lock:
            same = [
                item
                for item in self._rows.values()
                if _same_period(item, row)
            ]
            current = [item for item in same if item.status in {"published", "paused"}]
            predecessor = max(current, key=lambda item: item.edition_no) if current else None
            actual = "" if predecessor is None else predecessor.publication_id
            wanted = row.supersedes_publication_id
            if wanted and wanted != actual:
                raise StoreFault("invalid_action")
            next_no = 1 + max((item.edition_no for item in same), default=0)
            snapshot = copy.deepcopy(row.snapshot)
            snapshot["edition_no"] = next_no
            stored = replace(
                row,
                edition_no=next_no,
                status="published",
                supersedes_publication_id=wanted or actual,
                snapshot=snapshot,
                pause_reason="",
                paused_at=None,
            )
            if any(item.edition_no == next_no for item in same):
                raise StoreFault("invalid_action")
            self._rows[stored.publication_id] = stored
            for item in current:
                self._rows[item.publication_id] = replace(item, status="superseded")
            return _copy(stored)

    def pause(self, publication_id: str, reason: str, paused_at: object) -> ReportEdition:
        with self._lock:
            row = self._rows.get(publication_id)
            if row is None:
                raise StoreFault("not_found")
            if row.status != "published":
                raise StoreFault("invalid_action")
            stored = replace(row, status="paused", pause_reason=reason, paused_at=paused_at)
            self._rows[publication_id] = stored
            return _copy(stored)

    def drop_student(self, student_id: str) -> None:
        with self._lock:
            self._rows = {
                key: row for key, row in self._rows.items() if row.student_id != student_id
            }


def _same_period(left: ReportEdition, right: ReportEdition) -> bool:
    return (
        left.student_id == right.student_id
        and left.subject_id == right.subject_id
        and left.period_kind == right.period_kind
        and left.period_key == right.period_key
    )


def _copy(row: ReportEdition) -> ReportEdition:
    return replace(row, snapshot=copy.deepcopy(row.snapshot))
