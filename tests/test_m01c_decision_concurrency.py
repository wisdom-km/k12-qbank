"""M01-C target behavior for P0-04, P0-05, and P0-06.

These tests describe the approved result. On the unfixed baseline they fail.
"""

from __future__ import annotations

import os
import unittest
import uuid
from dataclasses import replace
from datetime import datetime, timezone
from unittest import mock

from fastapi.testclient import TestClient

from backend.ai.domain.records import Run, Suggestion
from backend.bootstrap.http_app import create_app
from backend.bootstrap.synthetic import ACTOR_TEACHER_ID, SYNTH_SECRET
from backend.identity.domain.records import Grant, Student
from backend.kernel.result import Err
from backend.practice.application.follow_up import _select
from backend.practice.domain.item import ItemBox, PracticeItem

STUDENT_ID = "student-m01c"


class LateDecisionTest(unittest.TestCase):
    def test_late_old_correct_does_not_restore_the_verdict(self) -> None:
        app = _app()
        with TestClient(app) as client:
            token = _login(client)
            paper_id = _paper(app, client, token)
            _items(app, paper_id, (_item(paper_id, 1),))
            intake_id = _upload(client, token, paper_id, 1, "M01C-P05-A")
            _seed(app, intake_id, paper_id, (_fact(paper_id, 1, "correct", 0.91, "local", "run-p05"),), "run-p05")
            first = _decide(
                client,
                token,
                paper_id,
                1,
                {"action": "adopt", "operation_key": "op-correct", "expected_decision_id": ""},
            )
            first_id = _current(app, paper_id, 1).decision_id
            revised = _decide(
                client,
                token,
                paper_id,
                1,
                {
                    "action": "revise",
                    "verdict": "incorrect",
                    "operation_key": "op-incorrect",
                    "expected_decision_id": first_id,
                    "expected_intake_id": intake_id,
                },
            )
            late = _decide(
                client,
                token,
                paper_id,
                1,
                {
                    "action": "adopt",
                    "operation_key": "op-correct",
                    "expected_decision_id": first_id,
                    "expected_intake_id": intake_id,
                },
            )
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(revised.status_code, 200, revised.text)
        with self.subTest("status"):
            self.assertEqual(late.status_code, 409, late.text)
        with self.subTest("code"):
            self.assertEqual(late.json().get("code"), "decision_conflict")
        with self.subTest("kept"):
            self.assertEqual(_current(app, paper_id, 1).verdict, "incorrect")
            self.assertEqual(len(_history(app, paper_id)), 2)
        with self.subTest("conflict fields"):
            body = late.json()
            self.assertEqual(body.get("current_verdict"), "incorrect")
            self.assertTrue(body.get("current_decision_id"))
            self.assertEqual(body.get("current_intake_id"), intake_id)
            self.assertIn("needs_recheck", body)

    def test_superseded_operation_key_conflicts_without_an_expected_id(self) -> None:
        app = _app()
        with TestClient(app) as client:
            token = _login(client)
            paper_id = _paper(app, client, token)
            _items(app, paper_id, (_item(paper_id, 1),))
            intake_id = _upload(client, token, paper_id, 1, "M01C-P05-B")
            _seed(app, intake_id, paper_id, (_fact(paper_id, 1, "correct", 0.91, "local", "run-p05b"),), "run-p05b")
            _decide(client, token, paper_id, 1, {"action": "adopt", "operation_key": "op-old"})
            _decide(client, token, paper_id, 1, {"action": "revise", "verdict": "incorrect", "operation_key": "op-new"})
            late = _decide(client, token, paper_id, 1, {"action": "adopt", "operation_key": "op-old"})
        with self.subTest("status"):
            self.assertEqual(late.status_code, 409, late.text)
        with self.subTest("kept"):
            self.assertEqual(_current(app, paper_id, 1).verdict, "incorrect")

    def test_stale_intake_id_is_evidence_changed(self) -> None:
        app = _app()
        with TestClient(app) as client:
            token = _login(client)
            paper_id = _paper(app, client, token)
            _items(app, paper_id, (_item(paper_id, 1),))
            _upload(client, token, paper_id, 1, "M01C-P05-C")
            late = _decide(
                client,
                token,
                paper_id,
                1,
                {"action": "manual", "verdict": "incorrect", "expected_intake_id": "intake-gone"},
            )
        with self.subTest("status"):
            self.assertEqual(late.status_code, 409, late.text)
        with self.subTest("code"):
            self.assertEqual(late.json().get("code"), "evidence_changed")
        with self.subTest("unwritten"):
            self.assertIsNone(_current(app, paper_id, 1))

    def test_latest_expected_id_still_allows_a_correction(self) -> None:
        app = _app()
        with TestClient(app) as client:
            token = _login(client)
            paper_id = _paper(app, client, token)
            _items(app, paper_id, (_item(paper_id, 1),))
            intake_id = _upload(client, token, paper_id, 1, "M01C-P05-D")
            _seed(app, intake_id, paper_id, (_fact(paper_id, 1, "correct", 0.91, "local", "run-p05d"),), "run-p05d")
            _decide(client, token, paper_id, 1, {"action": "adopt", "operation_key": "op-d1", "expected_decision_id": ""})
            current_id = _current(app, paper_id, 1).decision_id
            revised = _decide(
                client,
                token,
                paper_id,
                1,
                {
                    "action": "revise",
                    "verdict": "incorrect",
                    "operation_key": "op-d2",
                    "expected_decision_id": current_id,
                    "expected_intake_id": intake_id,
                },
            )
        self.assertEqual(revised.status_code, 200, revised.text)
        self.assertEqual(revised.json()["verdict"], "incorrect")
        self.assertNotEqual(_current(app, paper_id, 1).decision_id, current_id)
        self.assertEqual(len(_history(app, paper_id)), 2)


class BatchPreviewTest(unittest.TestCase):
    def test_empty_adopt_body_is_refused(self) -> None:
        app = _app()
        with TestClient(app) as client:
            token = _login(client)
            paper_id = _confident_pair(app, client, token, "M01C-P04-EMPTY")
            taken = client.post(_bulk(paper_id), json={}, headers=_csrf(token))
        with self.subTest("status"):
            self.assertEqual(taken.status_code, 409, taken.text)
        with self.subTest("code"):
            self.assertEqual(taken.json().get("code"), "batch_preview_required")
        with self.subTest("unwritten"):
            self.assertIsNone(_current(app, paper_id, 1))
            self.assertIsNone(_current(app, paper_id, 2))

    def test_empty_items_are_refused(self) -> None:
        app = _app()
        with TestClient(app) as client:
            token = _login(client)
            paper_id = _confident_pair(app, client, token, "M01C-P04-NONE")
            taken = client.post(
                _bulk(paper_id),
                json={"expected_threshold": 0.6, "operation_key": "batch-empty", "items": []},
                headers=_csrf(token),
            )
        self.assertEqual(taken.status_code, 409, taken.text)
        self.assertEqual(taken.json().get("code"), "batch_preview_required")
        self.assertIsNone(_current(app, paper_id, 1))

    def test_lower_runtime_threshold_does_not_expand_the_preview(self) -> None:
        app = _app()
        with TestClient(app) as client:
            token = _login(client)
            paper_id = _paper(app, client, token)
            _items(app, paper_id, (_item(paper_id, 1), _item(paper_id, 2)))
            intake_id = _upload(client, token, paper_id, 1, "M01C-P04-THR")
            _seed(
                app,
                intake_id,
                paper_id,
                (
                    _fact(paper_id, 1, "correct", 0.95, "local", "run-thr"),
                    _fact(paper_id, 2, "correct", 0.70, "local", "run-thr"),
                ),
                "run-thr",
            )
            taken = client.post(
                _bulk(paper_id),
                json={
                    "expected_threshold": 0.9,
                    "operation_key": "batch-thr",
                    "items": [_preview(1, intake_id, "run-thr", "correct")],
                },
                headers=_csrf(token),
            )
        with self.subTest("written set"):
            self.assertEqual(taken.status_code, 200, taken.text)
            self.assertEqual(taken.json().get("order_nos"), [1])
        with self.subTest("not expanded"):
            self.assertIsNone(_current(app, paper_id, 2))

    def test_new_confident_item_aborts_the_whole_group(self) -> None:
        app = _app()
        with TestClient(app) as client:
            token = _login(client)
            paper_id = _paper(app, client, token)
            _items(app, paper_id, (_item(paper_id, 1), _item(paper_id, 2)))
            intake_id = _upload(client, token, paper_id, 1, "M01C-P04-GROW")
            _seed(app, intake_id, paper_id, (_fact(paper_id, 1, "correct", 0.95, "local", "run-old"),), "run-old", "2026-11-25T00:00:01Z")
            _seed(
                app,
                intake_id,
                paper_id,
                (
                    _fact(paper_id, 1, "correct", 0.95, "local", "run-new"),
                    _fact(paper_id, 2, "correct", 0.95, "local", "run-new"),
                ),
                "run-new",
                "2026-11-25T00:00:02Z",
            )
            taken = client.post(
                _bulk(paper_id),
                json={
                    "expected_threshold": 0.6,
                    "operation_key": "batch-grow",
                    "items": [_preview(1, intake_id, "run-old", "correct")],
                },
                headers=_csrf(token),
            )
        with self.subTest("status"):
            self.assertEqual(taken.status_code, 409, taken.text)
        with self.subTest("code"):
            self.assertEqual(taken.json().get("code"), "batch_preview_changed")
        with self.subTest("unwritten"):
            self.assertIsNone(_current(app, paper_id, 1))
            self.assertIsNone(_current(app, paper_id, 2))

    def test_replaced_photo_aborts_the_preview(self) -> None:
        app = _app()
        with TestClient(app) as client:
            token = _login(client)
            paper_id = _paper(app, client, token)
            _items(app, paper_id, (_item(paper_id, 1),))
            intake_id = _upload(client, token, paper_id, 1, "M01C-P04-PHOTO")
            _seed(app, intake_id, paper_id, (_fact(paper_id, 1, "correct", 0.95, "local", "run-photo"),), "run-photo")
            replaced = _upload(client, token, paper_id, 1, "M01C-P04-PHOTO-NEW", replace=True)
            taken = client.post(
                _bulk(paper_id),
                json={
                    "expected_threshold": 0.6,
                    "operation_key": "batch-photo",
                    "items": [_preview(1, intake_id, "run-photo", "correct")],
                },
                headers=_csrf(token),
            )
        self.assertNotEqual(replaced, intake_id)
        with self.subTest("status"):
            self.assertEqual(taken.status_code, 409, taken.text)
        with self.subTest("unwritten"):
            self.assertIsNone(_current(app, paper_id, 1))

    def test_manual_decision_aborts_a_preview_that_expected_none(self) -> None:
        app = _app()
        with TestClient(app) as client:
            token = _login(client)
            paper_id = _paper(app, client, token)
            _items(app, paper_id, (_item(paper_id, 1),))
            intake_id = _upload(client, token, paper_id, 1, "M01C-P04-MANUAL")
            _seed(app, intake_id, paper_id, (_fact(paper_id, 1, "correct", 0.95, "local", "run-manual"),), "run-manual")
            saved = _decide(client, token, paper_id, 1, {"action": "manual", "verdict": "incorrect"})
            taken = client.post(
                _bulk(paper_id),
                json={
                    "expected_threshold": 0.6,
                    "operation_key": "batch-manual",
                    "items": [_preview(1, intake_id, "run-manual", "correct")],
                },
                headers=_csrf(token),
            )
        self.assertEqual(saved.status_code, 200, saved.text)
        with self.subTest("status"):
            self.assertEqual(taken.status_code, 409, taken.text)
        with self.subTest("kept manual"):
            current = _current(app, paper_id, 1)
            self.assertEqual(current.source, "manual")
            self.assertEqual(current.verdict, "incorrect")

    def test_batch_adopt_refuses_a_page_without_a_photo(self) -> None:
        app = _app()
        with TestClient(app) as client:
            token = _login(client)
            paper_id = _paper(app, client, token)
            _items(app, paper_id, (_item(paper_id, 1, page_no=1), _item(paper_id, 2, page_no=2)))
            intake_id = _upload(client, token, paper_id, 1, "M01C-P04-NOPHOTO")
            _seed(
                app,
                intake_id,
                paper_id,
                (
                    _fact(paper_id, 1, "correct", 0.95, "local", "run-nophoto"),
                    _fact(paper_id, 2, "correct", 0.95, "local", "run-nophoto"),
                ),
                "run-nophoto",
            )
            taken = client.post(
                _bulk(paper_id),
                json={
                    "expected_threshold": 0.6,
                    "operation_key": "batch-nophoto",
                    "items": [_preview(2, intake_id, "run-nophoto", "correct")],
                },
                headers=_csrf(token),
            )
        with self.subTest("status"):
            self.assertEqual(taken.status_code, 409, taken.text)
        with self.subTest("reason"):
            reasons = {(row.get("order_no"), row.get("reason")) for row in taken.json().get("differences") or []}
            self.assertIn((2, "photo_missing"), reasons)
        with self.subTest("unwritten"):
            self.assertIsNone(_current(app, paper_id, 2))
            self.assertIsNone(_current(app, paper_id, 1))

    def test_span_item_without_page_two_refuses_a_manual_decision(self) -> None:
        app = _app()
        with TestClient(app) as client:
            token = _login(client)
            paper_id = _paper(app, client, token)
            _items(app, paper_id, _span_items(paper_id))
            _upload(client, token, paper_id, 1, "M01C-D01-SPAN-P1")
            missing = _decide(client, token, paper_id, 2, {"action": "manual", "verdict": "correct"})
            kept = _decide(client, token, paper_id, 1, {"action": "manual", "verdict": "incorrect"})
        with self.subTest("missing page"):
            self.assertEqual(missing.status_code, 409, missing.text)
            self.assertEqual(missing.json().get("code"), "intake_photo_required")
            self.assertIsNone(_current(app, paper_id, 2))
        with self.subTest("page one still grades"):
            self.assertEqual(kept.status_code, 200, kept.text)
            self.assertEqual(_current(app, paper_id, 1).verdict, "incorrect")

    def test_locked_reread_refuses_a_dependent_page_that_is_gone(self) -> None:
        from backend.practice.application.decide import save_decision

        app = _app()
        with TestClient(app) as client:
            token = _login(client)
            paper_id = _paper(app, client, token)
            _items(app, paper_id, _span_items(paper_id))
            _upload(client, token, paper_id, 1, "M01C-D01-LOCK-P1")
        result = save_decision(
            paper_id=paper_id,
            order_no=2,
            action="manual",
            verdict="correct",
            corrected_transcription="",
            comment="",
            actor_id=ACTOR_TEACHER_ID,
            actor_role="teacher",
            store=app.state.loop.practice,
            auth=app.state.loop.auth,
            items=app.state.loop.items,
            decisions=app.state.loop.decisions,
            facts={"received_pages": [1, 2]},
            logger=_SilentLog(),
            request_id="m01c-lock-photo",
            intake=_DropPage(2),
        )
        self.assertIsInstance(result, Err)
        self.assertEqual(result.code, "intake_photo_required")
        self.assertIsNone(_current(app, paper_id, 2))

    def test_replay_is_idempotent_until_a_later_revision(self) -> None:
        app = _app()
        with TestClient(app) as client:
            token = _login(client)
            paper_id = _confident_pair(app, client, token, "M01C-P04-REPLAY")
            review = client.get(_review(paper_id))
            preview = review.json()["adopt_preview"]
            body = {
                "expected_threshold": preview["expected_threshold"],
                "operation_key": "batch-replay",
                "items": preview["items"],
            }
            first = client.post(_bulk(paper_id), json=body, headers=_csrf(token))
            written = len(_history(app, paper_id))
            second = client.post(_bulk(paper_id), json=body, headers=_csrf(token))
            current = _current(app, paper_id, 1)
            revised = _decide(
                client,
                token,
                paper_id,
                1,
                {
                    "action": "manual",
                    "verdict": "incorrect",
                    "operation_key": "op-after-batch",
                    "expected_decision_id": current.decision_id,
                    "expected_intake_id": current.evidence_intake_id,
                },
            )
            third = client.post(_bulk(paper_id), json=body, headers=_csrf(token))
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(second.status_code, 200, second.text)
        self.assertEqual(len(_history(app, paper_id)), written + 1)
        self.assertEqual(revised.status_code, 200, revised.text)
        with self.subTest("changed batch"):
            self.assertEqual(third.status_code, 409, third.text)
            self.assertEqual(third.json().get("code"), "batch_preview_changed")
            self.assertEqual(_current(app, paper_id, 1).verdict, "incorrect")
            self.assertEqual(len(_history(app, paper_id)), written + 1)

    def test_replacing_only_page_two_rejects_the_pinned_preview(self) -> None:
        app = _app()
        with TestClient(app) as client:
            token = _login(client)
            paper_id = _paper(app, client, token)
            _items(app, paper_id, _span_items(paper_id))
            first_intake = _upload(client, token, paper_id, 1, "M01C-P04-PIN-P1")
            second_intake = _upload(client, token, paper_id, 2, "M01C-P04-PIN-P2")
            _seed(
                app,
                first_intake,
                paper_id,
                (
                    _fact(paper_id, 1, "correct", 0.95, "local", "run-pin-1"),
                    _fact(paper_id, 2, "correct", 0.95, "local", "run-pin-1"),
                ),
                "run-pin-1",
            )
            _seed(
                app,
                second_intake,
                paper_id,
                (_fact(paper_id, 3, "incorrect", 0.95, "local", "run-pin-2"),),
                "run-pin-2",
                "2026-11-25T00:00:02Z",
            )
            preview = client.get(_review(paper_id)).json()["adopt_preview"]
            pinned = {item["order_no"]: item for item in preview["items"]}
            body = {
                "expected_threshold": preview["expected_threshold"],
                "operation_key": "batch-span-pin",
                "items": preview["items"],
            }
            adopted = client.post(_bulk(paper_id), json=body, headers=_csrf(token))
            written = len(_history(app, paper_id))
            replay = client.post(_bulk(paper_id), json=body, headers=_csrf(token))
            replaced = client.put(
                _intake(paper_id, 2) + "&replace=true",
                content=_jpeg("M01C-P04-PIN-P2-NEW"),
                headers={"Content-Type": "image/jpeg", "X-K12-CSRF": token},
            )
            taken = client.post(_bulk(paper_id), json=body, headers=_csrf(token))
        self.assertEqual(sorted(pinned), [1, 2, 3])
        self.assertEqual(
            [(row["page_no"], row["intake_id"]) for row in pinned[2]["page_intakes"]],
            [(1, first_intake), (2, second_intake)],
        )
        self.assertEqual(adopted.status_code, 200, adopted.text)
        self.assertEqual(replay.status_code, 200, replay.text)
        self.assertEqual(len(_history(app, paper_id)), written)
        self.assertEqual(replaced.status_code, 200, replaced.text)
        with self.subTest("page two pin"):
            self.assertEqual(taken.status_code, 409, taken.text)
            reasons = {(row.get("order_no"), row.get("reason")) for row in taken.json().get("differences") or []}
            self.assertIn((2, "photo_changed"), reasons)
        with self.subTest("unwritten"):
            self.assertEqual(len(_history(app, paper_id)), written)
            self.assertTrue(_current(app, paper_id, 2).needs_recheck)


class RecheckTest(unittest.TestCase):
    def test_replacing_page_two_marks_only_the_dependent_items(self) -> None:
        app = _app()
        with TestClient(app) as client:
            token = _login(client)
            paper_id, intakes = _confirmed_span(app, client, token, "M01C-P06-MARK")
            replaced = client.put(
                _intake(paper_id, 2) + "&replace=true",
                content=_jpeg("M01C-P06-MARK-NEW"),
                headers={"Content-Type": "image/jpeg", "X-K12-CSRF": token},
            )
            review = client.get(_review(paper_id))
        self.assertEqual(replaced.status_code, 200, replaced.text)
        body = replaced.json()
        with self.subTest("upload recheck"):
            self.assertEqual(body.get("recheck_required"), True)
            self.assertEqual(body.get("recheck_orders"), [2, 3])
            self.assertEqual(body.get("affected_orders"), [2, 3])
        with self.subTest("done"):
            self.assertFalse(review.json()["done"])
        with self.subTest("flags"):
            payload = review.json()
            by_order = {item["order_no"]: item for item in payload["items"]}
            self.assertEqual(payload.get("recheck_orders"), [2, 3])
            self.assertTrue(by_order[2].get("needs_recheck"))
            self.assertTrue(by_order[3].get("needs_recheck"))
            self.assertFalse(by_order[1].get("needs_recheck"))
            self.assertEqual(by_order[1]["decision"]["verdict"], "correct")
            self.assertEqual(by_order[3]["decision"]["verdict"], "incorrect")
            self.assertEqual(by_order[3].get("current_intake_id"), body.get("intake_id"))
        with self.subTest("history kept"):
            self.assertEqual(len(_history(app, paper_id)), 3)
            self.assertEqual(_current(app, paper_id, 1).verdict, "correct")
        self.assertNotEqual(intakes[2], body.get("intake_id"))

    def test_same_bytes_do_not_mark_recheck(self) -> None:
        app = _app()
        with TestClient(app) as client:
            token = _login(client)
            paper_id, intakes = _confirmed_span(app, client, token, "M01C-P06-SAME")
            replaced = client.put(
                _intake(paper_id, 2) + "&replace=true",
                content=_jpeg("M01C-P06-SAME-P2"),
                headers={"Content-Type": "image/jpeg", "X-K12-CSRF": token},
            )
            review = client.get(_review(paper_id))
        self.assertEqual(replaced.status_code, 200, replaced.text)
        body = replaced.json()
        with self.subTest("duplicate"):
            self.assertTrue(body.get("duplicate"))
            self.assertEqual(body.get("intake_id"), intakes[2])
        with self.subTest("no recheck"):
            self.assertEqual(body.get("recheck_required"), False)
            self.assertEqual(body.get("recheck_orders"), [])
            self.assertTrue(review.json()["done"])
            self.assertEqual(review.json().get("recheck_count"), 0)

    def test_new_ai_run_does_not_restore_done(self) -> None:
        app = _app()
        with TestClient(app) as client:
            token = _login(client)
            paper_id, _intakes = _confirmed_span(app, client, token, "M01C-P06-AI")
            replaced = client.put(
                _intake(paper_id, 2) + "&replace=true",
                content=_jpeg("M01C-P06-AI-NEW"),
                headers={"Content-Type": "image/jpeg", "X-K12-CSRF": token},
            )
            new_intake = str(replaced.json()["intake_id"])
            _seed(
                app,
                new_intake,
                paper_id,
                (
                    _fact(paper_id, 2, "incorrect", 0.99, "local", "run-rerun"),
                    _fact(paper_id, 3, "correct", 0.99, "local", "run-rerun"),
                ),
                "run-rerun",
                "2026-11-26T00:00:02Z",
            )
            review = client.get(_review(paper_id))
        payload = review.json()
        by_order = {item["order_no"]: item for item in payload["items"]}
        with self.subTest("done stays false"):
            self.assertFalse(payload["done"])
        with self.subTest("flags stay"):
            self.assertTrue(by_order[2].get("needs_recheck"))
            self.assertTrue(by_order[3].get("needs_recheck"))
            self.assertFalse(by_order[1].get("needs_recheck"))
        with self.subTest("verdicts stay"):
            self.assertEqual(by_order[2]["decision"]["verdict"], "incorrect")
            self.assertEqual(by_order[3]["decision"]["verdict"], "incorrect")

    def test_same_verdict_reconfirm_after_replace_writes_a_new_version(self) -> None:
        app = _app()
        with TestClient(app) as client:
            token = _login(client)
            paper_id, _intakes = _confirmed_span(app, client, token, "M01C-P06-RECONFIRM")
            replaced = client.put(
                _intake(paper_id, 2) + "&replace=true",
                content=_jpeg("M01C-P06-RECONFIRM-NEW"),
                headers={"Content-Type": "image/jpeg", "X-K12-CSRF": token},
            )
            new_intake = str(replaced.json()["intake_id"])
            before = _current(app, paper_id, 3).decision_id
            saved = _decide(
                client,
                token,
                paper_id,
                3,
                {
                    "action": "manual",
                    "verdict": "incorrect",
                    "operation_key": "op-reconfirm",
                    "expected_decision_id": before,
                    "expected_intake_id": new_intake,
                },
            )
        self.assertEqual(saved.status_code, 200, saved.text)
        after = _current(app, paper_id, 3)
        with self.subTest("new version"):
            self.assertNotEqual(after.decision_id, before)
        with self.subTest("cleared"):
            self.assertFalse(getattr(after, "needs_recheck", True))
            self.assertEqual(len([row for row in _history(app, paper_id) if row.order_no == 3]), 2)

    def test_follow_up_excludes_items_that_need_recheck(self) -> None:
        app = _app()
        with TestClient(app) as client:
            token = _login(client)
            paper_id, _intakes = _confirmed_span(app, client, token, "M01C-P06-FOLLOW")
            client.put(
                _intake(paper_id, 2) + "&replace=true",
                content=_jpeg("M01C-P06-FOLLOW-NEW"),
                headers={"Content-Type": "image/jpeg", "X-K12-CSRF": token},
            )
        paper = app.state.loop.practice.get_paper(paper_id)
        rows = tuple(app.state.loop.items.items_of(paper_id))
        current = tuple(app.state.loop.decisions.currents(paper_id))
        auto = _select([], rows, paper, current)
        explicit = _select([3], rows, paper, current)
        with self.subTest("auto"):
            self.assertIsInstance(auto, Err)
            self.assertEqual(getattr(auto, "code", ""), "no_retry_items")
        with self.subTest("explicit"):
            self.assertIsInstance(explicit, Err)
            self.assertEqual(getattr(explicit, "code", ""), "decision_needs_recheck")

    def test_old_operation_key_does_not_clear_recheck(self) -> None:
        app = _app()
        with TestClient(app) as client:
            token = _login(client)
            paper_id = _paper(app, client, token)
            _items(app, paper_id, _span_items(paper_id))
            _upload(client, token, paper_id, 1, "M01C-P06-KEY-P1")
            _upload(client, token, paper_id, 2, "M01C-P06-KEY-P2")
            saved = _decide(
                client,
                token,
                paper_id,
                2,
                {"action": "manual", "verdict": "incorrect", "operation_key": "op-keep-recheck"},
            )
            replaced = client.put(
                _intake(paper_id, 2) + "&replace=true",
                content=_jpeg("M01C-P06-KEY-NEW"),
                headers={"Content-Type": "image/jpeg", "X-K12-CSRF": token},
            )
            before = _current(app, paper_id, 2)
            replay = _decide(
                client,
                token,
                paper_id,
                2,
                {
                    "action": "manual",
                    "verdict": "correct",
                    "operation_key": "op-keep-recheck",
                    "expected_decision_id": before.decision_id,
                },
            )
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(replaced.status_code, 200, replaced.text)
        self.assertTrue(before.needs_recheck)
        self.assertEqual(replay.status_code, 200, replay.text)
        after = _current(app, paper_id, 2)
        self.assertEqual(after.decision_id, before.decision_id)
        self.assertTrue(after.needs_recheck)
        self.assertEqual(after.verdict, "incorrect")
        self.assertEqual(len([row for row in _history(app, paper_id) if row.order_no == 2]), 1)

    def test_empty_items_mark_every_current_decision(self) -> None:
        app = _app()
        with TestClient(app) as client:
            token = _login(client)
            paper_id, _intakes = _confirmed_span(app, client, token, "M01C-R08-EMPTY")
            _items(app, paper_id, ())
            replaced = client.put(
                _intake(paper_id, 1) + "&replace=true",
                content=_jpeg("M01C-R08-EMPTY-NEW"),
                headers={"Content-Type": "image/jpeg", "X-K12-CSRF": token},
            )
            review = client.get(_review(paper_id))
        self.assertEqual(replaced.status_code, 200, replaced.text)
        body = replaced.json()
        self.assertEqual(body.get("recheck_required"), True)
        self.assertEqual(body.get("recheck_orders"), [1, 2, 3])
        self.assertTrue(all(_current(app, paper_id, order).needs_recheck for order in (1, 2, 3)))
        self.assertFalse(review.json()["done"])

    def test_invalid_page_mapping_marks_every_current_decision(self) -> None:
        app = _app()
        with TestClient(app) as client:
            token = _login(client)
            paper_id, _intakes = _confirmed_span(app, client, token, "M01C-R08-MAP")
            rows = _span_items(paper_id)
            _items(app, paper_id, (rows[0], replace(rows[1], page_no=0), rows[2]))
            replaced = client.put(
                _intake(paper_id, 2) + "&replace=true",
                content=_jpeg("M01C-R08-MAP-NEW"),
                headers={"Content-Type": "image/jpeg", "X-K12-CSRF": token},
            )
            review = client.get(_review(paper_id))
        self.assertEqual(replaced.status_code, 200, replaced.text)
        body = replaced.json()
        self.assertEqual(body.get("recheck_required"), True)
        self.assertEqual(sorted(body.get("recheck_orders") or []), [1, 2, 3])
        payload = review.json()
        self.assertFalse(payload["done"])
        self.assertTrue(all(item["needs_recheck"] for item in payload["items"]))
        self.assertTrue(all(_current(app, paper_id, order).needs_recheck for order in (1, 2, 3)))


def _app() -> object:
    env = {
        "K12_LOG_FILE": "0",
        "K12_PAPER_QR": "on",
        "K12_PG_DSN": "",
        "K12_ENV": "development",
        "K12_AI_PROVIDER": "mock",
        "K12_AI_MOCK": "ok",
        "K12_AI_REVIEW_THRESHOLD": "0.6",
    }
    with mock.patch.dict(os.environ, env, clear=False):
        return create_app(seed=True)


def _login(client: TestClient) -> str:
    response = client.post("/api/login", json={"username": ACTOR_TEACHER_ID, "secret": SYNTH_SECRET})
    if response.status_code != 200:
        raise AssertionError(response.status_code)
    return str(response.json()["csrf_token"])


def _csrf(token: str) -> dict[str, str]:
    return {"X-K12-CSRF": token}


def _paper(app: object, client: TestClient, token: str) -> str:
    _plant(app)
    published = client.post("/api/catalog/q-v1/publish", headers=_csrf(token))
    if published.status_code != 200:
        raise AssertionError(published.text)
    opened = client.post(
        "/api/practice/papers",
        json={
            "student_id": STUDENT_ID,
            "subject_id": "math",
            "question_version_id": "q-v1",
            "review_version_id": "rev-1",
        },
        headers=_csrf(token),
    )
    if opened.status_code != 200:
        raise AssertionError(opened.text)
    return str(opened.json()["paper_id"])


def _items(app: object, paper_id: str, rows: tuple[PracticeItem, ...]) -> None:
    app.state.loop.items.set_items(paper_id, rows)  # type: ignore[attr-defined]


def _item(paper_id: str, order_no: int, page_no: int = 1) -> PracticeItem:
    return PracticeItem(
        paper_id=paper_id,
        order_no=order_no,
        question_version_id="q-v1",
        answer_version_id="a-v1",
        stem_text="计算：(-3)+5",
        answer_text="2",
        page_no=page_no,
    )


def _span_items(paper_id: str) -> tuple[PracticeItem, ...]:
    def box(box_no: int, page_no: int) -> ItemBox:
        return ItemBox(box_no=box_no, page_no=page_no, x=10, y=10, w=40, h=20, kind="answer")

    return (
        PracticeItem(
            paper_id=paper_id,
            order_no=1,
            question_version_id="q-v1",
            answer_version_id="a-v1",
            stem_text="甲",
            answer_text="2",
            page_no=1,
            slot_span=1,
            boxes=(box(1, 1),),
        ),
        PracticeItem(
            paper_id=paper_id,
            order_no=2,
            question_version_id="q-v1",
            answer_version_id="a-v1",
            stem_text="乙",
            answer_text="2",
            page_no=1,
            slot_span=2,
            boxes=(box(1, 1), box(2, 2)),
        ),
        PracticeItem(
            paper_id=paper_id,
            order_no=3,
            question_version_id="q-v1",
            answer_version_id="a-v1",
            stem_text="丙",
            answer_text="2",
            page_no=2,
            slot_span=1,
            boxes=(box(1, 2),),
        ),
    )


def _confirmed_span(app: object, client: TestClient, token: str, marker: str) -> tuple[str, dict[int, str]]:
    paper_id = _paper(app, client, token)
    _items(app, paper_id, _span_items(paper_id))
    first = _upload(client, token, paper_id, 1, marker + "-P1")
    second = _upload(client, token, paper_id, 2, marker + "-P2")
    _decide(client, token, paper_id, 1, {"action": "manual", "verdict": "correct"})
    _decide(client, token, paper_id, 2, {"action": "manual", "verdict": "incorrect"})
    _decide(client, token, paper_id, 3, {"action": "manual", "verdict": "incorrect"})
    return paper_id, {1: first, 2: second}


def _confident_pair(app: object, client: TestClient, token: str, marker: str) -> str:
    paper_id = _paper(app, client, token)
    _items(app, paper_id, (_item(paper_id, 1), _item(paper_id, 2)))
    intake_id = _upload(client, token, paper_id, 1, marker)
    _seed(
        app,
        intake_id,
        paper_id,
        (
            _fact(paper_id, 1, "correct", 0.95, "local", "run-pair"),
            _fact(paper_id, 2, "correct", 0.95, "local", "run-pair"),
        ),
        "run-pair",
    )
    return paper_id


def _upload(client: TestClient, token: str, paper_id: str, page_no: int, marker: str, replace: bool = False) -> str:
    suffix = "&replace=true" if replace else ""
    uploaded = client.put(
        _intake(paper_id, page_no) + suffix,
        content=_jpeg(marker),
        headers={"Content-Type": "image/jpeg", "X-K12-CSRF": token},
    )
    if uploaded.status_code != 200:
        raise AssertionError(uploaded.text)
    return str(uploaded.json()["intake_id"])


def _intake(paper_id: str, page_no: int) -> str:
    return "/api/practice/papers/" + paper_id + "/pages/" + str(page_no) + "/intake?located_by=manual"


def _seed(
    app: object,
    intake_id: str,
    paper_id: str,
    facts: tuple[Suggestion, ...],
    run_id: str,
    finished_at: str = "2026-11-25T00:00:01Z",
) -> None:
    app.state.loop.ai_runs.insert(  # type: ignore[attr-defined]
        Run(
            run_id=run_id,
            intake_id=intake_id,
            provider="mock",
            model="mock",
            prompt_version="transcribe-v1/judge-v1",
            status="succeeded",
            started_at="2026-11-25T00:00:00Z",
            finished_at=finished_at,
            external_match="unread",
            page_match="unread",
            suggestions=facts,
        )
    )


def _fact(paper_id: str, order_no: int, verdict: str, confidence: float, judged_by: str, run_id: str) -> Suggestion:
    return Suggestion(
        run_id=run_id,
        paper_id=paper_id,
        order_no=order_no,
        transcription="2",
        unreadable=False,
        confidence=confidence,
        verdict=verdict,
        reason="与标准答案一致",
        judged_by=judged_by,
    )


def _preview(order_no: int, intake_id: str, run_id: str, verdict: str) -> dict[str, object]:
    return {
        "order_no": order_no,
        "intake_id": intake_id,
        "ai_run_id": run_id,
        "verdict": verdict,
        "expected_decision_id": "",
    }


def _decide(client: TestClient, token: str, paper_id: str, order_no: int, body: dict[str, str]) -> object:
    url = "/api/practice/papers/" + paper_id + "/items/" + str(order_no) + "/decision"
    return client.put(url, json=body, headers=_csrf(token))


def _review(paper_id: str) -> str:
    return "/api/practice/papers/" + paper_id + "/review"


def _bulk(paper_id: str) -> str:
    return "/api/practice/papers/" + paper_id + "/decisions/adopt-confident"


def _current(app: object, paper_id: str, order_no: int) -> object:
    return app.state.loop.decisions.current(paper_id, order_no)  # type: ignore[attr-defined]


def _history(app: object, paper_id: str) -> tuple[object, ...]:
    return tuple(app.state.loop.decisions.history(paper_id))  # type: ignore[attr-defined]


def _jpeg(marker: str) -> bytes:
    return b"\xff\xd8" + marker.encode("ascii") + b"\xff\xd9"


class _SilentLog:
    def log(self, event: object) -> None:
        return


class _DropPage:
    def __init__(self, missing_page: int) -> None:
        self.missing_page = missing_page

    def current_unlocked(self, paper_id: str, page_no: int) -> object | None:
        if page_no == self.missing_page:
            return None
        return _LiveIntake("intake-lock-" + str(page_no))


class _LiveIntake:
    def __init__(self, intake_id: str) -> None:
        self.intake_id = intake_id
        self.archived_at = None
        self.superseded_at = None


def _plant(app: object) -> None:
    identity = app.state.loop.identity  # type: ignore[attr-defined]
    if getattr(identity, "students", None) is not None:
        _plant_into(identity)
        return
    opener = app.state.loop.opener  # type: ignore[attr-defined]
    with opener() as database:
        _plant_into(database)


def _plant_into(database: object) -> None:
    now = datetime.now(timezone.utc)
    students = database.students  # type: ignore[attr-defined]
    if students.by_id(STUDENT_ID) is not None:
        return
    students.insert(
        Student(
            student_id=STUDENT_ID,
            external_id="synth-m01c",
            name="m01c-student",
            grade="g7",
            subject_id="math",
            status="active",
            created_by=ACTOR_TEACHER_ID,
            created_at=now,
            updated_at=now,
        )
    )
    database.grants.insert(  # type: ignore[attr-defined]
        Grant(
            grant_id=str(uuid.uuid4()),
            teacher_id=ACTOR_TEACHER_ID,
            student_id=STUDENT_ID,
            subject_id="math",
            granted_by=ACTOR_TEACHER_ID,
            granted_at=now,
        )
    )
