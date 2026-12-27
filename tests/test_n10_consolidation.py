"""N10: confirmed mistakes become one printed sheet per student, and marking the sheet moves them on."""

from __future__ import annotations

import json
import os
import unittest
import uuid

from fastapi.testclient import TestClient

from backend.knowledge.models import QuestionKnowledge
from backend.practice.domain.flow_layout import _content
from backend.practice.domain.layout_params import load_layout
from backend.practice.domain.paper_heading import heading_rows
from tests.test_m05a_mistake_center import _app, _clone, _csrf, _decide, _login, _pg_app, _world
from tests.test_m05a_mistake_center import ACTOR_TEACHER_ID, STUDENT_NAME

WEAK = "/api/practice/consolidation/weak-points"
PREVIEW = "/api/practice/consolidation/preview"
PAPERS = "/api/practice/consolidation/papers"


class HeadingTests(unittest.TestCase):
    def test_heading_stays_between_the_number_and_the_first_question(self) -> None:
        params = load_layout()
        area = _content(params)
        self.assertEqual(heading_rows((), params), [])
        for names in (("有理数加法",), tuple(f"很长的知识点名称第{i}个" for i in range(60))):
            rows = heading_rows(names, params)
            self.assertTrue(rows)
            for text, _x, y, size in rows:
                self.assertGreaterEqual(float(y), area.top)
                self.assertLess(float(y) + float(size), params.header_y)
                self.assertTrue(text)
        self.assertIn("等 60 个", "".join(str(row[0]) for row in rows))


class MemoryTests(unittest.TestCase):
    def test_sheet_loop(self) -> None:
        _cover(self, _app())

    def test_no_grant(self) -> None:
        _refusals(self, _app())


@unittest.skipUnless(os.environ.get("K12_PG_DSN", "").strip(), "PostgreSQL only")
class PostgresTests(unittest.TestCase):
    def test_sheet_loop(self) -> None:
        _cover(self, _pg_app())

    def test_no_grant(self) -> None:
        _refusals(self, _pg_app())


def _cover(test: unittest.TestCase, app: object) -> None:
    client = TestClient(app)
    token = _login(client, ACTOR_TEACHER_ID)
    world = _world(app, client, token)
    student, subject, point = world["student_id"], world["subject_id"], world["point_id"]
    base = _prerequisite(app, client, token, world)
    before = _row(client, subject, student)
    test.assertIsNone(before)
    _decide(client, token, world["paper_id"], 1, {"action": "manual", "verdict": "incorrect"})
    row = _row(client, subject, student)
    test.assertEqual([item["point_id"] for item in row["points"]], [point])
    test.assertEqual(row["points"][0]["wrong_count"], 1)
    test.assertEqual(row["unlabeled_count"], 0)

    count = app.state.loop.practice.paper_count()
    ask = {"subject_id": subject, "per_point": 2, "students": [{"student_id": student, "point_ids": [point]}]}
    shown = client.post(PREVIEW, json=ask, headers=_csrf(token))
    test.assertEqual(shown.status_code, 200, shown.text)
    sheet = shown.json()["students"][0]
    test.assertEqual(app.state.loop.practice.paper_count(), count)
    kinds = [(item["kind"], item["question_version_id"]) for item in sheet["items"]]
    test.assertEqual(kinds[0], ("redo", world["source_id"]))
    test.assertEqual(kinds[1], ("practice", world["other_id"]))
    test.assertEqual(kinds[2], ("practice", base["question_id"]))
    test.assertEqual(sheet["gaps"][0]["missing_count"], 1)
    test.assertEqual(sheet["prerequisites"][0]["point_id"], base["point_id"])
    test.assertFalse(sheet["prerequisites"][0]["weak"])

    body = _issue_body(subject, sheet)
    made = client.post(PAPERS, json=body, headers=_csrf(token))
    test.assertEqual(made.status_code, 200, made.text)
    test.assertEqual(made.json()["unlinked"], {})
    test.assertTrue(made.json()["heading_printed"])
    paper_id = made.json()["results"][0]["paper_id"]
    paper = app.state.loop.practice.get_paper(paper_id)
    printed = json.loads(paper.layout_params)["heading"]
    test.assertIn("要巩固的知识点", printed[0][0])
    test.assertNotIn(STUDENT_NAME, paper.layout_params)
    again = client.post(PAPERS, json=body, headers=_csrf(token))
    test.assertEqual(again.status_code, 200, again.text)
    test.assertEqual(again.json()["results"][0]["paper_id"], paper_id)
    test.assertEqual(app.state.loop.practice.paper_count(), count + 1)
    mistake = _mistake(client, sheet["items"][0]["mistake_id"])
    test.assertEqual(mistake["correction_paper_id"], paper_id)
    test.assertEqual(sum(1 for event in mistake["events"] if event["event_type"] == "correction_issued"), 1)
    test.assertEqual(_row(client, subject, student)["waiting_count"], 1)
    pdf = client.post("/api/practice/papers/print-bundle", json={"paper_ids": [paper_id]}, headers=_csrf(token))
    test.assertEqual(pdf.status_code, 200)
    test.assertTrue(pdf.content.startswith(b"%PDF"))

    # An old preview printed twice does not take the first sheet's place.
    stale = client.post(PAPERS, json={**body, "operation_key": uuid.uuid4().hex}, headers=_csrf(token))
    test.assertEqual(stale.status_code, 200, stale.text)
    test.assertEqual(stale.json()["unlinked"], {student: 1})
    test.assertEqual(_mistake(client, mistake["mistake_id"])["correction_paper_id"], paper_id)

    # Marked right on the sheet, the mistake asks for a new question next.
    _decide(client, token, paper_id, 1, {"action": "manual", "verdict": "correct"})
    test.assertEqual(_mistake(client, mistake["mistake_id"])["lifecycle_status"], "corrected")
    fresh = "q-n10-new-" + uuid.uuid4().hex[:8]
    _question(app, client, token, fresh, point)
    second = client.post(PREVIEW, json={**ask, "per_point": 1}, headers=_csrf(token)).json()["students"][0]
    test.assertEqual([(item["kind"], item["question_version_id"]) for item in second["items"]], [("verify", fresh)])
    checked = client.post(PAPERS, json=_issue_body(subject, second), headers=_csrf(token))
    test.assertEqual(checked.status_code, 200, checked.text)
    verify_id = checked.json()["results"][0]["paper_id"]
    test.assertEqual(_mistake(client, mistake["mistake_id"])["lifecycle_status"], "pending_verification")
    _decide(client, token, verify_id, 1, {"action": "manual", "verdict": "correct"})
    done = _mistake(client, mistake["mistake_id"])
    test.assertTrue(done["verification_confirmed_at"])
    test.assertIsNone(_row(client, subject, student))

    # A wrong question without a point is counted, and still prints when it is ticked.
    bare = "q-n10-bare-" + uuid.uuid4().hex[:8]
    _question(app, client, token, bare, "")
    opened = client.post(
        "/api/practice/papers",
        json={"student_id": student, "subject_id": subject, "question_version_id": bare, "review_version_id": "rev-1"},
        headers=_csrf(token),
    )
    _decide(client, token, opened.json()["paper_id"], 1, {"action": "manual", "verdict": "blank"})
    row = _row(client, subject, student)
    test.assertEqual((row["points"], row["unlabeled_count"]), ([], 1))
    found = client.get("/api/practice/mistakes", params={"student_id": student, "q": "只有这道"}).json()
    test.assertEqual(found["total"], 1)
    test.assertEqual(client.get("/api/practice/mistakes", params={"student_id": student, "q": "没有这句"}).json()["total"], 0)
    ticked = {"student_id": student, "point_ids": [], "mistake_ids": [found["items"][0]["mistake_id"]]}
    third = client.post(PREVIEW, json={"subject_id": subject, "students": [ticked]}, headers=_csrf(token))
    test.assertEqual(third.status_code, 200, third.text)
    test.assertEqual([item["question_version_id"] for item in third.json()["students"][0]["items"]], [bare])


def _refusals(test: unittest.TestCase, app: object) -> None:
    client = TestClient(app)
    token = _login(client, ACTOR_TEACHER_ID)
    world = _world(app, client, token)
    student, subject = world["student_id"], world["subject_id"]
    _decide(client, token, world["paper_id"], 1, {"action": "manual", "verdict": "incorrect"})
    ask = {"subject_id": subject, "students": [{"student_id": student, "point_ids": [world["point_id"]]}]}
    sheet = client.post(PREVIEW, json=ask, headers=_csrf(token)).json()["students"][0]
    body = _issue_body(subject, sheet)
    count = app.state.loop.practice.paper_count()
    bad = json.loads(json.dumps(body))
    bad["students"][0]["items"][0]["kind"] = "verify"
    test.assertEqual(client.post(PAPERS, json=bad, headers=_csrf(token)).status_code, 400)
    bad["students"][0]["items"][0] = {"question_version_id": world["source_id"], "kind": "redo", "mistake_id": "no-such"}
    test.assertEqual(client.post(PAPERS, json=bad, headers=_csrf(token)).status_code, 400)
    for wrong in ({"per_point": 9}, {"subject_id": "music"}, {"students": []}):
        test.assertEqual(client.post(PREVIEW, json={**ask, **wrong}, headers=_csrf(token)).status_code, 400)
    unknown = {**ask, "students": [{"student_id": student, "point_ids": ["kp-gone"]}]}
    test.assertEqual(client.post(PREVIEW, json=unknown, headers=_csrf(token)).status_code, 404)

    with app.state.opener() as db:
        for grant in db.grants.list_all():
            if grant.student_id == student and grant.revoked_at is None:
                db.grants.revoke(grant.grant_id, app.state.deps.clock.now())
    listed = client.get(WEAK, params={"subject_id": subject})
    test.assertEqual(listed.status_code, 200)
    test.assertNotIn(student, listed.text)
    for path, payload in ((PREVIEW, ask), (PAPERS, body)):
        refused = client.post(path, json=payload, headers=_csrf(token))
        test.assertEqual(refused.status_code, 403, refused.text)
        test.assertNotIn(STUDENT_NAME, refused.text)
    test.assertEqual(app.state.loop.practice.paper_count(), count)
    guest = TestClient(app)
    test.assertEqual(guest.get(WEAK).status_code, 401)


def _issue_body(subject: str, sheet: dict[str, object]) -> dict[str, object]:
    return {
        "subject_id": subject,
        "operation_key": uuid.uuid4().hex,
        "template_id": "builtin-default",
        "students": [
            {
                "student_id": sheet["student_id"],
                "point_ids": sheet["point_ids"],
                "items": [{key: item[key] for key in ("question_version_id", "kind", "mistake_id")} for item in sheet["items"]],
            }
        ],
    }


def _row(client: TestClient, subject: str, student: str) -> dict[str, object] | None:
    answer = client.get(WEAK, params={"subject_id": subject})
    if answer.status_code != 200:
        raise AssertionError(answer.text)
    return next((row for row in answer.json()["students"] if row["student_id"] == student), None)


def _mistake(client: TestClient, mistake_id: str) -> dict[str, object]:
    return dict(client.get("/api/practice/mistakes/" + mistake_id).json())


def _question(app: object, client: TestClient, token: str, question_id: str, point_id: str) -> None:
    _clone(app, question_id, question_id[-8:], "只有这道 " + question_id[-8:])
    made = client.post("/api/catalog/" + question_id + "/publish", headers=_csrf(token))
    if made.status_code != 200:
        raise AssertionError(made.text)
    if point_id:
        app.state.loop.knowledge_tagger.tag_point(QuestionKnowledge(question_id, point_id, "primary"))


def _prerequisite(app: object, client: TestClient, token: str, world: dict[str, str]) -> dict[str, str]:
    from dataclasses import replace

    store = app.state.loop.knowledge_points
    main = next(row for row in store.list_points(world["subject_id"]) if row.knowledge_point_id == world["point_id"])
    need = "kp-n10-" + uuid.uuid4().hex[:8]
    store.insert(replace(main, knowledge_point_id=need, display_name="前置 " + need, prerequisite_ids=()))
    store.save(replace(main, prerequisite_ids=(need,)))
    question_id = "q-n10-pre-" + uuid.uuid4().hex[:8]
    _question(app, client, token, question_id, need)
    return {"point_id": need, "question_id": question_id}


if __name__ == "__main__":
    unittest.main()
