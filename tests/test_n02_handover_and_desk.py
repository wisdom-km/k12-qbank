"""N02: a student changes teacher with the unfinished papers, and one odd request never harms the desk."""

from __future__ import annotations

import os
import threading
import time
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Iterator
from unittest import mock
from urllib.parse import urlsplit

from fastapi.testclient import TestClient

from backend.bootstrap.file_log import FileLog
from backend.bootstrap.synthetic import ACTOR_TEACHER_ID, SYNTH_SECRET
from backend.identity.application.run import execute
from backend.kernel.result import Ok, StoreFault
from tests.test_m05a_mistake_center import _app, _clone, _copy_user, _csrf, _decide, _issue_body, _login, _pg_app, _world

_NEXT = "teacher-n02-next"
_OFFICE = "teacher-n02-office"


class DeskTest(unittest.TestCase):
    def setUp(self) -> None:
        self.app = _app()

    def test_rules_hold_in_memory(self) -> None:
        _rules(self, self.app)

    def test_body_without_a_length_is_counted_and_a_small_one_still_works(self) -> None:
        with TestClient(self.app) as client:
            headers = {**_csrf(_login(client, ACTOR_TEACHER_ID)), "Content-Type": "application/json"}
            course = b'{"subject_id": "math", "title": "n02-chunk", "student_ids": []}'
            big = client.post("/api/practice/teaching/courses", content=_chunks(b" " * 65536, 20), headers=headers)
            self.assertEqual((big.status_code, big.json()["code"]), (413, "payload_too_large"))
            small = client.post("/api/practice/teaching/courses", content=_chunks(course, 1), headers=headers)
            self.assertNotIn(small.status_code, {413, 422, 500}, small.text)
            self.assertNotIn("Field required", small.text)

    def test_health_answers_when_a_save_or_the_session_check_is_slow(self) -> None:
        from backend.bootstrap import http_app

        def slow_gate(request: object) -> object:
            if request.url.path != "/health":  # type: ignore[attr-defined]
                entered.set()
                leave.wait(5)
            return http_gate(request)

        def slow_save(*_args: object, **_kwargs: object) -> object:
            entered.set()
            leave.wait(5)
            return Ok({})

        http_gate = http_app.gate
        with TestClient(self.app) as client:
            headers = _csrf(_login(client, ACTOR_TEACHER_ID))
            for target, slow in (("backend.bootstrap.routes_teaching_board.save_board", slow_save), ("backend.bootstrap.http_app.gate", slow_gate)):
                entered, leave = threading.Event(), threading.Event()
                with self.subTest(target), mock.patch(target, slow):
                    save = threading.Thread(target=client.put, args=("/api/practice/teaching/sessions/s/board",), kwargs={"json": {}, "headers": headers})
                    save.start()
                    try:
                        self.assertTrue(entered.wait(5))
                        started = time.perf_counter()
                        self.assertEqual(client.get("/health").status_code, 200)
                        self.assertLess(time.perf_counter() - started, 2)
                    finally:
                        leave.set()
                        save.join()

    def test_cutoff_is_not_read_when_the_request_judges_nothing(self) -> None:
        with TestClient(self.app) as client, mock.patch("backend.ai.application.slots.active_confidence", return_value=0.9) as read:
            token = _login(client, ACTOR_TEACHER_ID)
            client.get("/api/session")
            self.assertEqual(read.call_count, 0)
            paper_id = _world(self.app, client, token)["paper_id"]
            shown = client.get("/api/practice/papers/" + paper_id + "/review")
            self.assertEqual(shown.status_code, 200, shown.text)
            self.assertEqual(read.call_count, 1)

    def test_lock_ends_on_time_when_the_person_keeps_trying(self) -> None:
        clock = self.app.state.deps.clock
        start = clock.now()
        with TestClient(self.app) as client, mock.patch.object(type(clock), "now") as now:
            for minute, wrong, code in [(0, True, "unauthenticated")] * 5 + [(1, False, "account_locked")] * 5 + [(16, False, "")]:
                now.return_value = start + timedelta(minutes=minute)
                secret = "wrong-one1" if wrong else SYNTH_SECRET
                tried = client.post("/api/login", json={"username": ACTOR_TEACHER_ID, "secret": secret})
                self.assertEqual(tried.json().get("code", ""), code)

    def test_old_logs_are_looked_for_once_a_day(self) -> None:
        from tests.test_file_log import _event

        now = [datetime(2026, 12, 27, tzinfo=timezone.utc)]
        with TemporaryDirectory() as folder:
            sink = FileLog(Path(folder), clock=lambda: now[0])
            with mock.patch.object(sink, "purge") as purge:
                sink.log(_event())
                sink.log(_event())
                self.assertEqual(purge.call_count, 1)
                now[0] += timedelta(days=1)
                sink.log(_event())
                self.assertEqual(purge.call_count, 2)


class DeskPgTest(unittest.TestCase):
    def setUp(self) -> None:
        dsn = os.environ.get("K12_PG_DSN", "").strip()
        if not dsn:
            self.skipTest("K12_PG_DSN is not set")
        name = urlsplit(dsn).path.strip("/").split("/")[-1]
        if name in {"k12", "k12_trial"} and os.environ.get("GITHUB_ACTIONS", "") == "":
            self.fail("refusing a local database")
        self.app = _pg_app()

    def test_rules_hold_in_postgres(self) -> None:
        _rules(self, self.app)

    def test_grant_stays_when_the_papers_cannot_move(self) -> None:
        with TestClient(self.app) as client:
            world = _world(self.app, client, _login(client, ACTOR_TEACHER_ID))
            office = _office(self.app, client)
            with mock.patch("backend.bootstrap.routes_roster.move_papers", side_effect=StoreFault("down")):
                failed = client.post("/api/admin/grants/handover", json=_handover(world), headers=_csrf(office))
            self.assertGreaterEqual(failed.status_code, 400)
            _login(client, ACTOR_TEACHER_ID)
            self.assertEqual(client.get("/api/practice/papers/" + world["paper_id"] + "/review").status_code, 200)

    def test_moved_paper_still_says_who_issued_it(self) -> None:
        with TestClient(self.app) as client:
            world = _world(self.app, client, _login(client, ACTOR_TEACHER_ID))
            moved = client.post("/api/admin/grants/handover", json=_handover(world), headers=_csrf(_office(self.app, client)))
            self.assertEqual(moved.status_code, 200, moved.text)
        seen: list[object] = []

        def look(db: object) -> Ok[bool]:
            seen.append(db.conn.execute("SELECT issued_by, teacher_id FROM papers WHERE paper_id = %s", (world["paper_id"],)).fetchone())  # type: ignore[attr-defined]
            return Ok(True)

        execute(self.app.state.opener, look, self.app.state.deps.logger, "n02-look")
        self.assertEqual(tuple(seen[0]), (ACTOR_TEACHER_ID, _NEXT))

    def test_v040_goes_down_and_up_again(self) -> None:
        import psycopg

        from backend.bootstrap.compose import repo_root
        from backend.bootstrap.migrate import discover, migrate

        dsn = os.environ["K12_PG_DSN"].strip()
        item = next(row for row in discover(repo_root()) if row.version == "V040")
        with psycopg.connect(dsn, autocommit=True) as conn:
            for _ in range(2):
                conn.execute(item.down.read_text(encoding="utf-8"))
                conn.execute("DELETE FROM schema_migrations WHERE version = 'V040'")
                self.assertEqual(list(migrate(dsn, repo_root(), "up")), ["V040"])
            found = conn.execute("SELECT count(*) FROM pg_indexes WHERE tablename = 'papers' AND indexname LIKE 'papers_%%'", ()).fetchone()
        self.assertEqual(int(found[0]), 4)

    def test_students_added_together_get_different_numbers(self) -> None:
        body = {"class_name": "", "grade_code": 7, "enrolled_on": "2026-09-01", "subject_ids": ["math"]}
        with TestClient(self.app) as client:
            headers = _csrf(_office(self.app, client))
            with ThreadPoolExecutor(4) as pool:
                jobs = [pool.submit(client.post, "/api/students", json={**body, "name": "并发" + str(n)}, headers=headers) for n in range(8)]
                rows = [job.result() for job in jobs]
        self.assertEqual([row.status_code for row in rows], [200] * 8, [row.text for row in rows])
        self.assertEqual(len({row.json()["external_id"] for row in rows}), 8)


def _rules(test: unittest.TestCase, app: object) -> None:
    with TestClient(app) as client:  # type: ignore[arg-type]
        token = _login(client, ACTOR_TEACHER_ID)
        world = _world(app, client, token)
        with test.subTest("a failed question copy leaves no empty paper"):
            _no_empty_paper(test, app, client, token, world)
        with test.subTest("a bad tag leaves no half-made version"):
            _no_half_version(test, app, client, token, world)
        with test.subTest("publish and revise name the person"):
            _question_audit(test, app, client, token)
        with test.subTest("unfinished papers follow the student"):
            _papers_follow(test, app, client, token, world)


def _papers_follow(test: unittest.TestCase, app: object, client: TestClient, token: str, world: dict[str, str]) -> None:
    done_id = world["paper_id"]
    test.assertEqual(_decide(client, token, done_id, 1, {"action": "manual", "verdict": "correct"}).status_code, 200)
    open_id = str(client.post("/api/practice/papers", json=_issue_body(world, 1), headers=_csrf(token)).json()["paper_id"])
    before = app.state.loop.practice.get_paper(open_id)  # type: ignore[attr-defined]
    refused = client.post("/api/admin/grants/handover/preview", json=_handover(world), headers=_csrf(token))
    test.assertEqual(refused.status_code, 403, refused.text)
    office = _office(app, client)
    preview = client.post("/api/admin/grants/handover/preview", json=_handover(world), headers=_csrf(office))
    test.assertEqual((preview.status_code, preview.json()), (200, {"open_papers": 1}), preview.text)
    moved = client.post("/api/admin/grants/handover", json=_handover(world), headers=_csrf(office))
    test.assertEqual((moved.status_code, moved.json()), (200, {"count": 1, "papers_moved": 1}), moved.text)
    store = app.state.loop.practice  # type: ignore[attr-defined]
    test.assertEqual(store.get_paper(open_id), replace(before, teacher_id=_NEXT))
    test.assertEqual(store.get_paper(done_id).teacher_id, ACTOR_TEACHER_ID)
    store.replace_paper(before)
    test.assertEqual(store.get_paper(open_id).teacher_id, _NEXT, "saving an old copy must not take the paper back")
    _login(client, ACTOR_TEACHER_ID)
    test.assertEqual(client.get("/api/practice/papers/" + open_id + "/review").status_code, 403)
    graded = _decide(client, _login(client, _NEXT), open_id, 1, {"action": "manual", "verdict": "partial"})
    test.assertEqual(graded.status_code, 200, graded.text)


def _no_empty_paper(test: unittest.TestCase, app: object, client: TestClient, token: str, world: dict[str, str]) -> None:
    loop = app.state.loop  # type: ignore[attr-defined]
    before = loop.practice.paper_count()
    with mock.patch.object(type(loop.items), "set_items", side_effect=StoreFault("down")):
        failed = client.post("/api/practice/papers", json=_issue_body(world, 1), headers=_csrf(token))
    test.assertGreaterEqual(failed.status_code, 400)
    test.assertEqual(loop.practice.paper_count(), before)


def _no_half_version(test: unittest.TestCase, app: object, client: TestClient, token: str, world: dict[str, str]) -> None:
    approvals = app.state.loop.approvals  # type: ignore[attr-defined]
    before = len(approvals.list_snapshots())
    body = {"stem": "改过的题干", "point_ids": ["kp-missing"]}
    failed = client.put("/api/catalog/" + world["source_id"] + "/revise", json=body, headers=_csrf(token))
    test.assertEqual(failed.status_code, 404, failed.text)
    test.assertEqual(len(approvals.list_snapshots()), before)


def _question_audit(test: unittest.TestCase, app: object, client: TestClient, token: str) -> None:
    suffix = uuid.uuid4().hex[:8]
    _clone(app, "q-n02-" + suffix, "a-n02-" + suffix, "审计 " + suffix)
    seen: list[tuple[str, str]] = []
    audit = app.state.deps.audit  # type: ignore[attr-defined]
    keep = type(audit).commit

    def commit(self: object, **row: object) -> object:
        seen.append((str(row["action"]), str(row["actor_user_id"])))
        return keep(self, **row)  # type: ignore[arg-type]

    with mock.patch.object(type(audit), "commit", commit):
        client.post("/api/catalog/q-n02-" + suffix + "/publish", headers=_csrf(token))
        client.post("/api/catalog/q-n02-" + suffix + "/revise", json={"stem": "新题干", "answer_text": "1"}, headers=_csrf(token))
    test.assertEqual(seen, [("question_published", ACTOR_TEACHER_ID), ("question_revised", ACTOR_TEACHER_ID)])


def _handover(world: dict[str, str]) -> dict[str, object]:
    return {"from_teacher_id": ACTOR_TEACHER_ID, "to_teacher_id": _NEXT, "subject_id": world["subject_id"], "student_ids": [world["student_id"]]}


def _office(app: object, client: TestClient) -> str:
    """Sign in the person who keeps the school roster, and make sure the next teacher exists."""
    _copy_user(app, _NEXT)

    def work(db: object) -> Ok[bool]:
        if db.users.by_username(_OFFICE) is None:  # type: ignore[attr-defined]
            teacher = db.users.by_username(ACTOR_TEACHER_ID)  # type: ignore[attr-defined]
            db.users.insert(replace(teacher, user_id=_OFFICE, username=_OFFICE, student_roster_scope="school"))  # type: ignore[attr-defined]
        return Ok(True)

    execute(app.state.opener, work, app.state.deps.logger, "n02-office")  # type: ignore[attr-defined]
    return _login(client, _OFFICE)


def _chunks(part: bytes, count: int) -> Iterator[bytes]:
    for _ in range(count):
        yield part


if __name__ == "__main__":
    unittest.main()
