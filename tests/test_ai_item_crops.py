"""Optional item crops are checked in memory. Bad bytes never start a run."""

from __future__ import annotations

import base64
import os
import unittest
from unittest import mock

from fastapi.testclient import TestClient

from backend.ai.application.item_crops import parse_item_crops
from backend.bootstrap.http_app import create_app
from backend.bootstrap.synthetic import ACTOR_TEACHER_ID, SYNTH_SECRET
from backend.practice.domain.item import ItemBox, PracticeItem

_TINY = b"\xff\xd8\xff\xd9"


class ItemCropParseTest(unittest.TestCase):
    def test_missing_crops_keep_the_old_path(self) -> None:
        crops, code = parse_item_crops(b"{}", {1}, 600_000)
        self.assertEqual(code, "")
        self.assertIsNone(crops)
        crops, code = parse_item_crops(b"", None, 600_000)
        self.assertEqual(code, "")
        self.assertIsNone(crops)

    def test_bad_magic_unknown_order_and_oversize_are_refused(self) -> None:
        bad, code = parse_item_crops(
            _body({"1": base64.b64encode(b"\x89PNG\r\n\x1a\n").decode("ascii")}),
            {1},
            600_000,
        )
        self.assertEqual(code, "item_crops_invalid")
        self.assertIsNone(bad)
        unknown, code = parse_item_crops(_body({"9": _encoded(_TINY)}), {1}, 600_000)
        self.assertEqual(code, "item_crops_invalid")
        self.assertIsNone(unknown)
        huge = b"\xff\xd8\xff" + (b"a" * 180_000)
        oversized, code = parse_item_crops(_body({"1": _encoded(huge)}), {1}, 600_000)
        self.assertEqual(code, "payload_too_large")
        self.assertIsNone(oversized)
        tight, code = parse_item_crops(_body({"1": _encoded(_TINY)}), {1}, 2)
        self.assertEqual(code, "payload_too_large")
        self.assertIsNone(tight)
        good, code = parse_item_crops(_body({"1": _encoded(_TINY)}), {1}, 600_000)
        self.assertEqual(code, "")
        self.assertEqual(good, {1: _TINY})


class ItemCropHttpTest(unittest.TestCase):
    def test_route_rejects_bad_crops_and_accepts_a_small_jpeg(self) -> None:
        env = {
            "K12_LOG_FILE": "0",
            "K12_PG_DSN": "",
            "K12_ENV": "development",
            "K12_AI_PROVIDER": "mock",
            "K12_AI_MOCK": "ok",
        }
        with mock.patch.dict(os.environ, env, clear=False):
            app = create_app(seed=True)
        with TestClient(app) as client:
            token = _login(client)
            published = client.post("/api/catalog/q-v1/publish", headers={"X-K12-CSRF": token})
            self.assertEqual(published.status_code, 200, published.text)
            opened = client.post(
                "/api/practice/papers",
                json={
                    "student_id": "student-synth",
                    "subject_id": "math",
                    "question_version_id": "q-v1",
                    "review_version_id": "rev-1",
                },
                headers={"X-K12-CSRF": token},
            )
            self.assertEqual(opened.status_code, 200, opened.text)
            paper_id = str(opened.json()["paper_id"])
            app.state.loop.items.set_items(
                paper_id,
                (
                    PracticeItem(
                        paper_id=paper_id,
                        order_no=1,
                        question_version_id="q-v1",
                        answer_version_id="a-v1",
                        stem_text="stem-synth",
                        answer_text="2",
                        page_no=1,
                        boxes=(ItemBox(1, 1, 10, 10, 40, 20, "large"),),
                    ),
                ),
            )
            uploaded = client.put(
                "/api/practice/papers/" + paper_id + "/pages/1/intake?located_by=manual",
                content=_TINY,
                headers={"Content-Type": "image/jpeg", "X-K12-CSRF": token},
            )
            self.assertEqual(uploaded.status_code, 200, uploaded.text)
            intake_id = str(uploaded.json()["intake_id"])
            before = len(app.state.loop.ai_runs.all_runs())
            refused = client.post(
                "/api/practice/intake/" + intake_id + "/ai-runs",
                json={"item_crops": {"9": _encoded(_TINY)}},
                headers={"X-K12-CSRF": token},
            )
            self.assertEqual(refused.status_code, 409, refused.text)
            self.assertEqual(refused.json()["code"], "item_crops_invalid")
            self.assertEqual(len(app.state.loop.ai_runs.all_runs()), before)
            huge = b"\xff\xd8\xff" + (b"b" * 180_000)
            oversized = client.post(
                "/api/practice/intake/" + intake_id + "/ai-runs",
                json={"item_crops": {"1": _encoded(huge)}},
                headers={"X-K12-CSRF": token},
            )
            self.assertEqual(oversized.status_code, 413, oversized.text)
            self.assertEqual(oversized.json()["code"], "payload_too_large")
            self.assertNotIn(_encoded(huge), refused.text)
            started = client.post(
                "/api/practice/intake/" + intake_id + "/ai-runs",
                json={"item_crops": {"1": _encoded(_TINY)}},
                headers={"X-K12-CSRF": token},
            )
            self.assertEqual(started.status_code, 202, started.text)
            self.assertNotIn(_encoded(_TINY), started.text)


def _body(crops: dict[str, str]) -> bytes:
    import json

    return json.dumps({"item_crops": crops}).encode("utf-8")


def _encoded(blob: bytes) -> str:
    return base64.b64encode(blob).decode("ascii")


def _login(client: TestClient) -> str:
    response = client.post("/api/login", json={"username": ACTOR_TEACHER_ID, "secret": SYNTH_SECRET})
    if response.status_code != 200:
        raise AssertionError(response.status_code)
    return str(response.json()["csrf_token"])
