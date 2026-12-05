"""Batch B10: text draft red line and the parent share portal."""

from __future__ import annotations

import json
import os
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from unittest import mock

from fastapi.testclient import TestClient

from backend.bootstrap.http_app import create_app
from backend.practice.application.report_draft import teaching_packet
from backend.practice.domain.parent_share import hash_token, passcode_matches

ADMIN_USER = "admin"
ADMIN_SECRET = "admin-pass1"
ADMIN_NEXT = "admin-pass2"
NAME = "合成丁名"
EXTERNAL = "ext-b10-d"
_GUIDE = "请机构管理员在『设置 → 机构共享 AI 接口』中启用并配置『学情分析与报告文本』槽位"


class DraftPacketTest(unittest.TestCase):
    def test_packet_keeps_teaching_facts_only(self) -> None:
        packet = teaching_packet(
            {
                "student": {
                    "student_id": "stu-secret",
                    "external_id": "ext-secret",
                    "name": NAME,
                    "grade": "七年级",
                    "class_name": "1班",
                },
                "subject_id": "math",
                "scope": "term",
                "term_key": "2026-fall",
                "summary": {"confirmed_items": 4, "avg_paper_rate": 80.0, "delta": 3.0},
                "trajectory": [{"id": "paper-secret", "title": "纸卷", "date": "2026-10-01", "pct_score": 80.0}],
                "abilities": {"dimensions": [{"key": "concept", "label": "概念基础", "score": 70}]},
                "review": {"strengths": "老师评语独有句" + NAME},
                "auto_summary": {"strengths": "系统摘要不应进模型"},
                "weak_points": [{"point_id": "kp-secret", "name": "二次函数"}],
                "prerequisites": [
                    {
                        "point_id": "kp-secret",
                        "prerequisite_id": "kp-prior",
                        "prerequisite_name": "因式分解",
                        "mastery": 40,
                        "wrong_question_ids": ["q-secret"],
                    }
                ],
            }
        )
        blob = json.dumps(packet, ensure_ascii=False)
        for banned in (NAME, "ext-secret", "stu-secret", "1班", "老师评语独有句", "paper-secret", "kp-secret", "q-secret", "系统摘要不应进模型"):
            self.assertNotIn(banned, blob)
        self.assertIn("七年级上", blob)
        self.assertIn("数学", blob)
        self.assertIn("二次函数", blob)
        self.assertIn("因式分解", blob)
        self.assertEqual(packet["type_rates"][0]["score"], 70)


class B10HttpTest(unittest.TestCase):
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
                "K12_CONFIG_KEY": "",
            },
            clear=False,
        )
        self._env.start()
        self.app = create_app(seed=True)
        self.seen: dict[str, object] = {}

        def fake(channel: dict[str, object], messages: list[dict[str, str]]) -> str:
            self.seen["key"] = channel.get("api_key")
            self.seen["messages"] = messages
            return json.dumps(
                {
                    "strengths": "模型优势",
                    "weaknesses": "模型薄弱",
                    "suggestions": "模型建议",
                    "suggested_abilities": {"concept": 66},
                },
                ensure_ascii=False,
            )

        self.app.state.draft_complete = fake

    def tearDown(self) -> None:
        self._env.stop()

    def test_mock_draft_does_not_save_a_review_and_blocks_cross_subject(self) -> None:
        with TestClient(self.app) as client:
            token = _login_admin(client)
            created = client.post("/api/students", json=_student(NAME, EXTERNAL), headers=_csrf(token))
            self.assertEqual(created.status_code, 200, created.text)
            student_id = str(created.json()["student_id"])
            teacher = client.post(
                "/api/admin/teachers",
                json={"username": "cross-b10", "secret": "Schoolpass1"},
                headers=_csrf(token),
            )
            self.assertEqual(teacher.status_code, 200, teacher.text)
            teacher_id = str(teacher.json()["user_id"])
            client.put(
                "/api/admin/teachers/" + teacher_id + "/permissions",
                json={"student_roster_scope": "none", "can_view_all_subjects": True},
                headers=_csrf(token),
            )
            own = client.post(
                "/api/admin/teachers",
                json={"username": "grant-b10", "secret": "Schoolpass1"},
                headers=_csrf(token),
            )
            own_id = str(own.json()["user_id"])
            client.post(
                "/api/admin/grants",
                json={"teacher_id": own_id, "student_id": student_id, "subject_id": "math"},
                headers=_csrf(token),
            )
            cross = _login(client, "cross-b10", "Schoolpass1")
            denied = client.post(
                "/api/practice/students/" + student_id + "/report/ai-draft",
                json={"subject_id": "math", "scope": "term", "term_key": "2026-fall"},
                headers=_csrf(cross),
            )
            allowed = _login(client, "grant-b10", "Schoolpass1")
            drafted = client.post(
                "/api/practice/students/" + student_id + "/report/ai-draft",
                json={"subject_id": "math", "scope": "term", "term_key": "2026-fall"},
                headers=_csrf(allowed),
            )
            review = client.app.state.loop.reports.review_of(student_id, "math", "2026-fall")
            rows = [row for row in client.app.state.loop.identity.audits.rows if row.action == "report_ai_draft_generated"]
        self.assertEqual(denied.status_code, 403, denied.text)
        self.assertEqual(drafted.status_code, 200, drafted.text)
        self.assertEqual(drafted.json()["source"], "mock")
        self.assertNotIn("messages", self.seen)
        self.assertIsNone(review)
        self.assertEqual(len(rows), 1)
        self.assertNotIn(NAME, rows[0].detail_json)
        self.assertNotIn(EXTERNAL, rows[0].detail_json)
        self.assertNotIn("api_key", rows[0].detail_json)
        self.assertNotIn(student_id, rows[0].detail_json)

    def test_ready_slot_sends_no_identity_and_both_key_modes_resolve(self) -> None:
        os.environ["K12_AI_PROVIDER"] = "volcengine"
        os.environ["K12_CONFIG_KEY"] = _config_key()
        with TestClient(self.app) as client:
            token = _login_admin(client)
            created = client.post("/api/students", json=_student(NAME, EXTERNAL), headers=_csrf(token))
            student_id = str(created.json()["student_id"])
            client.put(
                "/api/practice/students/" + student_id + "/report-review",
                json={
                    "subject_id": "math",
                    "teacher_rating": 80,
                    "ability_scores": {},
                    "strengths": "老师评语独有句",
                    "weaknesses": "",
                    "suggestions": "",
                    "term_key": "2026-fall",
                },
                headers=_csrf(token),
            )
            vision = client.put(
                "/api/admin/ai/slots/vision_grading",
                json=_slot("vision-key-b10"),
                headers=_csrf(token),
            )
            shared = client.put(
                "/api/admin/ai/slots/text_analysis",
                json={**_slot(""), "key_mode": "inherit_primary"},
                headers=_csrf(token),
            )
            drafted = client.post(
                "/api/practice/students/" + student_id + "/report/ai-draft",
                json={"subject_id": "math", "scope": "term", "term_key": "2026-fall"},
                headers=_csrf(token),
            )
            inherited_key = self.seen.get("key")
            own = client.put(
                "/api/admin/ai/slots/text_analysis",
                json={**_slot("text-key-b10"), "key_mode": "independent"},
                headers=_csrf(token),
            )
            second = client.post(
                "/api/practice/students/" + student_id + "/report/ai-draft",
                json={"subject_id": "math", "scope": "term", "term_key": "2026-fall"},
                headers=_csrf(token),
            )
            independent_key = self.seen.get("key")
            messages = json.dumps(self.seen.get("messages"), ensure_ascii=False)
        self.assertEqual(vision.status_code, 200, vision.text)
        self.assertEqual(shared.status_code, 200, shared.text)
        self.assertEqual(drafted.status_code, 200, drafted.text)
        self.assertEqual(drafted.json()["source"], "model")
        self.assertEqual(inherited_key, "vision-key-b10")
        self.assertEqual(own.status_code, 200, own.text)
        self.assertEqual(second.status_code, 200, second.text)
        self.assertEqual(independent_key, "text-key-b10")
        self.assertNotIn(NAME, messages)
        self.assertNotIn(EXTERNAL, messages)
        self.assertNotIn(student_id, messages)
        self.assertNotIn("老师评语独有句", messages)
        self.assertNotIn("vision-key-b10", messages)
        self.assertNotIn("text-key-b10", messages)

    def test_share_hashes_lock_revoke_expiry_and_hides_the_name(self) -> None:
        with TestClient(self.app) as client:
            token = _login_admin(client)
            created = client.post("/api/students", json=_student(NAME, EXTERNAL), headers=_csrf(token))
            student_id = str(created.json()["student_id"])
            client.put(
                "/api/practice/students/" + student_id + "/report-review",
                json={
                    "subject_id": "math",
                    "teacher_rating": 70,
                    "ability_scores": {"concept": 81},
                    "strengths": "老师已保存评语甲",
                    "weaknesses": "",
                    "suggestions": "老师已保存建议甲",
                    "term_key": "2026-fall",
                },
                headers=_csrf(token),
            )
            made = client.post(
                "/api/practice/students/" + student_id + "/report/shares",
                json={"subject_id": "math", "scope": "term", "term_key": "2026-fall", "expires_days": 7},
                headers=_csrf(token),
            )
            self.assertEqual(made.status_code, 200, made.text)
            body = made.json()
            share_token = str(body["share_url"]).removeprefix("/share/")
            code = str(body["passcode"])
            listed = client.get(
                "/api/practice/students/" + student_id + "/report/shares?subject_id=math"
            )
            row = client.app.state.loop.parent_shares.find_id(body["share_id"])
            created_rows = [item for item in client.app.state.loop.identity.audits.rows if item.action == "parent_share_created"]
        self.assertEqual(len(code), 4)
        self.assertTrue(code.isdigit())
        self.assertEqual(row.token_hash, hash_token(share_token))
        self.assertNotEqual(row.token_hash, share_token)
        self.assertTrue(passcode_matches(row.passcode_hash, code))
        self.assertNotEqual(row.passcode_hash, code)
        self.assertNotIn(share_token, listed.text)
        self.assertNotIn('"' + code + '"', listed.text)
        self.assertEqual(listed.json()["shares"][0]["status"], "有效")
        self.assertNotIn(NAME, created_rows[0].detail_json)
        self.assertNotIn(EXTERNAL, created_rows[0].detail_json)
        self.assertNotIn(code, created_rows[0].detail_json)
        self.assertNotIn("include_name", created_rows[0].detail_json)

        with TestClient(self.app) as public:
            meta = public.get("/api/public/shares/" + share_token + "/meta")
            wrong = "0000" if code != "0000" else "0001"
            for _ in range(4):
                failed = public.post("/api/public/shares/" + share_token + "/unlock", json={"passcode": wrong})
                self.assertEqual(failed.status_code, 400, failed.text)
                self.assertEqual(failed.json()["code"], "passcode_rejected")
            locked = public.post("/api/public/shares/" + share_token + "/unlock", json={"passcode": wrong})
            still = public.post("/api/public/shares/" + share_token + "/unlock", json={"passcode": code})
            self.assertEqual(meta.status_code, 200, meta.text)
            self.assertEqual(meta.json()["status"], "valid")
            self.assertNotIn(NAME, meta.text)
            self.assertNotIn(student_id, meta.text)
            self.assertEqual(locked.status_code, 429, locked.text)
            self.assertEqual(locked.json()["code"], "share_locked")
            self.assertEqual(still.status_code, 429, still.text)
            stored = self.app.state.loop.parent_shares.find_id(body["share_id"])
            self.app.state.loop.parent_shares.save(
                replace(stored, locked_until=datetime.now(timezone.utc) - timedelta(seconds=5))
            )
            opened = public.post("/api/public/shares/" + share_token + "/unlock", json={"passcode": code})
        self.assertEqual(opened.status_code, 200, opened.text)
        self.assertIn("老师已保存评语甲", opened.text)
        self.assertNotIn(NAME, opened.text)
        self.assertIn(EXTERNAL, opened.text)
        self.assertNotIn(student_id, opened.text)
        self.assertNotIn("未确认", opened.text)
        self.assertNotIn("suggested_abilities", opened.text)
        self.assertNotIn("auto_summary", opened.text)

        with TestClient(self.app) as client:
            token = _login(client, ADMIN_USER, ADMIN_NEXT)
            named = client.post(
                "/api/practice/students/" + student_id + "/report/shares",
                json={
                    "subject_id": "math",
                    "scope": "term",
                    "term_key": "2026-fall",
                    "expires_days": 30,
                    "include_name": True,
                },
                headers=_csrf(token),
            )
            named_body = named.json()
            named_token = str(named_body["share_url"]).removeprefix("/share/")
            revoked = client.post("/api/practice/shares/" + body["share_id"] + "/revoke", headers=_csrf(token))
            again = client.post("/api/practice/shares/" + body["share_id"] + "/revoke", headers=_csrf(token))
            audits = [item for item in client.app.state.loop.identity.audits.rows if item.action == "parent_share_revoked"]
            named_audits = [item for item in client.app.state.loop.identity.audits.rows if item.action == "parent_share_created" and "include_name" in item.detail_json]
        with TestClient(self.app) as public:
            gone = public.post("/api/public/shares/" + share_token + "/unlock", json={"passcode": code})
            shown = public.post(
                "/api/public/shares/" + named_token + "/unlock",
                json={"passcode": named_body["passcode"]},
            )
            self.app.state.loop.parent_shares.save(
                replace(
                    self.app.state.loop.parent_shares.find_id(named_body["share_id"]),
                    expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
                )
            )
            expired = public.post(
                "/api/public/shares/" + named_token + "/unlock",
                json={"passcode": named_body["passcode"]},
            )
            expired_meta = public.get("/api/public/shares/" + named_token + "/meta")
        self.assertEqual(revoked.status_code, 200, revoked.text)
        self.assertEqual(again.status_code, 200, again.text)
        self.assertEqual(len(audits), 1)
        self.assertNotIn(NAME, audits[0].detail_json)
        self.assertEqual(gone.status_code, 410, gone.text)
        self.assertEqual(gone.json()["code"], "share_unavailable")
        self.assertEqual(shown.status_code, 200, shown.text)
        self.assertIn(NAME, shown.text)
        self.assertEqual(len(named_audits), 1)
        self.assertNotIn(NAME, named_audits[0].detail_json)
        self.assertEqual(expired.status_code, 410, expired.text)
        self.assertEqual(expired_meta.json()["status"], "expired")
        self.assertNotIn(NAME, expired_meta.text)


class ProductionSlotTest(unittest.TestCase):
    def setUp(self) -> None:
        self._env = mock.patch.dict(
            os.environ,
            {
                "K12_BOOTSTRAP_ADMIN_USERNAME": ADMIN_USER,
                "K12_BOOTSTRAP_ADMIN_PASSWORD": ADMIN_SECRET,
                "K12_LOG_FILE": "0",
                "K12_PG_DSN": "",
                "K12_ENV": "production",
                "K12_AI_PROVIDER": "",
                "K12_CORS_ORIGINS": "http://127.0.0.1:5173",
            },
            clear=False,
        )
        self._env.start()
        self.app = create_app(seed=True)

    def tearDown(self) -> None:
        self._env.stop()

    def test_production_without_a_text_slot_is_409(self) -> None:
        called = {"n": 0}

        def fake(channel: dict[str, object], messages: list[dict[str, str]]) -> str:
            called["n"] += 1
            return "{}"

        self.app.state.draft_complete = fake
        with TestClient(self.app) as client:
            token = _login_admin(client)
            created = client.post("/api/students", json=_student(NAME, "ext-b10-prod"), headers=_csrf(token))
            student_id = str(created.json()["student_id"])
            drafted = client.post(
                "/api/practice/students/" + student_id + "/report/ai-draft",
                json={"subject_id": "math", "scope": "all", "term_key": ""},
                headers=_csrf(token),
            )
        self.assertEqual(drafted.status_code, 409, drafted.text)
        self.assertEqual(drafted.json()["code"], "text_slot_unconfigured")
        self.assertEqual(drafted.json()["message"], _GUIDE)
        self.assertEqual(called["n"], 0)


class TextCompleteFlagsTest(unittest.TestCase):
    def test_production_loopback_slot_is_rejected(self) -> None:
        from types import SimpleNamespace

        from backend.ai.application.text_channel import choose_text_channel

        resolved = SimpleNamespace(
            provider="openai_compatible",
            base_url="http://127.0.0.1:9/v1",
            model_name="slot-model",
            api_key="slot-secret",
            timeout_sec=30,
        )
        with mock.patch("backend.ai.application.text_channel.resolve", return_value=resolved):
            channel = choose_text_channel(object(), object(), env="production", provider="volcengine")
        self.assertEqual(channel["mode"], "rejected")
        self.assertNotIn("api_key", channel)

    def test_completion_does_not_follow_redirects(self) -> None:
        from backend.ai.adapters.text_complete import post_completion

        with mock.patch("backend.ai.adapters.text_complete.httpx.post") as post:
            response = mock.Mock(status_code=200, is_redirect=False)
            response.json.return_value = {"choices": [{"message": {"content": "{\"strengths\":\"a\"}"}}]}
            post.return_value = response
            text = post_completion("https://example.com/v1", "demo", "key", 5, [{"role": "user", "content": "{}"}])
        self.assertIn("strengths", text)
        self.assertIs(post.call_args.kwargs["follow_redirects"], False)
        self.assertIs(post.call_args.kwargs["trust_env"], False)


def _config_key() -> str:
    import base64

    return base64.b64encode(b"k" * 32).decode("ascii")


def _slot(api_key: str) -> dict[str, object]:
    return {
        "enabled": True,
        "provider": "openai_compatible",
        "base_url": "http://127.0.0.1:9/v1",
        "model_name": "slot-model",
        "key_mode": "independent",
        "timeout_sec": 30,
        "confidence_threshold": None,
        "api_key": api_key,
    }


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


def _student(name: str, external_id: str) -> dict[str, object]:
    return {
        "external_id": external_id,
        "name": name,
        "class_name": "1班",
        "subject_ids": ["math"],
        "grade_code": 7,
        "auto_promote": True,
    }
