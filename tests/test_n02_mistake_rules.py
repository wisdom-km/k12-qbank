"""N02: one conclusion, one mistake change. A second click or a changed mind must not distort the record."""

from __future__ import annotations

import os
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from types import SimpleNamespace
from unittest import mock
from urllib.parse import urlsplit

from fastapi.testclient import TestClient

from backend.bootstrap.synthetic import ACTOR_TEACHER_ID
from backend.practice.application.mistake_backfill import backfill_mistakes
from backend.practice.application.paper_access import granted_pairs, may_open_paper, may_read_student
from backend.practice.domain.decision import TeacherDecision
from tests.test_m05a_mistake_center import _app, _csrf, _decide, _issue_body, _login, _pg_app, _upload, _world


class AccessRuleTest(unittest.TestCase):
    def test_paper_opens_only_for_its_teacher_with_a_live_grant_or_for_an_admin(self) -> None:
        paper = SimpleNamespace(teacher_id="t1", student_id="s1", subject_id="math")
        granted = SimpleNamespace(allow=lambda *key: key == ("t1", "s1", "math") or key == ("t2", "s1", "math"))
        revoked = SimpleNamespace(allow=lambda *key: False)
        self.assertTrue(may_open_paper(granted, "teacher", "t1", paper))
        self.assertFalse(may_open_paper(granted, "teacher", "t2", paper))
        self.assertFalse(may_open_paper(revoked, "teacher", "t1", paper))
        self.assertTrue(may_open_paper(revoked, "admin", "a", paper))
        self.assertFalse(may_open_paper(granted, "student", "t1", paper))
        self.assertFalse(may_read_student(granted, "", "t1", "s1", "math"))

    def test_list_scope_drops_revoked_and_foreign_grants(self) -> None:
        def grant(teacher: str, student: str, revoked: object) -> object:
            return SimpleNamespace(teacher_id=teacher, student_id=student, subject_id="math", revoked_at=revoked)

        grants = SimpleNamespace(list_all=lambda: (grant("t1", "s1", None), grant("t1", "s2", "x"), grant("t2", "s3", None)))
        self.assertEqual(granted_pairs(grants, "t1"), {("s1", "math")})


class MistakeRulesTest(unittest.TestCase):
    def test_rules_hold_in_memory(self) -> None:
        _rules(self, _app())


class MistakeRulesPgTest(unittest.TestCase):
    def setUp(self) -> None:
        dsn = os.environ.get("K12_PG_DSN", "").strip()
        if not dsn:
            self.skipTest("K12_PG_DSN is not set")
        name = urlsplit(dsn).path.strip("/").split("/")[-1]
        if name in {"k12", "k12_trial"} and os.environ.get("GITHUB_ACTIONS", "") == "":
            self.fail("refusing a local database")

    def test_rules_hold_in_postgres(self) -> None:
        _rules(self, _pg_app())


def _rules(test: unittest.TestCase, app: object) -> None:
    with TestClient(app) as client:  # type: ignore[arg-type]
        token = _login(client, ACTOR_TEACHER_ID)
        world = _world(app, client, token)
        _decide(client, token, world["paper_id"], 1, {"action": "manual", "verdict": "incorrect"})
        mistake_id = str(_listed(client, world)["items"][0]["mistake_id"])
        with test.subTest("a changed verdict on the same answer is one error"):
            _regrade_counts_once(test, client, token, mistake_id)
        with test.subTest("two clicks issue one paper"):
            verification_id = _two_clicks(test, client, token, world, mistake_id)
        with test.subTest("deleting the unused paper frees the mistake"):
            _deleted_paper_frees(test, client, token, mistake_id, verification_id)
        with test.subTest("a stale row is refused"):
            _stale_row_refused(test, app, client, token, mistake_id)
        with test.subTest("reading the list never writes"):
            _reading_never_writes(test, app, client, token, world)


def _regrade_counts_once(test: unittest.TestCase, client: TestClient, token: str, mistake_id: str) -> None:
    paper_id = _issue(client, token, mistake_id, "issue-correction", {}).json()["paper_id"]
    _upload(client, token, paper_id)
    seen = []
    for verdict in ("incorrect", "partial", "correct", "incorrect", "correct"):
        saved = _decide(client, token, paper_id, 1, {"action": "manual", "verdict": verdict, "comment": "c" + str(len(seen))})
        test.assertEqual(saved.status_code, 200, saved.text)
        row = client.get("/api/practice/mistakes/" + mistake_id).json()
        seen.append((row["repeat_error_count"], row["lifecycle_status"]))
    wrong, right = (1, "pending_correction"), (0, "corrected")
    test.assertEqual(seen, [wrong, wrong, right, wrong, right])


def _two_clicks(test: unittest.TestCase, client: TestClient, token: str, world: dict[str, str], mistake_id: str) -> str:
    body = {"question_version_id": world["other_id"], "operation_key": "n02-" + uuid.uuid4().hex[:8]}
    with ThreadPoolExecutor(2) as pool:
        both = [job.result() for job in [pool.submit(_issue, client, token, mistake_id, "issue-verification", body) for _ in range(2)]]
    test.assertEqual([row.status_code for row in both], [200, 200], [row.text for row in both])
    papers = {row.json()["paper_id"] for row in both}
    test.assertEqual(len(papers), 1)
    paper_id = papers.pop()
    test.assertEqual(client.get("/api/practice/mistakes/" + mistake_id).json()["verification_paper_id"], paper_id)
    other = _issue(client, token, mistake_id, "issue-verification", {**body, "paper_title": "另一张"})
    test.assertEqual((other.status_code, other.json()["code"]), (409, "batch_intent_conflict"))
    return str(paper_id)


def _deleted_paper_frees(test: unittest.TestCase, client: TestClient, token: str, mistake_id: str, paper_id: str) -> None:
    test.assertEqual(client.get("/api/practice/mistakes/" + mistake_id).json()["lifecycle_status"], "pending_verification")
    gone = client.delete("/api/practice/papers/" + paper_id, headers=_csrf(token))
    test.assertEqual(gone.status_code, 200, gone.text)
    row = client.get("/api/practice/mistakes/" + mistake_id).json()
    test.assertEqual((row["verification_paper_id"], row["lifecycle_status"]), ("", "corrected"))
    test.assertIn("paper_withdrawn", {event["event_type"] for event in row["events"]})


def _stale_row_refused(test: unittest.TestCase, app: object, client: TestClient, token: str, mistake_id: str) -> None:
    store = app.state.loop.mistakes  # type: ignore[attr-defined]
    old = store.get(mistake_id)
    test.assertTrue(store.commit(replace(old, ai_explanation="n02"), None, insert=False, base=old))
    test.assertFalse(store.commit(replace(old, teacher_analysis="late"), None, insert=False, base=old))
    body = {"cause_category": "concept", "teacher_analysis": "慢了一步"}
    with mock.patch.object(type(store), "commit", return_value=False):
        late = client.put("/api/practice/mistakes/" + mistake_id + "/analysis", json=body, headers=_csrf(token))
    test.assertEqual((late.status_code, late.json()["code"]), (409, "mistake_changed"), late.text)
    test.assertEqual(store.get(mistake_id).ai_explanation, "n02")


def _reading_never_writes(test: unittest.TestCase, app: object, client: TestClient, token: str, world: dict[str, str]) -> None:
    loop = app.state.loop  # type: ignore[attr-defined]
    paper_id = str(client.post("/api/practice/papers", json=_issue_body(world, 1), headers=_csrf(token)).json()["paper_id"])
    _upload(client, token, paper_id)
    loop.decisions.replace(TeacherDecision(
        decision_id="decision-n02-" + uuid.uuid4().hex, paper_id=paper_id, order_no=1, verdict="incorrect",
        source="manual", decided_by=ACTOR_TEACHER_ID, decided_at="2026-12-15T00:00:00Z",
    ))
    before = _listed(client, world)["total"]
    with mock.patch.object(type(loop.mistakes), "commit", side_effect=AssertionError("a read wrote")):
        test.assertEqual(_listed(client, world)["total"], before)
    stores = (loop.mistakes, loop.decisions, loop.practice, loop.items, loop.intake)
    test.assertGreaterEqual(backfill_mistakes(*stores), 1)
    test.assertEqual(backfill_mistakes(*stores), 0)
    test.assertEqual(_listed(client, world)["total"], before + 1)
    test.assertTrue(all(row["stem"] for row in _listed(client, world)["items"]))


def _issue(client: TestClient, token: str, mistake_id: str, action: str, body: dict[str, str]) -> object:
    return client.post("/api/practice/mistakes/" + mistake_id + "/" + action, json=body, headers=_csrf(token))


def _listed(client: TestClient, world: dict[str, str]) -> dict[str, object]:
    found = client.get("/api/practice/mistakes", params={"student_id": world["student_id"]})
    assert found.status_code == 200, found.text
    return found.json()


if __name__ == "__main__":
    unittest.main()
