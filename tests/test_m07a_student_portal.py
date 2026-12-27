"""M07-A student accounts, grants, and recall scheduling."""

from __future__ import annotations

import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from fastapi.testclient import TestClient

from backend.bootstrap.http_app import create_app
from backend.bootstrap.synthetic import ACTOR_TEACHER_ID, SYNTH_SECRET
from backend.catalog.domain.snapshot import ApprovalSnapshot
from backend.knowledge.models import KnowledgeCard, KnowledgePoint, Method
from backend.practice.domain.intake_page import IntakePage
from backend.practice.domain.item import PracticeItem
from backend.practice.domain.mastery import MasteryRecord
from backend.practice.domain.mistake import MistakeRecord
from backend.practice.domain.paper import Paper
from backend.practice.domain.parent_share import ParentShare
from backend.practice.domain.report_edition import ReportEdition

_SECRET = "Studypass01"
_RESET = "Studypass02"
_OTHER = "Otherpass01"
_ANSWER = "AnsM07secret"
_IMAGE = "imgM07secret"
_NOTE = "私有笔记正文"
_ENV = {
    "K12_LOG_FILE": "0",
    "K12_PG_DSN": "",
    "K12_ENV": "development",
    "K12_AI_PROVIDER": "mock",
    "K12_RATE_LIMIT_LOGIN": "0",
}


class StudentPortalHttpTest(unittest.TestCase):
    def setUp(self) -> None:
        self._patch = mock.patch.dict(os.environ, _ENV, clear=False)
        self._patch.start()
        self.app = create_app(seed=True)
        self.client = TestClient(self.app)
        self.client.__enter__()
        self.admin = self._login("admin-synth")
        self.student_a = self._roster("stu-m07-a")
        self.student_b = self._roster("stu-m07-b")
        self._grant_teacher(self.student_a)
        self._issue(self.student_a, _SECRET)
        self._issue(self.student_b, _SECRET)

    def tearDown(self) -> None:
        self.client.__exit__(None, None, None)
        self._patch.stop()

    def test_issue_login_disable_and_reset_keep_the_secret_out_of_audit(self) -> None:
        session = self._as_student("stu-m07-a")
        current = session.get("/api/session")
        self.assertEqual(current.status_code, 200, current.text)
        body = current.json()
        self.assertEqual(body["role"], "student")
        self.assertEqual(body["student_id"], self.student_a)
        self.assertEqual(body["student_ids"], [])
        self.assertNotIn(_SECRET, current.text)
        denied = session.get("/api/students")
        self.assertEqual(denied.status_code, 403, denied.text)
        self.assertEqual(denied.json()["code"], "permission_denied")
        for path in (
            "/api/practice/papers",
            "/api/admin/audit",
            "/api/knowledge/points?subject_id=math",
        ):
            blocked = session.get(path)
            self.assertEqual(blocked.status_code, 403, path + " " + blocked.text)
            self.assertEqual(blocked.json()["code"], "permission_denied")
        stranger = self.client
        stranger.cookies.clear()
        missing = stranger.get("/api/student/today?subject_id=math")
        self.assertEqual(missing.status_code, 401, missing.text)
        teacher = self._login(ACTOR_TEACHER_ID)
        teacher_denied = self.client.get("/api/student/today?subject_id=math", headers={"X-K12-CSRF": teacher})
        self.assertEqual(teacher_denied.status_code, 403, teacher_denied.text)
        self.client.cookies.clear()
        admin = self._login("admin-synth")
        stopped = self.client.post(
            "/api/admin/students/" + self.student_a + "/account/status",
            json={"status": "disabled"},
            headers=self._csrf(admin),
        )
        self.assertEqual(stopped.status_code, 200, stopped.text)
        self.assertNotIn(_SECRET, stopped.text)
        stale = session.get("/api/session")
        self.assertEqual(stale.status_code, 401, stale.text)
        failed = self.client.post("/api/login", json={"username": "stu-m07-a", "secret": _SECRET})
        self.assertEqual(failed.status_code, 401, failed.text)
        self.client.cookies.clear()
        admin = self._login("admin-synth")
        restored = self.client.post(
            "/api/admin/students/" + self.student_a + "/account/status",
            json={"status": "active"},
            headers=self._csrf(admin),
        )
        self.assertEqual(restored.status_code, 200, restored.text)
        reset = self.client.post(
            "/api/admin/students/" + self.student_a + "/account/reset-password",
            json={"secret": _RESET},
            headers=self._csrf(admin),
        )
        self.assertEqual(reset.status_code, 200, reset.text)
        self.assertNotIn(_RESET, reset.text)
        self.assertNotIn(_SECRET, reset.text)
        old = session.get("/api/student/today?subject_id=math")
        self.assertEqual(old.status_code, 401, old.text)
        self.client.cookies.clear()
        rejected = self.client.post("/api/login", json={"username": "stu-m07-a", "secret": _SECRET})
        self.assertEqual(rejected.status_code, 401, rejected.text)
        fresh = self._as_student("stu-m07-a", _RESET)
        self.assertEqual(fresh.get("/api/session").status_code, 200)
        audit = "\n".join(str(row) for row, _total in [self._audits()])
        self.assertNotIn(_SECRET, audit)
        self.assertNotIn(_RESET, audit)
        teacher_token = self._login(ACTOR_TEACHER_ID)
        refused = self.client.post(
            "/api/admin/students/" + self.student_b + "/account/status",
            json={"status": "disabled"},
            headers=self._csrf(teacher_token),
        )
        self.assertEqual(refused.status_code, 403, refused.text)

    def test_student_changes_own_password_and_keeps_only_this_session(self) -> None:
        here = self._as_student("stu-m07-a")
        elsewhere = self._as_student("stu-m07-a")
        token = here.get("/api/session").json()["csrf_token"]
        wrong = here.post("/api/account/password", json={"old_secret": _RESET, "new_secret": _RESET}, headers=self._csrf(token))
        self.assertEqual((wrong.status_code, wrong.json()["code"]), (400, "current_password_wrong"))
        weak = here.post("/api/account/password", json={"old_secret": _SECRET, "new_secret": "short"}, headers=self._csrf(token))
        self.assertEqual((weak.status_code, weak.json()["code"]), (400, "weak_password"))
        changed = here.post("/api/account/password", json={"old_secret": _SECRET, "new_secret": _RESET}, headers=self._csrf(token))
        self.assertEqual(changed.status_code, 200, changed.text)
        self.assertEqual(here.get("/api/session").status_code, 200)
        self.assertEqual(elsewhere.get("/api/session").status_code, 401)
        self.client.cookies.clear()
        old = self.client.post("/api/login", json={"username": "stu-m07-a", "secret": _SECRET})
        self.assertEqual(old.status_code, 401)
        self.assertEqual(self._as_student("stu-m07-a", _RESET).get("/api/session").status_code, 200)
        self.assertEqual(self._as_student("stu-m07-b").get("/api/session").status_code, 200)

    def test_student_session_carries_the_roster_name(self) -> None:
        body = self._as_student("stu-m07-a").get("/api/session").json()
        self.assertIn("student_name", body)
        self.client.cookies.clear()
        self._login(ACTOR_TEACHER_ID)
        self.assertNotIn("student_name", self.client.get("/api/session").json())

    def test_grants_knowledge_mistakes_and_reports_stay_isolated(self) -> None:
        other = self.client.post(
            "/api/admin/teachers",
            json={"username": "other-m07", "secret": _OTHER},
            headers=self._csrf(self.admin),
        )
        self.assertEqual(other.status_code, 200, other.text)
        other_token = self._login("other-m07", _OTHER)
        blocked = self.client.put(
            "/api/practice/students/" + self.student_a + "/portal-grants",
            json={"subject_id": "math", "daily_card_limit": 2},
            headers=self._csrf(other_token),
        )
        self.assertEqual(blocked.status_code, 403, blocked.text)
        admin_card = self.client.post(
            "/api/practice/students/" + self.student_a + "/review-cards",
            json={"subject_id": "math", "card_id": "missing-card"},
            headers=self._csrf(self.admin),
        )
        self.assertEqual(admin_card.status_code, 403, admin_card.text)
        teacher = self._login(ACTOR_TEACHER_ID)
        saved = self.client.put(
            "/api/practice/students/" + self.student_a + "/portal-grants",
            json={
                "subject_id": "math",
                "allow_mistakes": True,
                "allow_mistake_answers": False,
                "allow_mistake_images": False,
                "allow_reports": True,
                "allow_boards": False,
                "daily_card_limit": 2,
                "daily_minutes_target": 15,
            },
            headers=self._csrf(teacher),
        )
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(saved.json()["daily_card_limit"], 2)
        bad_limit = self.client.put(
            "/api/practice/students/" + self.student_a + "/portal-grants",
            json={"subject_id": "math", "daily_card_limit": 0, "daily_minutes_target": 15},
            headers=self._csrf(teacher),
        )
        self.assertEqual(bad_limit.status_code, 400, bad_limit.text)
        self._knowledge()
        for card_id in ("card-raw-m07", "card-draft-m07", "card-private-m07", "card-retired-m07"):
            rejected = self.client.post(
                "/api/practice/students/" + self.student_a + "/review-cards",
                json={"subject_id": "math", "card_id": card_id},
                headers=self._csrf(teacher),
            )
            self.assertEqual(rejected.status_code, 400, card_id + " " + rejected.text)
        self._plant_mistake()
        self._plant_reports()
        share = self._plant_share()
        student = self._as_student("stu-m07-a", _SECRET)
        knowledge = student.get("/api/student/knowledge?subject_id=math")
        self.assertEqual(knowledge.status_code, 200, knowledge.text)
        text = knowledge.text
        self.assertIn("公开知识点", text)
        self.assertIn("公开方法", text)
        self.assertIn("公开定义", text)
        self.assertNotIn("草稿知识点", text)
        self.assertNotIn("草稿方法", text)
        self.assertNotIn("待核标题", text)
        self.assertNotIn("私有步骤正文", text)
        self.assertNotIn("停用标题", text)
        self.assertNotIn(_NOTE, text)
        hidden = student.get("/api/student/mistakes?subject_id=math&student_id=" + self.student_b)
        self.assertEqual(hidden.status_code, 200, hidden.text)
        self.assertNotIn(_ANSWER, hidden.text)
        self.assertNotIn(_IMAGE, hidden.text)
        self.assertNotIn("内部观察", hidden.text)
        self.assertNotIn(self.student_b, hidden.text)
        opened = self.client.put(
            "/api/practice/students/" + self.student_a + "/portal-grants",
            json={
                "subject_id": "math",
                "allow_mistakes": True,
                "allow_mistake_answers": True,
                "allow_mistake_images": True,
                "allow_reports": True,
                "daily_card_limit": 2,
                "daily_minutes_target": 15,
            },
            headers=self._csrf(teacher),
        )
        self.assertEqual(opened.status_code, 200, opened.text)
        shown = student.get("/api/student/mistakes?subject_id=math")
        self.assertIn(_ANSWER, shown.text)
        photos = {row["mistake_id"]: row.get("image_file_id") for row in shown.json()["mistakes"]}
        self.assertEqual((photos["mis-m07-correct"], photos["mis-m07-verify"]), (_IMAGE, None))
        self.assertNotIn("内部观察", shown.text)
        by_id = {row["mistake_id"]: row for row in shown.json()["mistakes"]}
        self.assertEqual(by_id["mis-m07-correct"]["options"], ["A. 3", "B. 5"])
        self._check_own_photo(student)
        shown_ids = [row["mistake_id"] for row in shown.json()["mistakes"]]
        self.assertIn("mis-m07-correct", shown_ids)
        self.assertNotIn("mis-m07-void", shown_ids)
        closed = self.client.put(
            "/api/practice/students/" + self.student_a + "/portal-grants",
            json={"subject_id": "math", "allow_mistakes": False, "allow_reports": True, "daily_card_limit": 2},
            headers=self._csrf(teacher),
        )
        self.assertEqual(closed.status_code, 200, closed.text)
        shut = student.get("/api/student/mistakes?subject_id=math")
        self.assertEqual(shut.json()["open"], False)
        self.assertEqual(shut.json()["mistakes"], [])
        self.assertNotIn(_ANSWER, shut.text)
        self.assertEqual(student.get("/api/student/mistakes/mis-m07-correct/image").status_code, 404)
        reports = student.get("/api/student/reports?subject_id=math")
        self.assertEqual(reports.status_code, 200, reports.text)
        self.assertIn("多复习", reports.text)
        self.assertIn("子项可见", reports.text)
        self.assertNotIn("内部评语不可见", reports.text)
        self.assertNotIn("列表内笔记不可见", reports.text)
        self.assertNotIn("列表内观察不可见", reports.text)
        self.assertNotIn("嵌套笔记不可见", reports.text)
        self.assertNotIn("teacher_note", reports.text)
        self.assertNotIn("internal_observation", reports.text)
        self.assertEqual(len(reports.json()["reports"]), 1)
        publication_id = reports.json()["reports"][0]["publication_id"]
        pdf = student.get("/api/student/reports/" + publication_id + "/pdf")
        self.assertEqual(pdf.status_code, 200, pdf.text)
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        self.assertEqual(student.get("/api/student/reports/" + self.paused_id + "/pdf").status_code, 404)
        self.assertEqual(student.get("/api/student/reports/" + self.other_id + "/pdf").status_code, 404)
        other_student = self._as_student("stu-m07-b")
        foreign = other_student.get("/api/student/reports?subject_id=math")
        self.assertEqual([row["publication_id"] for row in foreign.json()["reports"]], [self.other_id])
        self.assertNotIn(publication_id, foreign.text)
        self.assertEqual(other_student.get("/api/student/reports/" + publication_id + "/pdf").status_code, 404)
        kept = self.app.state.loop.parent_shares.find_id(share.share_id)
        self.assertEqual(kept.token_hash, share.token_hash)
        self.assertIsNone(kept.revoked_at)
        self.assertEqual(kept.view_count, 0)

    def test_review_schedule_is_idempotent_and_does_not_write_mastery(self) -> None:
        teacher = self._login(ACTOR_TEACHER_ID)
        self.client.put(
            "/api/practice/students/" + self.student_a + "/portal-grants",
            json={"subject_id": "math", "daily_card_limit": 2, "daily_minutes_target": 12},
            headers=self._csrf(teacher),
        )
        self._paper()
        self._plant_mistake()
        mastery = self._mastery()
        cards = [self._activate(teacher, "ladder"), self._activate(teacher, "skip"), self._activate(teacher, "extra-1"), self._activate(teacher, "extra-2"), self._activate(teacher, "extra-3")]
        student = self._as_student("stu-m07-a")
        today = student.get("/api/student/today?subject_id=math")
        self.assertEqual(today.status_code, 200, today.text)
        body = today.json()
        self.assertEqual(body["assigned_task_count"], 1)
        self.assertEqual(body["pending_correction_count"], 1)
        self.assertEqual(body["pending_verification_count"], 1)
        self.assertEqual(len(body["cards"]), 2)
        self.assertEqual(body["due_total"], 5)
        self.assertEqual(body["remaining_count"], 3)
        self.assertEqual(body["estimated_minutes"], 12)
        shown = {row["record_id"] for row in body["cards"]}
        self.assertEqual(len(shown), 2)
        self.assertTrue(shown.issubset({row["record_id"] for row in cards}))
        ladder = cards[0]["record_id"]
        expected = [
            ("forgot", 0, 2, "active"),
            ("hard", 0, 3, "active"),
            ("remembered", 1, 4, "active"),
            ("easy", 3, 5, "active"),
            ("easy", 14, 6, "active"),
            ("easy", 120, 7, "stable"),
        ]
        revision = 1
        for index, (rating, interval, next_revision, state) in enumerate(expected):
            sent = student.post(
                "/api/student/review-cards/" + ladder + "/feedback",
                json={"rating": rating, "operation_key": "step-" + str(index), "expected_revision": revision},
            )
            self.assertEqual(sent.status_code, 200, sent.text)
            got = sent.json()
            self.assertEqual(got["interval_days"], interval)
            self.assertEqual(got["revision"], next_revision)
            self.assertEqual(got["state"], state)
            self.assertIs(got["idempotent"], False)
            revision = next_revision
        again = student.post(
            "/api/student/review-cards/" + ladder + "/feedback",
            json={"rating": "easy", "operation_key": "step-5", "expected_revision": 1},
        )
        self.assertEqual(again.status_code, 200, again.text)
        self.assertIs(again.json()["idempotent"], True)
        self.assertEqual(again.json()["revision"], 7)
        self.assertEqual(len(self.app.state.loop.student_portal.events_for(ladder)), 6)
        clash = student.post(
            "/api/student/review-cards/" + ladder + "/feedback",
            json={"rating": "forgot", "operation_key": "step-new", "expected_revision": 1},
        )
        self.assertEqual(clash.status_code, 409, clash.text)
        self.assertEqual(clash.json()["code"], "conflict")
        self.assertEqual(clash.json()["revision"], 7)
        later = student.get("/api/student/today?subject_id=math")
        self.assertNotIn(ladder, {row["record_id"] for row in later.json()["cards"]})
        listed = student.get("/api/student/review-cards?subject_id=math")
        stable = next(row for row in listed.json()["cards"] if row["record_id"] == ladder)
        self.assertEqual(stable["state"], "stable")
        skip_id = cards[1]["record_id"]
        before = self.app.state.loop.student_portal.card(skip_id)
        skipped = student.post(
            "/api/student/review-cards/" + skip_id + "/feedback",
            json={"rating": "skip", "operation_key": "skip-1", "expected_revision": 1},
        )
        self.assertEqual(skipped.status_code, 200, skipped.text)
        self.assertEqual(skipped.json()["interval_days"], 0)
        self.assertEqual(skipped.json()["state"], "active")
        after = self.app.state.loop.student_portal.card(skip_id)
        self.assertEqual(after.interval_days, before.interval_days)
        self.assertGreater(after.due_at, before.due_at)
        repeated = student.post(
            "/api/student/review-cards/" + skip_id + "/feedback",
            json={"rating": "forgot", "operation_key": "skip-1", "expected_revision": 2},
        )
        self.assertIs(repeated.json()["idempotent"], True)
        self.assertEqual(repeated.json()["interval_days"], 0)
        self.assertEqual(len(self.app.state.loop.student_portal.events_for(skip_id)), 1)
        other = self._as_student("stu-m07-b")
        missing = other.post(
            "/api/student/review-cards/" + ladder + "/feedback",
            json={"rating": "forgot", "operation_key": "steal", "expected_revision": 7},
        )
        self.assertEqual(missing.status_code, 404, missing.text)
        kept = self.app.state.loop.mastery.rows_of(self.student_a, "math")
        self.assertEqual(kept, (mastery,))
        mistake = self.app.state.loop.mistakes.get("mis-m07-correct")
        self.assertEqual(mistake.lifecycle_status, "pending_correction")
        verified = self.app.state.loop.mistakes.get("mis-m07-verify")
        self.assertEqual(verified.lifecycle_status, "pending_verification")
        untouched = [row for row in cards if row["record_id"] not in shown and row["record_id"] != skip_id]
        for row in untouched:
            stored = self.app.state.loop.student_portal.card(row["record_id"])
            self.assertEqual(stored.state, "active")
            self.assertEqual(stored.interval_days, 0)
            self.assertEqual(stored.revision, 1)

    def _login(self, username: str, secret: str = SYNTH_SECRET) -> str:
        self.client.cookies.clear()
        response = self.client.post("/api/login", json={"username": username, "secret": secret})
        self.assertEqual(response.status_code, 200, response.text)
        return str(response.json()["csrf_token"])

    def _as_student(self, username: str, secret: str = _SECRET) -> TestClient:
        client = TestClient(self.app)
        client.__enter__()
        self.addCleanup(lambda: client.__exit__(None, None, None))
        response = client.post("/api/login", json={"username": username, "secret": secret})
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

    def _grant_teacher(self, student_id: str) -> None:
        granted = self.client.post(
            "/api/admin/grants",
            json={"teacher_id": ACTOR_TEACHER_ID, "student_id": student_id, "subject_id": "math"},
            headers=self._csrf(self.admin),
        )
        self.assertEqual(granted.status_code, 200, granted.text)

    def _issue(self, student_id: str, secret: str) -> None:
        issued = self.client.post(
            "/api/admin/students/" + student_id + "/account",
            json={"secret": secret},
            headers=self._csrf(self.admin),
        )
        self.assertEqual(issued.status_code, 200, issued.text)
        self.assertEqual(issued.json()["student_id"], student_id)
        self.assertEqual(issued.json()["role"], "student")
        self.assertNotIn(secret, issued.text)

    def _knowledge(self) -> None:
        bank = self.app.state.loop.knowledge_bank
        points = self.app.state.loop.knowledge_points
        points.save(KnowledgePoint("kp-ok-m07", "math", "公开知识点", "章", status="approved"))
        points.save(KnowledgePoint("kp-draft-m07", "math", "草稿知识点", "章", status="draft"))
        bank.create_method(Method("md-ok-m07", "math", "公开方法", "approved"), "admin")
        bank.create_method(Method("md-draft-m07", "math", "草稿方法", "draft"), "admin")
        self._card(bank, "card-ok-m07", "公开卡", "org_standard", "manual", (("定义", "公开定义"), ("教师笔记", _NOTE)))
        bank.create_card(
            "admin",
            "admin-synth",
            KnowledgeCard("card-raw-m07", "concept", "math", "未送审草稿", "org_standard"),
            (("定义", "草稿正文不可见"),),
        )
        self._card(bank, "card-draft-m07", "待核标题", "org_standard", "ocr", (("识别", "草稿正文"),))
        bank.create_card(
            "teacher",
            ACTOR_TEACHER_ID,
            KnowledgeCard("card-private-m07", "method", "math", "私有卡", "teacher_private"),
            (("步骤", "私有步骤正文"),),
        )
        retired, version = self._card(bank, "card-retired-m07", "停用标题", "org_standard", "manual", (("定义", "停用正文"),))
        bank.retire_card("admin", "admin-synth", retired.card_id)
        self.assertGreater(version.version_no, 0)

    def _card(self, bank: object, card_id: str, title: str, scope: str, origin: str, sections: tuple[tuple[str, str], ...]) -> tuple[object, object]:
        stored, version = bank.create_card(  # type: ignore[attr-defined]
            "admin",
            "admin-synth",
            KnowledgeCard(card_id, "concept", "math", title, scope, origin=origin),
            sections,
        )
        if origin == "manual":
            stored, version = bank.approve_version("admin", "admin-synth", card_id, version.version_no)  # type: ignore[attr-defined]
        return stored, version

    def _activate(self, teacher: str, suffix: str) -> dict[str, object]:
        card_id = "card-act-" + suffix
        self._card(
            self.app.state.loop.knowledge_bank,
            card_id,
            "激活" + suffix,
            "org_standard",
            "manual",
            (("定义", "正文" + suffix),),
        )
        created = self.client.post(
            "/api/practice/students/" + self.student_a + "/review-cards",
            json={"subject_id": "math", "card_id": card_id, "source_kind": "teacher_task"},
            headers=self._csrf(teacher),
        )
        self.assertEqual(created.status_code, 200, created.text)
        rejected = self.client.post(
            "/api/practice/students/" + self.student_a + "/review-cards",
            json={"subject_id": "math", "card_id": "card-draft-m07"},
            headers=self._csrf(teacher),
        )
        if suffix == "ladder":
            self.assertEqual(rejected.status_code, 400, rejected.text)
            private = self.client.post(
                "/api/practice/students/" + self.student_a + "/review-cards",
                json={"subject_id": "math", "card_id": "card-private-m07"},
                headers=self._csrf(teacher),
            )
            self.assertEqual(private.status_code, 400, private.text)
        return created.json()

    def _check_own_photo(self, student: TestClient) -> None:
        photo = b"\xff\xd8\xff\xe0" + b"0" * 32
        self.app.state.loop.files.store_bytes(_IMAGE, photo)
        own = student.get("/api/student/mistakes/mis-m07-correct/image")
        self.assertEqual((own.status_code, own.headers["content-type"], own.content), (200, "image/jpeg", photo))
        for hidden in ("mis-m07-other", "mis-m07-void", "mis-m07-verify", "mis-none"):
            refused = student.get("/api/student/mistakes/" + hidden + "/image")
            self.assertEqual((refused.status_code, refused.json()["code"]), (404, "not_found"), hidden)

    def _plant_mistake(self) -> None:
        self.app.state.loop.approvals.put(ApprovalSnapshot(
            question_version_id="q-m07",
            answer_version_id="a-m07",
            asset_ids=(),
            layout_template_id="",
            question_approved=True,
            answer_approved=True,
            retired=False,
            subject_id="math",
            stem="题干",
            answer_text=_ANSWER,
            options=("A. 3", "B. 5"),
        ))
        self.app.state.loop.practice.add_paper(_paper("paper-m07-issued", self.student_a, "已发放"))
        # The first question sits on page 2, so a photo of page 1 is the wrong evidence.
        self.app.state.loop.items.set_items("paper-m07-issued", tuple(
            PracticeItem(
                paper_id="paper-m07-issued", order_no=order_no, question_version_id="q-m07", answer_version_id="a-m07",
                stem_text="题干", answer_text=_ANSWER, page_no=page_no,
            )
            for order_no, page_no in ((1, 2), (2, 3))
        ))
        self.app.state.loop.intake.place(IntakePage(
            intake_id="in-m07",
            paper_id="paper-m07-issued",
            page_no=2,
            file_id=_IMAGE,
            checksum="sum",
            uploaded_by=ACTOR_TEACHER_ID,
            uploaded_at="2026-12-17T00:00:00Z",
            located_by=ACTOR_TEACHER_ID,
        ), replace=True)
        self.app.state.loop.mistakes.commit(_mistake("mis-m07-correct", self.student_a, "pending_correction"), None, insert=True)
        self.app.state.loop.mistakes.commit(_mistake("mis-m07-verify", self.student_a, "pending_verification"), None, insert=True)
        self.app.state.loop.mistakes.commit(_mistake("mis-m07-other", self.student_b, "pending_correction"), None, insert=True)
        self.app.state.loop.mistakes.commit(_mistake("mis-m07-void", self.student_a, "invalidated"), None, insert=True)

    def _paper(self) -> None:
        if self.app.state.loop.practice.list_papers_for_students([self.student_a]):
            return
        self.app.state.loop.practice.add_paper(_paper("paper-m07-issued", self.student_a, "已发放"))
        self.app.state.loop.practice.add_paper(_paper("paper-m07-wait", self.student_a, "待渲染"))

    def _plant_reports(self) -> None:
        now = datetime.now(timezone.utc)
        published = self.app.state.loop.editions.publish_next(_edition("rpub-m07-live", self.student_a, "2026-12", now))
        paused = self.app.state.loop.editions.publish_next(_edition("rpub-m07-pause", self.student_a, "2026-11", now))
        self.app.state.loop.editions.pause(paused.publication_id, "复核", now)
        other = self.app.state.loop.editions.publish_next(_edition("rpub-m07-other", self.student_b, "2026-12", now))
        self.paused_id = paused.publication_id
        self.other_id = other.publication_id
        self.assertEqual(published.status, "published")

    def _plant_share(self) -> ParentShare:
        now = datetime.now(timezone.utc)
        share = ParentShare(
            share_id="share-m07",
            token_hash="token-hash-m07",
            passcode_hash="pc",
            student_id=self.student_a,
            subject_id="math",
            scope="report",
            term_key="2026-12",
            include_name=False,
            created_by="admin-synth",
            created_at=now,
            expires_at=now + timedelta(days=7),
            revoked_at=None,
            failed_attempts=0,
            locked_until=None,
            last_viewed_at=None,
            view_count=0,
        )
        self.app.state.loop.parent_shares.save(share)
        return share

    def _mastery(self) -> MasteryRecord:
        now = datetime.now(timezone.utc)
        row = MasteryRecord(
            record_id="mas-m07",
            student_id=self.student_a,
            subject_id="math",
            target_kind="point",
            target_id="kp-ok-m07",
            suggested_level="L2",
            confirmed_level="L2",
            evidence_count=2,
            verified_count=1,
            evidence_digest="same",
            teacher_note="内部",
            confirmed_by=ACTOR_TEACHER_ID,
            confirmed_at=now,
            updated_at=now,
        )
        self.app.state.loop.mastery.save_many((row,))
        return row

    def _audits(self) -> tuple[tuple[object, ...], int]:
        return self.app.state.loop.identity.audits.list_rows(
            limit=500,
            offset=0,
            action="",
            actor_user_id="",
            since=None,
            until=None,
        )


def _paper(paper_id: str, student_id: str, status: str) -> Paper:
    return Paper(
        paper_id=paper_id,
        teacher_id=ACTOR_TEACHER_ID,
        student_id=student_id,
        subject_id="math",
        question_version_id="q-m07",
        answer_version_id="a-m07",
        asset_ids=(),
        layout_template_id="",
        review_version_id="rev-m07",
        file_id=None,
        status=status,
    )


def _mistake(mistake_id: str, student_id: str, status: str) -> MistakeRecord:
    return MistakeRecord(
        mistake_id=mistake_id,
        student_id=student_id,
        subject_id="math",
        source_paper_id="paper-m07-issued",
        source_order_no=1 if status == "pending_correction" else 2,
        source_question_version_id="q-m07",
        source_decision_id="dec-" + mistake_id,
        first_verdict="incorrect",
        lifecycle_status=status,
        teacher_analysis="内部观察",
    )


def _edition(publication_id: str, student_id: str, period_key: str, now: datetime) -> ReportEdition:
    return ReportEdition(
        publication_id=publication_id,
        student_id=student_id,
        subject_id="math",
        period_kind="monthly",
        period_key=period_key,
        edition_no=0,
        status="published",
        supersedes_publication_id="",
        evidence_digest="digest-" + publication_id,
        metrics_version="2026.12.13",
        snapshot={
            "family_advice": "多复习",
            "teacher_note": "内部评语不可见",
            "summary": {"confirmed_items": 1, "full_correct_rate": 1},
            "highlights": [
                {
                    "title": "公开要点",
                    "teacher_note": "列表内笔记不可见",
                    "internal_observation": "列表内观察不可见",
                    "children": [
                        {"label": "子项可见", "teacher_note": "嵌套笔记不可见"},
                    ],
                }
            ],
            "published_at": now.isoformat(),
        },
        pause_reason="",
        published_by="admin-synth",
        published_at=now,
        paused_at=None,
    )
