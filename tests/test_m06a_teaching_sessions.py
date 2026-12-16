"""M06-A plans, small courses, sessions, and classroom evidence."""

from __future__ import annotations

import hashlib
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
from backend.knowledge.models import KnowledgePoint
from backend.practice.domain.teaching import ClassroomResponse

_PNG = b"\x89PNG\r\n\x1a\n" + b"m06a"
_ORAL = "围观属于听讲、口头观察暂作观察，不能充当评分证据"
_PHOTO = "本人实作需要作答照片后才能确认结论"


class M06ATeachingTest(unittest.TestCase):
    def test_memory_plans_courses_and_classroom_evidence(self) -> None:
        app = _app()
        with TestClient(app) as client:
            _cover(self, app, client)


class M06ATeachingPgTest(unittest.TestCase):
    def setUp(self) -> None:
        dsn = os.environ.get("K12_PG_DSN", "").strip()
        if not dsn:
            self.skipTest("K12_PG_DSN is not set")
        name = urlsplit(dsn).path.strip("/").split("/")[-1]
        if name in {"k12", "k12_trial"} and os.environ.get("GITHUB_ACTIONS", "") == "":
            self.fail("refusing a local database")

    def test_postgres_plans_courses_and_classroom_evidence(self) -> None:
        app = _pg_app()
        with TestClient(app) as client:
            _cover(self, app, client)


def _cover(test: unittest.TestCase, app: object, client: TestClient) -> None:
    _ensure_admin(app)
    _plant(app, "s-m06a-1", "e-m06a-1", "c-m06a-1", grant=True)
    _plant(app, "s-m06a-2", "e-m06a-2", "c-m06a-2", grant=True)
    _plant(app, "s-m06a-x", "e-m06a-x", "c-m06a-x", grant=False)
    _copy_user(app, "t-m06a")
    admin = _login_as(client, ACTOR_ADMIN_ID)
    created = client.post(
        "/api/practice/teaching/plans",
        json=_plan_body("org-plan", "org_standard", "step-org"),
        headers=_csrf(admin),
    )
    test.assertEqual(created.status_code, 200, created.text)
    plan_id = str(created.json()["plan_id"])
    token = _login_as(client, ACTOR_TEACHER_ID)
    refused_scope = client.post(
        "/api/practice/teaching/plans",
        json=_plan_body("teacher-org", "org_standard", "step-no"),
        headers=_csrf(token),
    )
    test.assertEqual(refused_scope.status_code, 403, refused_scope.text)
    test.assertEqual(refused_scope.json()["code"], "permission_denied")
    listed = client.get("/api/practice/teaching/plans?subject_id=math")
    test.assertEqual(listed.status_code, 200, listed.text)
    org = next(item for item in listed.json()["plans"] if item["plan_id"] == plan_id)
    test.assertEqual(org["steps"][0]["title"], "step-org")
    before_courses = app.state.loop.teaching.count_courses()  # type: ignore[attr-defined]
    blocked = client.post(
        "/api/practice/teaching/courses",
        json={"subject_id": "math", "title": "blocked", "student_ids": ["s-m06a-1", "s-m06a-x"]},
        headers=_csrf(token),
    )
    test.assertEqual(blocked.status_code, 403, blocked.text)
    test.assertEqual(blocked.json()["message"], "permission_denied")
    test.assertNotIn("n-m06a", blocked.text)
    test.assertEqual(app.state.loop.teaching.count_courses(), before_courses)  # type: ignore[attr-defined]
    course = client.post(
        "/api/practice/teaching/courses",
        json={"subject_id": "math", "title": "small-class", "student_ids": ["s-m06a-1", "s-m06a-2"]},
        headers=_csrf(token),
    )
    test.assertEqual(course.status_code, 200, course.text)
    course_id = str(course.json()["course_id"])
    test.assertEqual(_class_name(app, "s-m06a-1"), "c-m06a-1")
    test.assertEqual(_class_name(app, "s-m06a-2"), "c-m06a-2")
    opened = client.post(
        "/api/practice/teaching/sessions",
        json={
            "course_id": course_id,
            "source_plan_id": plan_id,
            "title": "session-one",
            "scheduled_on": "2026-12-16",
            "duration_minutes": 60,
        },
        headers=_csrf(token),
    )
    test.assertEqual(opened.status_code, 200, opened.text)
    session = opened.json()
    session_id = str(session["session_id"])
    edited_steps = [dict(session["planned_steps"][0], title="step-session")]
    changed = client.put(
        "/api/practice/teaching/sessions/" + session_id,
        json={"planned_steps": edited_steps, "taught_step_ids": [], "summary": "after"},
        headers=_csrf(token),
    )
    test.assertEqual(changed.status_code, 200, changed.text)
    test.assertEqual(changed.json()["planned_steps"][0]["title"], "step-session")
    again = client.get("/api/practice/teaching/plans?subject_id=math")
    org_again = next(item for item in again.json()["plans"] if item["plan_id"] == plan_id)
    test.assertEqual(org_again["steps"][0]["title"], "step-org")
    admin = _login_as(client, ACTOR_ADMIN_ID)
    revised = client.put(
        "/api/practice/teaching/plans/" + plan_id,
        json=_plan_body("org-plan", "org_standard", "step-org-2", step_id=org["steps"][0]["step_id"]),
        headers=_csrf(admin),
    )
    test.assertEqual(revised.status_code, 200, revised.text)
    token = _login_as(client, ACTOR_TEACHER_ID)
    stored = client.get("/api/practice/teaching/sessions/" + session_id)
    test.assertEqual(stored.status_code, 200, stored.text)
    test.assertEqual(stored.json()["planned_steps"][0]["title"], "step-session")
    test.assertEqual(revised.json()["steps"][0]["title"], "step-org-2")
    private = client.post(
        "/api/practice/teaching/plans",
        json=_plan_body("own-plan", "teacher_private", "step-own"),
        headers=_csrf(token),
    )
    test.assertEqual(private.status_code, 200, private.text)
    private_id = str(private.json()["plan_id"])
    papers, decisions, responses, scores = _counts(app)
    marked = client.put(
        "/api/practice/teaching/sessions/" + session_id + "/attendance",
        json={
            "items": [
                {"student_id": "s-m06a-1", "attendance_status": "present", "observation_note": "oral"},
                {"student_id": "s-m06a-2", "attendance_status": "absent", "observation_note": ""},
            ]
        },
        headers=_csrf(token),
    )
    test.assertEqual(marked.status_code, 200, marked.text)
    test.assertEqual(_counts(app), (papers, decisions, responses, scores))
    test.assertEqual(responses, 0)
    test.assertEqual(papers, 0)
    test.assertEqual(decisions, 0)
    test.assertEqual(scores, 0)
    published = client.post("/api/catalog/q-v1/publish", headers=_csrf(token))
    test.assertEqual(published.status_code, 200, published.text)
    first_paper = _open_decided(client, token, "s-m06a-1", "q-v1", "incorrect")
    preview = client.get("/api/practice/teaching/sessions/" + session_id + "/prep-preview")
    test.assertEqual(preview.status_code, 200, preview.text)
    body = preview.json()
    test.assertEqual(body["status"], "planned")
    test.assertEqual(body["taught_step_ids"], [])
    test.assertTrue(body["read_only"])
    test.assertEqual(body["notice"], "只读预览，不记录为实际上课")
    test.assertIn("q-v1", [item["question_version_id"] for item in body["common_mistakes"]])
    test.assertNotIn("n-m06a", preview.text)
    stayed = client.get("/api/practice/teaching/sessions/" + session_id)
    test.assertEqual(stayed.json()["status"], "planned")
    test.assertEqual(stayed.json()["taught_step_ids"], [])
    activity = client.post(
        "/api/practice/teaching/sessions/" + session_id + "/activities",
        json={"title": "practice-1", "delivery_mode": "common", "question_version_id": "q-v1", "target_student_ids": []},
        headers=_csrf(token),
    )
    test.assertEqual(activity.status_code, 200, activity.text)
    test.assertEqual(activity.json()["source"], "classroom_practice")
    activity_id = str(activity.json()["activity_id"])
    _reject(test, client, token, activity_id, "watched", "correct", "")
    _reject(test, client, token, activity_id, "observed_oral", "partial", "")
    _reject(test, client, token, activity_id, "answered", "correct", "")
    uploaded = client.post(
        "/api/practice/teaching/activities/" + activity_id + "/evidence-image",
        content=_PNG,
        headers={"Content-Type": "image/png", "X-K12-CSRF": token},
    )
    test.assertEqual(uploaded.status_code, 200, uploaded.text)
    file_id = str(uploaded.json()["file_id"])
    test.assertTrue(file_id.startswith("cact-"), file_id)
    stolen = client.put(
        "/api/practice/teaching/activities/" + activity_id + "/responses/s-m06a-1",
        json={"participation_kind": "answered", "verdict": "correct", "evidence_file_id": "file-0123456789abcdef"},
        headers=_csrf(token),
    )
    test.assertIn(stolen.status_code, {400, 404}, stolen.text)
    saved = client.put(
        "/api/practice/teaching/activities/" + activity_id + "/responses/s-m06a-1",
        json={"participation_kind": "answered", "verdict": "correct", "evidence_file_id": file_id},
        headers=_csrf(token),
    )
    test.assertEqual(saved.status_code, 200, saved.text)
    test.assertEqual(saved.json()["source"], "classroom_practice")
    test.assertEqual(saved.json()["verdict"], "correct")
    image = client.get("/api/practice/teaching/activities/" + activity_id + "/responses/s-m06a-1/evidence-image")
    test.assertEqual(image.status_code, 200, image.content[:20])
    test.assertIn("image/png", image.headers["content-type"])
    test.assertEqual(image.headers["x-content-type-options"], "nosniff")
    test.assertTrue(image.content.startswith(b"\x89PNG"))
    wide = b"\xff\xd8\xff" + (b"\x00" * 1_200_000) + b"\xff\xd9"
    wide_up = client.post(
        "/api/practice/teaching/activities/" + activity_id + "/evidence-image",
        content=wide,
        headers={"Content-Type": "image/jpeg", "X-K12-CSRF": token},
    )
    test.assertEqual(wide_up.status_code, 200, wide_up.text)
    test.assertTrue(str(wide_up.json()["file_id"]).startswith("cact-"))
    _scores = _counts(app)[3]
    test.assertEqual(_scores, 0)
    other = _login_as(client, "t-m06a")
    hidden = client.get("/api/practice/teaching/plans?subject_id=math")
    test.assertEqual(hidden.status_code, 200, hidden.text)
    test.assertNotIn(private_id, [item["plan_id"] for item in hidden.json()["plans"]])
    stolen = client.put(
        "/api/practice/teaching/plans/" + private_id,
        json=_plan_body("own-plan", "teacher_private", "step-stolen"),
        headers=_csrf(other),
    )
    test.assertEqual(stolen.status_code, 403, stolen.text)
    test.assertEqual(stolen.json()["message"], "permission_denied")
    test.assertNotIn("n-m06a", stolen.text)
    test.assertNotIn("own-plan", stolen.text)
    _forbidden(test, client, other, session_id, activity_id)
    _lock_preview(test, app, client, token, session_id, course_id, first_paper)
    _lock_subject(test, app, client, token, private_id)
    _lock_photo(test, app, client, token, session_id, activity_id, plan_id)


def _reject(test: unittest.TestCase, client: TestClient, token: str, activity_id: str, kind: str, verdict: str, file_id: str) -> None:
    response = client.put(
        "/api/practice/teaching/activities/" + activity_id + "/responses/s-m06a-1",
        json={"participation_kind": kind, "verdict": verdict, "evidence_file_id": file_id},
        headers=_csrf(token),
    )
    test.assertEqual(response.status_code, 409, response.text)
    test.assertEqual(response.json()["code"], "classroom_evidence_required")
    expected = _ORAL if kind in {"watched", "observed_oral"} else _PHOTO
    test.assertEqual(response.json()["message"], expected)


def _forbidden(test: unittest.TestCase, client: TestClient, token: str, session_id: str, activity_id: str) -> None:
    paths = [
        ("GET", "/api/practice/teaching/sessions/" + session_id, None),
        ("PUT", "/api/practice/teaching/sessions/" + session_id + "/attendance", {"items": [{"student_id": "s-m06a-1", "attendance_status": "present"}]}),
        ("GET", "/api/practice/teaching/sessions/" + session_id + "/prep-preview", None),
        ("POST", "/api/practice/teaching/sessions/" + session_id + "/activities", {"title": "x", "delivery_mode": "common", "question_version_id": "q-v1"}),
        ("GET", "/api/practice/teaching/activities/" + activity_id + "/responses/s-m06a-1/evidence-image", None),
        ("PUT", "/api/practice/teaching/activities/" + activity_id + "/responses/s-m06a-1", {"participation_kind": "watched", "verdict": ""}),
    ]
    for method, path, payload in paths:
        if method == "GET":
            response = client.get(path)
        elif method == "POST":
            response = client.post(path, json=payload, headers=_csrf(token))
        else:
            response = client.put(path, json=payload, headers=_csrf(token))
        test.assertEqual(response.status_code, 403, path + " " + response.text)
        test.assertEqual(response.json()["code"], "permission_denied")
        test.assertNotIn("n-m06a", response.text)
        test.assertNotIn("e-m06a", response.text)
        test.assertNotIn("own-plan", response.text)


def _plan_body(title: str, scope: str, step_title: str, step_id: str = "stp-org") -> dict[str, object]:
    return {
        "subject_id": "math",
        "title": title,
        "plan_kind": "template",
        "scope": scope,
        "path_mode": "textbook",
        "steps": [{
            "step_id": step_id,
            "step_type": "note",
            "title": step_title,
            "public_body": "public",
            "teacher_note": "private-note",
            "reveal_answer": False,
        }],
        "status": "active",
    }


def _counts(app: object) -> tuple[int, int, int, int]:
    loop = app.state.loop  # type: ignore[attr-defined]
    own = {"s-m06a-1", "s-m06a-2"}
    papers = [paper for paper in loop.practice.list_papers() if paper.student_id in own]
    decisions = 0
    for paper in papers:
        decisions += len(loop.decisions.currents(paper.paper_id))
    scores = len(loop.reports.scores_of("s-m06a-1", "math")) + len(loop.reports.scores_of("s-m06a-2", "math"))
    responses = int(loop.teaching.count_responses())
    return len(papers), decisions, responses, scores


def _class_name(app: object, student_id: str) -> str:
    found: dict[str, str] = {}

    def work(db: object) -> Ok[bool]:
        row = db.students.by_id(student_id)  # type: ignore[attr-defined]
        found["class_name"] = "" if row is None else str(row.class_name or "")
        return Ok(True)

    result = execute(app.state.opener, work, app.state.deps.logger, "m06a-class")  # type: ignore[attr-defined]
    if isinstance(result, Err):
        raise AssertionError(result.code)
    return found["class_name"]


def _plant(app: object, student_id: str, external_id: str, class_name: str, grant: bool) -> None:
    now = datetime.now(timezone.utc)

    def work(db: object) -> Ok[bool]:
        if db.students.by_id(student_id) is None:  # type: ignore[attr-defined]
            db.students.insert(  # type: ignore[attr-defined]
                Student(
                    student_id=student_id,
                    external_id=external_id,
                    name="n-m06a-" + student_id[-1],
                    grade="g7",
                    subject_id="math",
                    status="active",
                    created_by=ACTOR_TEACHER_ID,
                    created_at=now,
                    updated_at=now,
                    class_name=class_name,
                )
            )
        if grant and db.grants.active(ACTOR_TEACHER_ID, student_id, "math") is None:  # type: ignore[attr-defined]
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

    result = execute(app.state.opener, work, app.state.deps.logger, "m06a-plant")  # type: ignore[attr-defined]
    if isinstance(result, Err):
        raise AssertionError(result.code)


def _ensure_admin(app: object) -> None:
    def work(db: object) -> Ok[bool]:
        if db.users.by_username(ACTOR_ADMIN_ID) is None:  # type: ignore[attr-defined]
            teacher = db.users.by_username(ACTOR_TEACHER_ID)  # type: ignore[attr-defined]
            db.users.insert(replace(teacher, user_id=ACTOR_ADMIN_ID, username=ACTOR_ADMIN_ID, role="admin"))  # type: ignore[attr-defined]
        return Ok(True)

    result = execute(app.state.opener, work, app.state.deps.logger, "m06a-admin")  # type: ignore[attr-defined]
    if isinstance(result, Err):
        raise AssertionError(result.code)


def _copy_user(app: object, username: str) -> None:
    def work(db: object) -> Ok[bool]:
        if db.users.by_username(username) is None:  # type: ignore[attr-defined]
            teacher = db.users.by_username(ACTOR_TEACHER_ID)  # type: ignore[attr-defined]
            db.users.insert(replace(teacher, user_id=username, username=username, role="teacher"))  # type: ignore[attr-defined]
        return Ok(True)

    result = execute(app.state.opener, work, app.state.deps.logger, "m06a-user")  # type: ignore[attr-defined]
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


def _login_as(client: TestClient, username: str) -> str:
    response = client.post("/api/login", json={"username": username, "secret": SYNTH_SECRET})
    if response.status_code != 200:
        raise AssertionError(response.status_code)
    return str(response.json()["csrf_token"])


def _csrf(token: str) -> dict[str, str]:
    return {"X-K12-CSRF": token}


def _lock_preview(
    test: unittest.TestCase,
    app: object,
    client: TestClient,
    token: str,
    session_id: str,
    course_id: str,
    first_paper: str,
) -> None:
    token = _login_as(client, ACTOR_TEACHER_ID)
    blank = _open_decided(client, token, "s-m06a-1", "q-v1", "blank")
    partial = _open_decided(client, token, "s-m06a-2", "q-v1", "partial")
    held = _open_decided(client, token, "s-m06a-2", "q-v1", "incorrect")
    replaced = client.put(
        "/api/practice/papers/" + held + "/pages/1/intake?located_by=manual&replace=true",
        content=b"\xff\xd8" + b"recheck-" + held.encode("ascii") + b"\xff\xd9",
        headers={"Content-Type": "image/jpeg", "X-K12-CSRF": token},
    )
    test.assertEqual(replaced.status_code, 200, replaced.text)
    loop = app.state.loop  # type: ignore[attr-defined]
    test.assertTrue(any(row.needs_recheck for row in loop.decisions.currents(held)))
    test.assertFalse(any(row.needs_recheck for row in loop.decisions.currents(first_paper)))
    before_session = client.get("/api/practice/teaching/sessions/" + session_id).json()
    before_teaching = (
        loop.teaching.count_plans(),
        loop.teaching.count_courses(),
        loop.teaching.count_responses(),
        tuple(row.session_id for row in loop.teaching.sessions_for(course_id, "math")),
    )
    before_rows = _decision_stamp(app, (first_paper, blank, partial, held))
    preview = client.get("/api/practice/teaching/sessions/" + session_id + "/prep-preview")
    test.assertEqual(preview.status_code, 200, preview.text)
    body = preview.json()
    test.assertEqual(body["common_mistakes"], [{"question_version_id": "q-v1", "student_count": 2}])
    test.assertEqual(body["pending_recheck_count"], 1)
    test.assertNotIn("n-m06a", preview.text)
    test.assertNotIn("e-m06a", preview.text)
    test.assertNotIn("s-m06a", preview.text)
    test.assertEqual(set(body["common_mistakes"][0]), {"question_version_id", "student_count"})
    test.assertEqual(client.get("/api/practice/teaching/sessions/" + session_id).json(), before_session)
    test.assertEqual(
        (
            loop.teaching.count_plans(),
            loop.teaching.count_courses(),
            loop.teaching.count_responses(),
            tuple(row.session_id for row in loop.teaching.sessions_for(course_id, "math")),
        ),
        before_teaching,
    )
    test.assertEqual(_decision_stamp(app, (first_paper, blank, partial, held)), before_rows)


def _decision_stamp(app: object, paper_ids: tuple[str, ...]) -> tuple[object, ...]:
    loop = app.state.loop  # type: ignore[attr-defined]
    stamped: list[object] = []
    for paper_id in paper_ids:
        paper = loop.practice.get_paper(paper_id)
        rows = tuple(
            (row.decision_id, row.order_no, row.verdict, row.needs_recheck)
            for row in loop.decisions.currents(paper_id)
        )
        stamped.append((paper_id, None if paper is None else paper.status, rows))
    return tuple(stamped)


def _lock_subject(test: unittest.TestCase, app: object, client: TestClient, token: str, plan_id: str) -> None:
    token = _login_as(client, ACTOR_TEACHER_ID)
    points = app.state.loop.knowledge_points  # type: ignore[attr-defined]
    if points.by_id("kp-m06a-phy") is None:
        points.insert(
            KnowledgePoint(
                knowledge_point_id="kp-m06a-phy",
                subject_id="physics",
                display_name="phy-m06a",
                chapter_name="motion",
            )
        )
    current = client.get("/api/practice/teaching/plans?subject_id=math")
    test.assertEqual(current.status_code, 200, current.text)
    plan = next(item for item in current.json()["plans"] if item["plan_id"] == plan_id)
    body = _plan_body("own-plan", "teacher_private", "step-own", step_id=plan["steps"][0]["step_id"])
    body["subject_id"] = "physics"
    body["point_ids"] = ["kp-m06a-phy"]
    refused = client.put("/api/practice/teaching/plans/" + plan_id, json=body, headers=_csrf(token))
    test.assertEqual(refused.status_code, 400, refused.text)
    test.assertEqual(refused.json()["code"], "validation_failed")
    test.assertEqual(refused.json()["message"], "教案学科不可更改")
    again = client.get("/api/practice/teaching/plans?subject_id=math")
    kept = next(item for item in again.json()["plans"] if item["plan_id"] == plan_id)
    test.assertEqual(kept["subject_id"], "math")
    test.assertEqual(kept["title"], plan["title"])
    test.assertEqual(kept["point_ids"], plan["point_ids"])
    test.assertEqual(kept["steps"], plan["steps"])
    physics = client.get("/api/practice/teaching/plans?subject_id=physics")
    test.assertEqual(physics.status_code, 200, physics.text)
    test.assertNotIn(plan_id, [item["plan_id"] for item in physics.json()["plans"]])


def _lock_photo(
    test: unittest.TestCase,
    app: object,
    client: TestClient,
    token: str,
    session_id: str,
    activity_id: str,
    plan_id: str,
) -> None:
    _grant(app, "t-m06a", "s-m06a-1", "math")
    other = _login_as(client, "t-m06a")
    course = client.post(
        "/api/practice/teaching/courses",
        json={"subject_id": "math", "title": "b-class", "student_ids": ["s-m06a-1"]},
        headers=_csrf(other),
    )
    test.assertEqual(course.status_code, 200, course.text)
    opened = client.post(
        "/api/practice/teaching/sessions",
        json={
            "course_id": course.json()["course_id"],
            "source_plan_id": plan_id,
            "title": "b-session",
            "scheduled_on": "2026-12-16",
            "duration_minutes": 45,
        },
        headers=_csrf(other),
    )
    test.assertEqual(opened.status_code, 200, opened.text)
    activity = client.post(
        "/api/practice/teaching/sessions/" + opened.json()["session_id"] + "/activities",
        json={"title": "b-practice", "delivery_mode": "common", "question_version_id": "q-v1", "target_student_ids": []},
        headers=_csrf(other),
    )
    test.assertEqual(activity.status_code, 200, activity.text)
    activity_b = str(activity.json()["activity_id"])
    payload = b"\x89PNG\r\n\x1a\n" + b"b-photo"
    uploaded = client.post(
        "/api/practice/teaching/activities/" + activity_b + "/evidence-image",
        content=payload,
        headers={"Content-Type": "image/png", "X-K12-CSRF": other},
    )
    test.assertEqual(uploaded.status_code, 200, uploaded.text)
    file_id_b = str(uploaded.json()["file_id"])
    tag = hashlib.sha256(activity_b.encode("utf-8")).hexdigest()[:8]
    test.assertEqual(file_id_b, "cact-" + tag + "-" + hashlib.sha256(payload).hexdigest()[:16])
    own_tag = hashlib.sha256(activity_id.encode("utf-8")).hexdigest()[:8]
    test.assertFalse(file_id_b.startswith("cact-" + own_tag + "-"))
    token = _login_as(client, ACTOR_TEACHER_ID)
    loop = app.state.loop  # type: ignore[attr-defined]
    before = loop.teaching.count_responses()
    test.assertIsNone(loop.teaching.response_of(activity_id, "s-m06a-2"))
    stolen = client.put(
        "/api/practice/teaching/activities/" + activity_id + "/responses/s-m06a-2",
        json={"participation_kind": "answered", "verdict": "correct", "evidence_file_id": file_id_b},
        headers=_csrf(token),
    )
    test.assertEqual(stolen.status_code, 400, stolen.text)
    test.assertEqual(stolen.json()["code"], "validation_failed")
    test.assertIsNone(loop.teaching.response_of(activity_id, "s-m06a-2"))
    test.assertEqual(loop.teaching.count_responses(), before)
    now = datetime.now(timezone.utc).replace(microsecond=0)
    loop.teaching.save_response(
        ClassroomResponse(
            "tresp-dirty-m06a",
            activity_id,
            session_id,
            "s-m06a-2",
            "answered",
            file_id_b,
            "correct",
            "",
            "t-m06a",
            now,
            now,
        )
    )
    hidden = client.get("/api/practice/teaching/activities/" + activity_id + "/responses/s-m06a-2/evidence-image")
    test.assertEqual(hidden.status_code, 404, hidden.content[:40])
    test.assertEqual(hidden.json()["code"], "not_found")
    test.assertNotIn(payload, hidden.content)
    own = client.get("/api/practice/teaching/activities/" + activity_id + "/responses/s-m06a-1/evidence-image")
    test.assertEqual(own.status_code, 200, own.content[:20])
    test.assertTrue(own.content.startswith(b"\x89PNG"))
    test.assertNotIn(b"b-photo", own.content)


def _grant(app: object, teacher_id: str, student_id: str, subject_id: str) -> None:
    now = datetime.now(timezone.utc)

    def work(db: object) -> Ok[bool]:
        if db.grants.active(teacher_id, student_id, subject_id) is None:  # type: ignore[attr-defined]
            db.grants.insert(  # type: ignore[attr-defined]
                Grant(
                    grant_id=str(uuid.uuid4()),
                    teacher_id=teacher_id,
                    student_id=student_id,
                    subject_id=subject_id,
                    granted_by=teacher_id,
                    granted_at=now,
                )
            )
        return Ok(True)

    result = execute(app.state.opener, work, app.state.deps.logger, "m06a-grant")  # type: ignore[attr-defined]
    if isinstance(result, Err):
        raise AssertionError(result.code)


def _open_decided(client: TestClient, token: str, student_id: str, question_id: str, verdict: str) -> str:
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
    paper_id = str(opened.json()["paper_id"])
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
    decided = client.put(
        "/api/practice/papers/" + paper_id + "/items/1/decision",
        json={"action": "manual", "verdict": verdict},
        headers=_csrf(token),
    )
    if decided.status_code != 200:
        raise AssertionError(decided.text)
    return paper_id
