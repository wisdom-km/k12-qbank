"""PostgreSQL institution brand. SQL stays in this file."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any, TypeVar

from backend.identity.domain.branding import DEFAULT_NAME, DEFAULT_SLOGAN, InstitutionBrand

T = TypeVar("T")


class PgBranding:
    def __init__(self, pool: object) -> None:
        self._pool = pool

    def read(self) -> InstitutionBrand:
        row = _run(
            self._pool,
            lambda conn: conn.execute(
                """
                SELECT org_name, org_slogan, logo_mime, updated_at, updated_by,
                       logo_bytes IS NOT NULL
                FROM institution_settings
                WHERE id = 1
                """
            ).fetchone(),
        )
        return _brand(row)

    def save_text(self, org_name: str, org_slogan: str, actor_id: str, moment: datetime) -> InstitutionBrand:
        row = _run(
            self._pool,
            lambda conn: conn.execute(
                """
                UPDATE institution_settings
                SET org_name = %s, org_slogan = %s, updated_at = %s, updated_by = %s
                WHERE id = 1
                RETURNING org_name, org_slogan, logo_mime, updated_at, updated_by,
                          logo_bytes IS NOT NULL
                """,
                (org_name, org_slogan, moment, actor_id),
            ).fetchone(),
        )
        return _brand(row)

    def save_logo(self, data: bytes, mime: str, actor_id: str, moment: datetime) -> InstitutionBrand:
        row = _run(
            self._pool,
            lambda conn: conn.execute(
                """
                UPDATE institution_settings
                SET logo_bytes = %s, logo_mime = %s, updated_at = %s, updated_by = %s
                WHERE id = 1
                RETURNING org_name, org_slogan, logo_mime, updated_at, updated_by,
                          logo_bytes IS NOT NULL
                """,
                (data, mime, moment, actor_id),
            ).fetchone(),
        )
        return _brand(row)

    def clear_logo(self, actor_id: str, moment: datetime) -> InstitutionBrand:
        row = _run(
            self._pool,
            lambda conn: conn.execute(
                """
                UPDATE institution_settings
                SET logo_bytes = NULL, logo_mime = NULL, updated_at = %s, updated_by = %s
                WHERE id = 1
                RETURNING org_name, org_slogan, logo_mime, updated_at, updated_by,
                          logo_bytes IS NOT NULL
                """,
                (moment, actor_id),
            ).fetchone(),
        )
        return _brand(row)

    def logo(self) -> tuple[bytes, str] | None:
        row = _run(
            self._pool,
            lambda conn: conn.execute(
                """
                SELECT logo_bytes, logo_mime
                FROM institution_settings
                WHERE id = 1 AND logo_bytes IS NOT NULL AND logo_mime IS NOT NULL
                """
            ).fetchone(),
        )
        if row is None:
            return None
        return bytes(row[0]), str(row[1])


def _brand(row: object) -> InstitutionBrand:
    if row is None:
        return InstitutionBrand(DEFAULT_NAME, DEFAULT_SLOGAN, False, None, datetime.now().astimezone(), None)
    return InstitutionBrand(
        org_name=str(row[0]),
        org_slogan=str(row[1]),
        has_logo=bool(row[5]),
        logo_mime=None if row[2] is None else str(row[2]),
        updated_at=row[3],
        updated_by=None if row[4] is None else str(row[4]),
    )


def _run(pool: object, work: Callable[[Any], T]) -> T:
    with pool.connection() as conn:  # type: ignore[attr-defined]
        with conn.transaction():
            return work(conn)
