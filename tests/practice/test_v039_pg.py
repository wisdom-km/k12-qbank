"""V039 up, down, up, and the portal store. Skips unless K12_PG_DSN is a scratch database."""

from __future__ import annotations

import os
import unittest
import uuid
from datetime import datetime, timezone
from urllib.parse import urlsplit

from backend.kernel.result import StoreFault
from backend.practice.domain.student_portal import PortalGrant, ReviewCard, ReviewEvent


class V039PgTest(unittest.TestCase):
    def setUp(self) -> None:
        dsn = os.environ.get("K12_PG_DSN", "").strip()
        if not dsn:
            self.skipTest("K12_PG_DSN is not set")
        name = urlsplit(dsn).path.strip("/").split("/")[-1]
        if name in {"k12", "k12_trial"} and os.environ.get("GITHUB_ACTIONS", "") == "":
            self.fail("refusing a local database")
        self.dsn = dsn

    def test_v039_down_then_up_twice_keeps_existing_users(self) -> None:
        import psycopg

        from backend.bootstrap.compose import repo_root
        from backend.bootstrap.migrate import LOCK_KEY, discover, migrate, sql_statements

        root = repo_root()
        migrate(self.dsn, root, "up")
        item = next(row for row in discover(root) if row.version == "V039")
        with psycopg.connect(self.dsn) as conn:
            conn.execute(
                """
                INSERT INTO users (
                    user_id, username, role, status, password_hash, password_algo, created_at, updated_at
                ) VALUES (%s, %s, 'teacher', 'active', 'hash', 'argon2id', NOW(), NOW())
                ON CONFLICT (user_id) DO NOTHING
                """,
                ("user-v039-keep", "v039-keep"),
            )
        for _ in range(2):
            with psycopg.connect(self.dsn) as conn:
                with conn.transaction():
                    conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_KEY,))
                    for statement in sql_statements(item.down.read_text(encoding="utf-8")):
                        conn.execute(statement)
                    conn.execute("DELETE FROM schema_migrations WHERE version = %s", ("V039",))
            with psycopg.connect(self.dsn) as conn:
                for table in (
                    "student_review_events",
                    "student_review_cards",
                    "student_portal_grants",
                    "student_account_links",
                ):
                    found = conn.execute("SELECT to_regclass(%s)", (table,)).fetchone()
                    self.assertIsNone(found[0] if found else None)
                kept = conn.execute("SELECT role FROM users WHERE user_id = %s", ("user-v039-keep",)).fetchone()
                self.assertEqual(kept[0], "teacher")
                check = conn.execute(
                    "SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'users_role_check'"
                ).fetchone()
                self.assertNotIn("student", str(check[0]))
            applied = migrate(self.dsn, root, "up")
            self.assertEqual(applied, ["V039"])
            with psycopg.connect(self.dsn) as conn:
                check = conn.execute(
                    "SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'users_role_check'"
                ).fetchone()
                self.assertIn("student", str(check[0]))
                for table in (
                    "student_account_links",
                    "student_portal_grants",
                    "student_review_cards",
                    "student_review_events",
                ):
                    found = conn.execute("SELECT to_regclass(%s)", (table,)).fetchone()
                    self.assertIsNotNone(found[0] if found else None)
                    foreign = conn.execute(
                        """
                        SELECT count(*) FROM pg_constraint
                        WHERE contype = 'f' AND conrelid = %s::regclass
                        """,
                        (table,),
                    ).fetchone()
                    self.assertEqual(int(foreign[0]), 0)
                kept = conn.execute("SELECT count(*) FROM users WHERE user_id = %s", ("user-v039-keep",)).fetchone()
                self.assertEqual(int(kept[0]), 1)

    def test_pg_feedback_is_idempotent_and_conflicts(self) -> None:
        from psycopg_pool import ConnectionPool

        from backend.bootstrap.compose import repo_root
        from backend.bootstrap.migrate import migrate
        from backend.practice.adapters.pg_portal import PgStudentPortal

        migrate(self.dsn, repo_root(), "up")
        pool = ConnectionPool(self.dsn, min_size=1, max_size=1, open=True)
        self.addCleanup(pool.close)
        portal = PgStudentPortal(pool)
        now = datetime.now(timezone.utc)
        student_id = "stu-" + uuid.uuid4().hex[:8]
        portal.save_grant(PortalGrant(
            student_id=student_id,
            subject_id="math",
            daily_card_limit=2,
            daily_minutes_target=12,
            updated_by="teacher",
            updated_at=now,
        ))
        card = ReviewCard(
            record_id="srev-" + uuid.uuid4().hex,
            student_id=student_id,
            subject_id="math",
            card_id="card-" + uuid.uuid4().hex[:8],
            card_version_no=1,
            source_kind="teacher_task",
            state="active",
            interval_days=0,
            consecutive_easy=0,
            due_at=now,
            last_reviewed_at=None,
            revision=1,
            created_at=now,
            updated_at=now,
        )
        portal.insert_card(card)
        event = _event(card, "op-1", 1, now)
        stored, idempotent = portal.apply_feedback(_moved(card, now), event, 1)
        self.assertFalse(idempotent)
        self.assertEqual(stored.result_revision, 2)
        again, replay = portal.apply_feedback(_moved(card, now), event, 1)
        self.assertTrue(replay)
        self.assertEqual(again.event_id, stored.event_id)
        self.assertEqual(len(portal.events_for(card.record_id)), 1)
        with self.assertRaises(StoreFault) as raised:
            portal.apply_feedback(_moved(card, now), _event(card, "op-2", 1, now), 1)
        self.assertEqual(raised.exception.code, "conflict")
        self.assertEqual(int((raised.exception.detail or {})["revision"]), 2)


def _moved(card: ReviewCard, now: datetime) -> ReviewCard:
    from dataclasses import replace

    return replace(card, interval_days=1, revision=2, due_at=now, last_reviewed_at=now, updated_at=now)


def _event(card: ReviewCard, key: str, revision: int, now: datetime) -> ReviewEvent:
    return ReviewEvent(
        event_id="srevt-" + uuid.uuid4().hex,
        record_id=card.record_id,
        student_id=card.student_id,
        operation_key=key,
        rating="remembered",
        prev_interval_days=0,
        next_interval_days=1,
        result_state="active",
        result_revision=revision + 1,
        result_due_at=now,
        created_at=now,
    )
