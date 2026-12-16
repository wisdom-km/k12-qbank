"""V036 up, down, up. Skips unless K12_PG_DSN is a scratch database."""

from __future__ import annotations

import os
import unittest
from urllib.parse import urlsplit

_TABLES = (
    "teaching_plans",
    "teaching_courses",
    "teaching_sessions",
    "teaching_attendance",
    "classroom_activities",
    "classroom_responses",
)


class V036PgTest(unittest.TestCase):
    def setUp(self) -> None:
        dsn = os.environ.get("K12_PG_DSN", "").strip()
        if not dsn:
            self.skipTest("K12_PG_DSN is not set")
        name = urlsplit(dsn).path.strip("/").split("/")[-1]
        if name in {"k12", "k12_trial"} and os.environ.get("GITHUB_ACTIONS", "") == "":
            self.fail("refusing a local database")
        self.dsn = dsn

    def test_v036_down_then_up_twice(self) -> None:
        import psycopg

        from backend.bootstrap.compose import repo_root
        from backend.bootstrap.migrate import LOCK_KEY, discover, migrate, sql_statements

        root = repo_root()
        item = next(row for row in discover(root) if row.version == "V036")
        for _ in range(2):
            with psycopg.connect(self.dsn) as conn:
                with conn.transaction():
                    conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_KEY,))
                    for statement in sql_statements(item.down.read_text(encoding="utf-8")):
                        conn.execute(statement)
                    conn.execute("DELETE FROM schema_migrations WHERE version = %s", ("V036",))
            with psycopg.connect(self.dsn) as conn:
                for table in _TABLES:
                    found = conn.execute("SELECT to_regclass(%s)", (table,)).fetchone()
                    self.assertIsNone(found[0] if found else None, table)
            applied = migrate(self.dsn, root, "up")
            self.assertEqual(applied, ["V036"])
            with psycopg.connect(self.dsn) as conn:
                for table in _TABLES:
                    found = conn.execute("SELECT to_regclass(%s)", (table,)).fetchone()
                    self.assertIsNotNone(found[0] if found else None, table)
                foreign = conn.execute(
                    """
                    SELECT count(*) FROM pg_constraint
                    WHERE contype = 'f'
                      AND conrelid IN (
                        'teaching_plans'::regclass,
                        'teaching_courses'::regclass,
                        'teaching_sessions'::regclass,
                        'teaching_attendance'::regclass,
                        'classroom_activities'::regclass,
                        'classroom_responses'::regclass
                      )
                    """
                ).fetchone()
                indexed = conn.execute(
                    """
                    SELECT indexname FROM pg_indexes
                    WHERE indexname IN (
                        'teaching_plans_subject_scope',
                        'teaching_courses_teacher_subject',
                        'teaching_sessions_course',
                        'classroom_activities_session',
                        'classroom_responses_session'
                    )
                    """
                ).fetchall()
            self.assertEqual(int(foreign[0]), 0)
            self.assertEqual(len(indexed), 5)
