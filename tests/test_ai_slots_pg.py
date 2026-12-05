"""V026 and PgAiSlotConfigs. Skipped unless K12_PG_DSN points at a scratch database."""

from __future__ import annotations

import os
import unittest
from datetime import datetime, timezone
from urllib.parse import urlsplit

from backend.ai.domain.slots import SlotRow


class AiSlotPgTest(unittest.TestCase):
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

    def test_v026_up_down_up(self) -> None:
        self.pool.close()
        self.pool = None
        _v026_round_trip(self.dsn)

    def test_pg_slot_round_trip_keeps_ciphertext(self) -> None:
        from backend.ai.adapters.pg_slots import PgAiSlotConfigs

        store = PgAiSlotConfigs(self.pool)
        moment = datetime(2026, 12, 5, tzinfo=timezone.utc)
        token = b"cipher-not-a-key"
        nonce = b"nonce-12-bytes"
        store.save(
            SlotRow(
                slot_key="vision_grading",
                enabled=True,
                provider="openai_compatible",
                base_url="https://8.8.8.8/v1",
                model_name="slot-model",
                key_mode="independent",
                api_key_ciphertext=token,
                api_key_nonce=nonce,
                api_key_hint="****9a3f",
                timeout_sec=30,
                confidence_threshold=0.8,
                updated_by="admin-synth",
                updated_at=moment,
            )
        )
        row = store.get("vision_grading")
        assert row is not None
        self.assertEqual(row.api_key_ciphertext, token)
        self.assertEqual(row.api_key_nonce, nonce)
        self.assertEqual(row.api_key_hint, "****9a3f")
        self.assertEqual(row.confidence_threshold, 0.8)
        self.assertEqual(len(store.list()), 4)
        self.assertNotIn(b"unit-key", row.api_key_ciphertext or b"")


def _v026_round_trip(dsn: str) -> None:
    import psycopg

    from backend.bootstrap.compose import repo_root
    from backend.bootstrap.migrate import discover, migrate, sql_statements

    root = repo_root()
    migrate(dsn, root, "up")
    item = next(row for row in discover(root) if row.version == "V026")
    _expect(dsn, True)
    try:
        with psycopg.connect(dsn) as conn:
            with conn.transaction():
                for statement in sql_statements(item.down.read_text(encoding="utf-8")):
                    conn.execute(statement)
                conn.execute("DELETE FROM schema_migrations WHERE version = %s", ("V026",))
        _expect(dsn, False)
    finally:
        migrate(dsn, root, "up")
        _expect(dsn, True)


def _expect(dsn: str, present: bool) -> None:
    import psycopg

    with psycopg.connect(dsn) as conn:
        found = conn.execute("SELECT to_regclass('public.ai_slot_configs')").fetchone()
    exists = found is not None and found[0] is not None
    if present and not exists:
        raise AssertionError("V026 table missing")
    if not present and exists:
        raise AssertionError("V026 table still present")
