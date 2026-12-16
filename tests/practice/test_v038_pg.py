"""V038 up, down, up. Skips unless K12_PG_DSN is a scratch database."""

from __future__ import annotations

import os
import unittest
from urllib.parse import urlsplit


class V038PgTest(unittest.TestCase):
    def setUp(self) -> None:
        dsn = os.environ.get("K12_PG_DSN", "").strip()
        if not dsn:
            self.skipTest("K12_PG_DSN is not set")
        name = urlsplit(dsn).path.strip("/").split("/")[-1]
        if name in {"k12", "k12_trial"} and os.environ.get("GITHUB_ACTIONS", "") == "":
            self.fail("refusing a local database")
        self.dsn = dsn

    def test_v038_down_then_up_twice(self) -> None:
        import psycopg

        from backend.bootstrap.compose import repo_root
        from backend.bootstrap.migrate import LOCK_KEY, discover, migrate, sql_statements

        root = repo_root()
        item = next(row for row in discover(root) if row.version == "V038")
        for _ in range(2):
            with psycopg.connect(self.dsn) as conn:
                with conn.transaction():
                    conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_KEY,))
                    for statement in sql_statements(item.down.read_text(encoding="utf-8")):
                        conn.execute(statement)
                    conn.execute("DELETE FROM schema_migrations WHERE version = %s", ("V038",))
            with psycopg.connect(self.dsn) as conn:
                found = conn.execute(
                    "SELECT to_regclass(%s)",
                    ("teaching_board_drafts",),
                ).fetchone()
                self.assertIsNone(found[0] if found else None)
                sessions = conn.execute("SELECT to_regclass(%s)", ("teaching_sessions",)).fetchone()
                self.assertIsNotNone(sessions[0] if sessions else None)
            applied = migrate(self.dsn, root, "up")
            self.assertEqual(applied, ["V038"])
            with psycopg.connect(self.dsn) as conn:
                found = conn.execute(
                    "SELECT to_regclass(%s)",
                    ("teaching_board_drafts",),
                ).fetchone()
                self.assertIsNotNone(found[0] if found else None)
                columns = conn.execute(
                    """
                    SELECT column_name, data_type, is_nullable
                    FROM information_schema.columns
                    WHERE table_name = 'teaching_board_drafts'
                    ORDER BY ordinal_position
                    """
                ).fetchall()
                self.assertEqual(
                    [(row[0], row[1], row[2]) for row in columns],
                    [
                        ("session_id", "text", "NO"),
                        ("status", "text", "NO"),
                        ("strokes_json", "jsonb", "NO"),
                        ("board_note", "text", "NO"),
                        ("target_plan_id", "text", "NO"),
                        ("updated_at", "timestamp with time zone", "NO"),
                    ],
                )
                check = conn.execute(
                    """
                    SELECT pg_get_constraintdef(oid)
                    FROM pg_constraint
                    WHERE contype = 'c' AND conrelid = 'teaching_board_drafts'::regclass
                    """
                ).fetchone()
                self.assertIsNotNone(check)
                for word in ("draft", "kept", "added_to_plan", "cleared"):
                    self.assertIn(word, str(check[0]))
                foreign = conn.execute(
                    """
                    SELECT count(*) FROM pg_constraint
                    WHERE contype = 'f' AND conrelid = 'teaching_board_drafts'::regclass
                    """
                ).fetchone()
            self.assertEqual(int(foreign[0]), 0)
