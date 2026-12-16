"""V037 up, down, up. Skips unless K12_PG_DSN is a scratch database."""

from __future__ import annotations

import os
import unittest
from urllib.parse import urlsplit


class V037PgTest(unittest.TestCase):
    def setUp(self) -> None:
        dsn = os.environ.get("K12_PG_DSN", "").strip()
        if not dsn:
            self.skipTest("K12_PG_DSN is not set")
        name = urlsplit(dsn).path.strip("/").split("/")[-1]
        if name in {"k12", "k12_trial"} and os.environ.get("GITHUB_ACTIONS", "") == "":
            self.fail("refusing a local database")
        self.dsn = dsn

    def test_v037_down_then_up_twice(self) -> None:
        import psycopg

        from backend.bootstrap.compose import repo_root
        from backend.bootstrap.migrate import LOCK_KEY, discover, migrate, sql_statements

        root = repo_root()
        item = next(row for row in discover(root) if row.version == "V037")
        for _ in range(2):
            with psycopg.connect(self.dsn) as conn:
                with conn.transaction():
                    conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_KEY,))
                    for statement in sql_statements(item.down.read_text(encoding="utf-8")):
                        conn.execute(statement)
                    conn.execute("DELETE FROM schema_migrations WHERE version = %s", ("V037",))
            with psycopg.connect(self.dsn) as conn:
                found = conn.execute(
                    "SELECT to_regclass(%s)",
                    ("teaching_presentation_states",),
                ).fetchone()
                self.assertIsNone(found[0] if found else None)
                sessions = conn.execute("SELECT to_regclass(%s)", ("teaching_sessions",)).fetchone()
                self.assertIsNotNone(sessions[0] if sessions else None)
            applied = migrate(self.dsn, root, "up")
            self.assertEqual(applied, ["V037"])
            with psycopg.connect(self.dsn) as conn:
                found = conn.execute(
                    "SELECT to_regclass(%s)",
                    ("teaching_presentation_states",),
                ).fetchone()
                self.assertIsNotNone(found[0] if found else None)
                column = conn.execute(
                    """
                    SELECT data_type, is_nullable, column_default
                    FROM information_schema.columns
                    WHERE table_name = 'teaching_presentation_states' AND column_name = 'state_json'
                    """
                ).fetchone()
                self.assertIsNotNone(column)
                self.assertEqual(column[0], "jsonb")
                self.assertEqual(column[1], "NO")
                foreign = conn.execute(
                    """
                    SELECT count(*) FROM pg_constraint
                    WHERE contype = 'f' AND conrelid = 'teaching_presentation_states'::regclass
                    """
                ).fetchone()
            self.assertEqual(int(foreign[0]), 0)
