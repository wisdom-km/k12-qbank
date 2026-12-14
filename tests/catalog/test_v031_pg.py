"""V031 up, down, up. Skips unless K12_PG_DSN is a scratch database."""

from __future__ import annotations

import os
import unittest
from urllib.parse import urlsplit


class V031PgTest(unittest.TestCase):
    def setUp(self) -> None:
        dsn = os.environ.get("K12_PG_DSN", "").strip()
        if not dsn:
            self.skipTest("K12_PG_DSN is not set")
        name = urlsplit(dsn).path.strip("/").split("/")[-1]
        if name in {"k12", "k12_trial"} and os.environ.get("GITHUB_ACTIONS", "") == "":
            self.fail("refusing a local database")
        self.dsn = dsn

    def test_v031_down_then_up(self) -> None:
        import psycopg

        from backend.bootstrap.compose import repo_root
        from backend.bootstrap.migrate import LOCK_KEY, discover, migrate, sql_statements

        root = repo_root()
        item = next(row for row in discover(root) if row.version == "V031")
        for _ in range(2):
            with psycopg.connect(self.dsn) as conn:
                with conn.transaction():
                    conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_KEY,))
                    for statement in sql_statements(item.down.read_text(encoding="utf-8")):
                        conn.execute(statement)
                    conn.execute("DELETE FROM schema_migrations WHERE version = %s", ("V031",))
            applied = migrate(self.dsn, root, "up")
            self.assertEqual(applied, ["V031"])
            with psycopg.connect(self.dsn) as conn:
                rows = conn.execute(
                    """
                    SELECT column_name, column_default, is_nullable
                    FROM information_schema.columns
                    WHERE table_name = 'teacher_decision'
                      AND column_name IN (
                        'operation_key', 'evidence_intake_id', 'needs_recheck',
                        'recheck_reason', 'recheck_marked_at'
                      )
                    """
                ).fetchall()
            found = {str(row[0]): row for row in rows}
            self.assertEqual(set(found), {
                "operation_key",
                "evidence_intake_id",
                "needs_recheck",
                "recheck_reason",
                "recheck_marked_at",
            })
            for name in ("operation_key", "evidence_intake_id", "recheck_reason"):
                self.assertIn("''", str(found[name][1]).replace("::text", ""))
                self.assertEqual(found[name][2], "NO")
            self.assertIn("false", str(found["needs_recheck"][1]).lower())
            self.assertEqual(found["needs_recheck"][2], "NO")
            self.assertEqual(found["recheck_marked_at"][2], "YES")
