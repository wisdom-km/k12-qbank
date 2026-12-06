"""Single-subject grants stay flat. A subject_ids batch is idempotent."""

from __future__ import annotations

import os
import unittest
from unittest import mock

from fastapi.testclient import TestClient

from backend.bootstrap.http_app import create_app
from backend.bootstrap.synthetic import ACTOR_ADMIN_ID, ACTOR_TEACHER_ID, SYNTH_SECRET


class GrantBatchHttpTest(unittest.TestCase):
    def test_single_grant_stays_flat_and_subject_ids_skip_existing(self) -> None:
        app = _app()
        with TestClient(app) as client:
            token = _login(client, ACTOR_ADMIN_ID)
            teacher = client.post(
                "/api/admin/teachers",
                json={"username": "grant-b16", "secret": "Batchpass16"},
                headers=_csrf(token),
            )
            self.assertEqual(teacher.status_code, 200, teacher.text)
            teacher_id = str(teacher.json()["user_id"])
            student = client.post("/api/students", json=_student(), headers=_csrf(token))
            self.assertEqual(student.status_code, 200, student.text)
            student_id = str(student.json()["student_id"])

            single = client.post(
                "/api/admin/grants",
                json={"teacher_id": teacher_id, "student_id": student_id, "subject_id": "math"},
                headers=_csrf(token),
            )
            self.assertEqual(single.status_code, 200, single.text)
            self.assertEqual(single.json()["subject_id"], "math")
            self.assertNotIn("granted", single.json())
            self.assertNotIn("skipped", single.json())

            batch = client.post(
                "/api/admin/grants",
                json={
                    "teacher_id": teacher_id,
                    "student_id": student_id,
                    "subject_id": "math",
                    "subject_ids": ["math", "chinese", "math"],
                },
                headers=_csrf(token),
            )
            self.assertEqual(batch.status_code, 200, batch.text)
            self.assertEqual([row["subject_id"] for row in batch.json()["granted"]], ["chinese"])
            self.assertEqual([row["subject_id"] for row in batch.json()["skipped"]], ["math"])

            again = client.post(
                "/api/admin/grants",
                json={
                    "teacher_id": teacher_id,
                    "student_id": student_id,
                    "subject_id": "chinese",
                    "subject_ids": ["chinese", "math"],
                },
                headers=_csrf(token),
            )
            self.assertEqual(again.status_code, 200, again.text)
            self.assertEqual(again.json()["granted"], [])
            self.assertCountEqual([row["subject_id"] for row in again.json()["skipped"]], ["chinese", "math"])

            refused = client.post(
                "/api/admin/grants",
                json={
                    "teacher_id": teacher_id,
                    "student_id": student_id,
                    "subject_id": "math",
                    "subject_ids": ["physics", "not a subject"],
                },
                headers=_csrf(token),
            )
            self.assertEqual(refused.status_code, 400, refused.text)
            self.assertEqual(refused.json()["code"], "validation_failed")
            listed = client.get("/api/admin/grants")
            active = {
                row["subject_id"]
                for row in listed.json()["grants"]
                if row["teacher_id"] == teacher_id and row["student_id"] == student_id and not row["revoked"]
            }
            self.assertEqual(active, {"math", "chinese"})

            teacher_token = _login(client, ACTOR_TEACHER_ID)
            denied = client.post(
                "/api/admin/grants",
                json={
                    "teacher_id": teacher_id,
                    "student_id": student_id,
                    "subject_id": "english",
                    "subject_ids": ["english"],
                },
                headers=_csrf(teacher_token),
            )
            self.assertEqual(denied.status_code, 403, denied.text)
            self.assertEqual(denied.json()["code"], "permission_denied")


def _app() -> object:
    env = {"K12_LOG_FILE": "0", "K12_PG_DSN": "", "K12_ENV": "development", "K12_AI_PROVIDER": "mock"}
    with mock.patch.dict(os.environ, env, clear=False):
        return create_app(seed=True)


def _login(client: TestClient, username: str) -> str:
    response = client.post("/api/login", json={"username": username, "secret": SYNTH_SECRET})
    if response.status_code != 200:
        raise AssertionError(response.text)
    token = response.json()["csrf_token"]
    if not isinstance(token, str):
        raise AssertionError("csrf token missing")
    return token


def _csrf(token: str) -> dict[str, str]:
    return {"X-K12-CSRF": token}


def _student() -> dict[str, object]:
    return {
        "external_id": "ext-b16-grant",
        "name": "授权生",
        "class_name": "1班",
        "subject_ids": ["math"],
        "grade_code": 7,
        "auto_promote": True,
    }
