"""Parent share hashes and the memory store. PostgreSQL runs only on a scratch database."""

from __future__ import annotations

import os
import threading
import time
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from urllib.parse import urlsplit

from backend.practice.application.parent_share import revoke_link, unlock_link
from backend.practice.domain.parent_share import (
    ParentShare,
    hash_passcode,
    hash_token,
    link_state,
    new_passcode,
    new_token,
    passcode_matches,
)

ROOT = Path(__file__).resolve().parents[2]
NOW = datetime(2026, 12, 6, tzinfo=timezone.utc)


def _row(student_id: str = "stu-contract") -> ParentShare:
    token = new_token()
    code = new_passcode()
    return ParentShare(
        share_id="ps-contract",
        token_hash=hash_token(token),
        passcode_hash=hash_passcode(code),
        student_id=student_id,
        subject_id="math",
        scope="term",
        term_key="2026-fall",
        include_name=False,
        created_by="teacher-contract",
        created_at=NOW,
        expires_at=NOW + timedelta(days=7),
        revoked_at=None,
        failed_attempts=0,
        locked_until=None,
        last_viewed_at=None,
        view_count=0,
    )


class ParentShareMemoryTest(unittest.TestCase):
    def test_plaintext_is_not_the_stored_hash(self) -> None:
        token = "token-plain-b10"
        code = "0428"
        token_hash = hash_token(token)
        stored = hash_passcode(code)
        self.assertEqual(len(token_hash), 64)
        self.assertNotEqual(token_hash, token)
        self.assertNotIn(token, token_hash)
        self.assertIn("$", stored)
        self.assertNotEqual(stored, code)
        self.assertTrue(passcode_matches(stored, code))
        self.assertFalse(passcode_matches(stored, "0429"))

    def test_sql_has_no_foreign_key(self) -> None:
        up = (ROOT / "backend" / "practice" / "migrations" / "V029__parent_share_links.sql").read_text(encoding="utf-8")
        down = (ROOT / "backend" / "practice" / "migrations" / "V029__parent_share_links.down.sql").read_text(encoding="utf-8")
        self.assertNotIn("REFERENCES", up.upper())
        self.assertIn("token_hash", up)
        self.assertIn("passcode_hash", up)
        self.assertIn("parent_share_links_student_subject_revoked", up)
        self.assertIn("DROP TABLE IF EXISTS parent_share_links", down)

    def test_memory_round_trip_and_drop(self) -> None:
        from backend.practice.adapters.memory_parent_shares import MemoryParentShares

        store = MemoryParentShares()
        row = _row()
        store.add(row)
        self.assertEqual(store.find_token(row.token_hash), row)
        self.assertEqual(store.find_id(row.share_id), row)
        self.assertEqual(len(store.list_student("stu-contract", "math")), 1)
        self.assertEqual(link_state(row, NOW), "valid")
        expired = replace(row, expires_at=NOW - timedelta(minutes=1))
        store.save(expired)
        self.assertEqual(link_state(store.find_id(row.share_id), NOW), "expired")
        store.drop_student("stu-contract")
        self.assertIsNone(store.find_id(row.share_id))


    def test_guessing_is_locked_when_the_wrong_codes_arrive_together(self) -> None:
        from backend.practice.adapters.memory_parent_shares import MemoryParentShares

        _guess_together(self, MemoryParentShares(), "stu-n01-guess")

    def test_link_stays_revoked_when_a_visitor_was_typing_the_code(self) -> None:
        from backend.practice.adapters.memory_parent_shares import MemoryParentShares

        _revoke_during_unlock(self, MemoryParentShares(), "stu-n01-revoke")


def _guess_together(test: unittest.TestCase, store: object, student_id: str) -> None:
    from concurrent.futures import ThreadPoolExecutor

    row = replace(_row(student_id), share_id="ps-" + student_id, passcode_hash=hash_passcode("0428"), token_hash=hash_token(student_id))
    store.drop_student(student_id)  # type: ignore[attr-defined]
    store.add(row)  # type: ignore[attr-defined]
    with ThreadPoolExecutor(12) as pool:
        answers = list(pool.map(lambda _: unlock_link(store, student_id, "9999", NOW).code, range(12)))
    test.assertEqual(answers.count("passcode_rejected"), 4, answers)
    test.assertEqual(unlock_link(store, student_id, "0428", NOW).code, "share_locked")
    store.drop_student(student_id)  # type: ignore[attr-defined]


def _revoke_during_unlock(test: unittest.TestCase, store: object, student_id: str) -> None:
    """The visitor has read the open link. The revocation lands before the visit is written."""
    from backend.practice.application import parent_share

    row = replace(_row(student_id), share_id="ps-" + student_id, passcode_hash=hash_passcode("0428"), token_hash=hash_token(student_id))
    store.drop_student(student_id)  # type: ignore[attr-defined]
    store.add(row)  # type: ignore[attr-defined]
    reading, matches = threading.Event(), parent_share.passcode_matches

    def slow(stored: str, code: str) -> bool:
        reading.set()
        time.sleep(0.2)
        return matches(stored, code)

    admin = SimpleNamespace(user_id="admin-n01", role="admin")
    with mock.patch.object(parent_share, "passcode_matches", slow):
        visit = threading.Thread(target=unlock_link, args=(store, student_id, "0428", NOW))
        visit.start()
        reading.wait(5)
        revoked = revoke_link(admin, row.share_id, None, store, NOW)
        visit.join()
    test.assertTrue(revoked.value["changed"])  # type: ignore[union-attr]
    test.assertIsNotNone(store.find_id(row.share_id).revoked_at)  # type: ignore[attr-defined]
    store.drop_student(student_id)  # type: ignore[attr-defined]


class ParentSharePgTest(unittest.TestCase):
    def setUp(self) -> None:
        dsn = os.environ.get("K12_PG_DSN", "").strip()
        if not dsn:
            self.skipTest("K12_PG_DSN is not set")
        name = urlsplit(dsn).path.strip("/").split("/")[-1]
        if name in {"k12", "k12_trial"} and os.environ.get("GITHUB_ACTIONS", "") == "":
            self.fail("refusing a local database")
        from psycopg_pool import ConnectionPool

        self.pool = ConnectionPool(dsn, min_size=1, max_size=1, open=True)

    def tearDown(self) -> None:
        pool = getattr(self, "pool", None)
        if pool is not None:
            pool.close()

    def test_pg_keeps_the_lock_and_the_revocation_when_requests_overlap(self) -> None:
        from psycopg_pool import ConnectionPool

        from backend.practice.adapters.pg_parent_shares import PgParentShares

        with ConnectionPool(os.environ["K12_PG_DSN"], min_size=1, max_size=6, open=True) as pool:
            _guess_together(self, PgParentShares(pool), "stu-n01-pg-guess")
            _revoke_during_unlock(self, PgParentShares(pool), "stu-n01-pg-revoke")

    def test_pg_round_trip(self) -> None:
        from backend.practice.adapters.pg_parent_shares import PgParentShares

        store = PgParentShares(self.pool)
        row = _row("stu-pg-b10")
        store.add(row)
        found = store.find_token(row.token_hash)
        self.assertIsNotNone(found)
        assert found is not None
        self.assertEqual(found.passcode_hash, row.passcode_hash)
        self.assertFalse(found.include_name)
        self.assertEqual(len(store.list_student("stu-pg-b10", "math")), 1)
        store.save(replace(found, view_count=2, failed_attempts=1))
        again = store.find_id(row.share_id)
        assert again is not None
        self.assertEqual(again.view_count, 2)
        store.drop_student("stu-pg-b10")
        self.assertIsNone(store.find_id(row.share_id))
