"""N01: one slow or crowded request must not take the rest of the desk down with it."""

from __future__ import annotations

import os
import threading
import time
import unittest
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator
from unittest import mock

from fastapi.testclient import TestClient

from backend.bootstrap.http_app import _WEB, create_app
from backend.bootstrap.pg_runtime import scoped_opener
from backend.bootstrap.synthetic import ACTOR_TEACHER_ID, SYNTH_SECRET

_ROOT = Path(__file__).resolve().parents[1]
_DAY = "2026-12-27"


class ScopedOpenerTest(unittest.TestCase):
    def test_every_use_case_finishes_when_more_of_them_arrive_than_the_pool_holds(self) -> None:
        pool = _Pool(3)
        opener = scoped_opener(pool)
        failures: list[str] = []

        def use_case() -> None:
            try:
                with opener():
                    time.sleep(0.03)
                    with pool.connection():
                        time.sleep(0.01)
            except TimeoutError as exc:
                failures.append(str(exc))

        threads = [threading.Thread(target=use_case) for _ in range(9)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(failures, [])


class DeskHttpTest(unittest.TestCase):
    def setUp(self) -> None:
        env = mock.patch.dict(os.environ, {"K12_LOG_FILE": "0", "K12_PG_DSN": "", "K12_ENV": "development", "K12_AI_PROVIDER": "mock"})
        env.start()
        self.addCleanup(env.stop)
        self.app = create_app(seed=True)

    def test_health_answers_when_a_report_draft_is_still_waiting_for_the_model(self) -> None:
        entered, leave = threading.Event(), threading.Event()

        def slow(channel: object, messages: object) -> str:
            entered.set()
            leave.wait(5)
            return "{}"

        self.app.state.draft_complete = slow
        channel = {"mode": "live", "model_name": "m", "base_url": "", "api_key": "", "timeout_sec": 30}
        with TestClient(self.app) as client, mock.patch("backend.bootstrap.routes_report_share._channel", return_value=channel):
            token = _login(client)
            student_id = client.get("/api/session").json()["student_ids"][0]
            draft = threading.Thread(
                target=client.post,
                args=(f"/api/practice/students/{student_id}/report/ai-draft",),
                kwargs={"json": {"subject_id": "math", "scope": "all"}, "headers": {"X-K12-CSRF": token}},
            )
            draft.start()
            try:
                self.assertTrue(entered.wait(5), "the draft never reached the model")
                started = time.perf_counter()
                self.assertEqual(client.get("/health").status_code, 200)
                self.assertLess(time.perf_counter() - started, 2)
            finally:
                leave.set()
                draft.join()

    def test_session_stays_open_when_the_current_password_is_wrong(self) -> None:
        with TestClient(self.app) as client:
            token = _login(client)
            refused = client.post(
                "/api/account/password",
                json={"old_secret": "wrong-one1", "new_secret": "Next-pass1"},
                headers={"X-K12-CSRF": token},
            )
            self.assertEqual(refused.status_code, 400, refused.text)
            self.assertEqual(refused.json()["code"], "current_password_wrong")
            self.assertEqual(client.get("/api/session").status_code, 200)

    def test_agenda_lists_the_lesson_and_attendance_comes_back_when_both_were_saved(self) -> None:
        with TestClient(self.app) as client:
            headers = {"X-K12-CSRF": _login(client)}
            student_id = client.get("/api/session").json()["student_ids"][0]
            course = client.post(
                "/api/practice/teaching/courses",
                json={"subject_id": "math", "title": "n01-course", "student_ids": [student_id]},
                headers=headers,
            )
            self.assertEqual(course.status_code, 200, course.text)
            lesson = client.post(
                "/api/practice/teaching/sessions",
                json={"course_id": course.json()["course_id"], "title": "n01-lesson", "scheduled_on": _DAY, "duration_minutes": 60},
                headers=headers,
            )
            self.assertEqual(lesson.status_code, 200, lesson.text)
            session_id = lesson.json()["session_id"]
            listed = client.get(f"/api/practice/teaching/agenda?from={_DAY}&to={_DAY}")
            self.assertEqual(listed.status_code, 200, listed.text)
            row = next(item for item in listed.json()["sessions"] if item["session_id"] == session_id)
            self.assertEqual((row["course_title"], row["student_count"], row["scheduled_on"]), ("n01-course", 1, _DAY))
            other = client.get("/api/practice/teaching/agenda?from=2026-12-28&to=2026-12-29")
            self.assertEqual(other.json()["sessions"], [])
            saved = client.put(
                f"/api/practice/teaching/sessions/{session_id}/attendance",
                json={"items": [{"student_id": student_id, "attendance_status": "late", "observation_note": ""}]},
                headers=headers,
            )
            self.assertEqual(saved.status_code, 200, saved.text)
            opened = client.get(f"/api/practice/teaching/sessions/{session_id}").json()
            self.assertEqual([item["attendance_status"] for item in opened["attendance"]], ["late"])

    def test_agenda_is_refused_when_the_range_is_reversed_or_too_long(self) -> None:
        with TestClient(self.app) as client:
            _login(client)
            for first, last in (("2026-12-28", "2026-12-27"), ("2026-01-01", "2026-12-31"), ("soon", "later")):
                found = client.get(f"/api/practice/teaching/agenda?from={first}&to={last}")
                self.assertEqual(found.status_code, 400, found.text)

    @unittest.skipUnless((_WEB / "assets").is_dir(), "the web build is missing")
    def test_a_hashed_asset_is_cached_and_the_page_is_not_when_the_build_exists(self) -> None:
        name = next((_WEB / "assets").glob("*.js")).name
        with TestClient(self.app) as client:
            self.assertIn("immutable", client.get("/assets/" + name).headers["cache-control"])
            self.assertNotIn("immutable", client.get("/today").headers.get("cache-control", ""))


class ProxyAddressTest(unittest.TestCase):
    def test_login_limit_sees_the_visitor_when_the_request_passes_nginx(self) -> None:
        nginx = (_ROOT / "docker/nginx.conf").read_text(encoding="utf-8")
        compose = (_ROOT / "docker/compose.trial.yml").read_text(encoding="utf-8")
        self.assertIn("proxy_set_header X-Forwarded-For $remote_addr;", nginx)
        self.assertNotIn("$proxy_add_x_forwarded_for", nginx)
        self.assertIn('FORWARDED_ALLOW_IPS: "*"', compose)


class _Pool:
    """Hands out a fixed number of connections and gives up after one second."""

    def __init__(self, size: int) -> None:
        self.max_size = size
        self._free = threading.BoundedSemaphore(size)

    @contextmanager
    def connection(self) -> Iterator["_Conn"]:
        if not self._free.acquire(timeout=1):
            raise TimeoutError("pool exhausted")
        try:
            yield _Conn()
        finally:
            self._free.release()


class _Conn:
    @contextmanager
    def transaction(self) -> Iterator[None]:
        yield


def _login(client: TestClient) -> str:
    response = client.post("/api/login", json={"username": ACTOR_TEACHER_ID, "secret": SYNTH_SECRET})
    if response.status_code != 200:
        raise AssertionError(response.text)
    return str(response.json()["csrf_token"])


if __name__ == "__main__":
    unittest.main()
