"""PRD-06: the server says what is still missing before the first paper."""

from __future__ import annotations

import os
import unittest
from dataclasses import replace
from unittest import mock

from fastapi.testclient import TestClient

from backend.bootstrap import http_gate
from backend.bootstrap.http_app import create_app

FIRST, NEXT, TEACH = "admin-pass1", "admin-pass2", "teach-pass1"
KEYS = {"teachers", "students", "students_with_teacher", "questions", "ready_questions", "has_paper"}


def _login(client: TestClient, name: str, secret: str) -> dict[str, object]:
    response = client.post("/api/login", json={"username": name, "secret": secret})
    assert response.status_code == 200, response.text
    client.headers["X-K12-CSRF"] = response.json()["csrf_token"]
    return response.json()


class FirstRunTest(unittest.TestCase):
    def setUp(self) -> None:
        env = {"K12_BOOTSTRAP_ADMIN_USERNAME": "admin", "K12_BOOTSTRAP_ADMIN_PASSWORD": FIRST}
        with mock.patch.dict(os.environ, env):
            self.app = create_app(seed=False)
        self.admin = TestClient(self.app)

    def _ready_admin(self) -> None:
        _login(self.admin, "admin", FIRST)
        body = {"old_secret": FIRST, "new_secret": NEXT}
        self.assertEqual(self.admin.post("/api/account/password", json=body).status_code, 200)

    def test_session_says_the_first_password_must_change(self) -> None:
        self.assertTrue(_login(self.admin, "admin", FIRST)["must_change_secret"])
        self.assertEqual(self.admin.get("/api/setup").json()["code"], "password_change_required")
        body = {"old_secret": FIRST, "new_secret": NEXT}
        self.assertEqual(self.admin.post("/api/account/password", json=body).status_code, 200)
        self.assertFalse(self.admin.get("/api/session").json()["must_change_secret"])
        self.assertEqual(self.admin.get("/api/setup").status_code, 200)

    def test_empty_system_then_a_teacher(self) -> None:
        self._ready_admin()
        empty = self.admin.get("/api/setup").json()
        self.assertEqual(set(empty), KEYS)
        self.assertEqual({key: int(value) for key, value in empty.items()}, dict.fromkeys(KEYS, 0))
        made = self.admin.post("/api/admin/teachers", json={"username": "t.one", "secret": TEACH})
        self.assertLess(made.status_code, 300, made.text)
        self.assertEqual(self.admin.get("/api/setup").json()["teachers"], 1)
        teacher = TestClient(self.app)
        _login(teacher, "t.one", TEACH)
        seen = teacher.get("/api/setup").json()
        self.assertEqual(seen, {"students": 0, "questions": 0, "ready_questions": 0, "has_paper": False})

    def test_signed_out_and_students_are_refused(self) -> None:
        self.assertEqual(self.admin.get("/api/setup").status_code, 401)
        student = mock.Mock(role="student")
        request = mock.Mock(method="GET")
        request.url.path = "/api/setup"
        self.assertTrue(http_gate._student_forbidden(request, student))
        request.url.path = "/api/session"
        self.assertFalse(http_gate._student_forbidden(request, student))


class CountsTest(unittest.TestCase):
    def test_retired_and_unapproved_questions(self) -> None:
        app = create_app(seed=True)
        store = app.state.loop.approvals
        row = store.list_snapshots()[0]
        before = store.count_by_subject()[row.subject_id]
        store.put(replace(row, question_version_id="n05-raw", answer_version_id="n05-a", question_approved=False))
        self.assertEqual(store.count_by_subject()[row.subject_id], (before[0] + 1, before[1]))
        store.put(replace(row, question_version_id="n05-old", answer_version_id="n05-b", retired=True))
        self.assertEqual(store.count_by_subject()[row.subject_id], (before[0] + 1, before[1]))


@unittest.skipUnless(os.environ.get("K12_PG_DSN"), "needs PostgreSQL")
class PostgresCountsTest(unittest.TestCase):
    def test_counts_match_the_rows(self) -> None:
        from tests.test_m05a_mistake_center import _pg_app

        app = _pg_app()
        store, practice = app.state.loop.approvals, app.state.loop.practice
        rows = [row for row in store.list_snapshots() if not row.retired]
        expected: dict[str, tuple[int, int]] = {}
        for row in rows:
            total, ready = expected.get(row.subject_id, (0, 0))
            expected[row.subject_id] = (total + 1, ready + int(row.question_approved and row.answer_approved))
        self.assertEqual(store.count_by_subject(), expected)
        self.assertEqual(practice.has_papers(), bool(practice.list_papers()))
        self.assertFalse(practice.has_papers("nobody"))


if __name__ == "__main__":
    unittest.main()
