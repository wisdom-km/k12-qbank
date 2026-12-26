"""In-memory runs. One active row per intake."""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timezone

from backend.ai.domain.day import STALE_AFTER, day_bounds
from backend.ai.domain.records import Run, Suggestion
from backend.kernel.result import StoreFault

_OPEN = frozenset({"queued", "running"})


class MemoryRuns:
    def __init__(self) -> None:
        self._rows: dict[str, Run] = {}
        self._lock = threading.Lock()

    def insert(self, run: Run, *, day: str = "", limit: int | None = None) -> None:
        with self._lock:
            if limit is not None and self._started_on(day) >= limit:
                raise StoreFault("ai_daily_limit")
            self._interrupt(lambda row: row.intake_id == run.intake_id and _parsed(row.started_at) < _parsed(run.started_at) - STALE_AFTER)
            if any(row.intake_id == run.intake_id and row.status in _OPEN for row in self._rows.values()):
                raise StoreFault("ai_run_in_progress")
            self._rows[run.run_id] = run

    def get(self, run_id: str) -> Run | None:
        with self._lock:
            return self._rows.get(run_id)

    def for_intake(self, intake_id: str) -> tuple[Run, ...]:
        with self._lock:
            rows = [row for row in self._rows.values() if row.intake_id == intake_id]
        return tuple(rows)

    def drop_intakes(self, intake_ids: tuple[str, ...] | list[str]) -> None:
        gone = set(intake_ids)
        if not gone:
            return
        with self._lock:
            self._rows = {key: row for key, row in self._rows.items() if row.intake_id not in gone}

    def all_runs(self) -> tuple[Run, ...]:
        with self._lock:
            rows = list(self._rows.values())
        return tuple(sorted(rows, key=lambda row: (row.started_at, row.run_id)))

    def count_started_on(self, day: str) -> int:
        with self._lock:
            return self._started_on(day)

    def _started_on(self, day: str) -> int:
        start, end = day_bounds(day)
        return sum(1 for row in self._rows.values() if start <= _parsed(row.started_at) < end)

    def mark_running(self, run_id: str) -> bool:
        with self._lock:
            current = self._rows.get(run_id)
            if current is None or current.status != "queued":
                return False
            self._rows[run_id] = replace(current, status="running")
            return True

    def finish(
        self,
        run_id: str,
        *,
        status: str,
        error_code: str,
        input_tokens: int | None,
        output_tokens: int | None,
        external_match: str,
        page_match: str,
        suggestions: tuple[Suggestion, ...],
    ) -> None:
        with self._lock:
            current = self._rows.get(run_id)
            if current is None:
                raise StoreFault("not_found")
            if current.status not in _OPEN:
                return
            self._rows[run_id] = replace(
                current,
                status=status,
                error_code=error_code,
                finished_at=_now(),
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                external_match=external_match,
                page_match=page_match,
                suggestions=suggestions,
            )

    def interrupt_open(self) -> int:
        with self._lock:
            return self._interrupt(lambda _row: True)

    def _interrupt(self, wanted: Callable[[Run], bool]) -> int:
        count = 0
        for run_id, current in list(self._rows.items()):
            if current.status not in _OPEN or not wanted(current):
                continue
            self._rows[run_id] = replace(current, status="failed", error_code="interrupted", finished_at=_now())
            count += 1
        return count

    def dump_text(self) -> str:
        """Test helper. Joins stored fields. It does not read a model response."""
        with self._lock:
            parts: list[str] = []
            for row in self._rows.values():
                parts.append(
                    " ".join(
                        (
                            row.run_id,
                            row.intake_id,
                            row.provider,
                            row.model,
                            row.prompt_version,
                            row.status,
                            row.error_code,
                            row.external_match,
                            row.page_match,
                        )
                    )
                )
                for item in row.suggestions:
                    parts.append(
                        " ".join(
                            (
                                str(item.order_no),
                                item.transcription,
                                item.verdict,
                                item.reason,
                                item.judged_by,
                                item.paper_id,
                            )
                        )
                    )
            return "\n".join(parts)


def _parsed(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
