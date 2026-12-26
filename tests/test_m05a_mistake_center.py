"""M05-A mistake center. Memory, PostgreSQL, and HTTP share one lifecycle."""

from __future__ import annotations

import json
import os
import unittest
import uuid
from dataclasses import replace
from datetime import datetime, timezone
from unittest import mock
from urllib.parse import urlsplit

from fastapi.testclient import TestClient

from backend.bootstrap.synthetic import ACTOR_TEACHER_ID, SYNTH_SECRET
from backend.identity.application.run import execute
from backend.identity.domain.records import Grant, Student
from backend.kernel.result import Err, Ok
from backend.knowledge.models import KnowledgePoint, Method, QuestionKnowledge, QuestionMethod
from backend.practice.application.mistake_actions import save_ai_explanation
from backend.practice.domain.decision import TeacherDecision

STUDENT_NAME = "name-bait-m05a"
EXTERNAL_ID = "ext-bait-m05a"
OTHER_TEACHER = "teacher-m05a-other"


class _Actor:
    def __init__(self, user_id: str, role: str = "teacher") -> None:
        self.user_id = user_id
        self.role = role


class MistakeCenterHttpTest(unittest.TestCase):
    def test_full_lifecycle_filters_and_rates(self) -> None:
        app = _app()
        with TestClient(app) as client:
            _lifecycle(self, app, client)

    def test_admission_recheck_and_invalidated_history(self) -> None:
        app = _app()
        with TestClient(app) as client:
            _admission(self, app, client)

    def test_other_teacher_is_denied_without_a_leak(self) -> None:
        app = _app()
        with TestClient(app) as client:
            _forbidden(self, app, client)


class MistakeCenterPgTest(unittest.TestCase):
    def setUp(self) -> None:
        dsn = os.environ.get("K12_PG_DSN", "").strip()
        if not dsn:
            self.skipTest("K12_PG_DSN is not set")
        name = urlsplit(dsn).path.strip("/").split("/")[-1]
        if name in {"k12", "k12_trial"} and os.environ.get("GITHUB_ACTIONS", "") == "":
            self.fail("refusing a local database")

    def test_postgres_lifecycle_admission_and_denial(self) -> None:
        app = _pg_app()
        with TestClient(app) as client:
            _lifecycle(self, app, client)
            _admission(self, app, client)
            _forbidden(self, app, client)


def _lifecycle(test: unittest.TestCase, app: object, client: TestClient) -> None:
    token = _login(client, ACTOR_TEACHER_ID)
    opened = client.get("/api/practice/mistakes")
    test.assertEqual(opened.status_code, 200, opened.text)
    world = _world(app, client, token)
    empty = client.get("/api/practice/mistakes", params={"student_id": world["student_id"]})
    test.assertEqual(empty.status_code, 200, empty.text)
    test.assertEqual(empty.json()["summary"]["total_mistakes"], 0)
    test.assertIsNone(empty.json()["summary"]["correction_rate"])
    test.assertIsNone(empty.json()["summary"]["verified_mastery_rate"])
    _decide(client, token, world["paper_id"], 1, {"action": "manual", "verdict": "incorrect"})
    again = _decide(
        client,
        token,
        world["paper_id"],
        1,
        {"action": "manual", "verdict": "incorrect", "comment": "note-2"},
    )
    test.assertEqual(again.status_code, 200, again.text)
    listed = client.get("/api/practice/mistakes", params=_filter(world, "pending_correction", "unattributed"))
    test.assertEqual(listed.status_code, 200, listed.text)
    test.assertNotIn(STUDENT_NAME, listed.text)
    test.assertNotIn(EXTERNAL_ID, listed.text)
    body = listed.json()
    test.assertEqual(body["summary"]["total_mistakes"], 1)
    test.assertEqual(len(body["items"]), 1)
    row = body["items"][0]
    test.assertEqual(row["first_verdict"], "incorrect")
    test.assertEqual(row["lifecycle_status"], "pending_correction")
    versions = {item["question_version_id"] for item in row["candidates"]}
    test.assertIn(world["other_id"], versions)
    test.assertNotIn(world["source_id"], versions)
    half_id = _question_only(app, world)
    refreshed = client.get("/api/practice/mistakes/" + str(row["mistake_id"]))
    test.assertEqual(refreshed.status_code, 200, refreshed.text)
    half_versions = {item["question_version_id"] for item in refreshed.json()["candidates"]}
    test.assertIn(world["other_id"], half_versions)
    test.assertNotIn(half_id, half_versions)
    before_half = _paper_count(app)
    rejected = client.post(
        "/api/practice/mistakes/" + str(row["mistake_id"]) + "/issue-verification",
        json={"question_version_id": half_id},
        headers=_csrf(token),
    )
    test.assertEqual(rejected.status_code, 409, rejected.text)
    test.assertEqual(rejected.json()["code"], "answer_not_approved")
    test.assertEqual(_paper_count(app), before_half)
    mistake_id = str(row["mistake_id"])
    tags = _tag_ids(app, world["source_id"])
    _ai(app, mistake_id, "ai-first")
    saved = client.put(
        "/api/practice/mistakes/" + mistake_id + "/analysis",
        json={
            "cause_category": "concept",
            "attributed_point_id": world["point_id"],
            "attributed_method_id": world["method_id"],
            "teacher_analysis": "概念没分清",
        },
        headers=_csrf(token),
    )
    test.assertEqual(saved.status_code, 200, saved.text)
    _ai(app, mistake_id, "ai-second")
    test.assertEqual(_tag_ids(app, world["source_id"]), tags)
    detail = client.get("/api/practice/mistakes/" + mistake_id)
    test.assertEqual(detail.json()["teacher_analysis"], "概念没分清")
    test.assertEqual(detail.json()["cause_category"], "concept")
    test.assertEqual(detail.json()["ai_explanation"], "ai-second")
    test.assertEqual(detail.json()["lifecycle_status"], "pending_correction")
    test.assertEqual(detail.json()["first_verdict"], "incorrect")
    correction = client.post(
        "/api/practice/mistakes/" + mistake_id + "/issue-correction",
        json={"paper_title": "原题订正"},
        headers=_csrf(token),
    )
    test.assertEqual(correction.status_code, 200, correction.text)
    test.assertEqual(correction.json()["question_version_id"], world["source_id"])
    test.assertNotIn(EXTERNAL_ID, correction.text)
    _assert_printed(test, app, str(correction.json()["paper_id"]), world["student_id"])
    graded = _decide(client, token, correction.json()["paper_id"], 1, {"action": "manual", "verdict": "correct"})
    test.assertEqual(graded.status_code, 200, graded.text)
    corrected = client.get("/api/practice/mistakes/" + mistake_id)
    test.assertEqual(corrected.json()["lifecycle_status"], "corrected")
    test.assertEqual(corrected.json()["first_verdict"], "incorrect")
    refused = client.post(
        "/api/practice/mistakes/" + mistake_id + "/mastery",
        json={"action": "mastered"},
        headers=_csrf(token),
    )
    test.assertEqual(refused.status_code, 409, refused.text)
    test.assertEqual(refused.json()["code"], "independent_verification_required")
    test.assertIn("原题重做不算独立验证", refused.json()["message"])
    same = client.post(
        "/api/practice/mistakes/" + mistake_id + "/issue-verification",
        json={"question_version_id": world["source_id"]},
        headers=_csrf(token),
    )
    test.assertEqual(same.status_code, 409, same.text)
    test.assertEqual(same.json()["code"], "same_question_not_verification")
    verified = client.post(
        "/api/practice/mistakes/" + mistake_id + "/issue-verification",
        json={"question_version_id": world["other_id"], "paper_title": "独立验证"},
        headers=_csrf(token),
    )
    test.assertEqual(verified.status_code, 200, verified.text)
    test.assertNotEqual(verified.json()["question_version_id"], world["source_id"])
    test.assertNotIn(EXTERNAL_ID, verified.text)
    _assert_printed(test, app, str(verified.json()["paper_id"]), world["student_id"])
    verdict = _decide(client, token, verified.json()["paper_id"], 1, {"action": "manual", "verdict": "correct"})
    test.assertEqual(verdict.status_code, 200, verdict.text)
    waiting = client.get("/api/practice/mistakes/" + mistake_id)
    test.assertEqual(waiting.json()["lifecycle_status"], "pending_verification")
    test.assertTrue(waiting.json()["verification_confirmed_at"])
    mastered = client.post(
        "/api/practice/mistakes/" + mistake_id + "/mastery",
        json={"action": "mastered", "note": "新题已独立做对"},
        headers=_csrf(token),
    )
    test.assertEqual(mastered.status_code, 200, mastered.text)
    test.assertEqual(mastered.json()["lifecycle_status"], "mastered")
    reopened = _decide(
        client,
        token,
        verified.json()["paper_id"],
        1,
        {"action": "manual", "verdict": "incorrect", "comment": "再次出错"},
    )
    test.assertEqual(reopened.status_code, 200, reopened.text)
    after = client.get("/api/practice/mistakes/" + mistake_id)
    test.assertEqual(after.json()["lifecycle_status"], "reopened")
    test.assertEqual(after.json()["previous_mastery_status"], "mastered")
    test.assertGreaterEqual(after.json()["repeat_error_count"], 1)
    test.assertEqual(after.json()["first_verdict"], "incorrect")
    kinds = {event["event_type"] for event in after.json()["events"]}
    test.assertIn("mistake_recorded", kinds)
    test.assertIn("verification_confirmed", kinds)
    test.assertIn("mastery_set", kinds)
    test.assertIn("repeat_error", kinds)
    counted = client.get("/api/practice/mistakes", params={"student_id": world["student_id"]})
    test.assertEqual(counted.json()["summary"]["total_mistakes"], 1)
    other = client.get("/api/practice/mistakes", params={"student_id": world["student_id"], "status": "mastered"}).json()
    test.assertEqual(other["total"], 0)
    test.assertEqual(other["status_counts"]["reopened"], 1)
    _assert_audit_ids(test, app)


def _admission(test: unittest.TestCase, app: object, client: TestClient) -> None:
    token = _login(client, ACTOR_TEACHER_ID)
    world = _world(app, client, token)
    bare = client.post("/api/practice/papers", json=_issue_body(world, 1), headers=_csrf(token))
    test.assertEqual(bare.status_code, 200, bare.text)
    bare_id = str(bare.json()["paper_id"])
    _upload(client, token, bare_id)
    missing = client.post("/api/practice/papers", json=_issue_body(world, 1), headers=_csrf(token))
    test.assertEqual(missing.status_code, 200, missing.text)
    missing_id = str(missing.json()["paper_id"])
    app.state.loop.decisions.replace(  # type: ignore[attr-defined]
        TeacherDecision(
            decision_id="decision-m05a-nophoto-" + uuid.uuid4().hex,
            paper_id=missing_id,
            order_no=1,
            verdict="incorrect",
            source="manual",
            decided_by=ACTOR_TEACHER_ID,
            decided_at="2026-12-15T00:00:00Z",
        )
    )
    paused = client.post("/api/practice/papers", json=_issue_body(world, 1), headers=_csrf(token))
    paused_id = str(paused.json()["paper_id"])
    decided = _decide(client, token, paused_id, 1, {"action": "manual", "verdict": "partial"})
    test.assertEqual(decided.status_code, 200, decided.text)
    shown = client.get("/api/practice/mistakes", params={"student_id": world["student_id"], "status": "pending_correction"})
    paused_row = next(item for item in shown.json()["items"] if item["source_paper_id"] == paused_id)
    app.state.loop.decisions.locked_paper(  # type: ignore[attr-defined]
        paused_id,
        lambda view: view.mark(paused_id, (1,), "photo_replaced", "2026-12-15T01:00:00Z"),
    )
    hidden = client.get("/api/practice/mistakes", params={"student_id": world["student_id"]})
    test.assertEqual(hidden.status_code, 200, hidden.text)
    sources = {item["source_paper_id"] for item in hidden.json()["items"]}
    test.assertNotIn(bare_id, sources)
    test.assertNotIn(missing_id, sources)
    test.assertNotIn(paused_id, sources)
    kept = client.get("/api/practice/mistakes/" + paused_row["mistake_id"])
    test.assertEqual(kept.status_code, 200, kept.text)
    test.assertTrue(kept.json()["source_needs_recheck"])
    _assert_recheck_blocks(test, app, client, token, world, paused_row["mistake_id"], kept.json())
    revoked_paper = client.post("/api/practice/papers", json=_issue_body(world, 1), headers=_csrf(token))
    revoked_id = str(revoked_paper.json()["paper_id"])
    _decide(client, token, revoked_id, 1, {"action": "manual", "verdict": "blank"})
    found = client.get("/api/practice/mistakes", params={"student_id": world["student_id"], "status": "pending_correction"})
    revoked = next(item for item in found.json()["items"] if item["source_paper_id"] == revoked_id)
    test.assertEqual(revoked["first_verdict"], "blank")
    changed = _decide(client, token, revoked_id, 1, {"action": "manual", "verdict": "correct", "comment": "改对"})
    test.assertEqual(changed.status_code, 200, changed.text)
    after = client.get("/api/practice/mistakes/" + revoked["mistake_id"])
    test.assertEqual(after.json()["lifecycle_status"], "invalidated")
    test.assertEqual(after.json()["first_verdict"], "blank")
    kinds = {event["event_type"] for event in after.json()["events"]}
    test.assertIn("reverted_by_correction", kinds)
    plain = client.get("/api/practice/mistakes", params={"student_id": world["student_id"]})
    test.assertEqual(plain.status_code, 200, plain.text)
    plain_body = plain.json()
    test.assertNotIn(revoked["mistake_id"], {item["mistake_id"] for item in plain_body["items"]})
    test.assertEqual(plain_body["total"], plain_body["summary"]["total_mistakes"])
    test.assertEqual(plain_body["summary"]["total_mistakes"], 0)
    test.assertIsNone(plain_body["summary"]["correction_rate"])
    test.assertIsNone(plain_body["summary"]["verified_mastery_rate"])
    summary = client.get("/api/practice/mistakes", params={"student_id": world["student_id"], "status": "invalidated"})
    test.assertEqual(summary.status_code, 200, summary.text)
    test.assertIn(revoked["mistake_id"], {item["mistake_id"] for item in summary.json()["items"]})
    test.assertEqual(summary.json()["summary"]["total_mistakes"], 0)
    test.assertIsNone(summary.json()["summary"]["correction_rate"])
    test.assertIsNone(summary.json()["summary"]["verified_mastery_rate"])
    _assert_invalidated_issues_nothing(test, app, client, token, world, revoked["mistake_id"])


def _forbidden(test: unittest.TestCase, app: object, client: TestClient) -> None:
    token = _login(client, ACTOR_TEACHER_ID)
    world = _world(app, client, token)
    _decide(client, token, world["paper_id"], 1, {"action": "manual", "verdict": "incorrect"})
    listed = client.get("/api/practice/mistakes", params={"student_id": world["student_id"]})
    mistake_id = listed.json()["items"][0]["mistake_id"]
    _copy_user(app, OTHER_TEACHER)
    other = _login(client, OTHER_TEACHER)
    paths = [
        ("GET", "/api/practice/mistakes?student_id=" + world["student_id"], None),
        ("GET", "/api/practice/mistakes/" + mistake_id, None),
        ("PUT", "/api/practice/mistakes/" + mistake_id + "/analysis", {"cause_category": "concept", "teacher_analysis": "x"}),
        ("POST", "/api/practice/mistakes/" + mistake_id + "/issue-correction", {}),
        ("POST", "/api/practice/mistakes/" + mistake_id + "/issue-verification", {"question_version_id": world["other_id"]}),
        ("POST", "/api/practice/mistakes/" + mistake_id + "/mastery", {"action": "mastered"}),
    ]
    for method, path, payload in paths:
        response = client.request(method, path, json=payload, headers=_csrf(other))
        test.assertEqual(response.status_code, 403, response.text)
        test.assertEqual(response.json()["code"], "permission_denied")
        test.assertNotIn(STUDENT_NAME, response.text)
        test.assertNotIn(EXTERNAL_ID, response.text)
        test.assertNotIn("total_mistakes", response.text)
    visible = client.get("/api/practice/mistakes", headers=_csrf(other))
    test.assertEqual(visible.status_code, 200, visible.text)
    test.assertNotIn(mistake_id, visible.text)
    test.assertNotIn(STUDENT_NAME, visible.text)


def _world(app: object, client: TestClient, token: str) -> dict[str, str]:
    suffix = uuid.uuid4().hex[:10]
    student_id = "student-m05a-" + suffix
    source_id = "q-m05a-a-" + suffix
    other_id = "q-m05a-b-" + suffix
    point_id = "kp-m05a-" + suffix
    method_id = "method-m05a-" + suffix
    _plant(app, student_id)
    subject = _clone(app, source_id, "a-" + suffix, "比较 " + suffix)
    _clone(app, other_id, "b-" + suffix, "另一题 " + suffix)
    for version_id in (source_id, other_id):
        published = client.post("/api/catalog/" + version_id + "/publish", headers=_csrf(token))
        if published.status_code != 200:
            raise AssertionError(published.text)
    _label(app, subject, point_id, method_id, source_id, other_id)
    opened = client.post(
        "/api/practice/papers",
        json={
            "student_id": student_id,
            "subject_id": subject,
            "question_version_id": source_id,
            "review_version_id": "rev-1",
        },
        headers=_csrf(token),
    )
    if opened.status_code != 200:
        raise AssertionError(opened.text)
    return {
        "student_id": student_id,
        "subject_id": subject,
        "source_id": source_id,
        "other_id": other_id,
        "point_id": point_id,
        "method_id": method_id,
        "paper_id": str(opened.json()["paper_id"]),
    }


def _paper_count(app: object) -> int:
    return int(app.state.loop.practice.paper_count())  # type: ignore[attr-defined]


def _student_number(student_id: str) -> str:
    return EXTERNAL_ID + "-" + student_id[-6:]


def _assert_printed(test: unittest.TestCase, app: object, paper_id: str, student_id: str) -> None:
    paper = app.state.loop.practice.get_paper(paper_id)  # type: ignore[attr-defined]
    test.assertIsNotNone(paper)
    number = _student_number(student_id)
    test.assertTrue(number)
    test.assertEqual(paper.printed_external_id, number)


def _question_only(app: object, world: dict[str, str]) -> str:
    suffix = world["source_id"].rsplit("-", 1)[-1]
    question_id = "q-m05a-c-" + suffix
    _clone(app, question_id, "c-" + suffix, "只核题干 " + suffix)
    approvals = app.state.loop.approvals  # type: ignore[attr-defined]
    opened = approvals.read_snapshot(question_id)
    approvals.put(replace(opened, question_approved=True, answer_approved=True, retired=False))
    app.state.loop.knowledge_tagger.tag_point(  # type: ignore[attr-defined]
        QuestionKnowledge(question_id, world["point_id"], "primary")
    )
    current = approvals.read_snapshot(question_id)
    approvals.put(replace(current, question_approved=True, answer_approved=False, retired=False))
    return question_id


def _assert_recheck_blocks(
    test: unittest.TestCase,
    app: object,
    client: TestClient,
    token: str,
    world: dict[str, str],
    mistake_id: str,
    before: dict[str, object],
) -> None:
    papers = _paper_count(app)
    calls = (
        ("/issue-correction", {}),
        ("/issue-verification", {"question_version_id": world["other_id"]}),
        ("/mastery", {"action": "mastered"}),
    )
    for path, payload in calls:
        response = client.post(
            "/api/practice/mistakes/" + mistake_id + path,
            json=payload,
            headers=_csrf(token),
        )
        test.assertEqual(response.status_code, 409, response.text)
        test.assertEqual(response.json()["code"], "decision_needs_recheck")
    test.assertEqual(_paper_count(app), papers)
    after = client.get("/api/practice/mistakes/" + mistake_id)
    test.assertEqual(after.status_code, 200, after.text)
    body = after.json()
    test.assertEqual(body["lifecycle_status"], before["lifecycle_status"])
    test.assertEqual(body["updated_at"], before["updated_at"])
    test.assertEqual(body["correction_paper_id"], before["correction_paper_id"])
    test.assertEqual(body["verification_paper_id"], before["verification_paper_id"])
    test.assertEqual(len(body["events"]), len(before["events"]))  # type: ignore[arg-type]


def _assert_invalidated_issues_nothing(
    test: unittest.TestCase,
    app: object,
    client: TestClient,
    token: str,
    world: dict[str, str],
    mistake_id: str,
) -> None:
    papers = _paper_count(app)
    calls = (
        ("/issue-correction", {}),
        ("/issue-verification", {"question_version_id": world["other_id"]}),
    )
    for path, payload in calls:
        response = client.post(
            "/api/practice/mistakes/" + mistake_id + path,
            json=payload,
            headers=_csrf(token),
        )
        test.assertEqual(response.status_code, 409, response.text)
        test.assertEqual(response.json()["code"], "invalid_action")
    test.assertEqual(_paper_count(app), papers)
    after = client.get("/api/practice/mistakes/" + mistake_id)
    test.assertEqual(after.json()["lifecycle_status"], "invalidated")
    test.assertEqual(after.json()["correction_paper_id"], "")
    test.assertEqual(after.json()["verification_paper_id"], "")


def _filter(world: dict[str, str], status: str, cause: str) -> dict[str, str]:
    return {
        "student_id": world["student_id"],
        "class_name": "c-m05a",
        "grade": "g7",
        "subject_id": world["subject_id"],
        "question_type": "fill_blank",
        "point_id": world["point_id"],
        "method_id": world["method_id"],
        "status": status,
        "cause_category": cause,
    }


def _issue_body(world: dict[str, str], count: int) -> dict[str, object]:
    del count
    return {
        "student_id": world["student_id"],
        "subject_id": world["subject_id"],
        "question_version_id": world["source_id"],
        "review_version_id": "rev-1",
    }


def _clone(app: object, question_id: str, answer_id: str, stem: str) -> str:
    current = app.state.loop.approvals.read_snapshot("q-v1")  # type: ignore[attr-defined]
    if current is None:
        raise AssertionError("q-v1 missing")
    app.state.loop.approvals.put(  # type: ignore[attr-defined]
        replace(
            current,
            question_version_id=question_id,
            answer_version_id=answer_id,
            stem=stem,
            type="fill_blank",
            structure="blank",
            question_approved=False,
            answer_approved=False,
            retired=False,
        )
    )
    return str(current.subject_id)


def _label(app: object, subject: str, point_id: str, method_id: str, source_id: str, other_id: str) -> None:
    points = app.state.loop.knowledge_points  # type: ignore[attr-defined]
    if points.by_id(point_id) is None:
        points.insert(KnowledgePoint(point_id, subject, "点" + point_id[-4:], "章"))
    methods = app.state.loop.knowledge_bank  # type: ignore[attr-defined]
    if methods.method_of(method_id) is None:
        methods._methods.insert(Method(method_id, subject, "法" + method_id[-4:]))  # type: ignore[attr-defined]
    tagger = app.state.loop.knowledge_tagger  # type: ignore[attr-defined]
    tagged = {link.question_version_id for link in tagger.points_on(source_id)}
    if source_id not in tagged:
        tagger.tag_point(QuestionKnowledge(source_id, point_id, "primary"))
    if not tagger.points_on(other_id):
        tagger.tag_point(QuestionKnowledge(other_id, point_id, "primary"))
    if not tagger.methods_on(source_id):
        tagger.tag_method(QuestionMethod(source_id, method_id))
    if not tagger.methods_on(other_id):
        tagger.tag_method(QuestionMethod(other_id, method_id))


def _tag_ids(app: object, question_id: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    tagger = app.state.loop.knowledge_tagger  # type: ignore[attr-defined]
    points = tuple(link.knowledge_point_id for link in tagger.points_on(question_id))
    methods = tuple(link.method_id for link in tagger.methods_on(question_id))
    return points, methods


def _ai(app: object, mistake_id: str, text: str) -> None:
    result = save_ai_explanation(
        _Actor(ACTOR_TEACHER_ID),
        mistake_id,
        text,
        mistakes=app.state.loop.mistakes,  # type: ignore[attr-defined]
        auth=app.state.loop.auth,  # type: ignore[attr-defined]
        logger=app.state.loop.logger,  # type: ignore[attr-defined]
        request_id="m05a-ai",
    )
    if isinstance(result, Err):
        raise AssertionError(result.code + " " + result.message)


def _plant(app: object, student_id: str) -> None:
    now = datetime.now(timezone.utc)

    def work(db: object) -> Ok[bool]:
        if db.students.by_id(student_id) is None:  # type: ignore[attr-defined]
            db.students.insert(  # type: ignore[attr-defined]
                Student(
                    student_id=student_id,
                    external_id=EXTERNAL_ID + "-" + student_id[-6:],
                    name=STUDENT_NAME,
                    grade="g7",
                    subject_id="math",
                    status="active",
                    created_by=ACTOR_TEACHER_ID,
                    created_at=now,
                    updated_at=now,
                    class_name="c-m05a",
                )
            )
            db.grants.insert(  # type: ignore[attr-defined]
                Grant(
                    grant_id=str(uuid.uuid4()),
                    teacher_id=ACTOR_TEACHER_ID,
                    student_id=student_id,
                    subject_id="math",
                    granted_by=ACTOR_TEACHER_ID,
                    granted_at=now,
                )
            )
        return Ok(True)

    result = execute(app.state.opener, work, app.state.deps.logger, "m05a-plant")  # type: ignore[attr-defined]
    if isinstance(result, Err):
        raise AssertionError(result.code)


def _copy_user(app: object, username: str) -> None:
    def work(db: object) -> Ok[bool]:
        if db.users.by_username(username) is None:  # type: ignore[attr-defined]
            teacher = db.users.by_username(ACTOR_TEACHER_ID)  # type: ignore[attr-defined]
            db.users.insert(replace(teacher, user_id=username, username=username, role="teacher"))  # type: ignore[attr-defined]
        return Ok(True)

    result = execute(app.state.opener, work, app.state.deps.logger, "m05a-user")  # type: ignore[attr-defined]
    if isinstance(result, Err):
        raise AssertionError(result.code)


_MISTAKE_ACTIONS = {
    "analysis_saved",
    "correction_issued",
    "verification_issued",
    "correction_confirmed",
    "verification_confirmed",
    "repeat_error",
    "mastery_set",
    "reverted_by_correction",
    "source_reconfirmed",
    "ai_explanation_saved",
}


def _assert_audit_ids(test: unittest.TestCase, app: object) -> None:
    identity = app.state.loop.identity  # type: ignore[attr-defined]
    book = getattr(identity, "audits", None)
    if book is not None and getattr(book, "rows", None) is not None:
        for row in book.rows:
            if not _mistake_action(str(row.action)):
                continue
            _assert_one_audit(test, str(row.detail_json))
        return
    if not hasattr(identity, "connection"):
        return
    with identity.connection() as conn:
        found = conn.execute(
            "SELECT action, COALESCE(detail_json::text, '') FROM audit_events WHERE target_kind = 'mistake'",
        ).fetchall()
    for action, detail in found:
        if _mistake_action(str(action)):
            _assert_one_audit(test, str(detail))


def _mistake_action(action: str) -> bool:
    return action.startswith("mistake") or action in _MISTAKE_ACTIONS


def _assert_one_audit(test: unittest.TestCase, detail_json: str) -> None:
    test.assertNotIn(STUDENT_NAME, detail_json)
    test.assertNotIn(EXTERNAL_ID, detail_json)
    if not detail_json or detail_json == "{}":
        return
    detail = json.loads(detail_json)
    test.assertTrue(set(detail).issubset({"mistake_id", "paper_id", "decision_id"}))


def _app() -> object:
    from backend.bootstrap.http_app import create_app

    env = {"K12_LOG_FILE": "0", "K12_PG_DSN": "", "K12_ENV": "development", "K12_AI_PROVIDER": "mock"}
    with mock.patch.dict(os.environ, env, clear=False):
        return create_app(seed=True)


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


def _login(client: TestClient, username: str) -> str:
    response = client.post("/api/login", json={"username": username, "secret": SYNTH_SECRET})
    if response.status_code != 200:
        raise AssertionError(response.text)
    return str(response.json()["csrf_token"])


def _csrf(token: str) -> dict[str, str]:
    return {"X-K12-CSRF": token}


def _upload(client: TestClient, token: str, paper_id: str) -> None:
    status = client.get("/api/practice/papers/" + paper_id + "/intake")
    if status.status_code != 200:
        raise AssertionError(status.text)
    for row in status.json().get("pages") or []:
        if row.get("received"):
            continue
        page_no = int(row.get("page_no") or 0)
        uploaded = client.put(
            "/api/practice/papers/" + paper_id + "/pages/" + str(page_no) + "/intake?located_by=manual",
            content=b"\xff\xd8" + b"photo-" + paper_id.encode("ascii") + b"-" + str(page_no).encode("ascii") + b"\xff\xd9",
            headers={"Content-Type": "image/jpeg", "X-K12-CSRF": token},
        )
        if uploaded.status_code != 200:
            raise AssertionError(uploaded.text)


def _decide(client: TestClient, token: str, paper_id: str, order_no: int, body: dict[str, str]) -> object:
    _upload(client, token, paper_id)
    return client.put(
        "/api/practice/papers/" + paper_id + "/items/" + str(order_no) + "/decision",
        json=body,
        headers=_csrf(token),
    )
