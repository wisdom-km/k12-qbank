"""PostgreSQL question layout overrides. SQL stays in this file."""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from typing import Any, TypeVar

from backend.practice.domain.layout_override import QuestionLayoutOverride

T = TypeVar("T")

_COLUMNS = "question_version_id, answer_space, option_cols, blank_widths, box_height, answer_style"


class PgLayoutOverrides:
    def __init__(self, pool: object) -> None:
        self._pool = pool

    def get(self, question_version_id: str) -> QuestionLayoutOverride | None:
        return _run(
            self._pool,
            lambda conn: _one(
                conn,
                f"SELECT {_COLUMNS} FROM question_layout_override WHERE question_version_id = %s",
                (question_version_id,),
            ),
        )

    def get_many(self, question_version_ids: Sequence[str]) -> dict[str, QuestionLayoutOverride]:
        ids = list(question_version_ids)
        if not ids:
            return {}
        rows = _run(
            self._pool,
            lambda conn: conn.execute(
                f"SELECT {_COLUMNS} FROM question_layout_override WHERE question_version_id = ANY(%s)",
                (ids,),
            ).fetchall(),
        )
        found = {row.question_version_id: row for row in (_override(item) for item in rows)}
        return found

    def save(self, override: QuestionLayoutOverride, updated_by: str) -> None:
        payload = None if override.blank_widths is None else json.dumps(list(override.blank_widths))

        def work(conn: Any) -> None:
            conn.execute(
                """
                INSERT INTO question_layout_override (
                    question_version_id, answer_space, option_cols, blank_widths,
                    box_height, answer_style, updated_by
                )
                VALUES (%s, %s, %s, %s::jsonb, %s, %s, %s)
                ON CONFLICT (question_version_id) DO UPDATE SET
                    answer_space = EXCLUDED.answer_space,
                    option_cols = EXCLUDED.option_cols,
                    blank_widths = EXCLUDED.blank_widths,
                    box_height = EXCLUDED.box_height,
                    answer_style = EXCLUDED.answer_style,
                    updated_by = EXCLUDED.updated_by,
                    updated_at = now()
                """,
                (
                    override.question_version_id,
                    override.answer_space,
                    override.option_cols,
                    payload,
                    override.box_height,
                    override.answer_style,
                    updated_by,
                ),
            )

        _run(self._pool, work)

    def ids(self) -> tuple[str, ...]:
        rows = _run(
            self._pool,
            lambda conn: conn.execute(
                "SELECT question_version_id FROM question_layout_override ORDER BY question_version_id"
            ).fetchall(),
        )
        return tuple(str(row[0]) for row in rows)

    def delete(self, question_version_id: str) -> bool:
        def work(conn: Any) -> bool:
            row = conn.execute(
                "DELETE FROM question_layout_override WHERE question_version_id = %s RETURNING question_version_id",
                (question_version_id,),
            ).fetchone()
            return row is not None

        return _run(self._pool, work)


def _one(conn: Any, statement: str, params: tuple[object, ...]) -> QuestionLayoutOverride | None:
    row = conn.execute(statement, params).fetchone()
    if row is None:
        return None
    return _override(row)


def _override(row: Sequence[object]) -> QuestionLayoutOverride:
    raw = row[3]
    widths: tuple[float, ...] | None = None
    if raw is not None:
        parsed = json.loads(raw) if isinstance(raw, str) else raw
        widths = tuple(float(item) for item in parsed)  # type: ignore[union-attr]
    return QuestionLayoutOverride(
        question_version_id=str(row[0]),
        answer_space=None if row[1] is None else str(row[1]),
        option_cols=None if row[2] is None else str(row[2]),
        blank_widths=widths,
        box_height=None if row[4] is None else float(row[4]),  # type: ignore[arg-type]
        answer_style=None if row[5] is None else str(row[5]),
    )


def _run(pool: object, work: Callable[[Any], T]) -> T:
    with pool.connection() as conn:  # type: ignore[attr-defined]
        with conn.transaction():
            return work(conn)
