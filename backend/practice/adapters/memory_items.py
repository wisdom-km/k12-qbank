"""In-memory practice items. An empty list is the single-item fallback."""

from __future__ import annotations

import threading
from collections.abc import Sequence

from backend.practice.adapters.memory import MemoryPractice
from backend.practice.domain.item import PracticeItem, stored_item
from backend.practice.domain.paper import Paper


class MemoryPracticeItems:
    def __init__(self) -> None:
        self._rows: dict[tuple[str, int], PracticeItem] = {}
        self._lock = threading.Lock()

    def items_of(self, paper_id: str) -> tuple[PracticeItem, ...]:
        with self._lock:
            found = [item for (stored_id, _), item in self._rows.items() if stored_id == paper_id]
        found.sort(key=lambda item: item.order_no)
        return tuple(found)

    def items_of_many(self, paper_ids: Sequence[str]) -> dict[str, tuple[PracticeItem, ...]]:
        wanted = [str(item) for item in paper_ids if str(item).strip()]
        with self._lock:
            grouped: dict[str, list[PracticeItem]] = {paper_id: [] for paper_id in wanted}
            for (stored_id, _), item in self._rows.items():
                if stored_id in grouped:
                    grouped[stored_id].append(item)
        return {
            paper_id: tuple(sorted(items, key=lambda item: item.order_no))
            for paper_id, items in grouped.items()
        }

    def drop_paper(self, paper_id: str) -> None:
        with self._lock:
            self._rows = {key: item for key, item in self._rows.items() if key[0] != paper_id}

    def set_items(self, paper_id: str, items: Sequence[PracticeItem]) -> None:
        """Delete this paper's rows, then insert the given sequence. Empty is legal."""
        stored = tuple(stored_item(paper_id, item) for item in items)
        with self._lock:
            self._rows = {key: item for key, item in self._rows.items() if key[0] != paper_id}
            for item in stored:
                self._rows[(paper_id, item.order_no)] = item


class MemoryComposedWriter:
    """Memory has no page table. The paper row and the item rows are the unit."""

    def __init__(self, store: MemoryPractice, items: MemoryPracticeItems) -> None:
        self._store = store
        self._items = items

    def place_composed(self, paper: Paper, items: tuple[PracticeItem, ...]) -> None:
        self._store.add_paper(paper)
        self._items.set_items(paper.paper_id, items)



