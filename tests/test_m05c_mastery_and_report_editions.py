"""M05-C mastery archive, new abilities, and frozen report editions."""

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
from backend.practice.domain.mastery import level_dropped, suggest_level

_NAME = "n-m05c"
_CLASS = "c-m05c"


class M05CLevelRulesTest(unittest.TestCase):
    def test_bands_never_default_to_l3(self) -> None:
        self.assertEqual(suggest_level(0, 0, 0, 0), "insufficient_evidence")
        self.assertEqual(suggest_level(1, 0, 0, 0), "L1")
        self.assertEqual(suggest_level(1, 1, 0, 0), "L2")
        self.assertEqual(suggest_level(2, 2, 0, 0), "L3")
        self.assertEqual(suggest_level(3, 3, 1, 0), "L4")
        self.assertEqual(suggest_level(4, 4, 2, 1), "L5")
        self.assertFalse(level_dropped("", "L1"))
        self.assertFalse(level_dropped("insufficient_evidence", "L1"))
        self.assertTrue(level_dropped("L3", "L2"))
        self.assertFalse(level_dropped("L2", "L3"))


class M05CMasteryAndEditionsTest(unittest.TestCase):
    def test_memory_mastery_abilities_and_editions(self) -> None:
        app = _app()
        with TestClient(app) as client:
            _cover(self, app, client)


class M05CMasteryAndEditionsPgTest(unittest.TestCase):
    def setUp(self) -> None:
        dsn = os.environ.get("K12_PG_DSN", "").strip()
        if not dsn:
            self.skipTest("K12_PG_DSN is not set")
        name = urlsplit(dsn).path.strip("/").split("/")[-1]
        if name in {"k12", "k12_trial"} and os.environ.get("GITHUB_ACTIONS", "") == "":
            self.fail("refusing a local database")

    def test_postgres_mastery_abilities_and_editions(self) -> None:
        app = _pg_app()
        with TestClient(app) as client:
            _cover(self, app, client)


def _cover(test: unittest.TestCase, app: object, client: TestClient) -> None:
    token = _login(client)
    world = _world(app, client, token)
    _zero_and_suggestion(test, client, token, world)
    _verification(test, client, token, world)
    _recheck_blocks_publish(test, app, client, token, world)
    _editions(test, app, client, token, world)
    _forbidden(test, app, client, world)


def _zero_and_suggestion(test: unittest.TestCase, client: TestClient, token: str, world: dict[str, str]) -> None:
    body = _mastery(client, world["student_m"])
    test.assertEqual(body.status_code, 200, body.text)
    rows = {row["target_id"]: row for row in body.json()["points"]}
    test.assertNotIn(world["point_other"], rows)
    empty = rows[world["point_empty"]]
    test.assertEqual(empty["suggested_level"], "insufficient_evidence")
    test.assertEqual(empty["confirmed_level"], "")
    test.assertEqual(empty["evidence_count"], 0)
    main = rows[world["point_main"]]
    test.assertEqual(main["suggested_level"], "L2")
    test.assertEqual(main["confirmed_level"], "")
    test.assertGreaterEqual(main["evidence_count"], 1)
    methods = {row["target_id"]: row for row in body.json()["methods"]}
    test.assertEqual(methods[world["method_main"]]["confirmed_level"], "")
    test.assertEqual(methods[world["method_main"]]["suggested_level"], "L2")
    saved = client.put(
        "/api/practice/students/" + world["student_m"] + "/mastery",
        json={
            "subject_id": "math",
            "items": [{
                "target_kind": "point",
                "target_id": world["point_main"],
                "confirmed_level": "L2",
                "teacher_note": "先记初步理解",
            }],
        },
        headers=_csrf(token),
    )
    test.assertEqual(saved.status_code, 200, saved.text)
    locked = _point(saved.json(), world["point_main"])
    test.assertEqual(locked["confirmed_level"], "L2")
    test.assertTrue(locked["evidence_digest"])
    test.assertFalse(locked["evidence_changed"])
    test.assertFalse(locked["regression_flagged"])
    test.assertNotIn(_NAME, saved.text)
    _open_decided(client, token, world["student_m"], world["q_bad_1"], "incorrect")
    _open_decided(client, token, world["student_m"], world["q_bad_2"], "incorrect")
    changed = _point(_mastery(client, world["student_m"]).json(), world["point_main"])
    test.assertEqual(changed["suggested_level"], "L1")
    test.assertEqual(changed["confirmed_level"], "L2")
    test.assertTrue(changed["evidence_changed"])
    test.assertTrue(changed["regression_flagged"])
    test.assertEqual(changed["teacher_note"], "先记初步理解")


def _verification(test: unittest.TestCase, client: TestClient, token: str, world: dict[str, str]) -> None:
    listed = client.get(
        "/api/practice/mistakes",
        params={"student_id": world["student_v"], "subject_id": "math"},
    )
    test.assertEqual(listed.status_code, 200, listed.text)
    mistake_id = str(listed.json()["items"][0]["mistake_id"])
    issued = client.post(
        "/api/practice/mistakes/" + mistake_id + "/issue-verification",
        json={"question_version_id": world["q_new"]},
        headers=_csrf(token),
    )
    test.assertEqual(issued.status_code, 200, issued.text)
    decided = _decide(client, token, str(issued.json()["paper_id"]), {"action": "manual", "verdict": "correct"})
    test.assertEqual(decided.status_code, 200, decided.text)
    row = _point(_mastery(client, world["student_v"]).json(), world["point_ver"])
    test.assertEqual(row["verified_count"], 1)
    test.assertEqual(row["confirmed_level"], "")
    test.assertEqual(row["suggested_level"], "L2")


def _recheck_blocks_publish(test: unittest.TestCase, app: object, client: TestClient, token: str, world: dict[str, str]) -> None:
    before = int(app.state.loop.editions.count())  # type: ignore[attr-defined]
    refused = _publish(client, token, world["student_r"], "family-note-x", "")
    test.assertEqual(refused.status_code, 409, refused.text)
    test.assertEqual(refused.json()["code"], "report_has_pending_recheck")
    test.assertIn("还有待复核的题目，不能发布正式报告", refused.json()["message"])
    test.assertEqual(int(app.state.loop.editions.count()), before)  # type: ignore[attr-defined]
    paused = _point(_mastery(client, world["student_r"]).json(), world["point_recheck"])
    test.assertEqual(paused["suggested_level"], "insufficient_evidence")
    test.assertEqual(paused["confirmed_level"], "")


def _editions(test: unittest.TestCase, app: object, client: TestClient, token: str, world: dict[str, str]) -> None:
    student_id = world["student_e"]
    review = client.put(
        "/api/practice/students/" + student_id + "/report-review",
        json={
            "subject_id": "math",
            "ability_scores": {"presentation": 70, "reading": 80},
            "strengths": "旧优势",
            "weaknesses": "",
            "suggestions": "",
        },
        headers=_csrf(token),
    )
    test.assertEqual(review.status_code, 200, review.text)
    before = _report(client, student_id).json()
    _assert_old_abilities(test, before)
    noted = client.put(
        "/api/practice/students/" + student_id + "/mastery",
        json={
            "subject_id": "math",
            "items": [{
                "target_kind": "point",
                "target_id": world["point_edition"],
                "confirmed_level": "L3",
                "teacher_note": "私评不要出去",
            }],
        },
        headers=_csrf(token),
    )
    test.assertEqual(noted.status_code, 200, noted.text)
    first = _publish(client, token, student_id, "family-note-1", "")
    test.assertEqual(first.status_code, 200, first.text)
    test.assertEqual(first.json()["edition_no"], 1)
    test.assertEqual(first.json()["status"], "published")
    publication_id = str(first.json()["publication_id"])
    world["publication_id"] = publication_id
    opened = client.get("/api/practice/report-publications/" + publication_id)
    test.assertEqual(opened.status_code, 200, opened.text)
    snapshot = opened.json()["snapshot"]
    test.assertEqual(snapshot["edition_no"], 1)
    test.assertEqual(snapshot["family_advice"], "family-note-1")
    test.assertEqual(snapshot["metrics_version"], "2026.12.13")
    by_key = {row["key"]: row for row in snapshot["ability_v2"]}
    test.assertEqual(by_key["math_computation"]["score"], 60)
    test.assertIsNone(by_key["spatial_intuition"]["score"])
    test.assertNotIn("presentation", by_key)
    test.assertEqual({row["key"]: row["status"] for row in snapshot["habits"]}["homework"], "good")
    test.assertEqual(snapshot["confirmed_mastery"][0]["confirmed_level"], "L3")
    test.assertNotIn("私评不要出去", json.dumps(snapshot, ensure_ascii=False))
    test.assertNotIn("teacher_note", json.dumps(snapshot["confirmed_mastery"], ensure_ascii=False))
    pdf = client.get("/api/practice/report-publications/" + publication_id + "/report.pdf")
    test.assertEqual(pdf.status_code, 200, pdf.content[:80])
    test.assertIn("application/pdf", pdf.headers["content-type"])
    test.assertTrue(pdf.content.startswith(b"%PDF"))
    test.assertIn(b"edition v1", pdf.content)
    test.assertIn(b"family-note-1", pdf.content)
    test.assertIn(b"banner current", pdf.content)
    test.assertNotIn(_NAME.encode("utf-8"), pdf.content)
    after = _report(client, student_id).json()
    _assert_old_abilities(test, after)
    test.assertEqual(_ability_map(before), _ability_map(after))
    scored = client.post(
        "/api/practice/students/" + student_id + "/exam-scores",
        json={
            "subject_id": "math",
            "source": "institution",
            "title": "阶段测验",
            "score": 88,
            "max_score": 100,
            "taken_on": "2026-12-01",
        },
        headers=_csrf(token),
    )
    test.assertEqual(scored.status_code, 200, scored.text)
    listed = client.get(
        "/api/practice/students/" + student_id + "/report/publications",
        params={"subject_id": "math"},
    )
    test.assertEqual(listed.status_code, 200, listed.text)
    current = listed.json()["publications"][0]
    test.assertEqual(current["publication_id"], publication_id)
    test.assertTrue(current["evidence_changed"])
    frozen = client.get("/api/practice/report-publications/" + publication_id).json()["snapshot"]
    test.assertEqual(frozen, snapshot)
    paused = client.post(
        "/api/practice/report-publications/" + publication_id + "/pause",
        json={"reason": "证据已更新"},
        headers=_csrf(token),
    )
    test.assertEqual(paused.status_code, 200, paused.text)
    test.assertEqual(paused.json()["status"], "paused")
    again = client.post(
        "/api/practice/report-publications/" + publication_id + "/pause",
        json={"reason": "再停一次"},
        headers=_csrf(token),
    )
    test.assertEqual(again.status_code, 409, again.text)
    test.assertEqual(again.json()["code"], "invalid_action")
    before_v2 = int(app.state.loop.editions.count())  # type: ignore[attr-defined]
    wrong = _publish(client, token, student_id, "family-note-2", "rpub-missing")
    test.assertEqual(wrong.status_code, 409, wrong.text)
    test.assertEqual(wrong.json()["code"], "invalid_action")
    test.assertEqual(int(app.state.loop.editions.count()), before_v2)  # type: ignore[attr-defined]
    second = _publish(client, token, student_id, "family-note-2", "")
    test.assertEqual(second.status_code, 200, second.text)
    test.assertEqual(second.json()["edition_no"], 2)
    test.assertEqual(second.json()["status"], "published")
    test.assertEqual(second.json()["supersedes_publication_id"], publication_id)
    second_id = str(second.json()["publication_id"])
    history = client.get(
        "/api/practice/students/" + student_id + "/report/publications",
        params={"subject_id": "math"},
    ).json()["publications"]
    by_edition = {row["edition_no"]: row for row in history}
    test.assertEqual(by_edition[1]["status"], "superseded")
    test.assertEqual(by_edition[2]["status"], "published")
    test.assertFalse(by_edition[2]["evidence_changed"])
    still = client.get("/api/practice/report-publications/" + publication_id).json()
    test.assertEqual(still["status"], "superseded")
    test.assertEqual(still["snapshot"], snapshot)
    historic = client.get("/api/practice/report-publications/" + publication_id + "/report.pdf")
    test.assertIn(b"edition v1", historic.content)
    test.assertIn(b"family-note-1", historic.content)
    test.assertIn(b"banner historical", historic.content)
    test.assertNotIn(b"family-note-2", historic.content)
    fresh = client.get("/api/practice/report-publications/" + second_id)
    test.assertEqual(fresh.json()["snapshot"]["edition_no"], 2)
    test.assertEqual(fresh.json()["snapshot"]["family_advice"], "family-note-2")
    updated = client.get("/api/practice/report-publications/" + second_id + "/report.pdf")
    test.assertEqual(updated.status_code, 200)
    test.assertIn(b"edition v2", updated.content)
    test.assertIn(b"family-note-2", updated.content)
    test.assertIn(b"banner current", updated.content)
    refused = client.post(
        "/api/practice/report-publications/" + publication_id + "/pause",
        json={},
        headers=_csrf(token),
    )
    test.assertEqual(refused.status_code, 409, refused.text)
    missing = client.get("/api/practice/report-publications/rpub-absent")
    test.assertEqual(missing.status_code, 404, missing.text)


def _forbidden(test: unittest.TestCase, app: object, client: TestClient, world: dict[str, str]) -> None:
    del client
    _copy_user(app, world["other"])
    with TestClient(app) as other:
        logged = other.post("/api/login", json={"username": world["other"], "secret": SYNTH_SECRET})
        test.assertEqual(logged.status_code, 200, logged.text)
        token = str(logged.json()["csrf_token"])
        publication_id = world["publication_id"]
        calls = [
            other.get("/api/practice/students/" + world["student_e"] + "/mastery", params={"subject_id": "math"}),
            other.put(
                "/api/practice/students/" + world["student_e"] + "/mastery",
                json={"subject_id": "math", "items": [{"target_kind": "point", "target_id": world["point_main"], "confirmed_level": "L5"}]},
                headers=_csrf(token),
            ),
            other.post(
                "/api/practice/students/" + world["student_e"] + "/report/publish",
                json={"subject_id": "math", "family_advice": "nope"},
                headers=_csrf(token),
            ),
            other.get("/api/practice/students/" + world["student_e"] + "/report/publications", params={"subject_id": "math"}),
            other.post("/api/practice/report-publications/" + publication_id + "/pause", json={}, headers=_csrf(token)),
            other.get("/api/practice/report-publications/" + publication_id),
            other.get("/api/practice/report-publications/" + publication_id + "/report.pdf"),
        ]
        for response in calls:
            test.assertEqual(response.status_code, 403, response.text)
            test.assertNotIn(_NAME, response.text)
            test.assertNotIn(world["external_e"], response.text)
            test.assertNotIn("family-note-1", response.text)


def _assert_old_abilities(test: unittest.TestCase, report: dict[str, object]) -> None:
    dims = _ability_map(report)
    test.assertEqual(dims["presentation"]["label"], "解答规范")
    test.assertEqual(dims["presentation"]["score"], 70)
    test.assertEqual(dims["reading"]["label"], "读题审题")
    test.assertEqual(dims["reading"]["score"], 80)
    test.assertNotIn("math_computation", dims)


def _ability_map(report: dict[str, object]) -> dict[str, dict[str, object]]:
    abilities = report["abilities"]
    assert isinstance(abilities, dict)
    dimensions = abilities["dimensions"]
    assert isinstance(dimensions, list)
    return {str(row["key"]): row for row in dimensions}


def _publish(client: TestClient, token: str, student_id: str, advice: str, supersedes: str) -> object:
    return client.post(
        "/api/practice/students/" + student_id + "/report/publish",
        json={
            "subject_id": "math",
            "period_kind": "term",
            "period_key": "",
            "family_advice": advice,
            "next_plan": "next-step",
            "ability_v2": {"math_computation": {"score": 60, "evidence_count": 1, "note": ""}},
            "habits": {"homework": {"status": "good", "note": "按时"}},
            "supersedes_publication_id": supersedes,
        },
        headers=_csrf(token),
    )


def _mastery(client: TestClient, student_id: str) -> object:
    return client.get("/api/practice/students/" + student_id + "/mastery", params={"subject_id": "math"})


def _point(body: dict[str, object], target_id: str) -> dict[str, object]:
    for row in body["points"]:  # type: ignore[index]
        if row["target_id"] == target_id:
            return row
    raise AssertionError(target_id)


def _report(client: TestClient, student_id: str) -> object:
    return client.get("/api/practice/students/" + student_id + "/report", params={"subject_id": "math"})


def _world(app: object, client: TestClient, token: str) -> dict[str, str]:
    suffix = uuid.uuid4().hex[:10]
    base = "m05c" + suffix
    questions = {
        "q_empty": "q-" + base + "-empty",
        "q_main": "q-" + base + "-main",
        "q_bad_1": "q-" + base + "-b1",
        "q_bad_2": "q-" + base + "-b2",
        "q_src": "q-" + base + "-src",
        "q_new": "q-" + base + "-new",
        "q_recheck": "q-" + base + "-re",
        "q_edition": "q-" + base + "-ed",
    }
    for question_id in questions.values():
        _clone(app, question_id, "stem-" + question_id)
        published = client.post("/api/catalog/" + question_id + "/publish", json={}, headers=_csrf(token))
        if published.status_code != 200:
            raise AssertionError(published.text)
        app.state.loop.approvals.set_difficulty(question_id, "medium")  # type: ignore[attr-defined]
    ids = {
        "point_empty": "kp-" + base + "-empty",
        "point_main": "kp-" + base + "-main",
        "point_other": "kp-" + base + "-other",
        "point_ver": "kp-" + base + "-ver",
        "point_recheck": "kp-" + base + "-re",
        "point_edition": "kp-" + base + "-ed",
        "method_main": "md-" + base + "-main",
    }
    points = app.state.loop.knowledge_points  # type: ignore[attr-defined]
    points.insert(KnowledgePoint(ids["point_empty"], "math", "空证据", "章"))
    points.insert(KnowledgePoint(ids["point_main"], "math", "主知识点", "章"))
    points.insert(KnowledgePoint(ids["point_other"], "math", "未出现", "章"))
    points.insert(KnowledgePoint(ids["point_ver"], "math", "验证点", "章"))
    points.insert(KnowledgePoint(ids["point_recheck"], "math", "复核点", "章"))
    points.insert(KnowledgePoint(ids["point_edition"], "math", "发布点", "章"))
    app.state.loop.knowledge_bank._methods.insert(Method(ids["method_main"], "math", "主方法"))  # type: ignore[attr-defined]
    tagger = app.state.loop.knowledge_tagger  # type: ignore[attr-defined]
    tagger.tag_point(QuestionKnowledge(questions["q_empty"], ids["point_empty"], "primary"))
    for key in ("q_main", "q_bad_1", "q_bad_2"):
        tagger.tag_point(QuestionKnowledge(questions[key], ids["point_main"], "primary"))
    tagger.tag_method(QuestionMethod(questions["q_main"], ids["method_main"]))
    for key in ("q_src", "q_new"):
        tagger.tag_point(QuestionKnowledge(questions[key], ids["point_ver"], "primary"))
    tagger.tag_point(QuestionKnowledge(questions["q_recheck"], ids["point_recheck"], "primary"))
    tagger.tag_point(QuestionKnowledge(questions["q_edition"], ids["point_edition"], "primary"))
    students = {
        "student_m": "stu-" + base + "-m",
        "student_v": "stu-" + base + "-v",
        "student_r": "stu-" + base + "-r",
        "student_e": "stu-" + base + "-e",
    }
    external_e = "e" + base + "e"
    for student_id, mark in (
        (students["student_m"], "m"),
        (students["student_v"], "v"),
        (students["student_r"], "r"),
        (students["student_e"], "e"),
    ):
        _plant(app, student_id, "e" + base + mark)
    _open_only(client, token, students["student_m"], questions["q_empty"])
    _open_decided(client, token, students["student_m"], questions["q_main"], "correct")
    _open_decided(client, token, students["student_v"], questions["q_src"], "incorrect")
    recheck_paper = _open_decided(client, token, students["student_r"], questions["q_recheck"], "correct")
    app.state.loop.decisions.locked_paper(  # type: ignore[attr-defined]
        recheck_paper,
        lambda view: view.mark(recheck_paper, (1,), "photo_replaced", "2026-12-16T01:00:00Z"),
    )
    _open_decided(client, token, students["student_e"], questions["q_edition"], "correct")
    return {
        **questions,
        **ids,
        **students,
        "external_e": external_e,
        "other": "t-" + base,
        "publication_id": "",
    }


def _clone(app: object, question_id: str, stem: str) -> None:
    current = app.state.loop.approvals.read_snapshot("q-v1")  # type: ignore[attr-defined]
    app.state.loop.approvals.put(  # type: ignore[attr-defined]
        replace(
            current,
            question_version_id=question_id,
            answer_version_id="a-" + question_id[2:],
            stem=stem,
            type="fill_blank",
            structure="blank",
            question_approved=False,
            answer_approved=False,
            retired=False,
        )
    )


def _plant(app: object, student_id: str, external_id: str) -> None:
    now = datetime.now(timezone.utc)

    def work(db: object) -> Ok[bool]:
        db.students.insert(  # type: ignore[attr-defined]
            Student(
                student_id=student_id,
                external_id=external_id,
                name=_NAME,
                grade="g7",
                subject_id="math",
                status="active",
                created_by=ACTOR_TEACHER_ID,
                created_at=now,
                updated_at=now,
                class_name=_CLASS,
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

    result = execute(app.state.opener, work, app.state.deps.logger, "m05c-plant")  # type: ignore[attr-defined]
    if isinstance(result, Err):
        raise AssertionError(result.code)


def _copy_user(app: object, username: str) -> None:
    def work(db: object) -> Ok[bool]:
        if db.users.by_username(username) is None:  # type: ignore[attr-defined]
            teacher = db.users.by_username(ACTOR_TEACHER_ID)  # type: ignore[attr-defined]
            db.users.insert(replace(teacher, user_id=username, username=username, role="teacher"))  # type: ignore[attr-defined]
        return Ok(True)

    result = execute(app.state.opener, work, app.state.deps.logger, "m05c-user")  # type: ignore[attr-defined]
    if isinstance(result, Err):
        raise AssertionError(result.code)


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


def _login(client: TestClient) -> str:
    response = client.post("/api/login", json={"username": ACTOR_TEACHER_ID, "secret": SYNTH_SECRET})
    if response.status_code != 200:
        raise AssertionError(response.status_code)
    return str(response.json()["csrf_token"])


def _csrf(token: str) -> dict[str, str]:
    return {"X-K12-CSRF": token}


def _open_only(client: TestClient, token: str, student_id: str, question_id: str) -> str:
    opened = client.post(
        "/api/practice/papers",
        json={
            "student_id": student_id,
            "subject_id": "math",
            "question_version_id": question_id,
            "review_version_id": "rev-1",
        },
        headers=_csrf(token),
    )
    if opened.status_code != 200:
        raise AssertionError(opened.text)
    return str(opened.json()["paper_id"])


def _open_decided(client: TestClient, token: str, student_id: str, question_id: str, verdict: str) -> str:
    paper_id = _open_only(client, token, student_id, question_id)
    decided = _decide(client, token, paper_id, {"action": "manual", "verdict": verdict})
    if decided.status_code != 200:
        raise AssertionError(decided.text)
    return paper_id


def _decide(client: TestClient, token: str, paper_id: str, body: dict[str, str]) -> object:
    status = client.get("/api/practice/papers/" + paper_id + "/intake")
    if status.status_code != 200:
        raise AssertionError(status.status_code)
    for row in status.json().get("pages") or []:
        if row.get("received"):
            continue
        page_no = int(row.get("page_no") or 0)
        uploaded = client.put(
            "/api/practice/papers/" + paper_id + "/pages/" + str(page_no) + "/intake?located_by=manual",
            content=b"\xff\xd8" + paper_id.encode("ascii") + b"-" + str(page_no).encode("ascii") + b"\xff\xd9",
            headers={"Content-Type": "image/jpeg", "X-K12-CSRF": token},
        )
        if uploaded.status_code != 200:
            raise AssertionError(uploaded.status_code)
    return client.put(
        "/api/practice/papers/" + paper_id + "/items/1/decision",
        json=body,
        headers=_csrf(token),
    )
