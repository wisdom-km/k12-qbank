"""A teacher who handed a student away cannot archive that student."""

from __future__ import annotations

import os
import unittest
from unittest import mock

from fastapi.testclient import TestClient

from backend.bootstrap.http_app import create_app

ADMIN_USER = "admin"
ADMIN_SECRET = "admin-pass1"
ADMIN_NEXT = "admin-pass2"
OWN_USER = "own-b8"
OWN_SECRET = "Ownpass1234"
NEXT_USER = "next-b8"
NEXT_SECRET = "Nextpass12"


class ArchiveAfterHandoverTest(unittest.TestCase):
    def setUp(self) -> None:
        self._env = mock.patch.dict(
            os.environ,
            {
                "K12_BOOTSTRAP_ADMIN_USERNAME": ADMIN_USER,
                "K12_BOOTSTRAP_ADMIN_PASSWORD": ADMIN_SECRET,
                "K12_LOG_FILE": "0",
                "K12_PG_DSN": "",
                "K12_ENV": "development",
                "K12_AI_PROVIDER": "mock",
            },
            clear=False,
        )
        self._env.start()
        self.app = create_app(seed=True)

    def tearDown(self) -> None:
        self._env.stop()

    def test_former_teacher_cannot_archive_after_handover(self) -> None:
        with TestClient(self.app) as client:
            admin = _login_admin(client)
            own_id = _hire(client, admin, OWN_USER, OWN_SECRET)
            next_id = _hire(client, admin, NEXT_USER, NEXT_SECRET)
            own = _login(client, OWN_USER, OWN_SECRET)
            created = client.post("/api/students", json=_student("甲"), headers=_csrf(own))
            self.assertEqual(created.status_code, 200, created.text)
            student_id = str(created.json()["student_id"])
            admin = _login(client, ADMIN_USER, ADMIN_NEXT)
            moved = client.post(
                "/api/admin/grants/handover",
                json={"from_teacher_id": own_id, "to_teacher_id": next_id, "subject_id": "math"},
                headers=_csrf(admin),
            )
            self.assertEqual(moved.status_code, 200, moved.text)
            own = _login(client, OWN_USER, OWN_SECRET)
            refused = client.post("/api/students/" + student_id + "/archive", headers=_csrf(own))
            admin = _login(client, ADMIN_USER, ADMIN_NEXT)
            listed = client.get("/api/admin/students", headers=_csrf(admin))
        self.assertEqual(refused.status_code, 403, refused.text)
        self.assertEqual(listed.status_code, 200, listed.text)
        row = next(item for item in listed.json()["students"] if item["student_id"] == student_id)
        self.assertEqual(row["status"], "active")


def _login_admin(client: TestClient) -> str:
    token = _login(client, ADMIN_USER, ADMIN_SECRET)
    changed = client.post(
        "/api/account/password",
        json={"old_secret": ADMIN_SECRET, "new_secret": ADMIN_NEXT},
        headers=_csrf(token),
    )
    if changed.status_code != 200:
        raise AssertionError(changed.text)
    return token


def _login(client: TestClient, username: str, secret: str) -> str:
    response = client.post("/api/login", json={"username": username, "secret": secret})
    if response.status_code != 200:
        raise AssertionError(response.text)
    token = response.json()["csrf_token"]
    if not isinstance(token, str):
        raise AssertionError("csrf token missing")
    return token


def _csrf(token: str) -> dict[str, str]:
    return {"X-K12-CSRF": token}


def _hire(client: TestClient, token: str, username: str, secret: str) -> str:
    created = client.post(
        "/api/admin/teachers",
        json={"username": username, "secret": secret},
        headers=_csrf(token),
    )
    if created.status_code != 200:
        raise AssertionError(created.text)
    user_id = str(created.json()["user_id"])
    saved = client.put(
        "/api/admin/teachers/" + user_id + "/permissions",
        json={"student_roster_scope": "own", "can_view_all_subjects": False},
        headers=_csrf(token),
    )
    if saved.status_code != 200:
        raise AssertionError(saved.text)
    return user_id


def _student(name: str) -> dict[str, object]:
    return {
        "external_id": "",
        "name": name,
        "class_name": "1班",
        "subject_ids": ["math"],
        "grade_code": 6,
        "auto_promote": True,
    }
