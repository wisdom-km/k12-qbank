"""In-memory teacher decisions. One current row per paper item."""

from __future__ import annotations

import threading
from collections.abc import Callable, Sequence
from dataclasses import replace
from typing import TypeVar

from backend.practice.domain.decision import TeacherDecision

T = TypeVar("T")


class MemoryDecisions:
    def __init__(self) -> None:
        self._rows: dict[str, TeacherDecision] = {}
        self._lock = threading.Lock()

    def current(self, paper_id: str, order_no: int) -> TeacherDecision | None:
        with self._lock:
            return self._current(paper_id, order_no)

    def currents(self, paper_id: str) -> tuple[TeacherDecision, ...]:
        with self._lock:
            rows = [
                row
                for row in self._rows.values()
                if row.paper_id == paper_id and not row.voided_at
            ]
        return tuple(sorted(rows, key=lambda row: row.order_no))

    def currents_of_many(self, paper_ids: Sequence[str]) -> dict[str, tuple[TeacherDecision, ...]]:
        wanted = [str(item) for item in paper_ids if str(item).strip()]
        with self._lock:
            grouped: dict[str, list[TeacherDecision]] = {paper_id: [] for paper_id in wanted}
            for row in self._rows.values():
                if row.paper_id in grouped and not row.voided_at:
                    grouped[row.paper_id].append(row)
        return {
            paper_id: tuple(sorted(rows, key=lambda row: row.order_no))
            for paper_id, rows in grouped.items()
        }

    def history(self, paper_id: str) -> tuple[TeacherDecision, ...]:
        with self._lock:
            rows = [row for row in self._rows.values() if row.paper_id == paper_id]
        return tuple(sorted(rows, key=lambda row: (row.order_no, row.decided_at, row.decision_id)))

    def drop_paper(self, paper_id: str) -> None:
        with self._lock:
            self._rows = {key: row for key, row in self._rows.items() if row.paper_id != paper_id}

    def all_current(self) -> tuple[TeacherDecision, ...]:
        with self._lock:
            rows = [row for row in self._rows.values() if not row.voided_at]
        return tuple(sorted(rows, key=lambda row: (row.decided_at, row.paper_id, row.order_no)))

    def replace(self, row: TeacherDecision) -> None:
        """Void the current row, then insert. The new row is the only current one."""
        with self._lock:
            _MemoryView(self).insert(row)

    def locked_paper(self, paper_id: str, work: Callable[[_MemoryView], T]) -> T:
        """One paper at a time. The view methods do not take this lock again."""
        del paper_id
        with self._lock:
            view = _MemoryView(self)
            rows = dict(self._rows)
            try:
                return work(view)
            except BaseException:
                self._rows = rows
                view.undo()
                raise

    def _current(self, paper_id: str, order_no: int) -> TeacherDecision | None:
        for row in self._rows.values():
            if row.paper_id == paper_id and row.order_no == order_no and not row.voided_at:
                return row
        return None


class _MemoryView:
    def __init__(self, store: MemoryDecisions) -> None:
        self._store = store
        self._undo: list[Callable[[], None]] = []

    def mistakes(self, port: object) -> object:
        """The mistake rows that must change together with this conclusion."""
        self._undo.append(port.mark())  # type: ignore[attr-defined]
        return port

    def undo(self) -> None:
        for restore in reversed(self._undo):
            restore()

    def current(self, paper_id: str, order_no: int) -> TeacherDecision | None:
        return self._store._current(paper_id, order_no)

    def currents(self, paper_id: str) -> tuple[TeacherDecision, ...]:
        rows = [
            row
            for row in self._store._rows.values()
            if row.paper_id == paper_id and not row.voided_at
        ]
        return tuple(sorted(rows, key=lambda row: row.order_no))

    def item_rows(self, paper_id: str, order_no: int) -> tuple[TeacherDecision, ...]:
        return tuple(
            row
            for row in self._store._rows.values()
            if row.paper_id == paper_id and row.order_no == order_no
        )

    def insert(self, row: TeacherDecision) -> None:
        current = self._store._current(row.paper_id, row.order_no)
        if current is not None:
            self._store._rows[current.decision_id] = replace(current, voided_at=row.decided_at)
        self._store._rows[row.decision_id] = row

    def mark(self, paper_id: str, order_nos: tuple[int, ...], reason: str, marked_at: str) -> tuple[int, ...]:
        found: list[int] = []
        for order_no in order_nos:
            row = self._store._current(paper_id, order_no)
            if row is None:
                continue
            self._store._rows[row.decision_id] = replace(
                row,
                needs_recheck=True,
                recheck_reason=reason,
                recheck_marked_at=marked_at,
            )
            found.append(order_no)
        return tuple(sorted(found))
