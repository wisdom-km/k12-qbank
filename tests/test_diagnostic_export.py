"""Admin diagnostic export: permission, Beijing time, and redaction."""

from __future__ import annotations

import json
import os
import re
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from backend.bootstrap.http_app import create_app
from backend.identity.api import Actor
from backend.identity.application.diagnostic_export import export_diagnostic_logs
from backend.identity.domain.records import Student, User
from backend.kernel.result import Err, Ok
from tests.identity.world import memory_world

ADMIN_USER = "admin"
ADMIN_SECRET = "admin-pass1"
ADMIN_NEXT = "admin-pass2"
SHANGHAI = timezone(timedelta(hours=8))
_PAIR = re.compile(r"(?i)(password|api[_-]?key|csrf[_-]?token|session[_-]?id)\s*=")


class DiagnosticExportHttpTest(unittest.TestCase):
    def test_a_teacher_cannot_export(self) -> None:
        with _client() as (admin, teacher):
            _login_admin(admin)
            token = _login(teacher, "teacher-synth", _teacher_secret())
            refused = teacher.get("/api/admin/logs/export")
            self.assertEqual(refused.status_code, 403)
            self.assertEqual(refused.json()["code"], "permission_denied")
            self.assertNotIn("k12-diagnostic", refused.headers.get("content-disposition", ""))
            self.assertEqual(teacher.get("/api/session").status_code, 200)
            self.assertTrue(token)

    def test_three_formats_are_beijing_redacted_and_filterable(self) -> None:
        moment = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(minutes=5)
        expected = moment.astimezone(SHANGHAI).strftime("%Y-%m-%d %H:%M:%S")
        planted = "planted"
        name = "合成甲"
        external = "ext-b12"
        with tempfile.TemporaryDirectory() as tmp:
            _plant(Path(tmp), moment, planted, name, external)
            with _client(tmp) as (admin, _teacher):
                token = _login_admin(admin)
                created = admin.post(
                    "/api/admin/students",
                    json={"external_id": external, "grade": "七年级", "subject_id": "math", "name": name},
                    headers={"X-K12-CSRF": token},
                )
                self.assertEqual(created.status_code, 200, created.text)
                broken = admin.post(
                    "/api/admin/students",
                    json={"external_id": "", "grade": "", "subject_id": ""},
                    headers={"X-K12-CSRF": token},
                )
                self.assertEqual(broken.status_code, 400)
                denied = admin.get("/api/admin/logs/export?format=xml&hours=24")
                self.assertEqual(denied.status_code, 400)
                self.assertEqual(denied.json()["code"], "validation_failed")
                wide = admin.get("/api/admin/logs/export?format=log&hours=0")
                self.assertEqual(wide.status_code, 400)
                for kind, media in (("log", "text/plain"), ("jsonl", "application/x-ndjson"), ("csv", "text/csv")):
                    response = admin.get("/api/admin/logs/export?format=" + kind + "&hours=24")
                    self.assertEqual(response.status_code, 200, response.text)
                    self.assertIn(media, response.headers["content-type"])
                    disposition = response.headers["content-disposition"]
                    self.assertRegex(disposition, r'filename="k12-diagnostic-\d{8}-\d{6}\.' + kind + r'"')
                    body = response.content
                    if kind == "csv":
                        self.assertTrue(body.startswith(b"\xef\xbb\xbf"))
                    text = body.decode("utf-8-sig")
                    self.assertIn(expected, text)
                    self.assertIn("+08:00", text)
                    self.assertIn("reset_teacher_password", text)
                    self.assertNotIn(planted, text)
                    self.assertNotIn(name, text)
                    self.assertNotIn(external, text)
                    self.assertIsNone(_PAIR.search(text))
                    if kind == "log":
                        self.assertIn("Asia/Shanghai +08:00", text)
                listed = admin.get("/api/admin/audit?outcome=ok&limit=50")
                self.assertEqual(listed.status_code, 200, listed.text)
                page = listed.json()
                self.assertGreaterEqual(page["total"], 2)
                signed = next(item for item in page["events"] if item["action"] == "login")
                for key in ("actor_username", "actor_role", "action", "target_kind", "target_id", "reason_code", "outcome", "detail", "request_id", "occurred_at"):
                    self.assertIn(key, signed)
                self.assertEqual(signed["outcome"], "ok")
                self.assertEqual(signed["actor_username"], ADMIN_USER)
                self.assertEqual(signed["actor_role"], "admin")
                boot = next(item for item in page["events"] if item["action"] == "bootstrap_admin")
                self.assertEqual(boot["actor_username"], "system")
                self.assertNotIn(name, json.dumps(page, ensure_ascii=False))
                first = admin.get("/api/admin/audit?outcome=ok&limit=1&offset=0").json()["events"][0]
                second = admin.get("/api/admin/audit?outcome=ok&limit=1&offset=1").json()["events"][0]
                self.assertNotEqual(first["request_id"] + first["action"], second["request_id"] + second["action"])
                failed = admin.get("/api/admin/audit?outcome=err")
                self.assertGreaterEqual(failed.json()["total"], 1)
                self.assertTrue(all(item["outcome"] == "err" for item in failed.json()["events"]))


class DiagnosticExportMemoryTest(unittest.TestCase):
    def test_ring_events_use_beijing_time_and_drop_secrets(self) -> None:
        world = memory_world()
        now = world.clock.now()
        actor = Actor("admin-1", "admin", "admin")
        planted = "planted"
        name = "合成甲"
        external = "ext-b12"

        def work(db: object) -> Ok[object] | Err:
            db.users.insert(  # type: ignore[attr-defined]
                User(
                    user_id="admin-1",
                    username="admin",
                    role="admin",
                    status="active",
                    password_hash="v1:unused",
                    password_algo="test",
                    created_at=now,
                    updated_at=now,
                )
            )
            db.students.insert(  # type: ignore[attr-defined]
                Student(
                    student_id="stu-1",
                    external_id=external,
                    name=name,
                    grade="七年级",
                    subject_id="math",
                    status="active",
                    created_by="admin-1",
                    created_at=now,
                    updated_at=now,
                )
            )
            return export_diagnostic_logs(
                db,
                actor,
                world.deps,
                "req-export",
                export_format="log",
                hours=24,
                log_dir=str(Path(tempfile.gettempdir()) / "k12-b12-missing-logs"),
                ring_events=[
                    {
                        "time": "2026-11-18T07:55:00Z",
                        "level": "ERROR",
                        "event": "probe_failed",
                        "module": "http",
                        "outcome": "err",
                        "request_id": "req-ring",
                        "action": "reset_teacher_password",
                        "duration_ms": 12,
                        "detail": json.dumps({"password": planted, "note": name + " " + external + " api_key=" + planted + "key"}, ensure_ascii=False),
                    }
                ],
            )

        result = world.run(work)
        self.assertIsInstance(result, Ok)
        body, media, filename = result.value  # type: ignore[misc]
        self.assertEqual(media, "text/plain; charset=utf-8")
        self.assertEqual(filename, "k12-diagnostic-20261118-160000.log")
        text = body.decode("utf-8")
        self.assertIn("2026-11-18 16:00:00", text)
        self.assertIn("2026-11-18 15:55:00", text)
        self.assertIn("+08:00", text)
        self.assertIn("导出排查日志", text)
        self.assertIn("reset_teacher_password", text)
        self.assertNotIn(planted, text)
        self.assertNotIn(name, text)
        self.assertNotIn(external, text)
        self.assertIsNone(_PAIR.search(text))
        refused = world.run(
            lambda db: export_diagnostic_logs(
                db,
                Actor("teacher-1", "teacher", "teacher.one"),
                world.deps,
                "req-denied",
                export_format="log",
                hours=24,
                log_dir="",
                ring_events=[],
            )
        )
        self.assertIsInstance(refused, Err)
        self.assertEqual(refused.code, "permission_denied")  # type: ignore[attr-defined]


def _plant(directory: Path, moment: datetime, planted: str, name: str, external: str) -> None:
    line = {
        "time": moment.isoformat().replace("+00:00", "Z"),
        "level": "ERROR",
        "event": "probe_failed",
        "module": "http",
        "outcome": "err",
        "request_id": "req-b12",
        "action": "reset_teacher_password",
        "duration_ms": 15,
        "detail": json.dumps(
            {
                "password": planted,
                "csrf_token": planted,
                "session_id": planted,
                "note": name + " " + external + " api_key=" + planted + "key " + "sk-" + planted,
            },
            ensure_ascii=False,
        ),
    }
    (directory / "runtime-b12.jsonl").write_text(json.dumps(line, ensure_ascii=False) + "\n", encoding="utf-8")


def _client(log_dir: str = ""):
    env = {
        "K12_BOOTSTRAP_ADMIN_USERNAME": ADMIN_USER,
        "K12_BOOTSTRAP_ADMIN_PASSWORD": ADMIN_SECRET,
        "K12_PG_DSN": "",
        "K12_LOG_FILE": "0",
    }
    if log_dir:
        env["K12_LOG_DIR"] = log_dir
    return _Clients(env)


class _Clients:
    def __init__(self, env: dict[str, str]) -> None:
        self._env = env
        self._patch = mock.patch.dict(os.environ, env)
        self._admin: TestClient | None = None
        self._teacher: TestClient | None = None

    def __enter__(self) -> tuple[TestClient, TestClient]:
        self._patch.start()
        app = create_app(seed=True)
        self._admin = TestClient(app)
        self._teacher = TestClient(app)
        self._admin.__enter__()
        self._teacher.__enter__()
        return self._admin, self._teacher

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        if self._teacher is not None:
            self._teacher.__exit__(exc_type, exc, tb)
        if self._admin is not None:
            self._admin.__exit__(exc_type, exc, tb)
        self._patch.stop()


def _login_admin(client: TestClient) -> str:
    token = _login(client, ADMIN_USER, ADMIN_SECRET)
    changed = client.post(
        "/api/account/password",
        json={"old_secret": ADMIN_SECRET, "new_secret": ADMIN_NEXT},
        headers={"X-K12-CSRF": token},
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


def _teacher_secret() -> str:
    from backend.bootstrap.synthetic import SYNTH_SECRET

    return SYNTH_SECRET
