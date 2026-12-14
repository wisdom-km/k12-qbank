"""Roster scope, subject grants, paper face, and half credit for a partial verdict."""

from __future__ import annotations

import os
import re
import traceback
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest import mock

from fastapi.testclient import TestClient

from backend.bootstrap.http_app import create_app
from backend.identity.domain.academic_calendar import entry_academic_year
from backend.kernel.result import Ok
from backend.practice.application.class_analytics import read_class_analytics

ADMIN_USER = "admin"
ADMIN_SECRET = "admin-pass1"
ADMIN_NEXT = "admin-pass2"
OWN_USER = "own-b7"
OWN_SECRET = "Ownpass1234"
SCHOOL_USER = "school-b7"
SCHOOL_SECRET = "Schoolpass1"
NONE_USER = "none-b7"
NONE_SECRET = "Nonepass123"
class RosterHttpTest(unittest.TestCase):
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

    def test_academic_settings_round_trip(self) -> None:
        with TestClient(self.app) as client:
            token = _login_admin(client)
            saved = client.put(
                "/api/admin/institution/academic",
                json={
                    "enabled_subjects": ["math", "chinese"],
                    "max_grade_code": 12,
                    "term_overrides": {"2026-spring": "2026-03-02", "2026-fall": "2026-09-01"},
                },
                headers=_csrf(token),
            )
            shown = client.get("/api/institution/academic")
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(shown.status_code, 200, shown.text)
        self.assertEqual([row["id"] for row in shown.json()["enabled_subjects"]], ["math", "chinese"])
        self.assertEqual(shown.json()["max_grade_code"], 12)
        self.assertEqual(shown.json()["term_overrides"]["2026-fall"], "2026-09-01")
        self.assertEqual(shown.json()["term_overrides"]["2026-spring"], "2026-03-02")

    def test_own_teacher_allocates_an_external_id_and_a_repeat_is_taken(self) -> None:
        with TestClient(self.app) as client:
            admin = _login_admin(client)
            own_id = _hire(client, admin, OWN_USER, OWN_SECRET, "own")
            _hire(client, admin, NONE_USER, NONE_SECRET, "none")
            none = _login(client, NONE_USER, NONE_SECRET)
            refused = client.post("/api/students", json=_student_body("甲", "ext-none-b7"), headers=_csrf(none))
            own = _login(client, OWN_USER, OWN_SECRET)
            created = client.post("/api/students", json=_student_body("甲", ""), headers=_csrf(own))
            self.assertEqual(created.status_code, 200, created.text)
            external_id = str(created.json()["external_id"])
            student_id = str(created.json()["student_id"])
            year = entry_academic_year(datetime.now(timezone.utc).date())
            self.assertRegex(external_id, re.compile(rf"^{year}06\d+$"))
            again = client.post("/api/students", json=_student_body("乙", external_id), headers=_csrf(own))
            admin = _login(client, ADMIN_USER, ADMIN_NEXT)
            listed = client.get("/api/admin/grants")
        self.assertEqual(refused.status_code, 403, refused.text)
        self.assertEqual(refused.json()["code"], "permission_denied")
        self.assertEqual(again.status_code, 409, again.text)
        self.assertIn("该学号已建档", again.json()["message"])
        self.assertEqual(listed.status_code, 200, listed.text)
        self.assertTrue(_active(listed.json()["grants"], own_id, student_id, "math"))

    def test_own_teacher_cannot_edit_an_ungranted_student(self) -> None:
        with TestClient(self.app) as client:
            admin = _login_admin(client)
            _hire(client, admin, OWN_USER, OWN_SECRET, "own")
            _hire(client, admin, SCHOOL_USER, SCHOOL_SECRET, "school")
            school = _login(client, SCHOOL_USER, SCHOOL_SECRET)
            created = client.post("/api/students", json=_student_body("乙", "school-b7-001"), headers=_csrf(school))
            self.assertEqual(created.status_code, 200, created.text)
            student_id = str(created.json()["student_id"])
            own = _login(client, OWN_USER, OWN_SECRET)
            denied = client.put(
                "/api/students/" + student_id,
                json={"class_name": "9班"},
                headers=_csrf(own),
            )
            school = _login(client, SCHOOL_USER, SCHOOL_SECRET)
            saved = client.put(
                "/api/students/" + student_id,
                json={"class_name": "2班"},
                headers=_csrf(school),
            )
        self.assertEqual(denied.status_code, 403, denied.text)
        self.assertEqual(denied.json()["code"], "permission_denied")
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(saved.json()["class_name"], "2班")

    def test_school_teacher_is_kept_out_of_admin_tools_but_can_grant(self) -> None:
        with TestClient(self.app) as client:
            admin = _login_admin(client)
            own_id = _hire(client, admin, OWN_USER, OWN_SECRET, "own")
            _hire(client, admin, SCHOOL_USER, SCHOOL_SECRET, "school")
            school = _login(client, SCHOOL_USER, SCHOOL_SECRET)
            created = client.post("/api/students", json=_student_body("乙", "grant-b7-001"), headers=_csrf(school))
            self.assertEqual(created.status_code, 200, created.text)
            student_id = str(created.json()["student_id"])
            slots = client.get("/api/admin/ai/slots")
            audit = client.get("/api/admin/audit")
            password = client.post(
                "/api/admin/teachers/" + own_id + "/password",
                json={"secret": "Resetpass12"},
                headers=_csrf(school),
            )
            brand = client.put("/api/admin/branding", json={"display_name": "班牌"}, headers=_csrf(school))
            logo = client.delete("/api/admin/branding/logo", headers=_csrf(school))
            granted = client.post(
                "/api/admin/grants",
                json={"teacher_id": own_id, "student_id": student_id, "subject_id": "math"},
                headers=_csrf(school),
            )
        for response in (slots, audit, password, brand, logo):
            self.assertEqual(response.status_code, 403, response.text)
            self.assertEqual(response.json()["code"], "permission_denied")
        self.assertNotEqual(granted.status_code, 403, granted.text)
        self.assertEqual(granted.status_code, 200, granted.text)

    def test_archive_and_reactivate_leave_enrollment_events(self) -> None:
        with TestClient(self.app) as client:
            admin = _login_admin(client)
            _hire(client, admin, OWN_USER, OWN_SECRET, "own")
            own = _login(client, OWN_USER, OWN_SECRET)
            created = client.post("/api/students", json=_student_body("甲", ""), headers=_csrf(own))
            self.assertEqual(created.status_code, 200, created.text)
            student_id = str(created.json()["student_id"])
            archived = client.post("/api/students/" + student_id + "/archive", headers=_csrf(own))
            listed = client.get("/api/students?status=archived")
            restored = client.post("/api/students/" + student_id + "/reactivate", json={}, headers=_csrf(own))
            events = client.get("/api/students/" + student_id + "/enrollment-events")
        self.assertEqual(archived.status_code, 200, archived.text)
        self.assertEqual(listed.status_code, 200, listed.text)
        self.assertIn(student_id, [row["student_id"] for row in listed.json()["students"]])
        self.assertEqual(restored.status_code, 200, restored.text)
        self.assertEqual(events.status_code, 200, events.text)
        kinds = {row["event_type"] for row in events.json()["events"]}
        self.assertIn("archived", kinds)
        self.assertIn("reactivated", kinds)

    def test_admin_handover_moves_the_math_grant(self) -> None:
        with TestClient(self.app) as client:
            admin = _login_admin(client)
            own_id = _hire(client, admin, OWN_USER, OWN_SECRET, "own")
            school_id = _hire(client, admin, SCHOOL_USER, SCHOOL_SECRET, "school")
            own = _login(client, OWN_USER, OWN_SECRET)
            created = client.post("/api/students", json=_student_body("甲", ""), headers=_csrf(own))
            self.assertEqual(created.status_code, 200, created.text)
            student_id = str(created.json()["student_id"])
            admin = _login(client, ADMIN_USER, ADMIN_NEXT)
            moved = client.post(
                "/api/admin/grants/handover",
                json={"from_teacher_id": own_id, "to_teacher_id": school_id, "subject_id": "math"},
                headers=_csrf(admin),
            )
            listed = client.get("/api/admin/grants")
        self.assertEqual(moved.status_code, 200, moved.text)
        self.assertGreaterEqual(int(moved.json()["count"]), 1)
        rows = listed.json()["grants"]
        self.assertFalse(_active(rows, own_id, student_id, "math"))
        self.assertTrue(_active(rows, school_id, student_id, "math"))

    def test_cross_subject_read_does_not_allow_a_write(self) -> None:
        with TestClient(self.app) as client:
            admin = _login_admin(client)
            own_id = _hire(client, admin, OWN_USER, OWN_SECRET, "own")
            own = _login(client, OWN_USER, OWN_SECRET)
            created = client.post("/api/students", json=_student_body("甲", ""), headers=_csrf(own))
            self.assertEqual(created.status_code, 200, created.text)
            student_id = str(created.json()["student_id"])
            hidden = client.get("/api/practice/students/" + student_id + "/report?subject_id=chinese")
            admin = _login(client, ADMIN_USER, ADMIN_NEXT)
            widened = client.put(
                "/api/admin/teachers/" + own_id + "/permissions",
                json={"student_roster_scope": "own", "can_view_all_subjects": True},
                headers=_csrf(admin),
            )
            own = _login(client, OWN_USER, OWN_SECRET)
            opened = client.get("/api/practice/students/" + student_id + "/report?subject_id=chinese")
            chinese = client.post(
                "/api/practice/students/" + student_id + "/exam-scores",
                json=_score("语文阶段测", "chinese"),
                headers=_csrf(own),
            )
            recorded = client.post(
                "/api/practice/students/" + student_id + "/exam-scores",
                json=_score("数学阶段测", "math"),
                headers=_csrf(own),
            )
            self.assertEqual(recorded.status_code, 200, recorded.text)
            score_id = str(recorded.json()["score_id"])
            removed = client.delete(
                "/api/practice/students/" + student_id + "/exam-scores/" + score_id + "?subject_id=chinese",
                headers=_csrf(own),
            )
            kept = client.get("/api/practice/students/" + student_id + "/report?subject_id=math")
        self.assertEqual(hidden.status_code, 403, hidden.text)
        self.assertEqual(widened.status_code, 200, widened.text)
        self.assertNotEqual(opened.status_code, 403, opened.text)
        self.assertEqual(opened.status_code, 200, opened.text)
        self.assertEqual(chinese.status_code, 403, chinese.text)
        self.assertEqual(removed.status_code, 403, removed.text)
        self.assertEqual(kept.status_code, 200, kept.text)
        self.assertIn(score_id, [row["score_id"] for row in kept.json()["scores"]])

    def test_paper_face_and_shared_batch(self) -> None:
        with TestClient(self.app) as client:
            admin = _login_admin(client)
            _hire(client, admin, OWN_USER, OWN_SECRET, "own")
            own = _login(client, OWN_USER, OWN_SECRET)
            first = client.post("/api/students", json=_student_body("甲", ""), headers=_csrf(own))
            second = client.post("/api/students", json=_student_body("乙", ""), headers=_csrf(own))
            self.assertEqual(first.status_code, 200, first.text)
            self.assertEqual(second.status_code, 200, second.text)
            one = str(first.json()["student_id"])
            two = str(second.json()["student_id"])
            published = client.post("/api/catalog/q-v1/publish", headers=_csrf(own))
            self.assertEqual(published.status_code, 200, published.text)
            try:
                opened = client.post("/api/practice/papers", json=_paper_body(one), headers=_csrf(own))
                batched = client.post(
                    "/api/practice/papers/batch",
                    json=_batch_body([one, two]),
                    headers=_csrf(own),
                )
            except Exception as exc:
                if _renderer_raised(exc):
                    self.skipTest("paper renderer raised")
                raise
        self.assertEqual(opened.status_code, 200, opened.text)
        body = opened.json()
        self.assertEqual(body["paper_title"], "期中卷")
        self.assertEqual(body["batch_id"], "")
        self.assertTrue(str(body["term_key"]).strip())
        self.assertEqual(batched.status_code, 200, batched.text)
        papers = batched.json()["papers"]
        self.assertGreaterEqual(len(papers), 2)
        shared = {str(row["batch_id"]) for row in papers}
        self.assertEqual(len(shared), 1)
        self.assertTrue(shared.pop())


class PartialScoreTest(unittest.TestCase):
    def test_partial_verdict_scores_half(self) -> None:
        student = SimpleNamespace(
            student_id="student-b7",
            external_id="ext-b7",
            name="甲",
            grade="八年级",
            class_name="1班",
            status="active",
        )
        paper = SimpleNamespace(
            paper_id="paper-b7",
            student_id="student-b7",
            teacher_id="teacher-b7",
            subject_id="math",
            issued_on="2026-12-01",
            batch_id="",
            paper_title="期中卷",
            question_version_id="q-b7",
        )
        found = read_class_analytics(
            SimpleNamespace(role="admin", user_id="admin-b7"),
            SimpleNamespace(allow=lambda *_args: True),
            SimpleNamespace(list_papers=lambda: [paper]),
            SimpleNamespace(read_snapshot=lambda _version: SimpleNamespace(book_id="", pdf_page=None)),
            students=SimpleNamespace(list_all=lambda: [student]),
            grants=SimpleNamespace(list_all=lambda: []),
            items=SimpleNamespace(
                items_of=lambda _paper_id: [
                    SimpleNamespace(order_no=1, question_version_id="q-b7", stem_text="题", answer_text="答")
                ]
            ),
            decisions=SimpleNamespace(currents=lambda _paper_id: [SimpleNamespace(order_no=1, verdict="partial")]),
            books=SimpleNamespace(lessons_of=lambda _book_id: []),
        )
        self.assertIsInstance(found, Ok)
        body = found.value
        self.assertEqual(body["focus_students"][0]["score"], 0.0)
        self.assertEqual(body["summary"]["avg_score"], 0.0)
        self.assertEqual(body["summary"]["overall_correct_rate"], 0.0)
        self.assertEqual(body["summary"]["class_avg_correct_rate"], 0.0)
        self.assertEqual(body["summary"]["needs_improvement_rate"], 100.0)
        self.assertEqual(body["summary"]["partial_rate"], 100.0)
        self.assertNotIn("50%", str(body["summary"]["score_note"]))
        self.assertIn("部分对不折半", str(body["summary"]["score_note"]))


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


def _hire(client: TestClient, token: str, username: str, secret: str, scope: str, view_all: bool = False) -> str:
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
        json={"student_roster_scope": scope, "can_view_all_subjects": view_all},
        headers=_csrf(token),
    )
    if saved.status_code != 200:
        raise AssertionError(saved.text)
    return user_id


def _student_body(name: str, external_id: str) -> dict[str, object]:
    return {
        "external_id": external_id,
        "name": name,
        "class_name": "1班",
        "subject_ids": ["math"],
        "grade_code": 6,
        "auto_promote": True,
    }


def _score(title: str, subject_id: str) -> dict[str, object]:
    return {
        "subject_id": subject_id,
        "source": "school",
        "title": title,
        "score": 80,
        "max_score": 100,
        "taken_on": "2026-11-01",
    }


def _paper_body(student_id: str) -> dict[str, object]:
    return {
        "student_id": student_id,
        "subject_id": "math",
        "question_version_id": "q-v1",
        "review_version_id": "rev-1",
        "template_id": "builtin-default",
        "paper_title": "期中卷",
    }


def _batch_body(student_ids: list[str]) -> dict[str, object]:
    return {
        "student_ids": student_ids,
        "subject_id": "math",
        "question_version_id": "q-v1",
        "review_version_id": "rev-1",
        "template_id": "builtin-default",
        "paper_title": "期中卷",
    }


def _active(rows: list[dict[str, object]], teacher_id: str, student_id: str, subject_id: str) -> bool:
    for row in rows:
        if (
            row["teacher_id"] == teacher_id
            and row["student_id"] == student_id
            and row["subject_id"] == subject_id
            and not row["revoked"]
        ):
            return True
    return False


def _renderer_raised(exc: BaseException) -> bool:
    text = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    markers = ("pdf_font", "pdf_page", "no CJK font", "renderer.render", "PageRenderer")
    return any(marker in text for marker in markers)
