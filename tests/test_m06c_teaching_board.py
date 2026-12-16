"""M06-C board drafts. Org-standard plans stay unchanged. Private ink stays off the projection."""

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
from backend.identity.application.run import execute
from backend.identity.domain.records import Grant, Student
from backend.kernel.result import Err, Ok

_STUDENT = "s-m06c-1"
_NAME = "NM06CNAME"
_EXTERNAL = "EM06CNO"
_NOTE = "公开板书 $|a|$"
_OWN = "个人板书公开"
_PRIVATE = "OWN-PRIVATE-M06C"
_NOTICE = "板书默认不进入机构共享库，预览确认后方可自行分享"
_ROOT = {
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
_STROKE = {
    "tool": "pen",
    "color": "#224488",
    "width": 2,
    "points": [{"x": 1, "y": 2}, {"x": 3, "y": 4}],
}
_ERASER = {
    "tool": "eraser",
    "color": "#ffffff",
    "width": 8,
    "points": [{"x": 5, "y": 6}],
}


class M06CBoardTest(unittest.TestCase):
    def test_memory_board_stays_out_of_org_standard(self) -> None:
        app = _app()
        with TestClient(app) as client:
            _cover(self, app, client)


class M06CBoardPgTest(unittest.TestCase):
    def setUp(self) -> None:
        dsn = os.environ.get("K12_PG_DSN", "").strip()
        if not dsn:
            self.skipTest("K12_PG_DSN is not set")
        name = urlsplit(dsn).path.strip("/").split("/")[-1]
        if name in {"k12", "k12_trial"} and os.environ.get("GITHUB_ACTIONS", "") == "":
            self.fail("refusing a local database")

    def test_postgres_board_stays_out_of_org_standard(self) -> None:
        app = _pg_app()
        with TestClient(app) as client:
            _cover(self, app, client)


def _cover(test: unittest.TestCase, app: object, client: TestClient) -> None:
    _ensure_admin(app)
    _plant(app)
    _copy_user(app, "t-m06c")
    _anonymous(test, client, "tses-m06c-none")
    admin = _login_as(client, ACTOR_ADMIN_ID)
    org = client.post(
        "/api/practice/teaching/plans",
        json={
            "subject_id": "math",
            "title": "机构标准教案",
            "plan_kind": "template",
            "scope": "org_standard",
            "path_mode": "textbook",
            "steps": [{
                "step_id": "stp-m06c-org",
                "step_type": "note",
                "title": "机构步骤",
                "public_body": "ORG-PUBLIC-M06C",
                "teacher_note": "",
            }],
        },
        headers=_csrf(admin),
    )
    test.assertEqual(org.status_code, 200, org.text)
    org_id = str(org.json()["plan_id"])
    token = _login_as(client, ACTOR_TEACHER_ID)
    course = client.post(
        "/api/practice/teaching/courses",
        json={"subject_id": "math", "title": "数轴小班", "student_ids": [_STUDENT]},
        headers=_csrf(token),
    )
    test.assertEqual(course.status_code, 200, course.text)
    opened = client.post(
        "/api/practice/teaching/sessions",
        json={
            "course_id": course.json()["course_id"],
            "source_plan_id": org_id,
            "title": "机构课",
            "scheduled_on": "2026-12-17",
            "duration_minutes": 40,
        },
        headers=_csrf(token),
    )
    test.assertEqual(opened.status_code, 200, opened.text)
    session_id = str(opened.json()["session_id"])
    own_plan = client.post(
        "/api/practice/teaching/plans",
        json={
            "subject_id": "math",
            "title": "个人备课",
            "plan_kind": "adhoc",
            "scope": "teacher_private",
            "path_mode": "textbook",
            "steps": [{
                "step_id": "stp-m06c-own",
                "step_type": "note",
                "title": "个人步骤",
                "public_body": "OWN-PUBLIC-M06C",
                "teacher_note": _PRIVATE,
            }],
        },
        headers=_csrf(token),
    )
    test.assertEqual(own_plan.status_code, 200, own_plan.text)
    own_id = str(own_plan.json()["plan_id"])
    own_session = client.post(
        "/api/practice/teaching/sessions",
        json={
            "course_id": course.json()["course_id"],
            "source_plan_id": own_id,
            "title": "个人课",
            "scheduled_on": "2026-12-17",
            "duration_minutes": 40,
        },
        headers=_csrf(token),
    )
    test.assertEqual(own_session.status_code, 200, own_session.text)
    own_session_id = str(own_session.json()["session_id"])
    org_before = _plan_snapshot(app, org_id)
    base = "/api/practice/teaching/sessions/" + session_id + "/board"
    empty = client.get(base)
    test.assertEqual(empty.status_code, 200, empty.text)
    test.assertEqual(empty.json()["status"], "cleared")
    test.assertEqual(empty.json()["strokes"], [])
    test.assertEqual(empty.json()["board_note"], "")
    test.assertEqual(empty.json()["target_plan_id"], "")
    test.assertEqual(empty.json()["shared_to_org_standard"], False)
    test.assertIsNone(app.state.loop.teaching.board_draft(session_id))  # type: ignore[attr-defined]
    saved = client.put(
        base,
        json={"strokes": [_STROKE, _ERASER], "board_note": _NOTE},
        headers=_csrf(token),
    )
    test.assertEqual(saved.status_code, 200, saved.text)
    test.assertEqual(saved.json()["status"], "draft")
    test.assertEqual(saved.json()["strokes"], [_STROKE, _ERASER])
    test.assertEqual(saved.json()["board_note"], _NOTE)
    test.assertFalse(saved.json()["shared_to_org_standard"])
    test.assertNotIn(_NAME, saved.text)
    test.assertNotIn(_STUDENT, saved.text)
    again = client.get(base)
    test.assertEqual(again.status_code, 200, again.text)
    test.assertEqual(again.json()["strokes"], saved.json()["strokes"])
    test.assertEqual(again.json()["board_note"], _NOTE)
    test.assertEqual(again.json()["stroke_count"], 2)
    _reject(test, client, base, token, {"strokes": [_huge()], "board_note": "x"})
    _reject(test, client, base, token, {"strokes": [_STROKE] * 201, "board_note": "x"})
    _reject(test, client, base, token, {"strokes": [_STROKE], "board_note": "x" * 1001})
    _reject(test, client, base, token, {"strokes": [{"tool": "spray", "color": "#000", "width": 2, "points": [{"x": 1, "y": 1}]}], "board_note": "x"})
    _reject(test, client, base, token, {"strokes": [{"tool": "pen", "color": "#000", "width": True, "points": [{"x": 1, "y": 1}]}], "board_note": "x"})
    test.assertEqual(client.get(base).json()["board_note"], _NOTE)
    test.assertEqual(client.get(base).json()["stroke_count"], 2)
    present = "/api/practice/teaching/sessions/" + session_id + "/presentation"
    started = client.post(present + "/start", headers=_csrf(token))
    test.assertEqual(started.status_code, 200, started.text)
    test.assertEqual(set(started.json()), _ROOT)
    hidden = json.dumps(started.json(), ensure_ascii=False)
    test.assertNotIn(_NOTE, hidden)
    test.assertNotIn(_NAME, hidden)
    test.assertNotIn("strokes", hidden)
    before_preview = _board_actions(app, session_id)
    preview = client.post(base + "/resolve", json={"action": "share_preview"}, headers=_csrf(token))
    test.assertEqual(preview.status_code, 200, preview.text)
    test.assertEqual(preview.json()["notice"], _NOTICE)
    test.assertEqual(preview.json()["preview"], _NOTE)
    test.assertEqual(preview.json()["stroke_count"], 2)
    test.assertTrue(preview.json()["shared_org_plan_unchanged"])
    test.assertFalse(preview.json()["shared_to_org_standard"])
    test.assertEqual(preview.json()["status"], "draft")
    test.assertEqual(_board_actions(app, session_id), before_preview)
    test.assertEqual(client.get(base).json()["status"], "draft")
    missing = client.post(base + "/resolve", json={}, headers=_csrf(token))
    test.assertEqual(missing.status_code, 400, missing.text)
    test.assertEqual(missing.json()["code"], "validation_failed")
    illegal = client.post(base + "/resolve", json={"action": "share"}, headers=_csrf(token))
    test.assertEqual(illegal.status_code, 400, illegal.text)
    test.assertEqual(illegal.json()["code"], "validation_failed")
    kept = client.post(base + "/resolve", json={"action": "keep"}, headers=_csrf(token))
    test.assertEqual(kept.status_code, 200, kept.text)
    test.assertEqual(kept.json()["status"], "kept")
    test.assertEqual(kept.json()["strokes"], [_STROKE, _ERASER])
    test.assertFalse(kept.json()["shared_to_org_standard"])
    added = client.post(base + "/resolve", json={"action": "add_to_plan"}, headers=_csrf(token))
    test.assertEqual(added.status_code, 200, added.text)
    test.assertEqual(added.json()["status"], "added_to_plan")
    test.assertEqual(added.json()["target_plan_id"], "")
    test.assertTrue(added.json()["shared_org_plan_unchanged"])
    test.assertFalse(added.json()["shared_to_org_standard"])
    _assert_plan(test, app, org_id, org_before)
    session = client.get("/api/practice/teaching/sessions/" + session_id)
    test.assertEqual(session.status_code, 200, session.text)
    step = session.json()["planned_steps"][-1]
    test.assertEqual(step["step_type"], "note")
    test.assertEqual(step["title"], "课后板书")
    test.assertEqual(step["teacher_note"], "")
    test.assertEqual(step["public_body"], _NOTE)
    test.assertNotIn("strokes", json.dumps(step, ensure_ascii=False))
    shown = client.get(present)
    test.assertEqual(shown.status_code, 200, shown.text)
    test.assertEqual(set(shown.json()), _ROOT)
    public = json.dumps(shown.json(), ensure_ascii=False)
    test.assertIn(_NOTE, public)
    test.assertNotIn(_NAME, public)
    test.assertNotIn('"points"', public)
    _pad_steps(app, session_id)
    overflow = client.post(base + "/resolve", json={"action": "add_to_plan"}, headers=_csrf(token))
    test.assertEqual(overflow.status_code, 400, overflow.text)
    test.assertEqual(overflow.json()["code"], "validation_failed")
    _assert_plan(test, app, org_id, org_before)
    own_base = "/api/practice/teaching/sessions/" + own_session_id + "/board"
    own_saved = client.put(
        own_base,
        json={"strokes": [_STROKE], "board_note": _OWN},
        headers=_csrf(token),
    )
    test.assertEqual(own_saved.status_code, 200, own_saved.text)
    own_added = client.post(own_base + "/resolve", json={"action": "add_to_plan"}, headers=_csrf(token))
    test.assertEqual(own_added.status_code, 200, own_added.text)
    test.assertEqual(own_added.json()["target_plan_id"], own_id)
    test.assertTrue(own_added.json()["shared_org_plan_unchanged"])
    own_after = app.state.loop.teaching.plan(own_id)  # type: ignore[attr-defined]
    test.assertEqual(own_after.scope, "teacher_private")
    test.assertEqual(own_after.owner_user_id, ACTOR_TEACHER_ID)
    test.assertEqual(own_after.steps[-1]["title"], "课后板书")
    test.assertEqual(own_after.steps[-1]["teacher_note"], "")
    test.assertEqual(own_after.steps[-1]["public_body"], _OWN)
    test.assertEqual(own_after.steps[0]["teacher_note"], _PRIVATE)
    _assert_plan(test, app, org_id, org_before)
    own_present = client.get("/api/practice/teaching/sessions/" + own_session_id + "/presentation")
    test.assertEqual(own_present.status_code, 200, own_present.text)
    test.assertNotIn(_PRIVATE, json.dumps(own_present.json(), ensure_ascii=False))
    cleared = client.post(base + "/resolve", json={"action": "clear"}, headers=_csrf(token))
    test.assertEqual(cleared.status_code, 200, cleared.text)
    test.assertEqual(cleared.json()["status"], "cleared")
    test.assertEqual(cleared.json()["strokes"], [])
    test.assertEqual(cleared.json()["board_note"], "")
    test.assertFalse(cleared.json()["shared_to_org_standard"])
    empty_add = client.post(base + "/resolve", json={"action": "add_to_plan"}, headers=_csrf(token))
    test.assertEqual(empty_add.status_code, 400, empty_add.text)
    test.assertEqual(empty_add.json()["message"], "没有可加入的板书")
    _assert_plan(test, app, org_id, org_before)
    actions = [item[0] for item in _board_actions(app, session_id)]
    test.assertIn("teaching_board_drafted", actions)
    test.assertIn("teaching_board_kept", actions)
    test.assertIn("teaching_board_added_to_plan", actions)
    test.assertIn("teaching_board_cleared", actions)
    test.assertNotIn("teaching_board_shared", actions)
    for _action, detail in _board_actions(app, session_id):
        test.assertIn("math", detail)
        test.assertNotIn(_NAME, detail)
        test.assertNotIn(_STUDENT, detail)
        test.assertNotIn(_PRIVATE, detail)
    stored = _plan_snapshot(app, org_id)
    other = _login_as(client, "t-m06c")
    for method, path, payload in (
        ("GET", base, None),
        ("PUT", base, {"strokes": [_STROKE], "board_note": "越权"}),
        ("POST", base + "/resolve", {"action": "clear"}),
    ):
        response = client.request(method, path, json=payload, headers=_csrf(other))
        test.assertEqual(response.status_code, 403, path + " " + response.text)
        test.assertEqual(response.json()["code"], "permission_denied")
    test.assertEqual(app.state.loop.teaching.board_draft(session_id)["status"], "cleared")  # type: ignore[attr-defined]
    test.assertEqual(_plan_snapshot(app, org_id), stored)
    boss = _login_as(client, ACTOR_ADMIN_ID)
    blocked = client.get(base, headers=_csrf(boss))
    test.assertEqual(blocked.status_code, 403, blocked.text)
    test.assertEqual(blocked.json()["code"], "permission_denied")
    client.cookies.clear()
    _anonymous(test, client, session_id)


def _anonymous(test: unittest.TestCase, client: TestClient, session_id: str) -> None:
    client.cookies.clear()
    base = "/api/practice/teaching/sessions/" + session_id + "/board"
    for method, path, payload in (
        ("GET", base, None),
        ("PUT", base, {"strokes": [], "board_note": ""}),
        ("POST", base + "/resolve", {"action": "keep"}),
    ):
        response = client.request(method, path, json=payload)
        test.assertEqual(response.status_code, 401, path + " " + response.text)
        test.assertEqual(response.json()["code"], "unauthenticated")


def _reject(test: unittest.TestCase, client: TestClient, base: str, token: str, payload: dict[str, object]) -> None:
    response = client.put(base, json=payload, headers=_csrf(token))
    test.assertEqual(response.status_code, 400, response.text)
    test.assertEqual(response.json()["code"], "validation_failed")


def _huge() -> dict[str, object]:
    return {"tool": "pen", "color": "#000000", "width": 1, "points": [{"x": 0, "y": 0}] * 501}


def _pad_steps(app: object, session_id: str) -> None:
    teaching = app.state.loop.teaching  # type: ignore[attr-defined]
    session = teaching.session(session_id)
    steps = [dict(step) for step in session.planned_steps]
    index = 0
    while len(steps) < 30:
        steps.append(
            {
                "step_id": "stp-m06c-pad-" + str(index),
                "step_type": "note",
                "title": "占位",
                "card_id": "",
                "card_version_no": 0,
                "question_version_id": "",
                "public_body": "",
                "teacher_note": "",
                "reveal_answer": False,
            }
        )
        index += 1
    teaching.save_session(replace(session, planned_steps=tuple(steps)))


def _plan_snapshot(app: object, plan_id: str) -> tuple[object, ...]:
    plan = app.state.loop.teaching.plan(plan_id)  # type: ignore[attr-defined]
    return (plan.scope, plan.owner_user_id, plan.updated_at, tuple(dict(step) for step in plan.steps))


def _assert_plan(test: unittest.TestCase, app: object, plan_id: str, before: tuple[object, ...]) -> None:
    test.assertEqual(_plan_snapshot(app, plan_id), before)
    test.assertEqual(before[0], "org_standard")


def _board_actions(app: object, session_id: str) -> list[tuple[str, str]]:
    identity = app.state.loop.identity  # type: ignore[attr-defined]
    book = getattr(identity, "audits", None)
    events = getattr(book, "events", None)
    if isinstance(events, list):
        return [
            (str(event.action), str(event.detail or ""))
            for event in events
            if str(getattr(event, "target_id", "") or "") == session_id
            and str(getattr(event, "action", "") or "").startswith("teaching_board")
        ]
    dsn = os.environ.get("K12_PG_DSN", "").strip()
    if not dsn:
        return []
    import psycopg

    with psycopg.connect(dsn) as conn:
        rows = conn.execute(
            """
            SELECT action, COALESCE(detail_json::text, '')
            FROM audit_events
            WHERE target_id = %s AND action LIKE 'teaching_board%%'
            ORDER BY event_id
            """,
            (session_id,),
        ).fetchall()
    return [(str(row[0]), str(row[1])) for row in rows]


def _plant(app: object) -> None:
    now = datetime.now(timezone.utc)

    def work(db: object) -> Ok[bool]:
        if db.students.by_id(_STUDENT) is None:  # type: ignore[attr-defined]
            db.students.insert(  # type: ignore[attr-defined]
                Student(
                    student_id=_STUDENT,
                    external_id=_EXTERNAL,
                    name=_NAME,
                    grade="g7",
                    subject_id="math",
                    status="active",
                    created_by=ACTOR_TEACHER_ID,
                    created_at=now,
                    updated_at=now,
                    class_name="c-m06c",
                )
            )
        if db.grants.active(ACTOR_TEACHER_ID, _STUDENT, "math") is None:  # type: ignore[attr-defined]
            db.grants.insert(  # type: ignore[attr-defined]
                Grant(
                    grant_id=str(uuid.uuid4()),
                    teacher_id=ACTOR_TEACHER_ID,
                    student_id=_STUDENT,
                    subject_id="math",
                    granted_by=ACTOR_TEACHER_ID,
                    granted_at=now,
                )
            )
        return Ok(True)

    result = execute(app.state.opener, work, app.state.deps.logger, "m06c-plant")  # type: ignore[attr-defined]
    if isinstance(result, Err):
        raise AssertionError(result.code)


def _ensure_admin(app: object) -> None:
    def work(db: object) -> Ok[bool]:
        if db.users.by_username(ACTOR_ADMIN_ID) is None:  # type: ignore[attr-defined]
            teacher = db.users.by_username(ACTOR_TEACHER_ID)  # type: ignore[attr-defined]
            db.users.insert(replace(teacher, user_id=ACTOR_ADMIN_ID, username=ACTOR_ADMIN_ID, role="admin"))  # type: ignore[attr-defined]
        return Ok(True)

    result = execute(app.state.opener, work, app.state.deps.logger, "m06c-admin")  # type: ignore[attr-defined]
    if isinstance(result, Err):
        raise AssertionError(result.code)


def _copy_user(app: object, username: str) -> None:
    def work(db: object) -> Ok[bool]:
        if db.users.by_username(username) is None:  # type: ignore[attr-defined]
            teacher = db.users.by_username(ACTOR_TEACHER_ID)  # type: ignore[attr-defined]
            db.users.insert(replace(teacher, user_id=username, username=username, role="teacher"))  # type: ignore[attr-defined]
        return Ok(True)

    result = execute(app.state.opener, work, app.state.deps.logger, "m06c-user")  # type: ignore[attr-defined]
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
