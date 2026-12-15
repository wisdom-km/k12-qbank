"""V034 up, down, up. Skips unless K12_PG_DSN is a scratch database."""

from __future__ import annotations

import os
import unittest
from urllib.parse import urlsplit

_TABLES = ("mistake_records", "mistake_events")


class V034PgTest(unittest.TestCase):
    def setUp(self) -> None:
        dsn = os.environ.get("K12_PG_DSN", "").strip()
        if not dsn:
            self.skipTest("K12_PG_DSN is not set")
        name = urlsplit(dsn).path.strip("/").split("/")[-1]
        if name in {"k12", "k12_trial"} and os.environ.get("GITHUB_ACTIONS", "") == "":
            self.fail("refusing a local database")
        self.dsn = dsn

    def test_v034_down_then_up_twice(self) -> None:
        import psycopg

        from backend.bootstrap.compose import repo_root
        from backend.bootstrap.migrate import LOCK_KEY, discover, migrate, sql_statements

        root = repo_root()
        item = next(row for row in discover(root) if row.version == "V034")
        for _ in range(2):
            with psycopg.connect(self.dsn) as conn:
                with conn.transaction():
                    conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_KEY,))
                    for statement in sql_statements(item.down.read_text(encoding="utf-8")):
                        conn.execute(statement)
                    conn.execute("DELETE FROM schema_migrations WHERE version = %s", ("V034",))
            with psycopg.connect(self.dsn) as conn:
                for table in _TABLES:
                    found = conn.execute("SELECT to_regclass(%s)", (table,)).fetchone()
                    self.assertIsNone(found[0] if found else None, table)
            applied = migrate(self.dsn, root, "up")
            self.assertEqual(applied, ["V034"])
            with psycopg.connect(self.dsn) as conn:
                for table in _TABLES:
                    found = conn.execute("SELECT to_regclass(%s)", (table,)).fetchone()
                    self.assertIsNotNone(found[0] if found else None, table)
                unique = conn.execute(
                    """
                    SELECT conname FROM pg_constraint
                    WHERE conname = 'mistake_records_source_anchor'
                    """
                ).fetchall()
                foreign = conn.execute(
                    """
                    SELECT count(*) FROM pg_constraint
                    WHERE contype = 'f'
                      AND conrelid IN ('mistake_records'::regclass, 'mistake_events'::regclass)
                    """
                ).fetchone()
                indexed = conn.execute(
                    """
                    SELECT indexname FROM pg_indexes
                    WHERE indexname = 'mistake_records_student_subject_status'
                    """
                ).fetchall()
            self.assertEqual(len(unique), 1)
            self.assertEqual(int(foreign[0]), 0)
            self.assertEqual(len(indexed), 1)
