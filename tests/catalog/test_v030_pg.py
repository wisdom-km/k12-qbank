"""V030 up, down, up. Skips unless K12_PG_DSN is a scratch database."""

from __future__ import annotations

import os
import unittest
from urllib.parse import urlsplit


class V030PgTest(unittest.TestCase):
    def setUp(self) -> None:
        dsn = os.environ.get("K12_PG_DSN", "").strip()
        if not dsn:
            self.skipTest("K12_PG_DSN is not set")
        name = urlsplit(dsn).path.strip("/").split("/")[-1]
        if name in {"k12", "k12_trial"} and os.environ.get("GITHUB_ACTIONS", "") == "":
            self.fail("refusing a local database")
        self.dsn = dsn

    def test_v030_down_then_up(self) -> None:
        import psycopg

        from backend.bootstrap.compose import repo_root
        from backend.bootstrap.migrate import LOCK_KEY, discover, migrate, sql_statements

        root = repo_root()
        item = next(row for row in discover(root) if row.version == "V030")
        for _ in range(2):
            with psycopg.connect(self.dsn) as conn:
                with conn.transaction():
                    conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_KEY,))
                    for statement in sql_statements(item.down.read_text(encoding="utf-8")):
                        conn.execute(statement)
                    conn.execute("DELETE FROM schema_migrations WHERE version = %s", ("V030",))
            applied = migrate(self.dsn, root, "up")
            self.assertEqual(applied, ["V030"])
            with psycopg.connect(self.dsn) as conn:
                row = conn.execute(
                    """
                    SELECT column_default, is_nullable
                    FROM information_schema.columns
                    WHERE table_name = 'approvals' AND column_name = 'difficulty'
                    """
                ).fetchone()
            self.assertIsNotNone(row)
            assert row is not None
            self.assertIn("''", str(row[0]).replace("::text", ""))
            self.assertEqual(row[1], "NO")
