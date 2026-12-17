"""M08-A acceptance: five students, one lesson, two rounds. Memory and PostgreSQL."""

from __future__ import annotations

import json
import os
import unittest
from dataclasses import replace
from unittest import mock
from urllib.parse import urlsplit

from fastapi.testclient import TestClient

from backend.ai.adapters.mock_model import MockModel
from backend.bootstrap.http_app import create_app
from backend.bootstrap.synthetic import ACTOR_ADMIN_ID, ACTOR_TEACHER_ID, SYNTH_SECRET
from backend.identity.api import Actor
from backend.identity.application.roles import change_role, disable_user
from backend.identity.application.run import execute
from backend.kernel.result import Err, Ok
from backend.knowledge.models import KnowledgePoint, QuestionKnowledge

_SECRET = "Walkpass01"
_PRIVATE = "PRIVNOTE-M08A"
_ANSWER = "ANS-M08A"
_BOARD = "BOARD-M08A"
_NOTE = "私评不要出去"
_ENV = {"K12_LOG_FILE": "0", "K12_PG_DSN": "", "K12_ENV": "development", "K12_AI_PROVIDER": "mock", "K12_AI_MOCK": "ok"}
_ROSTER = (
    ("m08a01", "u08a01", "甲班合成甲一", "c-m08a-jia"),
    ("m08a02", "u08a02", "甲班合成甲二", "c-m08a-jia"),
    ("m08a03", "u08a03", "甲班合成甲三", "c-m08a-jia"),
    ("m08a04", "u08a04", "乙班合成乙一", "c-m08a-yi"),
    ("m08a05", "u08a05", "乙班合成乙二", "c-m08a-yi"),
)


class MemoryFiveStudentTest(unittest.TestCase):
    def test_two_rounds_on_memory(self) -> None:
        with mock.patch.dict(os.environ, _ENV, clear=False):
            app = create_app(seed=True)
            with TestClient(app) as client:
                _cover(self, app, client)


class PgFiveStudentTest(unittest.TestCase):
    def test_two_rounds_on_postgres(self) -> None:
        dsn = os.environ.get("K12_PG_DSN", "").strip()
        if not dsn:
            self.skipTest("K12_PG_DSN is not set")
        name = urlsplit(dsn).path.strip("/").split("/")[-1]
        if name in {"k12", "k12_trial"} and os.environ.get("GITHUB_ACTIONS", "") == "":
            self.fail("refusing a local database")
        app = _pg_app()
        with TestClient(app) as client:
            _cover(self, app, client)


def _cover(test: unittest.TestCase, app: object, teacher: TestClient) -> None:
    opened: list[TestClient] = []
    try:
        _walk(test, app, teacher, opened)
    finally:
        for client in opened:
            client.__exit__(None, None, None)


def _walk(test: unittest.TestCase, app: object, teacher: TestClient, opened: list[TestClient]) -> None:
    _ensure_admin(app)
    admin = _client(app, ACTOR_ADMIN_ID, SYNTH_SECRET, opened)
    roster = [_student(test, admin, external, login, name, room) for external, login, name, room in _ROSTER]
    for row in roster:
        _grant(test, admin, row["student_id"])
        _issue(test, admin, row)
    rooms = {row["student_id"]: row["class_name"] for row in roster}
    _cards(test, app, admin, teacher, roster)
    questions = _questions(test, app, teacher)
    plan_id, session_id = _lesson_one(test, app, admin, teacher, roster, questions["common"])
    _presentation(test, teacher, session_id)
    _board(test, teacher, session_id, plan_id)
    papers = _batch(test, app, teacher, roster, questions)
    _grade(test, app, teacher, papers, questions)
    _analytics(test, teacher, roster, papers)
    mistake_id = _correction(test, teacher, papers["focus"], questions["common"])
    _portals(test, app, roster, opened)
    _round_two(test, app, teacher, roster[0], session_id, mistake_id, questions["verify"])
    _security(test, app, admin, teacher, roster)


def _student(test: unittest.TestCase, admin: TestClient, external: str, login: str, name: str, room: str) -> dict[str, str]:
    created = admin.post(
        "/api/students",
        json={"external_id": external, "name": name, "class_name": room, "subject_ids": ["math"], "grade_code": 7, "auto_promote": True},
    )
    _ok(test, created)
    body = created.json()
    return {
        "student_id": str(body["student_id"]),
        "external_id": external,
        "login": login,
        "name": name,
        "class_name": room,
        "grade": str(body.get("grade") or ""),
        "group": str(body.get("grade") or "") + "|" + room,
    }


def _grant(test: unittest.TestCase, admin: TestClient, student_id: str) -> None:
    granted = admin.post(
        "/api/admin/grants",
        json={"teacher_id": ACTOR_TEACHER_ID, "student_id": student_id, "subject_id": "math"},
    )
    _ok(test, granted)


def _issue(test: unittest.TestCase, admin: TestClient, row: dict[str, str]) -> None:
    issued = admin.post(
        "/api/admin/students/" + row["student_id"] + "/account",
        json={"login_name": row["login"], "secret": _SECRET},
    )
    _ok(test, issued)
    test.assertEqual(issued.json()["role"], "student")
    test.assertEqual(issued.json()["username"], row["login"])
    test.assertNotIn(_SECRET, issued.text)
    test.assertNotIn("password", issued.text)


def _cards(test: unittest.TestCase, app: object, admin: TestClient, teacher: TestClient, roster: list[dict[str, str]]) -> None:
    _login(teacher, app, ACTOR_TEACHER_ID, SYNTH_SECRET)
    _ok(test, _new_card(admin, "card-m08a-ok", "机构标准卡", "org_standard", "manual", "定义", "公开定义M08A"))
    _ok(test, admin.post("/api/knowledge/cards/card-m08a-ok/versions/1/approve"))
    _ok(test, _new_card(admin, "card-m08a-draft", "未核准草稿", "org_standard", "ocr", "识别", "草稿正文"))
    _ok(test, _new_card(teacher, "card-m08a-own", "教师私有卡", "teacher_private", "manual", "步骤", "私有步骤"))
    student_id = roster[0]["student_id"]
    blocked = admin.post("/api/practice/students/" + student_id + "/review-cards", json=_card_body("card-m08a-ok"))
    test.assertEqual(blocked.status_code, 403, blocked.text[:240])
    for card_id in ("card-m08a-draft", "card-m08a-own"):
        rejected = teacher.post("/api/practice/students/" + student_id + "/review-cards", json=_card_body(card_id))
        test.assertEqual(rejected.status_code, 400, card_id + " " + rejected.text[:240])
    grants = {"subject_id": "math", "allow_mistakes": True, "allow_mistake_answers": False, "allow_mistake_images": False, "allow_reports": True, "allow_boards": False, "daily_card_limit": 10, "daily_minutes_target": 20}
    for row in roster:
        _ok(test, teacher.put("/api/practice/students/" + row["student_id"] + "/portal-grants", json=grants))
        activated = teacher.post("/api/practice/students/" + row["student_id"] + "/review-cards", json=_card_body("card-m08a-ok"))
        _ok(test, activated)
        row["record_id"] = str(activated.json()["record_id"])
    again = teacher.post("/api/practice/students/" + student_id + "/review-cards", json=_card_body("card-m08a-ok"))
    test.assertEqual(again.status_code, 400, again.text[:240])
    test.assertEqual(again.json()["code"], "validation_failed")


def _new_card(client: TestClient, card_id: str, title: str, scope: str, origin: str, heading: str, body: str) -> object:
    return client.post("/api/knowledge/cards", json={"card_id": card_id, "card_type": "concept", "subject_id": "math", "title": title, "scope": scope, "origin": origin, "sections": [{"heading": heading, "body": body}]})


def _card_body(card_id: str) -> dict[str, str]:
    return {"subject_id": "math", "card_id": card_id, "source_kind": "teacher_task"}


def _questions(test: unittest.TestCase, app: object, teacher: TestClient) -> dict[str, str]:
    ids = {"common": "q-m08a-c", "p1": "q-m08a-p1", "p2": "q-m08a-p2", "verify": "q-m08a-v"}
    for key, question_id in ids.items():
        _clone(app, question_id, "stem-" + key, _ANSWER if key == "common" else "ans-" + key)
        published = teacher.post("/api/catalog/" + question_id + "/publish", json={})
        _ok(test, published)
    points = app.state.loop.knowledge_points  # type: ignore[attr-defined]
    points.insert(KnowledgePoint("kp-m08a", "math", "合成知识点", "章"))
    tagger = app.state.loop.knowledge_tagger  # type: ignore[attr-defined]
    for question_id in ids.values():
        tagger.tag_point(QuestionKnowledge(question_id, "kp-m08a", "primary"))
    return ids


def _lesson_one(
    test: unittest.TestCase,
    app: object,
    admin: TestClient,
    teacher: TestClient,
    roster: list[dict[str, str]],
    question_id: str,
) -> tuple[str, str]:
    created = admin.post("/api/practice/teaching/plans", json=_plan(question_id))
    _ok(test, created)
    plan_id = str(created.json()["plan_id"])
    before = {row["student_id"]: _class_name(app, row["student_id"]) for row in roster}
    course = teacher.post(
        "/api/practice/teaching/courses",
        json={"subject_id": "math", "title": "五人临时小班", "student_ids": [row["student_id"] for row in roster]},
    )
    _ok(test, course)
    for row in roster:
        test.assertEqual(_class_name(app, row["student_id"]), before[row["student_id"]])
        test.assertEqual(before[row["student_id"]], row["class_name"])
    opened = teacher.post("/api/practice/teaching/sessions", json={"course_id": course.json()["course_id"], "source_plan_id": plan_id, "title": "第一轮", "scheduled_on": "2026-12-17", "duration_minutes": 40})
    _ok(test, opened)
    session_id = str(opened.json()["session_id"])
    papers, responses = _teaching_counts(app)
    preview = teacher.get("/api/practice/teaching/sessions/" + session_id + "/prep-preview")
    _ok(test, preview)
    body = preview.json()
    test.assertEqual(body["status"], "planned")
    test.assertEqual(body["taught_step_ids"], [])
    test.assertTrue(body["read_only"])
    test.assertEqual(body["notice"], "只读预览，不记录为实际上课")
    test.assertEqual(_teaching_counts(app), (papers, responses))
    stayed = teacher.get("/api/practice/teaching/sessions/" + session_id)
    test.assertEqual(stayed.json()["status"], "planned")
    test.assertEqual(stayed.json()["taught_step_ids"], [])
    return plan_id, session_id


def _presentation(test: unittest.TestCase, teacher: TestClient, session_id: str) -> None:
    root = "/api/practice/teaching/sessions/" + session_id + "/presentation"
    started = teacher.post(root + "/start")
    _ok(test, started)
    hidden = _step(started.json(), "question")
    test.assertFalse(hidden["answer_revealed"])
    test.assertEqual(hidden["answer_text"], "")
    packed = _dump(started.json())
    test.assertNotIn(_PRIVATE, packed)
    test.assertNotIn("teacher_note", packed)
    revealed = teacher.put(root + "/state", json={"revealed_step_ids": ["stp-m08a-q"]})
    _ok(test, revealed)
    shown = _step(revealed.json(), "question")
    test.assertTrue(shown["answer_revealed"])
    test.assertEqual(shown["answer_text"], _ANSWER)
    test.assertNotIn(_PRIVATE, _dump(revealed.json()))


def _board(test: unittest.TestCase, teacher: TestClient, session_id: str, plan_id: str) -> None:
    before = _plan_steps(teacher, plan_id)
    base = "/api/practice/teaching/sessions/" + session_id + "/board"
    saved = teacher.put(base, json={"strokes": [{"tool": "pen", "color": "#224488", "width": 2, "points": [{"x": 1, "y": 2}]}], "board_note": _BOARD})
    _ok(test, saved)
    test.assertFalse(saved.json()["shared_to_org_standard"])
    illegal = teacher.post(base + "/resolve", json={"action": "share"})
    test.assertEqual(illegal.status_code, 400, illegal.text[:240])
    added = teacher.post(base + "/resolve", json={"action": "add_to_plan"})
    _ok(test, added)
    test.assertEqual(added.json()["status"], "added_to_plan")
    test.assertEqual(added.json()["target_plan_id"], "")
    test.assertTrue(added.json()["shared_org_plan_unchanged"])
    test.assertFalse(added.json()["shared_to_org_standard"])
    test.assertEqual(_plan_steps(teacher, plan_id), before)
    session = teacher.get("/api/practice/teaching/sessions/" + session_id)
    step = session.json()["planned_steps"][-1]
    test.assertEqual(step["title"], "课后板书")
    test.assertEqual(step["public_body"], _BOARD)
    test.assertNotIn("课后板书", _dump(before))


def _batch(test: unittest.TestCase, app: object, teacher: TestClient, roster: list[dict[str, str]], questions: dict[str, str]) -> dict[str, str]:
    personal = {"m08a01": questions["p1"], "m08a02": questions["p2"], "m08a03": questions["p1"], "m08a04": questions["p2"], "m08a05": questions["p1"]}
    locked = {row["student_id"]: [personal[row["external_id"]]] for row in roster}
    body = {
        "student_ids": [row["student_id"] for row in roster],
        "subject_id": "math",
        "mode": "mixed",
        "total_per_student": 2,
        "common_count": 1,
        "point_ids": ["kp-m08a"],
        "locked_common_ids": [questions["common"]],
        "locked_student_items": locked,
    }
    before = _paper_count(app)
    preview = teacher.post("/api/practice/papers/personalized-preview", json=body)
    _ok(test, preview)
    test.assertEqual(_paper_count(app), before)
    lists: dict[str, list[str]] = {}
    for draft in preview.json()["drafts"]:
        kinds = {item["slot_kind"] for item in draft["items"]}
        test.assertEqual(kinds, {"common", "personalized"})
        lists[str(draft["student_id"])] = [str(item["question_version_id"]) for item in draft["items"]]
    unique = {tuple(items) for items in lists.values()}
    test.assertGreater(len(unique), 1)
    packed = [{"student_id": student_id, "items": [{"question_version_id": question_id} for question_id in items]} for student_id, items in lists.items()]
    issued = teacher.post("/api/practice/papers/batch", json={"student_ids": list(lists), "subject_id": "math", "review_version_id": "rev-1", "template_id": "builtin-default", "operation_key": "m08a-r1", "student_items": packed})
    _ok(test, issued)
    test.assertEqual(issued.json()["succeeded_count"], 5)
    by_student = {str(row["student_id"]): str(row["paper_id"]) for row in issued.json()["results"]}
    papers = {row["external_id"]: by_student[row["student_id"]] for row in roster}
    papers["focus"] = papers["m08a01"]
    for row in roster:
        paper = app.state.loop.practice.get_paper(papers[row["external_id"]])  # type: ignore[attr-defined]
        test.assertEqual(paper.class_name_snapshot, row["class_name"])
    return papers


def _grade(test: unittest.TestCase, app: object, teacher: TestClient, papers: dict[str, str], questions: dict[str, str]) -> None:
    _mark(test, app, teacher, papers["m08a01"], questions["common"], "incorrect", "correct")
    _mark(test, app, teacher, papers["m08a02"], questions["common"], "correct", "correct")
    untouched = teacher.get("/api/practice/papers/" + papers["m08a03"] + "/intake")
    _ok(test, untouched)
    test.assertTrue(all(not row.get("received") for row in untouched.json().get("pages") or []))
    _mark(test, app, teacher, papers["m08a04"], questions["common"], "incorrect", "correct")
    _replace_photo(test, teacher, papers["m08a04"])
    currents = app.state.loop.decisions.currents(papers["m08a04"])  # type: ignore[attr-defined]
    test.assertTrue(currents)
    test.assertTrue(all(row.needs_recheck for row in currents))
    listed = teacher.get("/api/practice/mistakes", params={"student_id": _student_id(app, papers["m08a04"]), "subject_id": "math"})
    _ok(test, listed)
    if listed.json()["items"]:
        blocked = teacher.post(
            "/api/practice/mistakes/" + str(listed.json()["items"][0]["mistake_id"]) + "/issue-correction",
            json={"paper_title": "待复核不能订正"},
        )
        test.assertEqual(blocked.status_code, 409, blocked.text[:240])
        test.assertEqual(blocked.json()["code"], "decision_needs_recheck")
    _mark(test, app, teacher, papers["m08a05"], questions["common"], "correct", "correct", fail_ai=True)


def _analytics(test: unittest.TestCase, teacher: TestClient, roster: list[dict[str, str]], papers: dict[str, str]) -> None:
    del papers
    jia = _summary(test, teacher, roster[0]["group"])
    yi = _summary(test, teacher, roster[3]["group"])
    test.assertEqual(jia["student_total"], 3)
    test.assertEqual(yi["student_total"], 2)
    test.assertEqual(jia["confirmed_items"], 4)
    test.assertEqual(yi["confirmed_items"], 2)
    test.assertEqual(jia["active_students"], 2)
    test.assertEqual(yi["active_students"], 1)
    test.assertEqual(jia["complete_paper_count"], 2)
    test.assertEqual(yi["complete_paper_count"], 1)
    test.assertNotEqual(jia["confirmed_items"], yi["confirmed_items"])


def _correction(test: unittest.TestCase, teacher: TestClient, paper_id: str, source: str) -> str:
    listed = teacher.get("/api/practice/mistakes", params={"subject_id": "math"})
    _ok(test, listed)
    row = next(item for item in listed.json()["items"] if item.get("source_paper_id") == paper_id or item.get("paper_id") == paper_id)
    mistake_id = str(row["mistake_id"])
    correction = teacher.post("/api/practice/mistakes/" + mistake_id + "/issue-correction", json={"paper_title": "原题订正"})
    _ok(test, correction)
    corrected_paper = str(correction.json()["paper_id"])
    _decide_all(test, teacher, corrected_paper, "correct")
    corrected = teacher.get("/api/practice/mistakes/" + mistake_id)
    test.assertEqual(corrected.json()["lifecycle_status"], "corrected")
    refused = teacher.post("/api/practice/mistakes/" + mistake_id + "/mastery", json={"action": "mastered"})
    test.assertEqual(refused.status_code, 409, refused.text[:240])
    test.assertEqual(refused.json()["code"], "independent_verification_required")
    same = teacher.post("/api/practice/mistakes/" + mistake_id + "/issue-verification", json={"question_version_id": source, "paper_title": "同题"})
    test.assertEqual(same.status_code, 409, same.text[:240])
    test.assertEqual(same.json()["code"], "same_question_not_verification")
    return mistake_id


def _portals(test: unittest.TestCase, app: object, roster: list[dict[str, str]], opened: list[TestClient]) -> None:
    before = int(app.state.loop.mastery.count())  # type: ignore[attr-defined]
    levels = _levels(app, roster[0]["student_id"])
    for row in roster:
        client = _client(app, row["login"], _SECRET, opened)
        for path in ("/api/student/today?subject_id=math", "/api/student/knowledge?subject_id=math", "/api/student/mistakes?subject_id=math"):
            got = client.get(path)
            _ok(test, got)
            test.assertEqual(got.headers.get("cache-control"), "no-store, private")
        sent = client.post(
            "/api/student/review-cards/" + row["record_id"] + "/feedback",
            json={"rating": "remembered", "operation_key": "m08a-" + row["login"], "expected_revision": 1},
        )
        _ok(test, sent)
        row["client"] = client  # type: ignore[assignment]
    test.assertEqual(int(app.state.loop.mastery.count()), before)  # type: ignore[attr-defined]
    test.assertEqual(_levels(app, roster[0]["student_id"]), levels)
    student_a = roster[0]["client"]
    student_b = roster[1]
    denied_paths = ("/api/students", "/api/practice/papers", "/api/admin/audit", "/api/knowledge/points?subject_id=math", "/api/practice/analytics/class", "/api/practice/students/" + student_b["student_id"] + "/mastery?subject_id=math")
    for path in denied_paths:
        denied = student_a.get(path)
        test.assertEqual(denied.status_code, 403, path + " " + denied.text[:180])
    own = student_a.get("/api/student/mistakes?subject_id=math&student_id=" + student_b["student_id"])
    _ok(test, own)
    test.assertNotIn(student_b["name"], own.text)
    test.assertNotIn(student_b["external_id"], own.text)
    test.assertNotIn(student_b["student_id"], own.text)


def _round_two(
    test: unittest.TestCase,
    app: object,
    teacher: TestClient,
    focus: dict[str, str],
    first_session: str,
    mistake_id: str,
    verify_id: str,
) -> None:
    current = teacher.get("/api/practice/teaching/sessions/" + first_session).json()
    second = teacher.post("/api/practice/teaching/sessions", json={"course_id": current["course_id"], "source_plan_id": current["source_plan_id"], "title": "第二轮", "scheduled_on": "2026-12-18", "duration_minutes": 40})
    _ok(test, second)
    test.assertNotEqual(second.json()["session_id"], first_session)
    verified = teacher.post("/api/practice/mistakes/" + mistake_id + "/issue-verification", json={"question_version_id": verify_id, "paper_title": "独立验证"})
    _ok(test, verified)
    test.assertNotEqual(verified.json()["question_version_id"], "")
    paper_id = str(verified.json()["paper_id"])
    _upload(teacher, paper_id)
    _decide_all(test, teacher, paper_id, "correct")
    waiting = teacher.get("/api/practice/mistakes/" + mistake_id)
    test.assertEqual(waiting.json()["lifecycle_status"], "pending_verification")
    mastered = teacher.post("/api/practice/mistakes/" + mistake_id + "/mastery", json={"action": "mastered", "note": "新题已独立做对"})
    _ok(test, mastered)
    test.assertEqual(mastered.json()["lifecycle_status"], "mastered")
    student_id = focus["student_id"]
    noted = teacher.put("/api/practice/students/" + student_id + "/mastery", json={"subject_id": "math", "items": [{"target_kind": "point", "target_id": "kp-m08a", "confirmed_level": "L3", "teacher_note": _NOTE}]})
    _ok(test, noted)
    first = _publish(teacher, student_id, "family-m08a-v1", "")
    _ok(test, first)
    test.assertEqual(first.json()["edition_no"], 1)
    publication_id = str(first.json()["publication_id"])
    student = focus["client"]
    _assert_student_report(test, student, publication_id, 1)
    share = teacher.post(
        "/api/practice/students/" + student_id + "/report/shares",
        json={"subject_id": "math", "scope": "term", "expires_days": 7, "include_name": False},
    )
    _ok(test, share)
    share_id = str(share.json()["share_id"])
    test.assertNotIn(_SECRET, share.text)
    _decide_all(test, teacher, paper_id, "correct", "更正后仍做对")
    revised = teacher.put("/api/practice/students/" + student_id + "/mastery", json={"subject_id": "math", "items": [{"target_kind": "point", "target_id": "kp-m08a", "confirmed_level": "L4", "teacher_note": _NOTE}]})
    _ok(test, revised)
    second_pub = _publish(teacher, student_id, "family-m08a-v2", "")
    _ok(test, second_pub)
    test.assertEqual(second_pub.json()["edition_no"], 2)
    history = teacher.get("/api/practice/students/" + student_id + "/report/publications", params={"subject_id": "math"})
    by_edition = {row["edition_no"]: row for row in history.json()["publications"]}
    test.assertEqual(by_edition[1]["status"], "superseded")
    test.assertEqual(by_edition[2]["status"], "published")
    _assert_student_report(test, student, str(second_pub.json()["publication_id"]), 2)
    test.assertEqual(student.get("/api/student/reports/" + publication_id + "/pdf").status_code, 404)
    kept = app.state.loop.parent_shares.find_id(share_id)  # type: ignore[attr-defined]
    test.assertIsNone(kept.revoked_at)
    test.assertEqual(kept.view_count, 0)


def _security(test: unittest.TestCase, app: object, admin: TestClient, teacher: TestClient, roster: list[dict[str, str]]) -> None:
    left = roster[1]["client"]
    signed_out = left.post("/api/logout")
    _ok(test, signed_out)
    stale = left.get("/api/session")
    test.assertEqual(stale.status_code, 401, stale.text[:180])
    stopped = admin.post(
        "/api/admin/students/" + roster[2]["student_id"] + "/account/status",
        json={"status": "disabled"},
    )
    _ok(test, stopped)
    test.assertNotIn(_SECRET, stopped.text)
    disabled = roster[2]["client"].get("/api/student/today?subject_id=math")
    test.assertEqual(disabled.status_code, 401, disabled.text[:180])
    replay = TestClient(app)
    replay.__enter__()
    try:
        failed = replay.post("/api/login", json={"username": roster[2]["login"], "secret": _SECRET})
        test.assertEqual(failed.status_code, 401, failed.text[:180])
        test.assertNotIn(_SECRET, failed.text)
    finally:
        replay.__exit__(None, None, None)
    admin_id = str(admin.get("/api/session").json()["user_id"])
    http_off = admin.post("/api/admin/teachers/" + admin_id + "/disable", json={})
    test.assertNotEqual(http_off.status_code, 200, http_off.text[:180])
    still = admin.get("/api/session")
    _ok(test, still)
    test.assertEqual(still.json()["role"], "admin")
    found: dict[str, str] = {}

    def work(db: object) -> Ok[bool]:
        actor = Actor(admin_id, "admin", ACTOR_ADMIN_ID)
        others = [user for user in db.users.list_role("admin") if str(user.user_id) != admin_id and str(user.status) == "active"]  # type: ignore[attr-defined]
        for user in others:
            moved = change_role(db, actor, str(user.user_id), "teacher", app.state.deps, "m08a-other")  # type: ignore[attr-defined]
            if isinstance(moved, Err):
                found["other"] = moved.code
                raise RuntimeError("m08a-other")
        stopped_user = disable_user(db, actor, admin_id, app.state.deps, "m08a-off")  # type: ignore[attr-defined]
        changed = change_role(db, actor, admin_id, "teacher", app.state.deps, "m08a-role")  # type: ignore[attr-defined]
        user = db.users.by_id(admin_id)  # type: ignore[attr-defined]
        found["disable"] = stopped_user.code if isinstance(stopped_user, Err) else "ok"
        found["role"] = changed.code if isinstance(changed, Err) else "ok"
        found["status"] = str(user.status)
        found["kept"] = str(user.role)
        if others:
            found["rolled"] = "yes"
            raise RuntimeError("m08a-rollback")
        return Ok(True)

    result = execute(app.state.opener, work, app.state.deps.logger, "m08a-last-admin")  # type: ignore[attr-defined]
    test.assertNotIn("other", found)
    if found.get("rolled") == "yes":
        test.assertIsInstance(result, Err)
    else:
        test.assertIsInstance(result, Ok)
    test.assertEqual(found["disable"], "last_admin")
    test.assertEqual(found["role"], "last_admin")
    test.assertEqual(found["status"], "active")
    test.assertEqual(found["kept"], "admin")
    text = _audit_text(admin)
    test.assertNotIn(_SECRET, text)
    for row in roster:
        test.assertNotIn(row["name"], text)
        test.assertNotIn(row["external_id"], text)
    del teacher


def _assert_student_report(test: unittest.TestCase, student: TestClient, publication_id: str, edition: int) -> None:
    listed = student.get("/api/student/reports?subject_id=math")
    _ok(test, listed)
    test.assertEqual(listed.headers.get("cache-control"), "no-store, private")
    match = [row for row in listed.json()["reports"] if row["publication_id"] == publication_id]
    test.assertEqual(len(match), 1)
    test.assertEqual(match[0]["edition_no"], edition)
    test.assertNotIn("teacher_note", listed.text)
    test.assertNotIn("internal_observation", listed.text)
    test.assertNotIn(_NOTE, listed.text)
    pdf = student.get("/api/student/reports/" + publication_id + "/pdf")
    _ok(test, pdf)
    test.assertTrue(pdf.content.startswith(b"%PDF"))
    test.assertIn(b"edition v" + str(edition).encode("ascii"), pdf.content)
    test.assertNotIn(_NOTE.encode("utf-8"), pdf.content)
    test.assertNotIn(b"teacher_note", pdf.content)


def _publish(teacher: TestClient, student_id: str, advice: str, supersedes: str) -> object:
    body = {"subject_id": "math", "period_kind": "term", "period_key": "", "family_advice": advice, "next_plan": "next-m08a", "ability_v2": {"math_computation": {"score": 60, "evidence_count": 1, "note": ""}}, "habits": {"homework": {"status": "good", "note": "按时"}}, "supersedes_publication_id": supersedes}
    return teacher.post("/api/practice/students/" + student_id + "/report/publish", json=body)


def _summary(test: unittest.TestCase, teacher: TestClient, group: str) -> dict[str, object]:
    response = teacher.get("/api/practice/analytics/class", params={"group": group})
    _ok(test, response)
    summary = response.json()["summary"]
    test.assertIsInstance(summary, dict)
    return summary


def _mark(
    test: unittest.TestCase,
    app: object,
    teacher: TestClient,
    paper_id: str,
    common_id: str,
    common_verdict: str,
    other_verdict: str,
    fail_ai: bool = False,
) -> None:
    intake_ids = _upload(teacher, paper_id)
    if fail_ai:
        test.assertTrue(intake_ids)
        _fail_ai(test, app, teacher, intake_ids[0])
    for order_no, question_id in _orders(app, paper_id):
        verdict = common_verdict if question_id == common_id else other_verdict
        decided = teacher.put(
            "/api/practice/papers/" + paper_id + "/items/" + str(order_no) + "/decision",
            json={"action": "manual", "verdict": verdict},
        )
        _ok(test, decided)


def _decide_all(test: unittest.TestCase, teacher: TestClient, paper_id: str, verdict: str, comment: str = "") -> None:
    _upload(teacher, paper_id)
    status = teacher.get("/api/practice/papers/" + paper_id + "/intake")
    _ok(test, status)
    body: dict[str, str] = {"action": "manual", "verdict": verdict}
    if comment:
        body["comment"] = comment
    orders = [int(row.get("order_no") or 1) for row in (status.json().get("items") or [])] or [1]
    for order_no in orders:
        decided = teacher.put("/api/practice/papers/" + paper_id + "/items/" + str(order_no) + "/decision", json=body)
        if not (decided.status_code == 404 and order_no != 1):
            _ok(test, decided)


def _upload(teacher: TestClient, paper_id: str) -> list[str]:
    status = teacher.get("/api/practice/papers/" + paper_id + "/intake")
    if status.status_code != 200:
        raise AssertionError(status.text[:300])
    found: list[str] = []
    for row in status.json().get("pages") or []:
        if row.get("received"):
            if row.get("intake_id"):
                found.append(str(row["intake_id"]))
            continue
        page_no = int(row.get("page_no") or 0)
        uploaded = teacher.put(
            "/api/practice/papers/" + paper_id + "/pages/" + str(page_no) + "/intake?located_by=manual",
            content=b"\xff\xd8" + paper_id.encode("ascii") + b"\xff\xd9",
            headers={"Content-Type": "image/jpeg", "X-K12-CSRF": str(teacher.headers.get("x-k12-csrf") or "")},
        )
        if uploaded.status_code != 200:
            raise AssertionError(uploaded.text[:300])
        if uploaded.json().get("intake_id"):
            found.append(str(uploaded.json()["intake_id"]))
    return found


def _replace_photo(test: unittest.TestCase, teacher: TestClient, paper_id: str) -> None:
    status = teacher.get("/api/practice/papers/" + paper_id + "/intake")
    _ok(test, status)
    replaced_any = False
    for row in status.json().get("pages") or []:
        if not row.get("received"):
            continue
        page_no = int(row.get("page_no") or 0)
        replaced = teacher.put(
            "/api/practice/papers/" + paper_id + "/pages/" + str(page_no) + "/intake?located_by=manual&replace=true",
            content=b"\xff\xd8" + b"recheck" + b"\xff\xd9",
            headers={"Content-Type": "image/jpeg", "X-K12-CSRF": str(teacher.headers.get("x-k12-csrf") or "")},
        )
        _ok(test, replaced)
        replaced_any = True
    test.assertTrue(replaced_any)


def _fail_ai(test: unittest.TestCase, app: object, teacher: TestClient, intake_id: str) -> None:
    app.state.loop = replace(app.state.loop, model=MockModel(scenario="timeout"))  # type: ignore[attr-defined]
    started = teacher.post("/api/practice/intake/" + intake_id + "/ai-runs", json={})
    test.assertEqual(started.status_code, 202, started.text[:300])
    run_id = str(started.json()["run_id"])
    done = None
    for _ in range(40):
        current = teacher.get("/api/practice/ai-runs/" + run_id)
        if current.status_code == 200 and current.json().get("status") in {"failed", "succeeded"}:
            done = current
            break
    test.assertIsNotNone(done)
    test.assertEqual(done.json()["status"], "failed")  # type: ignore[union-attr]
    test.assertEqual(done.json()["suggestions"], [])  # type: ignore[union-attr]


def _orders(app: object, paper_id: str) -> list[tuple[int, str]]:
    rows = list(app.state.loop.items.items_of(paper_id))  # type: ignore[attr-defined]
    rows.sort(key=lambda row: int(row.order_no))
    if rows:
        return [(int(row.order_no), str(row.question_version_id)) for row in rows]
    paper = app.state.loop.practice.get_paper(paper_id)  # type: ignore[attr-defined]
    return [(1, str(paper.question_version_id))]


def _plan(question_id: str) -> dict[str, object]:
    step = {"step_id": "stp-m08a-q", "step_type": "question", "title": "例题", "question_version_id": question_id, "teacher_note": _PRIVATE, "reveal_answer": False}
    return {"subject_id": "math", "title": "机构标准教案", "plan_kind": "template", "scope": "org_standard", "path_mode": "textbook", "steps": [step], "status": "active"}


def _plan_steps(teacher: TestClient, plan_id: str) -> list[dict[str, object]]:
    listed = teacher.get("/api/practice/teaching/plans?subject_id=math")
    if listed.status_code != 200:
        raise AssertionError(listed.text[:300])
    org = next(item for item in listed.json()["plans"] if item["plan_id"] == plan_id)
    return list(org["steps"])


def _step(payload: dict[str, object], kind: str) -> dict[str, object]:
    return next(step for step in payload["steps"] if step["step_type"] == kind)  # type: ignore[index]


def _dump(payload: object) -> str:
    return json.dumps(payload, ensure_ascii=False)


def _clone(app: object, question_id: str, stem: str, answer: str) -> None:
    current = app.state.loop.approvals.read_snapshot("q-v1")  # type: ignore[attr-defined]
    app.state.loop.approvals.put(  # type: ignore[attr-defined]
        replace(
            current,
            question_version_id=question_id,
            answer_version_id="a-" + question_id,
            stem=stem,
            answer_text=answer,
            subject_id="math",
            question_approved=False,
            answer_approved=False,
            retired=False,
        )
    )


def _class_name(app: object, student_id: str) -> str:
    found: dict[str, str] = {}

    def work(db: object) -> Ok[bool]:
        row = db.students.by_id(student_id)  # type: ignore[attr-defined]
        found["class_name"] = "" if row is None else str(row.class_name or "")
        return Ok(True)

    result = execute(app.state.opener, work, app.state.deps.logger, "m08a-class")  # type: ignore[attr-defined]
    if isinstance(result, Err):
        raise AssertionError(result.code)
    return found["class_name"]


def _ensure_admin(app: object) -> None:
    def work(db: object) -> Ok[bool]:
        if db.users.by_username(ACTOR_ADMIN_ID) is None:  # type: ignore[attr-defined]
            teacher = db.users.by_username(ACTOR_TEACHER_ID)  # type: ignore[attr-defined]
            db.users.insert(replace(teacher, user_id=ACTOR_ADMIN_ID, username=ACTOR_ADMIN_ID, role="admin"))  # type: ignore[attr-defined]
        return Ok(True)

    result = execute(app.state.opener, work, app.state.deps.logger, "m08a-admin")  # type: ignore[attr-defined]
    if isinstance(result, Err):
        raise AssertionError(result.code)


def _teaching_counts(app: object) -> tuple[int, int]:
    papers = _paper_count(app)
    responses = int(app.state.loop.teaching.count_responses())  # type: ignore[attr-defined]
    return papers, responses


def _paper_count(app: object) -> int:
    return len(app.state.loop.practice.list_papers())  # type: ignore[attr-defined]


def _levels(app: object, student_id: str) -> list[tuple[str, str]]:
    rows = app.state.loop.mastery.rows_of(student_id, "math")  # type: ignore[attr-defined]
    return [(str(row.target_id), str(row.confirmed_level)) for row in rows]


def _student_id(app: object, paper_id: str) -> str:
    paper = app.state.loop.practice.get_paper(paper_id)  # type: ignore[attr-defined]
    return str(paper.student_id)


def _audit_text(admin: TestClient) -> str:
    chunks: list[str] = []
    offset = 0
    while True:
        page = admin.get("/api/admin/audit", params={"limit": 200, "offset": offset})
        if page.status_code != 200:
            raise AssertionError(page.text[:300])
        body = page.json()
        chunks.append(page.text)
        events = body.get("events") or []
        offset += len(events)
        total = int(body.get("total") or 0)
        if not events or offset >= total:
            return "\n".join(chunks)


def _client(app: object, username: str, secret: str, opened: list[TestClient]) -> TestClient:
    client = TestClient(app)
    client.__enter__()
    opened.append(client)
    _login(client, app, username, secret)
    return client


def _login(client: TestClient, app: object, username: str, secret: str) -> None:
    client.cookies.clear()
    response = client.post("/api/login", json={"username": username, "secret": secret})
    if response.status_code == 429:
        _clear_attempts(app)
        response = client.post("/api/login", json={"username": username, "secret": secret})
    if response.status_code != 200:
        raise AssertionError(str(response.status_code))
    client.headers["X-K12-CSRF"] = str(response.json()["csrf_token"])


def _clear_attempts(app: object) -> None:
    def work(db: object) -> Ok[bool]:
        rows = getattr(db.attempts, "_rows", None)
        if isinstance(rows, list):
            rows.clear()
        return Ok(True)

    execute(app.state.opener, work, app.state.deps.logger, "m08a-attempts")  # type: ignore[attr-defined]
    dsn = os.environ.get("K12_PG_DSN", "").strip()
    if not dsn:
        return
    name = urlsplit(dsn).path.strip("/").split("/")[-1]
    if name in {"k12", "k12_trial", "postgres"}:
        return
    import psycopg

    with psycopg.connect(dsn) as conn:
        conn.execute("DELETE FROM login_attempts")
        conn.commit()


def _ok(test: unittest.TestCase, response: object, code: int = 200) -> None:
    status = getattr(response, "status_code", 0)
    text = str(getattr(response, "text", ""))[:400]
    test.assertEqual(status, code, text)


def _pg_app() -> object:
    names = ("K12_ENV", "K12_LOG_FILE", "K12_AI_PROVIDER", "K12_AI_MOCK", "K12_PAPER_QR", "K12_FILE_DIR", "K12_PG_POOL_MAX")
    previous = {name: os.environ.get(name) for name in names}
    os.environ.update({"K12_ENV": "development", "K12_LOG_FILE": "0", "K12_AI_PROVIDER": "mock", "K12_AI_MOCK": "ok", "K12_PAPER_QR": "on", "K12_FILE_DIR": "", "K12_PG_POOL_MAX": "5"})
    try:
        return create_app(seed=True, persist=True)
    finally:
        for name, value in previous.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
