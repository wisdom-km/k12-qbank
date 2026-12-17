"""The student home is a browser route. A refresh must receive the app shell."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from backend.bootstrap import http_app
from backend.bootstrap.http_app import create_app

_ENV = {
    "K12_LOG_FILE": "0",
    "K12_PG_DSN": "",
    "K12_ENV": "development",
    "K12_AI_PROVIDER": "mock",
    "K12_RATE_LIMIT_LOGIN": "0",
}


class StudentWebRouteTest(unittest.TestCase):
    def test_student_path_returns_the_spa_shell(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "index.html").write_text("<!doctype html><title>k12-student</title>", encoding="utf-8")
            with mock.patch.dict(os.environ, _ENV, clear=False):
                previous = http_app._WEB
                http_app._WEB = root
                try:
                    client = TestClient(create_app(seed=False))
                    page = client.get("/student")
                    login = client.get("/login")
                finally:
                    http_app._WEB = previous
        self.assertEqual(page.status_code, 200)
        self.assertIn("text/html", page.headers["content-type"])
        self.assertIn("k12-student", page.text)
        self.assertEqual(login.status_code, 200)
        self.assertIn("k12-student", login.text)
