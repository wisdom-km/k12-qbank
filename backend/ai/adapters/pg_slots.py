"""PostgreSQL AI slots. SQL stays in this file. The key column is ciphertext."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any, TypeVar

from backend.ai.domain.slots import SlotRow

T = TypeVar("T")

_COLUMNS = """
    slot_key, enabled, provider, base_url, model_name, key_mode,
    api_key_ciphertext, api_key_nonce, api_key_hint, timeout_sec,
    confidence_threshold, updated_by, updated_at
"""


class PgAiSlotConfigs:
    def __init__(self, pool: object) -> None:
        self._pool = pool

    def get(self, slot_key: str) -> SlotRow | None:
        row = _run(
            self._pool,
            lambda conn: conn.execute(
                f"SELECT {_COLUMNS} FROM ai_slot_configs WHERE slot_key = %s",
                (slot_key,),
            ).fetchone(),
        )
        if row is None:
            return None
        return _slot(row)

    def save(self, row: SlotRow) -> None:
        _run(
            self._pool,
            lambda conn: conn.execute(
                f"""
                INSERT INTO ai_slot_configs ({_COLUMNS})
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (slot_key) DO UPDATE SET
                    enabled = EXCLUDED.enabled,
                    provider = EXCLUDED.provider,
                    base_url = EXCLUDED.base_url,
                    model_name = EXCLUDED.model_name,
                    key_mode = EXCLUDED.key_mode,
                    api_key_ciphertext = EXCLUDED.api_key_ciphertext,
                    api_key_nonce = EXCLUDED.api_key_nonce,
                    api_key_hint = EXCLUDED.api_key_hint,
                    timeout_sec = EXCLUDED.timeout_sec,
                    confidence_threshold = EXCLUDED.confidence_threshold,
                    updated_by = EXCLUDED.updated_by,
                    updated_at = EXCLUDED.updated_at
                """,
                _values(row),
            ),
        )

    def list(self) -> tuple[SlotRow, ...]:
        rows = _run(
            self._pool,
            lambda conn: conn.execute(
                f"SELECT {_COLUMNS} FROM ai_slot_configs ORDER BY slot_key"
            ).fetchall(),
        )
        return tuple(_slot(row) for row in rows)


def _values(row: SlotRow) -> tuple[object, ...]:
    return (
        row.slot_key,
        row.enabled,
        row.provider,
        row.base_url,
        row.model_name,
        row.key_mode,
        row.api_key_ciphertext,
        row.api_key_nonce,
        row.api_key_hint,
        row.timeout_sec,
        row.confidence_threshold,
        row.updated_by,
        row.updated_at,
    )


def _slot(row: object) -> SlotRow:
    record = tuple(row)  # type: ignore[arg-type]
    threshold = record[10]
    cipher = None if record[6] is None else bytes(record[6])
    nonce = None if record[7] is None else bytes(record[7])
    moment = record[12]
    if not isinstance(moment, datetime):
        moment = datetime.now().astimezone()
    return SlotRow(
        slot_key=str(record[0]),
        enabled=bool(record[1]),
        provider=str(record[2]),
        base_url=str(record[3]),
        model_name=str(record[4]),
        key_mode=str(record[5]),
        api_key_ciphertext=cipher,
        api_key_nonce=nonce,
        api_key_hint=str(record[8]),
        timeout_sec=int(record[9]),
        confidence_threshold=None if threshold is None else float(threshold),
        updated_by=str(record[11]),
        updated_at=moment,
    )


def _run(pool: object, work: Callable[[Any], T]) -> T:
    with pool.connection() as conn:  # type: ignore[attr-defined]
        with conn.transaction():
            return work(conn)
