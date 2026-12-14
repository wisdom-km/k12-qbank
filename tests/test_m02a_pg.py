"""P0-07 and P1-08 on scratch PostgreSQL. Skips unless K12_PG_DSN is set."""

from __future__ import annotations

import os
import threading
import time
import unittest
from urllib.parse import urlsplit

from backend.bootstrap.synthetic import ACTOR_ADMIN_ID, ACTOR_TEACHER_ID, SYNTH_SECRET


class M02APgTest(unittest.TestCase):
    def setUp(self) -> None:
        dsn = os.environ.get("K12_PG_DSN", "").strip()
        if not dsn:
            self.skipTest("K12_PG_DSN is not set")
        name = urlsplit(dsn).path.strip("/").split("/")[-1]
        if name in {"k12", "k12_trial"} and os.environ.get("GITHUB_ACTIONS", "") == "":
            self.fail("refusing a local database")
        self.dsn = dsn
        self._servers: list[tuple[object, threading.Thread, object]] = []

    def tearDown(self) -> None:
        for server, thread, app in self._servers:
            _stop(server, thread, app)
        self._servers.clear()

    def test_concurrent_student_create_and_batch_issue_stay_unique(self) -> None:
        import httpx

        app = _pg_app()
        _ensure_admin(app)
        port = _serve(self, app)
        base = "http://127.0.0.1:" + str(port)
        admin_token, admin_cookie = _session(base, "m02a-pg-admin", "M02apass123")
        student = {
            "name": "幂等甲",
            "external_id": "",
            "class_name": "1班",
            "subject_ids": ["math"],
            "grade_code": 7,
            "enrolled_on": "2024-09-01",
            "auto_promote": True,
            "operation_key": "stu1",
        }
        created = _race(
            lambda: _send(base, admin_cookie, admin_token, "POST", "/api/students", student),
        )
        self.assertEqual([item["status_code"] for item in created], [200, 200], [item["text"] for item in created])
        student_ids = {item["json"]["student_id"] for item in created}
        external_ids = {item["json"]["external_id"] for item in created}
        self.assertEqual(len(student_ids), 1, [item["text"] for item in created])
        self.assertEqual(len(external_ids), 1)
        self.assertTrue(next(iter(external_ids)))
        with httpx.Client(base_url=base, timeout=30, trust_env=False, cookies={"k12_sid": admin_cookie}) as client:
            listed = client.get("/api/students?status=active", headers={"X-K12-CSRF": admin_token})
        self.assertEqual(listed.status_code, 200, listed.text)
        self.assertEqual(sum(1 for row in listed.json()["students"] if row.get("name") == "幂等甲"), 1)

        teacher_token, teacher_cookie = _session(base, ACTOR_TEACHER_ID, SYNTH_SECRET)
        with httpx.Client(base_url=base, timeout=30, trust_env=False, cookies={"k12_sid": teacher_cookie}) as client:
            published = client.post("/api/catalog/q-v1/publish", headers={"X-K12-CSRF": teacher_token})
            self.assertEqual(published.status_code, 200, published.text)
            before = client.get("/api/practice/papers")
            self.assertEqual(before.status_code, 200, before.text)
            before_count = int(before.json()["count"])
        batch = {
            "student_ids": ["student-synth"],
            "subject_id": "math",
            "question_version_id": "q-v1",
            "review_version_id": "rev-1",
            "template_id": "builtin-default",
            "paper_title": "单人",
            "operation_key": "bat1",
        }
        issued = _race(
            lambda: _send(base, teacher_cookie, teacher_token, "POST", "/api/practice/papers/batch", batch),
        )
        self.assertEqual([item["status_code"] for item in issued], [200, 200], [item["text"] for item in issued])
        paper_ids = {item["json"]["papers"][0]["paper_id"] for item in issued}
        self.assertEqual(len(paper_ids), 1, [item["text"] for item in issued])
        with httpx.Client(base_url=base, timeout=30, trust_env=False, cookies={"k12_sid": teacher_cookie}) as client:
            after = client.get("/api/practice/papers")
            looked = client.get("/api/practice/papers/batch/bat1")
            conflict = client.post(
                "/api/practice/papers/batch",
                headers={"X-K12-CSRF": teacher_token},
                json={**batch, "paper_title": "另一卷"},
            )
        self.assertEqual(after.status_code, 200, after.text)
        self.assertEqual(int(after.json()["count"]) - before_count, 1, after.text)
        self.assertEqual(looked.status_code, 200, looked.text)
        self.assertEqual(looked.json().get("operation_key"), "bat1")
        self.assertEqual(looked.json()["papers"][0]["paper_id"], next(iter(paper_ids)))
        self.assertEqual(conflict.status_code, 409, conflict.text)
        self.assertEqual(conflict.json().get("code"), "batch_intent_conflict")
        with httpx.Client(base_url=base, timeout=30, trust_env=False, cookies={"k12_sid": teacher_cookie}) as client:
            still = client.get("/api/practice/papers")
        self.assertEqual(int(still.json()["count"]) - before_count, 1)

        import psycopg

        with psycopg.connect(self.dsn) as conn:
            batches = conn.execute(
                "SELECT COUNT(*) FROM paper_issue_batch WHERE operation_key = %s",
                ("bat1",),
            ).fetchone()
            items = conn.execute(
                "SELECT COUNT(*) FROM paper_issue_batch_item WHERE operation_key = %s",
                ("bat1",),
            ).fetchone()
            keys = conn.execute(
                "SELECT COUNT(*) FROM student_create_key WHERE operation_key = %s",
                ("stu1",),
            ).fetchone()
        self.assertEqual(int(batches[0]), 1)
        self.assertEqual(int(items[0]), 1)
        self.assertEqual(int(keys[0]), 1)


def _ensure_admin(app: object) -> None:
    from backend.identity.application.run import execute
    from backend.identity.application.synthetic_seed import seed_smoke_admin
    from backend.kernel.result import Err

    result = execute(
        app.state.opener,  # type: ignore[attr-defined]
        lambda db: seed_smoke_admin(
            db,
            app.state.deps,  # type: ignore[attr-defined]
            user_id="m02a-pg-admin",
            username="m02a-pg-admin",
            secret="M02apass123",
        ),
        app.state.deps.logger,  # type: ignore[attr-defined]
        "m02a-pg",
    )
    if isinstance(result, Err):
        raise AssertionError(result.code)


def _pg_app() -> object:
    from backend.bootstrap.http_app import create_app

    previous = {
        "K12_ENV": os.environ.get("K12_ENV"),
        "K12_LOG_FILE": os.environ.get("K12_LOG_FILE"),
        "K12_AI_PROVIDER": os.environ.get("K12_AI_PROVIDER"),
        "K12_PG_POOL_MAX": os.environ.get("K12_PG_POOL_MAX"),
        "K12_OPENAPI": os.environ.get("K12_OPENAPI"),
        "K12_SESSION_SECURE": os.environ.get("K12_SESSION_SECURE"),
        "K12_CONFIG_KEY": os.environ.get("K12_CONFIG_KEY"),
    }
    os.environ["K12_ENV"] = "development"
    os.environ["K12_LOG_FILE"] = "0"
    os.environ["K12_AI_PROVIDER"] = "mock"
    os.environ["K12_PG_POOL_MAX"] = "8"
    os.environ["K12_OPENAPI"] = ""
    os.environ["K12_SESSION_SECURE"] = ""
    os.environ["K12_CONFIG_KEY"] = ""
    try:
        return create_app(seed=True, persist=True)
    finally:
        for name, value in previous.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def _serve(test: M02APgTest, app: object) -> int:
    import socket

    import uvicorn

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = int(sock.getsockname()[1])
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error", access_log=False)
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    test._servers.append((server, thread, app))
    deadline = time.time() + 15
    while time.time() < deadline:
        if getattr(server, "started", False):
            return port
        time.sleep(0.05)
    raise AssertionError("temporary server did not start")


def _stop(server: object, thread: threading.Thread, app: object) -> None:
    server.should_exit = True  # type: ignore[attr-defined]
    thread.join(timeout=10)
    pool = getattr(getattr(app, "state", None) and app.state.loop, "identity", None)  # type: ignore[attr-defined]
    close = getattr(pool, "close", None)
    if callable(close):
        close()


def _session(base: str, username: str, secret: str) -> tuple[str, str]:
    import httpx

    with httpx.Client(base_url=base, timeout=30, trust_env=False) as client:
        response = client.post("/api/login", json={"username": username, "secret": secret})
        if response.status_code != 200:
            raise AssertionError(response.text)
        cookie = str(client.cookies.get("k12_sid") or "")
        if not cookie:
            raise AssertionError("session cookie missing")
        return str(response.json()["csrf_token"]), cookie


def _send(base: str, cookie: str, token: str, method: str, path: str, body: dict[str, object]) -> dict[str, object]:
    import httpx

    with httpx.Client(base_url=base, timeout=30, trust_env=False, cookies={"k12_sid": cookie}) as client:
        response = client.request(method, path, headers={"X-K12-CSRF": token}, json=body)
        payload: object = {}
        try:
            payload = response.json()
        except ValueError:
            payload = {}
        return {"status_code": response.status_code, "text": response.text, "json": payload}


def _race(call: object) -> list[object]:
    barrier = threading.Barrier(2)
    found: list[object] = []
    errors: list[BaseException] = []
    lock = threading.Lock()

    def run() -> None:
        try:
            barrier.wait(10)
            response = call()  # type: ignore[operator]
            with lock:
                found.append(response)
        except BaseException as exc:  # noqa: BLE001 - the test reports the worker failure
            with lock:
                errors.append(exc)

    threads = [threading.Thread(target=run), threading.Thread(target=run)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(40)
    if errors:
        raise AssertionError(errors)
    if len(found) != 2:
        raise AssertionError(found)
    return found
