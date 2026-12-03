"""PostgreSQL named paper templates. SQL stays on paper_layout_template."""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from typing import Any, TypeVar

from psycopg.types.json import Json

from backend.kernel.result import StoreFault
from backend.practice.domain.layout_params import LayoutError, layout_mapping, parse_layout
from backend.practice.domain.layout_template import BUILTIN_ID, PaperLayoutTemplate

T = TypeVar("T")

_COLUMNS = "template_id, name, params, is_default"


class PgLayoutTemplates:
    def __init__(self, pool: object) -> None:
        self._pool = pool

    def list_all(self) -> tuple[PaperLayoutTemplate, ...]:
        rows = _run(self._pool, lambda conn: conn.execute(f"SELECT {_COLUMNS} FROM paper_layout_template ORDER BY template_id").fetchall())
        return tuple(_template(row) for row in rows)

    def get(self, template_id: str) -> PaperLayoutTemplate | None:
        return _run(
            self._pool,
            lambda conn: _one(
                conn,
                f"SELECT {_COLUMNS} FROM paper_layout_template WHERE template_id = %s",
                (template_id,),
            ),
        )

    def get_default(self) -> PaperLayoutTemplate | None:
        return _run(
            self._pool,
            lambda conn: _one(
                conn,
                f"SELECT {_COLUMNS} FROM paper_layout_template WHERE is_default",
                (),
            ),
        )

    def save(self, template: PaperLayoutTemplate, updated_by: str) -> None:
        payload = Json(layout_mapping(template.params))

        def work(conn: Any) -> None:
            if template.is_default:
                conn.execute(
                    """
                    UPDATE paper_layout_template
                    SET is_default = false
                    WHERE is_default AND template_id <> %s
                    """,
                    (template.template_id,),
                )
            conn.execute(
                """
                INSERT INTO paper_layout_template (template_id, name, params, is_default, updated_by)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (template_id) DO UPDATE SET
                    name = EXCLUDED.name,
                    params = EXCLUDED.params,
                    is_default = EXCLUDED.is_default,
                    updated_by = EXCLUDED.updated_by,
                    updated_at = now()
                """,
                (template.template_id, template.name, payload, template.is_default, updated_by),
            )

        _run(self._pool, work)

    def set_default(self, template_id: str, updated_by: str) -> bool:
        def work(conn: Any) -> bool:
            if template_id == BUILTIN_ID:
                conn.execute("UPDATE paper_layout_template SET is_default = false WHERE is_default")
                return True
            found = conn.execute(
                "SELECT template_id FROM paper_layout_template WHERE template_id = %s",
                (template_id,),
            ).fetchone()
            if found is None:
                return False
            conn.execute("UPDATE paper_layout_template SET is_default = false WHERE is_default")
            conn.execute(
                """
                UPDATE paper_layout_template
                SET is_default = true, updated_by = %s, updated_at = now()
                WHERE template_id = %s
                """,
                (updated_by, template_id),
            )
            return True

        return _run(self._pool, work)

    def delete(self, template_id: str) -> bool:
        def work(conn: Any) -> bool:
            row = conn.execute(
                "DELETE FROM paper_layout_template WHERE template_id = %s RETURNING template_id",
                (template_id,),
            ).fetchone()
            return row is not None

        return _run(self._pool, work)


def _one(conn: Any, statement: str, params: tuple[object, ...]) -> PaperLayoutTemplate | None:
    row = conn.execute(statement, params).fetchone()
    if row is None:
        return None
    return _template(row)


def _template(row: Sequence[object]) -> PaperLayoutTemplate:
    raw = row[2]
    parsed = raw if isinstance(raw, dict) else json.loads(str(raw))
    params = parse_layout(parsed)
    if isinstance(params, LayoutError):
        raise StoreFault("invalid")
    return PaperLayoutTemplate(str(row[0]), str(row[1]), params, bool(row[3]))


def _run(pool: object, work: Callable[[Any], T]) -> T:
    with pool.connection() as conn:  # type: ignore[attr-defined]
        with conn.transaction():
            return work(conn)
