"""AI slot encryption, SSRF, and hot vision. Synthetic keys only."""

from __future__ import annotations

import base64
import json
import os
import threading
import unittest
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from fastapi.testclient import TestClient

# The module builds its default app at import. Keep that import off a process DSN.
_PROCESS_DSN = os.environ.get("K12_PG_DSN")
os.environ["K12_PG_DSN"] = ""
try:
    from backend.ai.adapters.config_cipher import AesSlotCipher
    from backend.ai.adapters.memory_slots import MemoryAiSlotConfigs
    from backend.ai.adapters.slot_probe import probe_slot
    from backend.ai.adapters.slot_vision import SlotVision
    from backend.ai.application.slot_url import reject_base_url
    from backend.ai.application.slots import apply_update, probe_saved, public_document, resolve
    from backend.ai.domain.probe import ProbeFault
    from backend.bootstrap.http_app import create_app
    from backend.bootstrap.synthetic import ACTOR_ADMIN_ID, SYNTH_SECRET
    from backend.kernel.result import Err, Ok
    from backend.practice.api import current_review_threshold
finally:
    if _PROCESS_DSN is None:
        os.environ.pop("K12_PG_DSN", None)
    else:
        os.environ["K12_PG_DSN"] = _PROCESS_DSN

UNIT_KEY = "unit-key-9a3f"
OTHER_KEY = "unit-key-other"
CONFIG_KEY = base64.b64encode(b"k" * 32).decode("ascii")
MOMENT = datetime(2026, 12, 5, tzinfo=timezone.utc)
_ENV = (
    "K12_ENV",
    "K12_CONFIG_KEY",
    "K12_CORS_ORIGINS",
    "K12_AI_PROVIDER",
    "K12_AI_BASE_URL",
    "K12_AI_MODEL",
    "K12_AI_API_KEY",
    "K12_AI_REVIEW_THRESHOLD",
)


class _Redirect(BaseHTTPRequestHandler):
    def do_POST(self) -> None:  # noqa: N802
        self.server.paths.append(self.path)  # type: ignore[attr-defined]
        self.send_response(302)
        self.send_header("Location", "/secret")
        self.end_headers()

    def log_message(self, format: str, *args: object) -> None:
        return


class SlotRulesTest(unittest.TestCase):
    def setUp(self) -> None:
        self._saved = {name: os.environ.get(name) for name in _ENV}
        os.environ["K12_ENV"] = "development"
        os.environ["K12_CONFIG_KEY"] = CONFIG_KEY
        os.environ["K12_AI_PROVIDER"] = "mock"
        for name in ("K12_AI_BASE_URL", "K12_AI_MODEL", "K12_AI_API_KEY", "K12_AI_REVIEW_THRESHOLD"):
            os.environ.pop(name, None)
        self._dsn = mock.patch.dict(os.environ, {"K12_PG_DSN": ""}, clear=False)
        self._dsn.start()
        self.addCleanup(self._dsn.stop)

    def tearDown(self) -> None:
        for name, value in self._saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value

    def test_cipher_round_trip_and_hint_do_not_keep_the_secret(self) -> None:
        cipher = AesSlotCipher()
        token, nonce = cipher.encrypt(UNIT_KEY)
        self.assertNotIn(UNIT_KEY.encode("utf-8"), token)
        self.assertEqual(cipher.decrypt(token, nonce), UNIT_KEY)
        os.environ["K12_CONFIG_KEY"] = base64.b64encode(b"z" * 32).decode("ascii")
        with self.assertRaises(Exception):
            cipher.decrypt(token, nonce)

    def test_ssrf_blocks_private_ranges_and_allows_dev_loopback(self) -> None:
        self.assertIsNone(reject_base_url("http://127.0.0.1:9/v1", development=True))
        self.assertEqual(reject_base_url("http://127.0.0.1:9/v1", development=False), "base_url_rejected")
        for url in (
            "http://example.com/v1",
            "https://10.1.2.3/v1",
            "https://172.16.0.4/v1",
            "https://192.168.1.8/v1",
            "https://169.254.169.254/latest",
            "https://127.0.0.2/v1",
            "https://user:pass@8.8.8.8/v1",
            "https://[::1]/v1",
        ):
            self.assertEqual(reject_base_url(url, development=True), "base_url_rejected", url)
        self.assertIsNone(reject_base_url("https://8.8.8.8/v1", development=False))
        self.assertEqual(
            reject_base_url("https://public.example/v1", development=False, resolve=lambda _host, _port: ["10.0.0.8"]),
            "base_url_rejected",
        )
        self.assertIsNone(
            reject_base_url("https://public.example/v1", development=False, resolve=lambda _host, _port: ["8.8.8.8"])
        )

    def test_inherit_uses_the_primary_key_and_independent_keeps_its_own(self) -> None:
        store, cipher = MemoryAiSlotConfigs(), AesSlotCipher()
        self.assertIsInstance(_save(store, cipher, "vision_grading", api_key=UNIT_KEY), Ok)
        inherited = _save(store, cipher, "text_analysis", key_mode="inherit_primary")
        self.assertIsInstance(inherited, Ok)
        own = _save(store, cipher, "tutor_chat", key_mode="independent", api_key=OTHER_KEY)
        self.assertIsInstance(own, Ok)
        primary = resolve(store, cipher, "vision_grading", MOMENT)
        shared = resolve(store, cipher, "text_analysis", MOMENT)
        separate = resolve(store, cipher, "tutor_chat", MOMENT)
        assert primary is not None and shared is not None and separate is not None
        self.assertEqual(primary.api_key, UNIT_KEY)
        self.assertEqual(shared.api_key, UNIT_KEY)
        self.assertEqual(separate.api_key, OTHER_KEY)
        self.assertEqual(primary.source, "db")
        blank = apply_update(
            store, cipher, "tutor_chat", {**_fields(), "key_mode": "independent", "api_key": ""}, "admin-synth", MOMENT, development=True
        )
        assert isinstance(blank, Ok)
        kept = resolve(store, cipher, "tutor_chat", MOMENT)
        assert kept is not None
        self.assertEqual(kept.api_key, OTHER_KEY)

    def test_blank_save_can_clear_and_vision_ignores_inherit(self) -> None:
        store, cipher = MemoryAiSlotConfigs(), AesSlotCipher()
        _save(store, cipher, "vision_grading", api_key=UNIT_KEY)
        forced = apply_update(
            store,
            cipher,
            "vision_grading",
            {**_fields(), "key_mode": "inherit_primary", "api_key": ""},
            "admin-synth",
            MOMENT,
            development=True,
        )
        assert isinstance(forced, Ok)
        self.assertEqual(forced.value["slot"]["key_mode"], "independent")
        self.assertTrue(forced.value["slot"]["has_key"])
        cleared = apply_update(
            store,
            cipher,
            "vision_grading",
            {**_fields(), "clear_key": True, "api_key": UNIT_KEY},
            "admin-synth",
            MOMENT,
            development=True,
        )
        assert isinstance(cleared, Ok)
        self.assertTrue(cleared.value["key_cleared"])
        self.assertFalse(cleared.value["slot"]["has_key"])
        self.assertNotIn(UNIT_KEY, json.dumps(cleared.value))

    def test_env_fallback_does_not_replace_an_enabled_database_slot(self) -> None:
        store, cipher = MemoryAiSlotConfigs(), AesSlotCipher()
        os.environ["K12_AI_PROVIDER"] = "openai_compatible"
        os.environ["K12_AI_BASE_URL"] = "https://8.8.8.8/v1"
        os.environ["K12_AI_MODEL"] = "env-model"
        os.environ["K12_AI_API_KEY"] = "env-key-should-not-leak"
        fallback = resolve(store, cipher, "vision_grading", MOMENT)
        assert fallback is not None
        self.assertEqual(fallback.source, "env")
        self.assertEqual(fallback.model_name, "env-model")
        _save(store, cipher, "vision_grading", api_key=UNIT_KEY, model_name="db-model")
        chosen = resolve(store, cipher, "vision_grading", MOMENT)
        assert chosen is not None
        self.assertEqual(chosen.source, "db")
        self.assertEqual(chosen.model_name, "db-model")
        self.assertEqual(chosen.api_key, UNIT_KEY)

    def test_hot_model_reads_the_slot_on_each_call(self) -> None:
        store, cipher = MemoryAiSlotConfigs(), AesSlotCipher()
        fallback = _Fallback()
        factory = _Factory()
        vision = SlotVision(store, cipher, fallback, factory)
        self.assertEqual(vision.transcribe(b"", ()), "fallback")
        _save(store, cipher, "vision_grading", api_key=UNIT_KEY, model_name="first-model", provider="openai_compatible")
        self.assertEqual(vision.transcribe(b"", ()), "db")
        _save(store, cipher, "vision_grading", api_key=UNIT_KEY, model_name="second-model", provider="volcengine")
        self.assertEqual(vision.judge(()), "db")
        self.assertEqual(factory.seen[0][1], "first-model")
        self.assertFalse(factory.seen[0][4])
        self.assertEqual(factory.seen[1][1], "second-model")
        self.assertTrue(factory.seen[1][4])
        self.assertEqual(factory.seen[0][2], UNIT_KEY)
        self.assertEqual(fallback.calls, 1)

    def test_probe_does_not_follow_a_redirect(self) -> None:
        server = ThreadingHTTPServer(("127.0.0.1", 0), _Redirect)
        server.paths = []  # type: ignore[attr-defined]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with self.assertRaises(ProbeFault) as caught:
                probe_slot(f"http://127.0.0.1:{server.server_port}/v1", "model", UNIT_KEY, 2)
        finally:
            server.shutdown()
            thread.join(timeout=2)
            server.server_close()
        self.assertEqual(caught.exception.status, "network_error")
        self.assertEqual(server.paths, ["/v1/chat/completions"])  # type: ignore[attr-defined]
        self.assertNotIn(UNIT_KEY, str(caught.exception))

    def test_production_without_a_config_key_starts_and_refuses_a_new_key(self) -> None:
        os.environ["K12_ENV"] = "production"
        os.environ["K12_CORS_ORIGINS"] = "https://trial.example"
        os.environ.pop("K12_CONFIG_KEY", None)
        create_app(seed=False)
        os.environ.pop("K12_CORS_ORIGINS", None)
        os.environ["K12_ENV"] = "development"
        os.environ["K12_CONFIG_KEY"] = CONFIG_KEY
        app = create_app(seed=True)
        os.environ["K12_ENV"] = "production"
        os.environ.pop("K12_CONFIG_KEY", None)
        with TestClient(app) as client:
            headers = _admin(client)
            listed = client.get("/api/admin/ai/slots", headers=headers)
            self.assertEqual(listed.status_code, 200, listed.text)
            body = listed.json()
            self.assertIs(body["key_encryption_ready"], False)
            self.assertEqual(body["key_encryption_mode"], "missing")
            self.assertIn("K12_CONFIG_KEY", body["key_encryption_message"])
            refused = client.put("/api/admin/ai/slots/vision_grading", headers=headers, json={**_fields(), "api_key": UNIT_KEY})
            self.assertEqual(refused.status_code, 409)
            self.assertEqual(refused.json()["code"], "config_key_missing")
            self.assertNotIn(UNIT_KEY, refused.text)
            self.assertIsNone(app.state.loop.ai_slots.get("vision_grading"))

    def test_admin_login_uses_memory_when_process_dsn_is_a_placeholder(self) -> None:
        """M00-B. Memory slot HTTP stays in memory when the process DSN was set."""
        placeholder = "postgresql://k12:placeholder@127.0.0.1:1/k12_not_used"
        with mock.patch.dict(os.environ, {"K12_PG_DSN": placeholder}, clear=False):
            with mock.patch.dict(os.environ, {"K12_PG_DSN": ""}, clear=False):
                self.assertEqual(os.environ.get("K12_PG_DSN", ""), "")
                app = create_app(seed=True)
                self.assertIsNotNone(app.state.loop.ai_slots)
                self.assertIsNotNone(app.state.loop.identity.audits.rows)
                with TestClient(app) as client:
                    headers = _admin(client)
                self.assertIn("X-K12-CSRF", headers)
            self.assertEqual(os.environ.get("K12_PG_DSN"), placeholder)

    def test_http_save_returns_only_the_hint_and_the_audit_omits_the_key(self) -> None:
        app = create_app(seed=True)
        seen: list[str] = []

        def capture(base: str, model: str, key: str, timeout: float) -> None:
            seen.append(key)

        app.state.ai_slot_probe = capture
        with TestClient(app) as client:
            headers = _admin(client)
            saved = client.put(
                "/api/admin/ai/slots/vision_grading",
                headers=headers,
                json={**_fields(), "api_key": UNIT_KEY, "confidence_threshold": 0.8, "provider": "openai_compatible"},
            )
            self.assertEqual(saved.status_code, 200, saved.text)
            self.assertNotIn(UNIT_KEY, saved.text)
            self.assertIn("****9a3f", saved.text)
            listed = client.get("/api/admin/ai/slots", headers=headers)
            self.assertNotIn(UNIT_KEY, listed.text)
            self.assertEqual(listed.json()["slots"][0]["source"], "db")
            status = client.get("/api/ai/status", headers=headers)
            self.assertEqual(status.json()["confidence_threshold"], 0.8)
            shared = client.put(
                "/api/admin/ai/slots/text_analysis",
                headers=headers,
                json={**_fields(), "key_mode": "inherit_primary", "api_key": ""},
            )
            self.assertEqual(shared.status_code, 200, shared.text)
            probed = client.post("/api/admin/ai/slots/text_analysis/test", headers=headers)
            self.assertEqual(probed.status_code, 200, probed.text)
            self.assertNotIn(UNIT_KEY, probed.text)
            self.assertEqual(seen, [UNIT_KEY])
            blocked = client.put(
                "/api/admin/ai/slots/question_import",
                headers=headers,
                json={**_fields(), "base_url": "https://10.0.0.8/v1"},
            )
            self.assertEqual(blocked.status_code, 400)
            self.assertNotIn("10.0.0.8", blocked.text)
            audit = client.get("/api/admin/audit?limit=20", headers=headers)
            self.assertNotIn(UNIT_KEY, audit.text)
            self.assertIn("ai_slot_updated", audit.text)
        self.assertEqual(current_review_threshold(), 0.6)

    def test_dev_ephemeral_mode_is_labeled(self) -> None:
        os.environ.pop("K12_CONFIG_KEY", None)
        store, cipher = MemoryAiSlotConfigs(), AesSlotCipher()
        state = cipher.status()
        self.assertEqual(state.mode, "dev_ephemeral")
        saved = _save(store, cipher, "vision_grading", api_key=UNIT_KEY)
        assert isinstance(saved, Ok)
        document = public_document(store, cipher, MOMENT)
        self.assertEqual(document["key_encryption_mode"], "dev_ephemeral")
        self.assertNotIn(UNIT_KEY, json.dumps(document))
        probed = probe_saved(store, cipher, "missing-slot", lambda *_args: None, development=True)
        self.assertIsNone(probed)


def _fields() -> dict[str, object]:
    return {
        "enabled": True,
        "provider": "openai_compatible",
        "base_url": "https://8.8.8.8/v1",
        "model_name": "slot-model",
        "key_mode": "independent",
        "timeout_sec": 30,
        "confidence_threshold": None,
    }


def _save(store: object, cipher: object, slot_key: str, **extra: object) -> Ok[dict[str, object]] | Err:
    fields = _fields()
    fields.update(extra)
    return apply_update(store, cipher, slot_key, fields, "admin-synth", MOMENT, development=True)


def _admin(client: TestClient) -> dict[str, str]:
    signed = client.post("/api/login", json={"username": ACTOR_ADMIN_ID, "secret": SYNTH_SECRET})
    assert signed.status_code == 200
    return {"X-K12-CSRF": signed.json()["csrf_token"]}


class _Fallback:
    def __init__(self) -> None:
        self.calls = 0

    def transcribe(self, image: bytes, items: tuple[object, ...]) -> str:
        self.calls += 1
        return "fallback"

    def judge(self, items: tuple[object, ...]) -> str:
        self.calls += 1
        return "fallback"


class _Echo:
    def transcribe(self, image: bytes, items: tuple[object, ...]) -> str:
        return "db"

    def judge(self, items: tuple[object, ...]) -> str:
        return "db"


class _Factory:
    def __init__(self) -> None:
        self.seen: list[tuple[object, ...]] = []

    def __call__(self, base: str, model: str, key: str, timeout: float, thinking: bool) -> _Echo:
        self.seen.append((base, model, key, timeout, thinking))
        return _Echo()
