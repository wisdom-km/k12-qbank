"""In-memory AI slots. Ciphertext stays in the row. This file does not encrypt."""

from __future__ import annotations

import threading

from backend.ai.domain.slots import SlotRow


class MemoryAiSlotConfigs:
    def __init__(self) -> None:
        self._rows: dict[str, SlotRow] = {}
        self._lock = threading.Lock()

    def get(self, slot_key: str) -> SlotRow | None:
        with self._lock:
            return self._rows.get(slot_key)

    def save(self, row: SlotRow) -> None:
        with self._lock:
            self._rows[row.slot_key] = row

    def list(self) -> tuple[SlotRow, ...]:
        with self._lock:
            rows = list(self._rows.values())
        return tuple(sorted(rows, key=lambda item: item.slot_key))
