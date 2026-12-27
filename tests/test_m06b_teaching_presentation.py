"""M06-B public projection. Private prep text never appears in the response."""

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

from backend.bootstrap.synthetic import ACTOR_ADMIN_ID, ACTOR_TEACHER_ID, SYNTH_SECRET
from backend.catalog.api import ApprovalSnapshot
from backend.identity.application.run import execute
from backend.identity.domain.records import Grant, Student
from backend.kernel.result import Err, Ok
from backend.knowledge.models import KnowledgeCard

_PNG = b"\x89PNG\r\n\x1a\n" + b"m06b"
_ANSWER = "ANS-M06B-HIDDEN-94"
_MARKERS = (
    "teacher_note",
    "observation_note",
    "summary",
    "cact-",
    "NM06BNAME",
    "EM06BNO",
    "NOTEPRIV-M06B",
    "INTPRIV-M06B",
    "CARDPRIV-M06B",
    "OBSMARK-M06B",
    "SUMMARK-M06B",
    "RESPPRIV-M06B",
    "s-m06b-1",
    "paper-m06b-1",
    "student_ids",
    "common_mistakes",
    "pending_recheck_count",
    "classroom_responses",
    "homework_paper_ids",
    "attendance",
)
_STEP_KEYS = {
    "step_id",
    "step_type",
    "title",
    "public_content",
    "substeps",
    "answer_revealed",
    "answer_text",
    "widget",
}
_ROOT_KEYS = {
    "session_id",
    "title",
    "subject_id",
    "status",
    "active",
    "safe_cover",
    "blank_screen",
    "current_step_index",
    "step_count",
    "zoom_percent",
    "revealed_step_ids",
    "revealed_substep_counts",
    "safe_cover_notice",
    "steps",
}


class M06BPresentationTest(unittest.TestCase):
    def test_memory_public_projection_stays_inside_the_whitelist(self) -> None:
        app = _app()
        with TestClient(app) as client:
            _cover(self, app, client)


class M06BPresentationPgTest(unittest.TestCase):
    def setUp(self) -> None:
        dsn = os.environ.get("K12_PG_DSN", "").strip()
        if not dsn:
            self.skipTest("K12_PG_DSN is not set")
        name = urlsplit(dsn).path.strip("/").split("/")[-1]
        if name in {"k12", "k12_trial"} and os.environ.get("GITHUB_ACTIONS", "") == "":
            self.fail("refusing a local database")

    def test_postgres_public_projection_stays_inside_the_whitelist(self) -> None:
        app = _pg_app()
        with TestClient(app) as client:
            _cover(self, app, client)


def _cover(test: unittest.TestCase, app: object, client: TestClient) -> None:
    _ensure_admin(app)
    _plant(app)
    _copy_user(app, "t-m06b")
    _question(app)
    _card(app)
    admin = _login_as(client, ACTOR_ADMIN_ID)
    del admin
    token = _login_as(client, ACTOR_TEACHER_ID)
    plan = client.post(
        "/api/practice/teaching/plans",
        json={
            "subject_id": "math",
            "title": "公开教案",
            "plan_kind": "template",
            "scope": "teacher_private",
            "path_mode": "textbook",
            "steps": [
                {
                    "step_id": "stp-m06b-card",
                    "step_type": "card",
                    "title": "知识卡",
                    "card_id": "card-m06b-1",
                    "public_body": "NOTEPUB-SHOULD-NOT-REPLACE-CARD",
                    "teacher_note": "NOTEPRIV-M06B",
                },
                {
                    "step_id": "stp-m06b-q",
                    "step_type": "question",
                    "title": "例题",
                    "question_version_id": "q-m06b-1",
                    "teacher_note": "NOTEPRIV-M06B",
                },
                {
                    "step_id": "stp-m06b-note",
                    "step_type": "note",
                    "title": "讲解",
                    "public_body": "NOTEPUB-M06B",
                    "teacher_note": "NOTEPRIV-M06B",
                },
                {
                    "step_id": "stp-m06b-act",
                    "step_type": "interactive",
                    "title": "互动占位",
                    "public_body": "INTPUB-M06B",
                    "teacher_note": "INTPRIV-M06B",
                },
            ],
        },
        headers=_csrf(token),
    )
    test.assertEqual(plan.status_code, 200, plan.text)
    course = client.post(
        "/api/practice/teaching/courses",
        json={"subject_id": "math", "title": "公开小班", "student_ids": ["s-m06b-1"]},
        headers=_csrf(token),
    )
    test.assertEqual(course.status_code, 200, course.text)
    opened = client.post(
        "/api/practice/teaching/sessions",
        json={
            "course_id": course.json()["course_id"],
            "source_plan_id": plan.json()["plan_id"],
            "title": "公开课",
            "scheduled_on": "2026-12-16",
            "duration_minutes": 40,
            "homework_paper_ids": ["paper-m06b-1"],
        },
        headers=_csrf(token),
    )
    test.assertEqual(opened.status_code, 200, opened.text)
    session_id = str(opened.json()["session_id"])
    summarized = client.put(
        "/api/practice/teaching/sessions/" + session_id,
        json={"summary": "SUMMARK-M06B"},
        headers=_csrf(token),
    )
    test.assertEqual(summarized.status_code, 200, summarized.text)
    attendance = client.put(
        "/api/practice/teaching/sessions/" + session_id + "/attendance",
        json={
            "items": [{
                "student_id": "s-m06b-1",
                "attendance_status": "present",
                "observation_note": "OBSMARK-M06B",
            }],
        },
        headers=_csrf(token),
    )
    test.assertEqual(attendance.status_code, 200, attendance.text)
    activity = client.post(
        "/api/practice/teaching/sessions/" + session_id + "/activities",
        json={
            "title": "实作",
            "delivery_mode": "common",
            "question_version_id": "q-m06b-1",
            "target_student_ids": [],
        },
        headers=_csrf(token),
    )
    test.assertEqual(activity.status_code, 200, activity.text)
    activity_id = str(activity.json()["activity_id"])
    uploaded = client.post(
        "/api/practice/teaching/activities/" + activity_id + "/evidence-image",
        content=_PNG,
        headers={"Content-Type": "image/png", "X-K12-CSRF": token},
    )
    test.assertEqual(uploaded.status_code, 200, uploaded.text)
    test.assertTrue(str(uploaded.json()["file_id"]).startswith("cact-"))
    noted = client.put(
        "/api/practice/teaching/activities/" + activity_id + "/responses/s-m06b-1",
        json={
            "participation_kind": "answered",
            "verdict": "",
            "teacher_note": "RESPPRIV-M06B",
            "evidence_file_id": uploaded.json()["file_id"],
        },
        headers=_csrf(token),
    )
    test.assertEqual(noted.status_code, 200, noted.text)
    root = "/api/practice/teaching/sessions/" + session_id + "/presentation"
    before = app.state.loop.teaching.presentation_state(session_id)  # type: ignore[attr-defined]
    test.assertIsNone(before)
    started = client.post(root + "/start", headers=_csrf(token))
    test.assertEqual(started.status_code, 200, started.text)
    _assert_public(test, started.json(), hidden=True)
    test.assertTrue(started.json()["active"])
    test.assertTrue(started.json()["safe_cover"])
    test.assertFalse(started.json()["blank_screen"])
    test.assertEqual(started.json()["zoom_percent"], 100)
    test.assertEqual(started.json()["current_step_index"], 0)
    fetched = client.get(root)
    test.assertEqual(fetched.status_code, 200, fetched.text)
    test.assertEqual(fetched.json(), started.json())
    question = _step(started.json(), "question")
    test.assertEqual(question["answer_revealed"], False)
    test.assertEqual(question["answer_text"], "")
    test.assertEqual(question["public_content"], "STEM-M06B-PUBLIC")
    card = _step(started.json(), "card")
    test.assertEqual(card["public_content"], "CARDPUB-M06B")
    test.assertEqual(card["substeps"]["total_substeps"], 2)
    test.assertEqual(card["substeps"]["items"], [])
    test.assertEqual(_step(started.json(), "note")["public_content"], "NOTEPUB-M06B")
    test.assertEqual(_step(started.json(), "interactive")["public_content"], "INTPUB-M06B")
    test.assertEqual(_step(started.json(), "interactive")["answer_text"], "")
    moved = client.put(
        root + "/state",
        json={"current_step_index": 1, "zoom_percent": 150, "blank_screen": True, "safe_cover": False},
        headers=_csrf(token),
    )
    test.assertEqual(moved.status_code, 200, moved.text)
    test.assertEqual(moved.json()["current_step_index"], 1)
    test.assertEqual(moved.json()["zoom_percent"], 150)
    test.assertTrue(moved.json()["blank_screen"])
    test.assertFalse(moved.json()["safe_cover"])
    _assert_public(test, moved.json(), hidden=True)
    again = client.get(root)
    test.assertEqual(again.json()["current_step_index"], 1)
    test.assertEqual(again.json()["zoom_percent"], 150)
    revealed = client.put(
        root + "/state",
        json={"revealed_step_ids": ["stp-m06b-q"], "revealed_substep_counts": {"stp-m06b-card": 1}},
        headers=_csrf(token),
    )
    test.assertEqual(revealed.status_code, 200, revealed.text)
    shown = _step(revealed.json(), "question")
    test.assertTrue(shown["answer_revealed"])
    test.assertEqual(shown["answer_text"], _ANSWER)
    test.assertEqual(_step(revealed.json(), "card")["substeps"]["items"], ["CARDSUB1-M06B"])
    text = json.dumps(revealed.json(), ensure_ascii=False)
    test.assertNotIn("CARDSUB2-M06B", text)
    test.assertNotIn("CARDPRIV-M06B", text)
    test.assertNotIn("NOTEPRIV-M06B", text)
    refused_page = client.put(root + "/state", json={"current_step_index": 9}, headers=_csrf(token))
    test.assertEqual(refused_page.status_code, 400, refused_page.text)
    test.assertEqual(refused_page.json()["code"], "validation_failed")
    refused_zoom = client.put(root + "/state", json={"zoom_percent": 50}, headers=_csrf(token))
    test.assertEqual(refused_zoom.status_code, 400, refused_zoom.text)
    refused_step = client.put(
        root + "/state",
        json={"revealed_step_ids": ["stp-missing"]},
        headers=_csrf(token),
    )
    test.assertEqual(refused_step.status_code, 400, refused_step.text)
    refused_count = client.put(
        root + "/state",
        json={"revealed_substep_counts": {"stp-m06b-card": -1}},
        headers=_csrf(token),
    )
    test.assertEqual(refused_count.status_code, 400, refused_count.text)
    kept = client.get(root)
    test.assertEqual(kept.json()["current_step_index"], 1)
    test.assertEqual(kept.json()["zoom_percent"], 150)
    test.assertEqual(_step(kept.json(), "question")["answer_text"], _ANSWER)
    missing = client.post(root + "/stop", json={}, headers=_csrf(token))
    test.assertEqual(missing.status_code, 400, missing.text)
    test.assertEqual(missing.json()["code"], "validation_failed")
    denied = client.post(root + "/stop", json={"confirmed": False}, headers=_csrf(token))
    test.assertEqual(denied.status_code, 400, denied.text)
    test.assertEqual(denied.json()["code"], "validation_failed")
    word = client.post(root + "/stop", json={"confirmed": "true"}, headers=_csrf(token))
    test.assertEqual(word.status_code, 400, word.text)
    still = client.get(root)
    test.assertTrue(still.json()["active"])
    stopped = client.post(root + "/stop", json={"confirmed": True}, headers=_csrf(token))
    test.assertEqual(stopped.status_code, 200, stopped.text)
    test.assertFalse(stopped.json()["active"])
    test.assertTrue(stopped.json()["safe_cover"])
    test.assertFalse(stopped.json()["blank_screen"])
    test.assertEqual(stopped.json()["zoom_percent"], 150)
    test.assertEqual(stopped.json()["current_step_index"], 1)
    _assert_public(test, stopped.json(), hidden=False)
    resumed = client.post(root + "/start", headers=_csrf(token))
    test.assertEqual(resumed.status_code, 200, resumed.text)
    test.assertTrue(resumed.json()["active"])
    test.assertFalse(resumed.json()["blank_screen"])
    test.assertTrue(resumed.json()["safe_cover"])
    test.assertEqual(resumed.json()["zoom_percent"], 150)
    test.assertEqual(resumed.json()["current_step_index"], 1)
    stored = app.state.loop.teaching.presentation_state(session_id)  # type: ignore[attr-defined]
    test.assertTrue(stored["active"])
    other = _login_as(client, "t-m06b")
    for method, path, payload in (
        ("POST", root + "/start", {}),
        ("GET", root, None),
        ("PUT", root + "/state", {"blank_screen": True}),
        ("POST", root + "/stop", {"confirmed": True}),
    ):
        if method == "GET":
            response = client.get(path)
        elif method == "POST":
            response = client.post(path, json=payload, headers=_csrf(other))
        else:
            response = client.put(path, json=payload, headers=_csrf(other))
        test.assertEqual(response.status_code, 403, path + " " + response.text)
        test.assertEqual(response.json()["code"], "permission_denied")
        _assert_text_clean(test, response.text)
    boss = _login_as(client, ACTOR_ADMIN_ID)
    blocked = client.post(root + "/start", headers=_csrf(boss))
    test.assertEqual(blocked.status_code, 403, blocked.text)
    test.assertEqual(blocked.json()["code"], "permission_denied")
    client.cookies.clear()
    quiet = client.get(root)
    test.assertEqual(quiet.status_code, 401, quiet.text)
    test.assertEqual(quiet.json()["code"], "unauthenticated")
    for path, payload in (
        (root + "/start", {}),
        (root + "/state", {"zoom_percent": 100}),
        (root + "/stop", {"confirmed": True}),
    ):
        method = client.put if path.endswith("/state") else client.post
        response = method(path, json=payload)
        test.assertEqual(response.status_code, 401, path + " " + response.text)
        test.assertEqual(response.json()["code"], "unauthenticated")


def _assert_public(test: unittest.TestCase, payload: dict[str, object], *, hidden: bool) -> None:
    test.assertEqual(set(payload), _ROOT_KEYS)
    test.assertEqual(payload["safe_cover_notice"], "课堂演示准备中 / 安全封面")
    for step in payload["steps"]:  # type: ignore[union-attr]
        test.assertEqual(set(step), _STEP_KEYS)
        test.assertEqual(set(step["substeps"]), {"items", "total_substeps"})
    extra = (_ANSWER, "CARDSUB1-M06B", "CARDSUB2-M06B") if hidden else ("CARDSUB2-M06B",)
    _assert_text_clean(test, json.dumps(payload, ensure_ascii=False), extra)
    _walk(test, payload)


def _assert_text_clean(test: unittest.TestCase, text: str, extra: tuple[str, ...] = ()) -> None:
    for marker in _MARKERS + extra:
        test.assertNotIn(marker, text)


def _walk(test: unittest.TestCase, node: object) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            test.assertNotIn(key, _MARKERS)
            _walk(test, value)
    elif isinstance(node, list):
        for item in node:
            _walk(test, item)


def _step(payload: dict[str, object], kind: str) -> dict[str, object]:
    return next(step for step in payload["steps"] if step["step_type"] == kind)  # type: ignore[union-attr]


def _question(app: object) -> None:
    app.state.loop.approvals.put(  # type: ignore[attr-defined]
        ApprovalSnapshot(
            question_version_id="q-m06b-1",
            answer_version_id="a-m06b-1",
            asset_ids=(),
            layout_template_id="layout-1",
            question_approved=True,
            answer_approved=True,
            retired=False,
            subject_id="math",
            stem="STEM-M06B-PUBLIC",
            answer_text=_ANSWER,
        )
    )


def _card(app: object) -> None:
    bank = app.state.loop.knowledge_bank  # type: ignore[attr-defined]
    try:
        _card, version = bank.create_card(
            "admin",
            ACTOR_ADMIN_ID,
            KnowledgeCard(
                "card-m06b-1",
                "concept",
                "math",
                "公开卡",
                "org_standard",
                "",
                (),
                "",
                "approved",
                origin="manual",
            ),
            (
                ("定义", "CARDPUB-M06B"),
                ("分步", "CARDSUB1-M06B"),
                ("再分", "CARDSUB2-M06B"),
                ("教师笔记", "CARDPRIV-M06B"),
            ),
        )
    except Exception as exc:
        if str(getattr(exc, "code", "") or "") != "duplicate":
            raise
        return
    bank.approve_version("admin", ACTOR_ADMIN_ID, "card-m06b-1", version.version_no)


def _plant(app: object) -> None:
    now = datetime.now(timezone.utc)

    def work(db: object) -> Ok[bool]:
        if db.students.by_id("s-m06b-1") is None:  # type: ignore[attr-defined]
            db.students.insert(  # type: ignore[attr-defined]
                Student(
                    student_id="s-m06b-1",
                    external_id="EM06BNO",
                    name="NM06BNAME",
                    grade="g7",
                    subject_id="math",
                    status="active",
                    created_by=ACTOR_TEACHER_ID,
                    created_at=now,
                    updated_at=now,
                    class_name="c-m06b",
                )
            )
        if db.grants.active(ACTOR_TEACHER_ID, "s-m06b-1", "math") is None:  # type: ignore[attr-defined]
            db.grants.insert(  # type: ignore[attr-defined]
                Grant(
                    grant_id=str(uuid.uuid4()),
                    teacher_id=ACTOR_TEACHER_ID,
                    student_id="s-m06b-1",
                    subject_id="math",
                    granted_by=ACTOR_TEACHER_ID,
                    granted_at=now,
                )
            )
        return Ok(True)

    result = execute(app.state.opener, work, app.state.deps.logger, "m06b-plant")  # type: ignore[attr-defined]
    if isinstance(result, Err):
        raise AssertionError(result.code)


def _ensure_admin(app: object) -> None:
    def work(db: object) -> Ok[bool]:
        if db.users.by_username(ACTOR_ADMIN_ID) is None:  # type: ignore[attr-defined]
            teacher = db.users.by_username(ACTOR_TEACHER_ID)  # type: ignore[attr-defined]
            db.users.insert(replace(teacher, user_id=ACTOR_ADMIN_ID, username=ACTOR_ADMIN_ID, role="admin"))  # type: ignore[attr-defined]
        return Ok(True)

    result = execute(app.state.opener, work, app.state.deps.logger, "m06b-admin")  # type: ignore[attr-defined]
    if isinstance(result, Err):
        raise AssertionError(result.code)


def _copy_user(app: object, username: str) -> None:
    def work(db: object) -> Ok[bool]:
        if db.users.by_username(username) is None:  # type: ignore[attr-defined]
            teacher = db.users.by_username(ACTOR_TEACHER_ID)  # type: ignore[attr-defined]
            db.users.insert(replace(teacher, user_id=username, username=username, role="teacher"))  # type: ignore[attr-defined]
        return Ok(True)

    result = execute(app.state.opener, work, app.state.deps.logger, "m06b-user")  # type: ignore[attr-defined]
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


def _release_login_window() -> None:
    """The scratch suite shares one IP window of 20 logins a minute."""
    dsn = os.environ.get("K12_PG_DSN", "").strip()
    if not dsn:
        return
    name = urlsplit(dsn).path.strip("/").split("/")[-1]
    if name in {"k12", "k12_trial"}:
        return
    import psycopg

    with psycopg.connect(dsn) as conn:
        conn.execute("DELETE FROM login_attempts")
        conn.commit()


def _login_as(client: TestClient, username: str) -> str:
    response = client.post("/api/login", json={"username": username, "secret": SYNTH_SECRET})
    if response.status_code == 429:
        _release_login_window()
        response = client.post("/api/login", json={"username": username, "secret": SYNTH_SECRET})
    if response.status_code != 200:
        raise AssertionError(response.status_code)
    return str(response.json()["csrf_token"])


def _csrf(token: str) -> dict[str, str]:
    return {"X-K12-CSRF": token}
