"""M07-C read-only account and portal echoes, plus the shared-device cache header."""

from __future__ import annotations

import os
import unittest
from unittest import mock

from fastapi.testclient import TestClient

from backend.bootstrap.http_app import create_app
from backend.bootstrap.synthetic import ACTOR_TEACHER_ID, SYNTH_SECRET

_SECRET = "Studypass01"
_OTHER = "Otherpass01"
_ENV = {
    "K12_LOG_FILE": "0",
    "K12_PG_DSN": "",
    "K12_ENV": "development",
    "K12_AI_PROVIDER": "mock",
    "K12_RATE_LIMIT_LOGIN": "0",
}
_ACCOUNT_KEYS = {"student_id", "issued", "user_id", "username", "status"}
_GRANT_KEYS = {
    "student_id",
    "subject_id",
    "allow_mistakes",
    "allow_mistake_answers",
    "allow_mistake_images",
    "allow_reports",
    "allow_boards",
    "daily_card_limit",
    "daily_minutes_target",
}


class PortalReadHttpTest(unittest.TestCase):
    def setUp(self) -> None:
        self._patch = mock.patch.dict(os.environ, _ENV, clear=False)
        self._patch.start()
        self.app = create_app(seed=True)
        self.client = TestClient(self.app)
        self.client.__enter__()
        self.admin = self._login("admin-synth")
        self.student_a = self._roster("stu-m07c-a")
        self.student_b = self._roster("stu-m07c-b")
        self._grant_teacher(self.student_a, "math")

    def tearDown(self) -> None:
        self.client.__exit__(None, None, None)
        self._patch.stop()

    def test_account_read_is_admin_only_and_omits_the_secret(self) -> None:
        empty = self.client.get("/api/admin/students/" + self.student_a + "/account")
        self.assertEqual(empty.status_code, 200, empty.text)
        self.assertEqual(set(empty.json()), _ACCOUNT_KEYS)
        self.assertEqual(empty.json()["issued"], False)
        self.assertEqual(empty.json()["username"], "")
        self.assertEqual(empty.json()["status"], "")
        self.assertNotIn("password", empty.text)
        self.assertNotIn("password_hash", empty.text)
        teacher = self._login(ACTOR_TEACHER_ID)
        refused = self.client.get(
            "/api/admin/students/" + self.student_a + "/account",
            headers=self._csrf(teacher),
        )
        self.assertEqual(refused.status_code, 403, refused.text)
        self.client.cookies.clear()
        self.admin = self._login("admin-synth")
        issued = self.client.post(
            "/api/admin/students/" + self.student_a + "/account",
            json={"login_name": "", "secret": _SECRET},
            headers=self._csrf(self.admin),
        )
        self.assertEqual(issued.status_code, 200, issued.text)
        self.assertNotIn(_SECRET, issued.text)
        self.client.cookies.clear()
        self.admin = self._login("admin-synth")
        opened = self.client.get("/api/admin/students/" + self.student_a + "/account")
        self.assertEqual(opened.status_code, 200, opened.text)
        body = opened.json()
        self.assertEqual(set(body), _ACCOUNT_KEYS)
        self.assertEqual(body["issued"], True)
        self.assertEqual(body["username"], "stu-m07c-a")
        self.assertEqual(body["status"], "active")
        self.assertNotIn(_SECRET, opened.text)
        self.assertNotIn("password", opened.text)
        student = self._as_student("stu-m07c-a")
        blocked = student.get("/api/admin/students/" + self.student_a + "/account")
        self.assertEqual(blocked.status_code, 403, blocked.text)
        self.client.cookies.clear()
        self.admin = self._login("admin-synth")
        stopped = self.client.post(
            "/api/admin/students/" + self.student_a + "/account/status",
            json={"status": "disabled"},
            headers=self._csrf(self.admin),
        )
        self.assertEqual(stopped.status_code, 200, stopped.text)
        again = self.client.get("/api/admin/students/" + self.student_a + "/account")
        self.assertEqual(again.json()["status"], "disabled")
        self.assertEqual(again.json()["issued"], True)
        missing = self.client.get("/api/admin/students/missing-m07c/account")
        self.assertEqual(missing.status_code, 404, missing.text)

    def test_portal_grant_read_follows_the_teaching_grant(self) -> None:
        other = self.client.post(
            "/api/admin/teachers",
            json={"username": "other-m07c", "secret": _OTHER},
            headers=self._csrf(self.admin),
        )
        self.assertEqual(other.status_code, 200, other.text)
        other_token = self._login("other-m07c", _OTHER)
        blocked = self.client.get(
            "/api/practice/students/" + self.student_a + "/portal-grants?subject_id=math",
            headers=self._csrf(other_token),
        )
        self.assertEqual(blocked.status_code, 403, blocked.text)
        self.client.cookies.clear()
        self.admin = self._login("admin-synth")
        self._issue(self.student_a)
        student = self._as_student("stu-m07c-a")
        student_denied = student.get("/api/practice/students/" + self.student_a + "/portal-grants?subject_id=math")
        self.assertEqual(student_denied.status_code, 403, student_denied.text)
        self.client.cookies.clear()
        admin = self._login("admin-synth")
        defaults = self.client.get(
            "/api/practice/students/" + self.student_a + "/portal-grants?subject_id=math",
            headers=self._csrf(admin),
        )
        self.assertEqual(defaults.status_code, 200, defaults.text)
        self.assertEqual(set(defaults.json()), _GRANT_KEYS)
        self.assertEqual(defaults.json()["allow_mistakes"], True)
        self.assertEqual(defaults.json()["allow_mistake_answers"], False)
        self.assertEqual(defaults.json()["allow_mistake_images"], False)
        self.assertEqual(defaults.json()["allow_reports"], True)
        self.assertEqual(defaults.json()["allow_boards"], False)
        self.assertEqual(defaults.json()["daily_card_limit"], 10)
        self.assertEqual(defaults.json()["daily_minutes_target"], 20)
        teacher = self._login(ACTOR_TEACHER_ID)
        saved = self.client.put(
            "/api/practice/students/" + self.student_a + "/portal-grants",
            json={
                "subject_id": "math",
                "allow_mistakes": True,
                "allow_mistake_answers": True,
                "allow_mistake_images": False,
                "allow_reports": True,
                "allow_boards": True,
                "daily_card_limit": 4,
                "daily_minutes_target": 25,
            },
            headers=self._csrf(teacher),
        )
        self.assertEqual(saved.status_code, 200, saved.text)
        echoed = self.client.get(
            "/api/practice/students/" + self.student_a + "/portal-grants?subject_id=math",
            headers=self._csrf(teacher),
        )
        self.assertEqual(echoed.status_code, 200, echoed.text)
        self.assertEqual(echoed.json()["allow_mistake_answers"], True)
        self.assertEqual(echoed.json()["allow_boards"], True)
        self.assertEqual(echoed.json()["daily_card_limit"], 4)
        self.assertEqual(echoed.json()["daily_minutes_target"], 25)
        cross = self.client.get(
            "/api/practice/students/" + self.student_b + "/portal-grants?subject_id=math",
            headers=self._csrf(teacher),
        )
        self.assertEqual(cross.status_code, 403, cross.text)
        wrong_subject = self.client.get(
            "/api/practice/students/" + self.student_a + "/portal-grants?subject_id=chinese",
            headers=self._csrf(teacher),
        )
        self.assertEqual(wrong_subject.status_code, 403, wrong_subject.text)

    def test_student_and_session_responses_are_not_stored(self) -> None:
        self._issue(self.student_a)
        guest = self.client
        guest.cookies.clear()
        session = guest.get("/api/session")
        self.assertEqual(session.status_code, 401, session.text)
        self.assertEqual(session.headers["cache-control"], "no-store, private")
        today = guest.get("/api/student/today?subject_id=math")
        self.assertEqual(today.status_code, 401, today.text)
        self.assertEqual(today.headers["cache-control"], "no-store, private")
        pdf = guest.get("/api/student/reports/missing-m07c/pdf")
        self.assertEqual(pdf.headers["cache-control"], "no-store, private")
        student = self._as_student("stu-m07c-a")
        live = student.get("/api/session")
        self.assertEqual(live.status_code, 200, live.text)
        self.assertEqual(live.headers["cache-control"], "no-store, private")
        cards = student.get("/api/student/review-cards?subject_id=math")
        self.assertEqual(cards.status_code, 200, cards.text)
        self.assertEqual(cards.headers["cache-control"], "no-store, private")
        brand = student.get("/api/branding")
        self.assertEqual(brand.status_code, 200, brand.text)
        self.assertEqual(brand.headers["cache-control"], "no-store")

    def _login(self, username: str, secret: str = SYNTH_SECRET) -> str:
        self.client.cookies.clear()
        response = self.client.post("/api/login", json={"username": username, "secret": secret})
        self.assertEqual(response.status_code, 200, response.text)
        return str(response.json()["csrf_token"])

    def _as_student(self, username: str) -> TestClient:
        client = TestClient(self.app)
        client.__enter__()
        self.addCleanup(lambda: client.__exit__(None, None, None))
        response = client.post("/api/login", json={"username": username, "secret": _SECRET})
        self.assertEqual(response.status_code, 200, response.text)
        client.headers["X-K12-CSRF"] = response.json()["csrf_token"]
        return client

    def _csrf(self, token: str) -> dict[str, str]:
        return {"X-K12-CSRF": token}

    def _roster(self, external_id: str) -> str:
        created = self.client.post(
            "/api/students",
            json={
                "external_id": external_id,
                "name": "",
                "class_name": "1班",
                "subject_ids": ["math"],
                "grade_code": 7,
                "auto_promote": True,
            },
            headers=self._csrf(self.admin),
        )
        self.assertEqual(created.status_code, 200, created.text)
        return str(created.json()["student_id"])

    def _grant_teacher(self, student_id: str, subject_id: str) -> None:
        granted = self.client.post(
            "/api/admin/grants",
            json={"teacher_id": ACTOR_TEACHER_ID, "student_id": student_id, "subject_id": subject_id},
            headers=self._csrf(self.admin),
        )
        self.assertEqual(granted.status_code, 200, granted.text)

    def _issue(self, student_id: str) -> None:
        issued = self.client.post(
            "/api/admin/students/" + student_id + "/account",
            json={"secret": _SECRET},
            headers=self._csrf(self.admin),
        )
        self.assertEqual(issued.status_code, 200, issued.text)
        self.assertNotIn(_SECRET, issued.text)
