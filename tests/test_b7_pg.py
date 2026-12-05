"""V027 enrollment tables. Skipped unless K12_PG_DSN points at a scratch database."""

from __future__ import annotations

import os
import unittest
from urllib.parse import urlsplit


class EnrollmentPgTest(unittest.TestCase):
    def setUp(self) -> None:
        dsn = os.environ.get("K12_PG_DSN", "").strip()
        if not dsn:
            self.skipTest("K12_PG_DSN is not set")
        name = urlsplit(dsn).path.strip("/").split("/")[-1]
        if name in {"k12", "k12_trial"}:
            self.fail("refusing a local database")
        from psycopg_pool import ConnectionPool

        from backend.bootstrap.compose import repo_root
        from backend.bootstrap.migrate import migrate

        self.dsn = dsn
        migrate(dsn, repo_root(), "up")
        self.pool = ConnectionPool(dsn, min_size=1, max_size=1, open=True)

    def tearDown(self) -> None:
        pool = getattr(self, "pool", None)
        if pool is not None:
            pool.close()

    def test_v027_up_down_up(self) -> None:
        self.pool.close()
        self.pool = None
        _v027_round_trip(self.dsn)


def _v027_round_trip(dsn: str) -> None:
    import psycopg

    from backend.bootstrap.compose import repo_root
    from backend.bootstrap.migrate import discover, migrate, sql_statements

    root = repo_root()
    migrate(dsn, root, "up")
    item = next(row for row in discover(root) if row.version == "V027")
    _expect_subjects(dsn, True)
    try:
        with psycopg.connect(dsn) as conn:
            with conn.transaction():
                for statement in sql_statements(item.down.read_text(encoding="utf-8")):
                    conn.execute(statement)
                conn.execute("DELETE FROM schema_migrations WHERE version = %s", ("V027",))
        _expect_subjects(dsn, False)
    finally:
        migrate(dsn, root, "up")
        _expect_subjects(dsn, True)
        _expect_column(dsn, "papers", "paper_title", True)


def _expect_subjects(dsn: str, present: bool) -> None:
    import psycopg

    with psycopg.connect(dsn) as conn:
        found = conn.execute("SELECT to_regclass('public.student_subjects')").fetchone()
    exists = found is not None and found[0] is not None
    if present and not exists:
        raise AssertionError("student_subjects missing")
    if not present and exists:
        raise AssertionError("student_subjects still present")


def _expect_column(dsn: str, table: str, column: str, present: bool) -> None:
    import psycopg

    with psycopg.connect(dsn) as conn:
        found = conn.execute(
            """
            SELECT 1
            FROM information_schema.columns
            WHERE table_schema = 'public' AND table_name = %s AND column_name = %s
            """,
            (table, column),
        ).fetchone()
    exists = found is not None
    if present and not exists:
        raise AssertionError(column + " missing on " + table)
    if not present and exists:
        raise AssertionError(column + " still present on " + table)
