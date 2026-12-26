"""N01: a stop, a retry, or a replaced photo must not cost the teacher a paper, a mistake, or a picture."""

from __future__ import annotations

import os
import unittest
import uuid
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import mock
from urllib.parse import urlsplit

from fastapi.testclient import TestClient

from backend.bootstrap.synthetic import ACTOR_TEACHER_ID, SYNTH_SECRET
from backend.kernel.result import Ok
from backend.practice.adapters.memory_issue_batch import MemoryIssueBatches
from backend.practice.application import mistake_sync
from backend.practice.application.archive_intake import PageView, PaperClock, clocks_for, select_eligible
from backend.practice.application.batch_resume import resume_batch
from tests.test_m05a_mistake_center import _app, _csrf, _decide, _login, _pg_app, _upload, _world

CUTOFF = datetime(2026, 11, 27, tzinfo=timezone.utc)
NEXT_SECRET = "Next1pass9"


class _Killed(BaseException):
    """The process stopped. Nothing in the use case may catch this."""


class ArchiveKeepsUnreadPhotosTest(unittest.TestCase):
    def test_photo_stays_when_its_paper_waits_for_a_recheck(self) -> None:
        old = CUTOFF - timedelta(days=5)
        page = _page(uploaded=old)
        self.assertEqual(len(select_eligible((page,), {"paper-1": PaperClock(1, 1, old)}, CUTOFF)), 1)
        self.assertEqual(select_eligible((page,), {"paper-1": PaperClock(1, 1, old, rechecks=1)}, CUTOFF), ())

    def test_photo_stays_when_it_arrived_after_the_cutoff(self) -> None:
        clock = {"paper-1": PaperClock(1, 1, CUTOFF - timedelta(days=5))}
        self.assertEqual(select_eligible((_page(uploaded=CUTOFF + timedelta(days=1)),), clock, CUTOFF), ())

    def test_clock_counts_the_recheck_when_the_store_marks_one(self) -> None:
        row = SimpleNamespace(decided_at="2026-10-01T00:00:00Z", needs_recheck=True)
        items = SimpleNamespace(items_of=lambda paper_id: (1,))
        decisions = SimpleNamespace(currents=lambda paper_id: (row,))
        self.assertEqual(clocks_for((_page(uploaded=CUTOFF),), items, decisions)["paper-1"].rechecks, 1)


class BatchRestartTest(unittest.TestCase):
    def test_memory_batch_issues_one_paper_each_when_it_was_killed_midway(self) -> None:
        _killed_batch(self, MemoryIssueBatches())

    def test_postgres_batch_issues_one_paper_each_when_it_was_killed_midway(self) -> None:
        dsn = _dsn(self)
        from psycopg_pool import ConnectionPool

        from backend.practice.adapters.pg_issue_batch import PgIssueBatches

        with TestClient(_pg_app()):
            with ConnectionPool(dsn, min_size=1, max_size=3, open=True) as pool:
                _killed_batch(self, PgIssueBatches(pool))


class MistakeRetryTest(unittest.TestCase):
    def test_neither_is_saved_when_the_mistake_write_fails_and_the_retry_saves_both(self) -> None:
        _retry_finishes(self, _app())

    def test_postgres_neither_is_saved_when_the_mistake_write_fails_and_the_retry_saves_both(self) -> None:
        _dsn(self)
        _retry_finishes(self, _pg_app())


class PasswordChangeTest(unittest.TestCase):
    def test_other_devices_sign_out_when_the_password_changes(self) -> None:
        _other_devices(self, _app())

    def test_postgres_other_devices_sign_out_when_the_password_changes(self) -> None:
        _dsn(self)
        _other_devices(self, _pg_app())


def _killed_batch(test: unittest.TestCase, store: object) -> None:
    key = "n01-" + uuid.uuid4().hex[:10]
    papers: dict[str, tuple[str, str]] = {}
    stop = {"at": "s2"}

    def open_student(student_id: str, batch_id: str) -> Ok[object]:
        paper_id = "paper-" + uuid.uuid4().hex[:8]
        papers[paper_id] = (student_id, batch_id)
        if student_id == stop["at"]:
            raise _Killed()
        return Ok(SimpleNamespace(paper=SimpleNamespace(paper_id=paper_id)))

    def run() -> object:
        return resume_batch(
            store=store,
            teacher_id="teacher-n01",
            operation_key=key,
            intent_digest="same",
            student_ids=("s1", "s2", "s3"),
            open_student=open_student,
            load_opened=lambda paper_id: papers.get(paper_id),
            find_issued=lambda student_id, batch_id: next(
                (paper_id for paper_id, owner in papers.items() if owner == (student_id, batch_id)), ""
            ),
        )

    with test.assertRaises(_Killed):
        run()
    stop["at"] = ""
    outcome = run()
    test.assertEqual(outcome.value["status"], "completed")  # type: ignore[attr-defined]
    test.assertEqual(sorted(owner[0] for owner in papers.values()), ["s1", "s2", "s3"])


def _retry_finishes(test: unittest.TestCase, app: object) -> None:
    with TestClient(app, raise_server_exceptions=False) as client:  # type: ignore[arg-type]
        token = _login(client, ACTOR_TEACHER_ID)
        world = _world(app, client, token)
        _decide(client, token, world["paper_id"], 1, {"action": "manual", "verdict": "incorrect"})
        listed = client.get("/api/practice/mistakes", params={"student_id": world["student_id"]}).json()
        mistake_id = str(listed["items"][0]["mistake_id"])
        issued = client.post(
            "/api/practice/mistakes/" + mistake_id + "/issue-correction", json={"paper_title": "订正"}, headers=_csrf(token)
        )
        test.assertEqual(issued.status_code, 200, issued.text)
        paper_id = str(issued.json()["paper_id"])
        _upload(client, token, paper_id)
        body = {"action": "manual", "verdict": "incorrect", "operation_key": "n01-" + uuid.uuid4().hex[:8]}
        with mock.patch.object(mistake_sync, "commit_step", side_effect=RuntimeError("synthetic stop")):
            first = _decide(client, token, paper_id, 1, body)
        # N02: the conclusion now shares one transaction with its mistake, so a failed try leaves nothing behind.
        test.assertEqual(first.json()["code"], "store_failed", first.text)  # type: ignore[attr-defined]
        test.assertIsNone(app.state.loop.decisions.current(paper_id, 1))  # type: ignore[attr-defined]
        for _ in range(2):
            again = _decide(client, token, paper_id, 1, body)
            test.assertEqual(again.status_code, 200, again.text)  # type: ignore[attr-defined]
        detail = client.get("/api/practice/mistakes/" + mistake_id).json()
        graded = [event for event in detail["events"] if event.get("paper_id") == paper_id and event.get("decision_id")]
        test.assertEqual(len(graded), 1, detail["events"])


def _other_devices(test: unittest.TestCase, app: object) -> None:
    with TestClient(app) as here, TestClient(app) as there:  # type: ignore[arg-type]
        token = _login(here, ACTOR_TEACHER_ID)
        _login(there, ACTOR_TEACHER_ID)
        changed = here.post(
            "/api/account/password", json={"old_secret": SYNTH_SECRET, "new_secret": NEXT_SECRET}, headers=_csrf(token)
        )
        test.assertEqual(changed.status_code, 200, changed.text)
        try:
            test.assertEqual(here.get("/api/practice/papers").status_code, 200)
            test.assertEqual(there.get("/api/practice/papers").status_code, 401)
        finally:
            here.post(
                "/api/account/password", json={"old_secret": NEXT_SECRET, "new_secret": SYNTH_SECRET}, headers=_csrf(token)
            )


def _page(*, uploaded: datetime) -> PageView:
    page = PageView("in-1", "paper-1", 1, "file-" + "ab" * 8, "cd" * 32, "intake", None, None)
    return replace(page, uploaded_at=uploaded)


def _dsn(test: unittest.TestCase) -> str:
    dsn = os.environ.get("K12_PG_DSN", "").strip()
    if not dsn:
        test.skipTest("K12_PG_DSN is not set")
    name = urlsplit(dsn).path.strip("/").split("/")[-1]
    if name in {"k12", "k12_trial"} and os.environ.get("GITHUB_ACTIONS", "") == "":
        test.fail("refusing a local database")
    return dsn


if __name__ == "__main__":
    unittest.main()
