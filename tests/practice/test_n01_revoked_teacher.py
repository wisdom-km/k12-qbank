"""N01: a teacher whose grant was revoked loses the photo, the verdicts, and the recognition too (R6, AC-07)."""

from __future__ import annotations

import os
import unittest
from unittest import mock

from fastapi.testclient import TestClient

from backend.bootstrap.http_app import create_app
from backend.bootstrap.synthetic import ACTOR_ADMIN_ID, ACTOR_TEACHER_ID, SYNTH_SECRET

_ENV = {
    "K12_LOG_FILE": "0",
    "K12_PG_DSN": "",
    "K12_ENV": "development",
    "K12_AI_PROVIDER": "mock",
    "K12_AI_MOCK": "ok",
}
_PHOTO = b"\xff\xd8" + b"N01-REVOKED" + b"\xff\xd9"


class RevokedTeacherTest(unittest.TestCase):
    def test_every_paper_request_is_refused_when_the_grant_was_revoked(self) -> None:
        with mock.patch.dict(os.environ, _ENV):
            app = create_app(seed=True)
            with TestClient(app) as teacher, TestClient(app) as admin:
                headers = _login(teacher, ACTOR_TEACHER_ID)
                student_id = teacher.get("/api/session").json()["student_ids"][0]
                self.assertEqual(teacher.post("/api/catalog/q-v1/publish", headers=headers).status_code, 200)
                paper = teacher.post(
                    "/api/practice/papers",
                    json={
                        "student_id": student_id,
                        "subject_id": "math",
                        "question_version_id": "q-v1",
                        "review_version_id": "rev-1",
                    },
                    headers=headers,
                )
                self.assertEqual(paper.status_code, 200, paper.text)
                root = "/api/practice/papers/" + paper.json()["paper_id"]
                upload = root + "/pages/1/intake?located_by=manual"
                photo = {**headers, "Content-Type": "image/jpeg"}
                sent = teacher.put(upload, content=_PHOTO, headers=photo)
                self.assertEqual(sent.status_code, 200, sent.text)
                intake = "/api/practice/intake/" + sent.json()["intake_id"]
                run = teacher.post(intake + "/ai-runs", headers=headers)
                self.assertEqual(run.status_code, 202, run.text)

                calls = {
                    "photo": lambda: teacher.get(intake + "/image"),
                    "pages": lambda: teacher.get(root + "/intake"),
                    "replace": lambda: teacher.put(upload + "&replace=true", content=_PHOTO, headers=photo),
                    "review": lambda: teacher.get(root + "/review"),
                    "decide": lambda: teacher.put(
                        root + "/items/1/decision", json={"action": "manual", "verdict": "correct"}, headers=headers
                    ),
                    "adopt": lambda: teacher.post(
                        root + "/decisions/adopt-confident",
                        json={"expected_threshold": 0.5, "operation_key": "n01", "items": []},
                        headers=headers,
                    ),
                    "run": lambda: teacher.post(intake + "/ai-runs", headers=headers),
                    "suggestion": lambda: teacher.get("/api/practice/ai-runs/" + run.json()["run_id"]),
                }
                for name in ("photo", "pages", "review", "suggestion"):
                    with self.subTest(before=name):
                        self.assertEqual(calls[name]().status_code, 200)

                revoked = admin.post(
                    "/api/admin/grants/revoke",
                    json={"teacher_id": ACTOR_TEACHER_ID, "student_id": student_id, "subject_id": "math"},
                    headers=_login(admin, ACTOR_ADMIN_ID),
                )
                self.assertEqual(revoked.status_code, 200, revoked.text)
                for name, call in calls.items():
                    with self.subTest(after=name):
                        answer = call()
                        self.assertEqual(answer.status_code, 403, answer.text[:200])
                        self.assertEqual(answer.json()["code"], "permission_denied")
                with self.subTest(after="admin"):
                    self.assertEqual(admin.get(root + "/review").status_code, 200)


def _login(client: TestClient, username: str) -> dict[str, str]:
    response = client.post("/api/login", json={"username": username, "secret": SYNTH_SECRET})
    if response.status_code != 200:
        raise AssertionError(response.text)
    return {"X-K12-CSRF": str(response.json()["csrf_token"])}


if __name__ == "__main__":
    unittest.main()
