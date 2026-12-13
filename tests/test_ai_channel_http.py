"""AI status and the admin probe. The key never appears in a response."""

from __future__ import annotations

import json
import os
import unittest
from unittest import mock

from fastapi.testclient import TestClient

# The module builds its default app at import. Keep that import off a process DSN.
_PROCESS_DSN = os.environ.get("K12_PG_DSN")
os.environ["K12_PG_DSN"] = ""
try:
    from backend.ai.domain.probe import ProbeFault
    from backend.bootstrap.http_app import create_app
    from backend.bootstrap.synthetic import ACTOR_ADMIN_ID, ACTOR_TEACHER_ID, SYNTH_SECRET
finally:
    if _PROCESS_DSN is None:
        os.environ.pop("K12_PG_DSN", None)
    else:
        os.environ["K12_PG_DSN"] = _PROCESS_DSN

MARKER = "unit-channel-marker-9f3a"


class AiChannelHttpTest(unittest.TestCase):
    def setUp(self) -> None:
        self._dsn = mock.patch.dict(os.environ, {"K12_PG_DSN": ""}, clear=False)
        self._dsn.start()
        self.addCleanup(self._dsn.stop)

    def test_admin_login_uses_memory_when_process_dsn_is_a_placeholder(self) -> None:
        """M00-B. A process DSN must not turn this memory HTTP test into PostgreSQL."""
        placeholder = "postgresql://k12:placeholder@127.0.0.1:1/k12_not_used"
        with mock.patch.dict(os.environ, {"K12_PG_DSN": placeholder}, clear=False):
            with mock.patch.dict(os.environ, {"K12_PG_DSN": ""}, clear=False):
                self.assertEqual(os.environ.get("K12_PG_DSN", ""), "")
                app = create_app(seed=True)
                self.assertIsNotNone(app.state.loop.identity.audits.rows)
                with TestClient(app) as client:
                    token = _login(client, ACTOR_ADMIN_ID)
                self.assertTrue(token)
            self.assertEqual(os.environ.get("K12_PG_DSN"), placeholder)

    def test_status_omits_the_key_when_unconfigured_and_when_configured(self) -> None:
        with TestClient(create_app(seed=True)) as client:
            open_status = client.get("/api/ai/status")
            self.assertEqual(open_status.status_code, 401)
            teacher = _login(client, ACTOR_TEACHER_ID)
            plain = client.get("/api/ai/status", headers=_csrf(teacher))
            self.assertEqual(plain.status_code, 200, plain.text)
            self.assertEqual(plain.json()["configured"], False)
            self.assertEqual(plain.json()["key_managed_by"], "unconfigured")
            self.assertNotIn("api_key", plain.json())
            env = {
                "K12_AI_PROVIDER": "volcengine",
                "K12_AI_BASE_URL": "http://127.0.0.1:9",
                "K12_AI_MODEL": "unit-model",
                "K12_AI_API_KEY": MARKER,
            }
            with mock.patch.dict(os.environ, env, clear=False):
                body = client.get("/api/ai/status")
            self.assertEqual(body.status_code, 200, body.text)
            payload = body.json()
            self.assertEqual(payload["configured"], True)
            self.assertEqual(payload["provider"], "volcengine")
            self.assertEqual(payload["model"], "unit-model")
            self.assertEqual(payload["key_managed_by"], "server_env")
            self.assertEqual(payload["daily_limit"], 500)
            self.assertEqual(payload["used_today"], 0)
            self.assertNotIn(MARKER, json.dumps(payload))
            self.assertNotIn("api_key", payload)
            self.assertNotIn("base_url", payload)

    def test_probe_skips_the_network_until_configured(self) -> None:
        with TestClient(create_app(seed=True)) as client:
            teacher = _login(client, ACTOR_TEACHER_ID)
            called = {"n": 0}

            def boom() -> None:
                called["n"] += 1
                raise AssertionError("probe ran")

            client.app.state.ai_probe = boom
            refused = client.post("/api/admin/ai/test-connection", headers=_csrf(teacher))
            self.assertEqual(refused.status_code, 403)
            self.assertEqual(called["n"], 0)
            admin = _login(client, ACTOR_ADMIN_ID)
            idle = client.post("/api/admin/ai/test-connection", headers=_csrf(admin))
            self.assertEqual(idle.status_code, 200, idle.text)
            self.assertEqual(idle.json()["ok"], False)
            self.assertEqual(idle.json()["status"], "unconfigured")
            self.assertIsNone(idle.json()["latency_ms"])
            self.assertEqual(idle.json()["message"], "服务端尚未配置 AI 通道环境变量")
            self.assertEqual(called["n"], 0)
            env = {
                "K12_AI_PROVIDER": "volcengine",
                "K12_AI_BASE_URL": "http://127.0.0.1:9",
                "K12_AI_MODEL": "unit-model",
                "K12_AI_API_KEY": MARKER,
            }

            def ok() -> None:
                called["n"] += 1

            def timeout() -> None:
                called["n"] += 1
                raise ProbeFault("timeout")

            client.app.state.ai_probe = ok
            with mock.patch.dict(os.environ, env, clear=False):
                reached = client.post("/api/admin/ai/test-connection", headers=_csrf(admin))
            self.assertEqual(reached.status_code, 200, reached.text)
            self.assertEqual(reached.json()["ok"], True)
            self.assertEqual(reached.json()["status"], "ok")
            self.assertEqual(reached.json()["message"], "连通正常")
            self.assertIsInstance(reached.json()["latency_ms"], int)
            self.assertNotIn(MARKER, json.dumps(reached.json()))
            client.app.state.ai_probe = timeout
            with mock.patch.dict(os.environ, env, clear=False):
                slow = client.post("/api/admin/ai/test-connection", headers=_csrf(admin))
            self.assertEqual(slow.status_code, 200, slow.text)
            self.assertEqual(slow.json()["ok"], False)
            self.assertEqual(slow.json()["status"], "timeout")
            self.assertEqual(slow.json()["message"], "连接超时")
            self.assertNotIn(MARKER, slow.text)
            actions = [row.action for row in client.app.state.loop.identity.audits.rows]
            self.assertGreaterEqual(actions.count("ai_connection_tested"), 3)
            self.assertTrue(all(row.detail_json == "" for row in client.app.state.loop.identity.audits.rows if row.action == "ai_connection_tested"))


def _login(client: TestClient, username: str) -> str:
    response = client.post("/api/login", json={"username": username, "secret": SYNTH_SECRET})
    if response.status_code != 200:
        raise AssertionError(response.status_code)
    return str(response.json()["csrf_token"])


def _csrf(token: str) -> dict[str, str]:
    return {"X-K12-CSRF": token}
