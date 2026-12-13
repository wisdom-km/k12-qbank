"""P0-05 concurrency and recheck durability on scratch PostgreSQL.

Skipped unless K12_PG_DSN names a database other than k12 or k12_trial.
"""

from __future__ import annotations

import os
import threading
import time
import unittest
from urllib.parse import urlsplit

from tests.test_m01c_decision_concurrency import (
    _confirmed_span,
    _csrf,
    _current,
    _history,
    _item,
    _items,
    _jpeg,
    _login,
    _paper,
    _upload,
)


class DecisionConcurrencyPgTest(unittest.TestCase):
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

    def test_two_threads_cannot_both_create_the_first_decision(self) -> None:
        import httpx

        app = _pg_app()
        port = _serve(self, app)
        with httpx.Client(base_url="http://127.0.0.1:" + str(port), timeout=20) as client:
            token = _login(client)
            paper_id = _paper(app, client, token)
            _items(app, paper_id, (_item(paper_id, 1),))
            _upload(client, token, paper_id, 1, "M01C-PG-RACE-CREATE")
            results = _race(
                lambda marker: client.put(
                    "/api/practice/papers/" + paper_id + "/items/1/decision",
                    json={
                        "action": "manual",
                        "verdict": marker,
                        "expected_decision_id": "",
                        "operation_key": "op-create-" + marker,
                    },
                    headers=_csrf(token),
                ),
                ("correct", "incorrect"),
            )
        statuses = sorted(response.status_code for response in results)
        self.assertEqual(statuses, [200, 409])
        conflict = next(response for response in results if response.status_code == 409)
        self.assertEqual(conflict.json().get("code"), "decision_conflict")
        self.assertEqual(_count_rows(self.dsn, paper_id, 1), 1)

    def test_two_threads_cannot_both_revise_the_same_decision(self) -> None:
        import httpx

        app = _pg_app()
        port = _serve(self, app)
        with httpx.Client(base_url="http://127.0.0.1:" + str(port), timeout=20) as client:
            token = _login(client)
            paper_id = _paper(app, client, token)
            _items(app, paper_id, (_item(paper_id, 1),))
            _upload(client, token, paper_id, 1, "M01C-PG-RACE-REVISE")
            first = client.put(
                "/api/practice/papers/" + paper_id + "/items/1/decision",
                json={
                    "action": "manual",
                    "verdict": "correct",
                    "expected_decision_id": "",
                    "operation_key": "op-seed",
                },
                headers=_csrf(token),
            )
            self.assertEqual(first.status_code, 200, first.text)
            current_id = str(first.json()["decision_id"])
            results = _race(
                lambda marker: client.put(
                    "/api/practice/papers/" + paper_id + "/items/1/decision",
                    json={
                        "action": "manual",
                        "verdict": marker,
                        "expected_decision_id": current_id,
                        "operation_key": "op-revise-" + marker,
                    },
                    headers=_csrf(token),
                ),
                ("incorrect", "partial"),
            )
        statuses = sorted(response.status_code for response in results)
        self.assertEqual(statuses, [200, 409])
        conflict = next(response for response in results if response.status_code == 409)
        self.assertEqual(conflict.json().get("code"), "decision_conflict")
        self.assertEqual(_count_rows(self.dsn, paper_id, 1), 2)

    def test_recheck_survives_a_new_connection(self) -> None:
        import httpx

        app = _pg_app()
        port = _serve(self, app)
        with httpx.Client(base_url="http://127.0.0.1:" + str(port), timeout=20) as client:
            token = _login(client)
            paper_id, _intakes = _confirmed_span(app, client, token, "M01C-PG-RECHECK")
            replaced = client.put(
                "/api/practice/papers/" + paper_id + "/pages/2/intake?located_by=manual&replace=true",
                content=_jpeg("M01C-PG-RECHECK-NEW"),
                headers={"Content-Type": "image/jpeg", "X-K12-CSRF": token},
            )
            self.assertEqual(replaced.status_code, 200, replaced.text)
            self.assertEqual(_current(app, paper_id, 2).needs_recheck, True)
            self.assertEqual(len(_history(app, paper_id)), 3)
        _stop(*self._servers.pop())
        self.assertEqual(_flag(self.dsn, paper_id, 2), True)
        app = _pg_app()
        port = _serve(self, app)
        with httpx.Client(base_url="http://127.0.0.1:" + str(port), timeout=20) as client:
            token = _login(client)
            review = client.get("/api/practice/papers/" + paper_id + "/review")
        self.assertEqual(review.status_code, 200, review.text)
        payload = review.json()
        by_order = {item["order_no"]: item for item in payload["items"]}
        self.assertEqual(payload["done"], False)
        self.assertEqual(by_order[2]["needs_recheck"], True)
        self.assertEqual(by_order[3]["needs_recheck"], True)
        self.assertEqual(by_order[1]["needs_recheck"], False)
        self.assertEqual(_flag(self.dsn, paper_id, 2), True)


def _pg_app() -> object:
    from backend.bootstrap.http_app import create_app

    previous = {
        "K12_ENV": os.environ.get("K12_ENV"),
        "K12_LOG_FILE": os.environ.get("K12_LOG_FILE"),
        "K12_AI_PROVIDER": os.environ.get("K12_AI_PROVIDER"),
        "K12_AI_MOCK": os.environ.get("K12_AI_MOCK"),
        "K12_PAPER_QR": os.environ.get("K12_PAPER_QR"),
        "K12_FILE_DIR": os.environ.get("K12_FILE_DIR"),
        "K12_PG_POOL_MAX": os.environ.get("K12_PG_POOL_MAX"),
    }
    os.environ["K12_ENV"] = "development"
    os.environ["K12_LOG_FILE"] = "0"
    os.environ["K12_AI_PROVIDER"] = "mock"
    os.environ["K12_AI_MOCK"] = "ok"
    os.environ["K12_PAPER_QR"] = "on"
    os.environ["K12_FILE_DIR"] = ""
    os.environ["K12_PG_POOL_MAX"] = "5"
    try:
        return create_app(seed=True, persist=True)
    finally:
        for name, value in previous.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def _serve(test: DecisionConcurrencyPgTest, app: object) -> int:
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


def _race(call, markers: tuple[str, str]) -> list[object]:
    barrier = threading.Barrier(2)
    found: list[object] = []
    errors: list[BaseException] = []
    lock = threading.Lock()

    def run(marker: str) -> None:
        try:
            barrier.wait(10)
            response = call(marker)
            with lock:
                found.append(response)
        except BaseException as exc:  # noqa: BLE001 - the test reports the worker failure
            with lock:
                errors.append(exc)

    threads = [threading.Thread(target=run, args=(marker,)) for marker in markers]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(20)
    if errors:
        raise errors[0]
    return found


def _count_rows(dsn: str, paper_id: str, order_no: int) -> int:
    import psycopg

    with psycopg.connect(dsn) as conn:
        row = conn.execute(
            "SELECT COUNT(*) FROM teacher_decision WHERE paper_id = %s AND order_no = %s",
            (paper_id, order_no),
        ).fetchone()
    return int(row[0])


def _flag(dsn: str, paper_id: str, order_no: int) -> bool:
    import psycopg

    with psycopg.connect(dsn) as conn:
        row = conn.execute(
            """
            SELECT needs_recheck
            FROM teacher_decision
            WHERE paper_id = %s AND order_no = %s AND voided_at IS NULL
            """,
            (paper_id, order_no),
        ).fetchone()
    return bool(row[0])
