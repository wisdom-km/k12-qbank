"""V033 up, down, up. Skips unless K12_PG_DSN is a scratch database."""

from __future__ import annotations

import os
import unittest
from urllib.parse import urlsplit

_TABLES = (
    "textbook_nodes",
    "textbook_lesson_points",
    "knowledge_cards",
    "knowledge_card_versions",
    "knowledge_pack_apply",
)
_POINT_COLUMNS = ("status", "current_version", "merged_into_id", "updated_at")
_METHOD_COLUMNS = ("status", "current_version", "updated_at")


class V033PgTest(unittest.TestCase):
    def setUp(self) -> None:
        dsn = os.environ.get("K12_PG_DSN", "").strip()
        if not dsn:
            self.skipTest("K12_PG_DSN is not set")
        name = urlsplit(dsn).path.strip("/").split("/")[-1]
        if name in {"k12", "k12_trial"} and os.environ.get("GITHUB_ACTIONS", "") == "":
            self.fail("refusing a local database")
        self.dsn = dsn

    def test_v033_down_then_up(self) -> None:
        import psycopg

        from backend.bootstrap.compose import repo_root
        from backend.bootstrap.migrate import LOCK_KEY, discover, migrate, sql_statements

        root = repo_root()
        item = next(row for row in discover(root) if row.version == "V033")
        for _ in range(2):
            with psycopg.connect(self.dsn) as conn:
                with conn.transaction():
                    conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_KEY,))
                    for statement in sql_statements(item.down.read_text(encoding="utf-8")):
                        conn.execute(statement)
                    conn.execute("DELETE FROM schema_migrations WHERE version = %s", ("V033",))
            with psycopg.connect(self.dsn) as conn:
                for table in _TABLES:
                    found = conn.execute("SELECT to_regclass(%s)", (table,)).fetchone()
                    self.assertIsNone(found[0] if found else None, table)
                self.assertFalse(_columns(conn, "knowledge_points", _POINT_COLUMNS))
                self.assertFalse(_columns(conn, "knowledge_methods", _METHOD_COLUMNS))
            applied = migrate(self.dsn, root, "up")
            self.assertEqual(applied, ["V033"])
            with psycopg.connect(self.dsn) as conn:
                for table in _TABLES:
                    found = conn.execute("SELECT to_regclass(%s)", (table,)).fetchone()
                    self.assertIsNotNone(found[0] if found else None, table)
                self.assertTrue(_columns(conn, "knowledge_points", _POINT_COLUMNS))
                self.assertTrue(_columns(conn, "knowledge_methods", _METHOD_COLUMNS))
                check = conn.execute(
                    """
                    SELECT conname FROM pg_constraint
                    WHERE conname IN (
                        'knowledge_points_status',
                        'knowledge_methods_status',
                        'textbook_nodes_type',
                        'knowledge_cards_type',
                        'knowledge_card_versions_review'
                    )
                    """
                ).fetchall()
            self.assertEqual(len(check), 5)


def _columns(conn, table: str, names: tuple[str, ...]) -> bool:
    rows = conn.execute(
        """
        SELECT column_name FROM information_schema.columns
        WHERE table_name = %s
        """,
        (table,),
    ).fetchall()
    found = {str(row[0]) for row in rows}
    return set(names).issubset(found)
