"""V028 knowledge tables and the triple report key. Skips unless K12_PG_DSN is a scratch database."""

from __future__ import annotations

import os
import unittest
from urllib.parse import urlsplit

from backend.knowledge.models import KnowledgePoint


class KnowledgePgTest(unittest.TestCase):
    def setUp(self) -> None:
        dsn = os.environ.get("K12_PG_DSN", "").strip()
        if not dsn:
            self.skipTest("K12_PG_DSN is not set")
        name = urlsplit(dsn).path.strip("/").split("/")[-1]
        if name in {"k12", "k12_trial"} and os.environ.get("GITHUB_ACTIONS", "") == "":
            self.fail("refusing a local database")
        from psycopg_pool import ConnectionPool

        self.dsn = dsn
        self.pool = ConnectionPool(dsn, min_size=1, max_size=1, open=True)

    def tearDown(self) -> None:
        pool = getattr(self, "pool", None)
        if pool is not None:
            pool.close()

    def test_point_round_trip_and_review_key(self) -> None:
        from backend.knowledge.pg import PgKnowledgePoints

        store = PgKnowledgePoints(self.pool)
        point = KnowledgePoint("kp-b8", "math", "二次函数", "函数", "senior", "", ("kp-quad", "kp-factor"))
        store.save(point)
        found = store.by_id("kp-b8")
        self.assertIsNotNone(found)
        assert found is not None
        self.assertEqual(found.grade_band, "senior")
        self.assertEqual(found.prerequisite_ids, ("kp-quad", "kp-factor"))
        with self.pool.connection() as conn:
            row = conn.execute(
                """
                SELECT conkey
                FROM pg_constraint
                WHERE conrelid = 'student_report_reviews'::regclass AND contype = 'p'
                """
            ).fetchone()
        self.assertIsNotNone(row)
        self.assertEqual(len(row[0]), 3)

    def test_v028_down_then_up(self) -> None:
        import psycopg

        from backend.bootstrap.compose import repo_root
        from backend.bootstrap.migrate import LOCK_KEY, discover, migrate, sql_statements

        self.pool.close()
        self.pool = None
        root = repo_root()
        item = next(row for row in discover(root) if row.version == "V028")
        for _ in range(2):
            with psycopg.connect(self.dsn) as conn:
                with conn.transaction():
                    conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_KEY,))
                    for statement in sql_statements(item.down.read_text(encoding="utf-8")):
                        conn.execute(statement)
                    conn.execute("DELETE FROM schema_migrations WHERE version = %s", ("V028",))
            applied = migrate(self.dsn, root, "up")
            self.assertEqual(applied, ["V028"])
        later = next((row for row in discover(root) if row.version == "V033"), None)
        if later is None:
            return
        with psycopg.connect(self.dsn) as conn:
            with conn.transaction():
                conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_KEY,))
                for statement in sql_statements(later.down.read_text(encoding="utf-8")):
                    conn.execute(statement)
                conn.execute("DELETE FROM schema_migrations WHERE version = %s", ("V033",))
        restored = migrate(self.dsn, root, "up")
        self.assertEqual(restored, ["V033"])
