"""PRD-11: one password sheet for a class. A second run leaves every issued login alone."""

from __future__ import annotations

import os
import unittest
import uuid
from dataclasses import replace
from unittest import mock

from fastapi.testclient import TestClient

from backend.bootstrap.http_app import create_app
from backend.bootstrap.synthetic import ACTOR_TEACHER_ID, SYNTH_SECRET
from backend.identity.application.student_accounts_batch import new_password
from backend.identity.application.run import execute
from backend.identity.domain.rules import password_ok
from backend.kernel.result import Ok
from tests.test_m05a_mistake_center import _pg_app

_ENV = {
    "K12_LOG_FILE": "0",
    "K12_ENV": "development",
    "K12_AI_PROVIDER": "mock",
    "K12_RATE_LIMIT_LOGIN": "0",
}
_BATCH = "/api/admin/student-accounts/batch"
_DSN = os.environ.get("K12_PG_DSN", "").strip()


class StudentAccountBatchTest(unittest.TestCase):
    dsn = ""

    def _app(self) -> object:
        return create_app(seed=True)

    def setUp(self) -> None:
        patch = mock.patch.dict(os.environ, {**_ENV, "K12_PG_DSN": self.dsn}, clear=False)
        patch.start()
        self.addCleanup(patch.stop)
        self.app = self._app()
        self.client = TestClient(self.app)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)
        self.tag = uuid.uuid4().hex[:8]
        self.token = self._login(self.client, "admin-synth", SYNTH_SECRET)

    def test_a_class_gets_logins_that_work_and_a_second_run_changes_nothing(self) -> None:
        students = [self._student(f"N03-{self.tag}-{number}") for number in range(3)]
        first = self._batch(students)
        self.assertEqual([row["result"] for row in first], ["issued"] * 3)
        self.assertEqual(len({row["password"] for row in first}), 3)
        for row in first:
            self.assertEqual(row["username"], row["username"].lower())
            self.assertTrue(password_ok(row["password"]))
            self.assertTrue(self._can_login(row["username"], row["password"]))
        late = self._student(f"N03-{self.tag}-9")
        second = self._batch([*students, late])
        self.assertEqual([row.get("reason", "") for row in second], ["already_issued"] * 3 + [""])
        self.assertEqual([("password" in row) for row in second], [False, False, False, True])
        self.assertTrue(self._can_login(first[0]["username"], first[0]["password"]))

    def test_passwords_stay_out_of_audit_and_out_of_the_list(self) -> None:
        student = self._student(f"N03-{self.tag}-a")
        issued = self._batch([student])[0]
        audit = self.client.get("/api/admin/audit?limit=200")
        self.assertIn("issue_student_account", audit.text)
        self.assertNotIn(issued["password"], audit.text)
        listed = self.client.get("/api/admin/student-accounts")
        self.assertEqual(listed.status_code, 200, listed.text)
        self.assertNotIn(issued["password"], listed.text)
        mine = [row for row in listed.json()["accounts"] if row["student_id"] == student]
        self.assertEqual(mine, [{"student_id": student, "username": issued["username"], "status": "active"}])

    def test_reset_replaces_the_password_and_closes_the_old_session(self) -> None:
        student, bare = self._student(f"N03-{self.tag}-r"), self._student(f"N03-{self.tag}-b")
        issued = self._batch([student])[0]
        session = TestClient(self.app)
        self._login(session, issued["username"], issued["password"])
        rows = self._batch([student, bare], "reset")
        self.assertEqual([row["result"] for row in rows], ["reset", "skipped"])
        self.assertEqual(rows[1]["reason"], "not_issued")
        self.assertEqual(session.get("/api/session").status_code, 401)
        self.assertFalse(self._can_login(issued["username"], issued["password"]))
        self.assertTrue(self._can_login(issued["username"], rows[0]["password"]))

    def test_students_who_cannot_have_a_login_are_skipped_with_a_reason(self) -> None:
        gone, stopped = self._student(f"N03-{self.tag}-g"), self._student(f"N03-{self.tag}-s")
        short, good = self._student(self.tag[:2]), self._student(f"N03-{self.tag}-ok")
        self._batch([stopped])
        self._post("/api/admin/students/" + stopped + "/account/status", {"status": "disabled"})
        self._post("/api/admin/students/" + gone + "/archive", {})
        rows = self._batch([gone, short, "missing-student", good])
        self.assertEqual(
            [row.get("reason", "") for row in rows], ["archived", "username_invalid", "not_found", ""]
        )
        self.assertEqual(self._batch([stopped], "reset")[0]["reason"], "disabled")

    def test_only_an_admin_and_only_a_sane_request(self) -> None:
        student = self._student(f"N03-{self.tag}-t")
        for body in (
            {"student_ids": []},
            {"student_ids": [student, student]},
            {"student_ids": [str(number) for number in range(51)]},
        ):
            refused = self.client.post(_BATCH, json=body, headers={"X-K12-CSRF": self.token})
            self.assertEqual(refused.status_code, 400, refused.text)
        teacher = TestClient(self.app)
        token = self._login(teacher, ACTOR_TEACHER_ID, SYNTH_SECRET)
        blocked = teacher.post(_BATCH, json={"student_ids": [student]}, headers={"X-K12-CSRF": token})
        self.assertEqual((blocked.status_code, blocked.json()["code"]), (403, "permission_denied"))
        self.assertEqual(teacher.get("/api/admin/student-accounts").status_code, 403)
        issued = self._batch([student])[0]
        self.assertEqual(issued["result"], "issued")
        pupil = TestClient(self.app)
        token = self._login(pupil, issued["username"], issued["password"])
        self.assertEqual(pupil.get("/api/admin/student-accounts").status_code, 403)

    def test_generated_passwords_have_no_look_alike_characters(self) -> None:
        for _ in range(200):
            value = new_password()
            self.assertTrue(password_ok(value))
            self.assertFalse(set(value) & set("ilo01"))

    def _batch(self, student_ids: list[str], mode: str = "issue") -> list[dict[str, str]]:
        return self._post(_BATCH, {"student_ids": student_ids, "mode": mode})["rows"]

    def _post(self, path: str, body: dict[str, object]) -> dict[str, object]:
        response = self.client.post(path, json=body, headers={"X-K12-CSRF": self.token})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def _student(self, external_id: str) -> str:
        body = {"external_id": external_id, "grade_code": 7, "subject_ids": ["math"], "class_name": "1班"}
        return str(self._post("/api/students", body)["student_id"])

    def _login(self, client: TestClient, username: str, secret: str) -> str:
        done = client.post("/api/login", json={"username": username, "secret": secret})
        self.assertEqual(done.status_code, 200, done.text)
        return str(client.get("/api/session").json()["csrf_token"])

    def _can_login(self, username: str, secret: str) -> bool:
        return TestClient(self.app).post("/api/login", json={"username": username, "secret": secret}).status_code == 200


@unittest.skipUnless(_DSN, "K12_PG_DSN is not set")
class StudentAccountBatchPgTest(StudentAccountBatchTest):
    dsn = _DSN

    def _app(self) -> object:
        app = _pg_app()

        def work(db: object) -> Ok[bool]:
            if db.users.by_username("admin-synth") is None:  # type: ignore[attr-defined]
                teacher = db.users.by_username(ACTOR_TEACHER_ID)  # type: ignore[attr-defined]
                db.users.insert(replace(teacher, user_id="admin-synth", username="admin-synth", role="admin"))  # type: ignore[attr-defined]
            return Ok(True)

        execute(app.state.opener, work, app.state.deps.logger, "n03-admin")  # type: ignore[attr-defined]
        return app


if __name__ == "__main__":
    unittest.main()
