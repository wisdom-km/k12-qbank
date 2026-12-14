"""Class analytics counts only confirmed decisions for students the actor may see."""

from __future__ import annotations

import json
import os
import unittest
import uuid
from dataclasses import replace
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest import mock

from fastapi.testclient import TestClient

from backend.ai.domain.records import Run, Suggestion
from backend.bootstrap.http_app import create_app
from backend.bootstrap.synthetic import ACTOR_ADMIN_ID, ACTOR_TEACHER_ID, SYNTH_SECRET
from backend.catalog.domain.book_lesson import BookLesson
from backend.catalog.domain.publication import Publication
from backend.identity.domain.records import Grant, Student
from backend.kernel.result import Err
from backend.practice.application.class_analytics import read_class_analytics

WEAK = "student-weak-b3"
MID = "student-mid-b3"
HIGH = "student-high-b3"
IDLE = "student-idle-b3"
HIDDEN = "student-hidden-b3"
BOOK = "book-synth-b3"
NAME_WEAK = "name-weak-b3"
NAME_MID = "name-mid-b3"
NAME_HIGH = "name-high-b3"
NAME_HIDDEN = "name-hidden-b3"


class ClassAnalyticsHttpTest(unittest.TestCase):
    def test_class_name_round_trip_stays_compatible_when_omitted(self) -> None:
        app = _app()
        with TestClient(app) as client:
            admin = _login(client, ACTOR_ADMIN_ID)
            plain = client.post(
                "/api/admin/students",
                json={"external_id": "ext-plain-b3", "grade": "七年级", "subject_id": "math"},
                headers=_csrf(admin),
            )
            named = client.post(
                "/api/admin/students",
                json={
                    "external_id": "ext-room-b3",
                    "grade": "七年级",
                    "subject_id": "math",
                    "name": "name-room-b3",
                    "class_name": "1班",
                },
                headers=_csrf(admin),
            )
            student_id = str(named.json()["student_id"])
            kept = client.post(
                "/api/admin/students/" + student_id,
                json={"external_id": "ext-room-b3", "grade": "八年级", "subject_id": "math", "name": "name-room-b3"},
                headers=_csrf(admin),
            )
            cleared = client.put(
                "/api/admin/students/" + student_id,
                json={
                    "external_id": "ext-room-b3",
                    "grade": "八年级",
                    "subject_id": "math",
                    "name": "name-room-b3",
                    "class_name": "  ",
                },
                headers=_csrf(admin),
            )
            too_long = client.post(
                "/api/admin/students",
                json={"external_id": "ext-long-b3", "grade": "七年级", "subject_id": "math", "class_name": "班" * 33},
                headers=_csrf(admin),
            )
            listed = client.get("/api/admin/students")
            teacher = _login(client, ACTOR_TEACHER_ID)
            visible = client.get("/api/students")
        self.assertEqual(plain.status_code, 200, plain.text)
        self.assertEqual(plain.json()["class_name"], "")
        self.assertEqual(named.status_code, 200, named.text)
        self.assertEqual(named.json()["class_name"], "1班")
        self.assertEqual(kept.status_code, 200, kept.text)
        self.assertEqual(kept.json()["class_name"], "1班")
        self.assertEqual(kept.json()["grade"], "八年级")
        self.assertEqual(cleared.status_code, 200, cleared.text)
        self.assertEqual(cleared.json()["class_name"], "")
        self.assertEqual(too_long.status_code, 400, too_long.text)
        self.assertEqual(too_long.json()["code"], "validation_failed")
        room = next(row for row in listed.json()["students"] if row["external_id"] == "ext-room-b3")
        self.assertEqual(room["class_name"], "")
        self.assertTrue(all("class_name" in row for row in visible.json()["students"]))
        blob = json.dumps(_audit_blob(app), ensure_ascii=False)
        self.assertNotIn("name-room-b3", blob)
        self.assertNotIn("1班", blob)

    def test_confirmed_class_totals_follow_the_group_and_ignore_unconfirmed(self) -> None:
        app = _app()
        with TestClient(app) as client:
            token = _login(client, ACTOR_TEACHER_ID)
            hidden_grant = _plant(app)
            _publish(client, token)
            _catalog(app)
            weak = _issued(client, token, WEAK, ["q-rational", "q-rational", "q-equation", "q-equation", "q-rational"])
            mid = _issued(client, token, MID, ["q-rational", "q-rational", "q-rational", "q-equation"])
            high = _issued(client, token, HIGH, ["q-loose"])
            hidden = _issued(client, token, HIDDEN, ["q-loose"])
            _decide(client, token, weak, 1, "incorrect")
            _decide(client, token, weak, 2, "incorrect")
            _decide(client, token, weak, 3, "incorrect")
            _decide(client, token, weak, 4, "correct")
            _decide(client, token, mid, 1, "correct")
            _decide(client, token, mid, 2, "correct")
            _decide(client, token, mid, 3, "correct")
            _decide(client, token, mid, 4, "incorrect")
            _decide(client, token, high, 1, "correct")
            _decide(client, token, hidden, 1, "correct")
            _suggest(app, weak)
            _date(app, weak, "2026-12-01")
            _date(app, mid, "2026-12-02")
            _date(app, high, "2026-12-02")
            _date(app, hidden, "2026-12-09")
            app.state.loop.identity.grants.revoke(hidden_grant, datetime.now(timezone.utc))  # type: ignore[attr-defined]
            refused = read_class_analytics(
                SimpleNamespace(role="student", user_id="no-role-b3"),
                app.state.loop.auth,  # type: ignore[attr-defined]
                app.state.loop.practice,  # type: ignore[attr-defined]
                app.state.loop.approvals,  # type: ignore[attr-defined]
                students=app.state.loop.identity.students,  # type: ignore[attr-defined]
                grants=app.state.loop.identity.grants,  # type: ignore[attr-defined]
                items=app.state.loop.items,  # type: ignore[attr-defined]
                decisions=app.state.loop.decisions,  # type: ignore[attr-defined]
                books=app.state.loop.books,  # type: ignore[attr-defined]
            )
            whole = client.get("/api/practice/analytics/class")
            room = client.get("/api/practice/analytics/class", params={"group": "七年级|1班"})
            other = client.get("/api/practice/analytics/class", params={"group": "八年级|2班"})
            day = client.get("/api/practice/analytics/class", params={"issued_on": "2026-12-01"})
            blank = client.get("/api/practice/analytics/class", params={"group": "没有|班"})
            admin = _login(client, ACTOR_ADMIN_ID)
            admin_body = client.get("/api/practice/analytics/class").json()
        self.assertIsInstance(refused, Err)
        self.assertEqual(refused.code, "permission_denied")  # type: ignore[attr-defined]
        self.assertEqual(whole.status_code, 200, whole.text)
        body = whole.json()
        self.assertEqual(body["selected"], {"group": "全部", "issued_on": "", "batch_id": "", "view": "current"})
        self.assertEqual(body["summary"]["student_total"], 6)
        self.assertEqual(body["summary"]["active_students"], 3)
        self.assertEqual(body["summary"]["confirmed_items"], 9)
        self.assertEqual(body["summary"]["avg_score"], 66.7)
        self.assertEqual(body["summary"]["max_score"], 100.0)
        self.assertEqual(body["summary"]["min_score"], 25.0)
        self.assertEqual(body["summary"]["pass_rate"], 66.7)
        self.assertEqual(
            [(row["label"], row["count"]) for row in body["distribution"]],
            [("<60", 1), ("60-70", 0), ("70-80", 1), ("80-90", 0), ("90-95", 0), ("≥95", 1)],
        )
        self.assertEqual([row["lesson_title"] for row in body["lessons"]], ["有理数", "方程", "未归类"])
        rational = body["lessons"][0]
        self.assertEqual(rational["confirmed_count"], 5)
        self.assertEqual(rational["correct_count"], 3)
        self.assertEqual(rational["mastery_rate"], 60.0)
        self.assertEqual(body["lessons"][1]["mastery_rate"], 33.3)
        self.assertEqual(body["lessons"][2]["mastery_rate"], 100.0)
        overview = body["mastery_overview"]
        self.assertEqual(overview["lesson_count"], 3)
        self.assertEqual(overview["mastered_pct"], 33.3)
        self.assertEqual(overview["basic_pct"], 0.0)
        self.assertEqual(overview["weak_pct"], 66.7)
        self.assertEqual(overview["avg_mastery"], 64.4)
        self.assertEqual([row["student_id"] for row in body["focus_students"]], [WEAK, MID, HIGH])
        self.assertEqual(body["focus_students"][0]["score"], 25.0)
        self.assertEqual(body["focus_students"][0]["top_weak_lesson"], "有理数")
        self.assertEqual(body["focus_students"][0]["top_weak_rate"], 0.0)
        self.assertEqual(body["focus_students"][0]["class_name"], "1班")
        self.assertNotIn(HIDDEN, [row["student_id"] for row in body["focus_students"]])
        self.assertNotIn("2026-12-09", body["filters"]["dates"])
        self.assertEqual(body["filters"]["dates"], ["2026-12-02", "2026-12-01"])
        room_body = room.json()
        self.assertEqual(room_body["summary"]["student_total"], 3)
        self.assertEqual(room_body["summary"]["active_students"], 2)
        self.assertEqual(room_body["summary"]["confirmed_items"], 8)
        self.assertEqual(room_body["summary"]["avg_score"], 50.0)
        self.assertEqual(room_body["summary"]["pass_rate"], 50.0)
        self.assertEqual(room_body["distribution"][0]["count"], 1)
        self.assertEqual(room_body["distribution"][2]["count"], 1)
        self.assertNotIn("未归类", [row["lesson_title"] for row in room_body["lessons"]])
        self.assertEqual(other.json()["summary"]["avg_score"], 100.0)
        self.assertEqual(other.json()["summary"]["confirmed_items"], 1)
        day_body = day.json()
        self.assertEqual(day_body["summary"]["confirmed_items"], 4)
        self.assertEqual(day_body["summary"]["active_students"], 1)
        self.assertEqual(day_body["summary"]["avg_score"], 25.0)
        self.assertEqual(day_body["lessons"][0]["confirmed_count"], 2)
        self.assertIsNone(blank.json()["summary"]["avg_score"])
        self.assertIsNone(blank.json()["summary"]["pass_rate"])
        self.assertEqual(blank.json()["summary"]["active_students"], 0)
        self.assertEqual(blank.json()["mastery_overview"]["avg_mastery"], None)
        self.assertEqual(admin_body["summary"]["confirmed_items"], 10)
        self.assertEqual(admin_body["summary"]["student_total"], 7)
        self.assertIn(HIDDEN, [row["student_id"] for row in admin_body["focus_students"]])
        blob = json.dumps(_audit_blob(app), ensure_ascii=False)
        for name in (NAME_WEAK, NAME_MID, NAME_HIGH, NAME_HIDDEN):
            self.assertNotIn(name, blob)
        self.assertIn(NAME_WEAK, json.dumps(body["focus_students"], ensure_ascii=False))


def _app() -> object:
    env = {"K12_LOG_FILE": "0", "K12_PG_DSN": "", "K12_ENV": "development", "K12_AI_PROVIDER": "mock"}
    with mock.patch.dict(os.environ, env, clear=False):
        return create_app(seed=True)


def _login(client: TestClient, username: str) -> str:
    response = client.post("/api/login", json={"username": username, "secret": SYNTH_SECRET})
    if response.status_code != 200:
        raise AssertionError(response.text)
    return str(response.json()["csrf_token"])


def _csrf(token: str) -> dict[str, str]:
    return {"X-K12-CSRF": token}


def _plant(app: object) -> str:
    identity = app.state.loop.identity  # type: ignore[attr-defined]
    now = datetime.now(timezone.utc)
    _insert(identity, WEAK, "ext-weak-b3", NAME_WEAK, "七年级", "1班", now)
    _insert(identity, MID, "ext-mid-b3", NAME_MID, "七年级", "1班", now)
    _insert(identity, HIGH, "ext-high-b3", NAME_HIGH, "八年级", "2班", now)
    _insert(identity, IDLE, "ext-idle-b3", "name-idle-b3", "七年级", "1班", now)
    _insert(identity, HIDDEN, "ext-hidden-b3", NAME_HIDDEN, "九年级", "9班", now)
    hidden_grant = str(uuid.uuid4())
    for student_id, grant_id in (
        (WEAK, str(uuid.uuid4())),
        (MID, str(uuid.uuid4())),
        (HIGH, str(uuid.uuid4())),
        (IDLE, str(uuid.uuid4())),
        (HIDDEN, hidden_grant),
    ):
        identity.grants.insert(
            Grant(
                grant_id=grant_id,
                teacher_id=ACTOR_TEACHER_ID,
                student_id=student_id,
                subject_id="math",
                granted_by=ACTOR_TEACHER_ID,
                granted_at=now,
            )
        )
    return hidden_grant


def _insert(identity: object, student_id: str, external_id: str, name: str, grade: str, room: str, now: datetime) -> None:
    identity.students.insert(  # type: ignore[attr-defined]
        Student(
            student_id=student_id,
            external_id=external_id,
            name=name,
            grade=grade,
            subject_id="math",
            status="active",
            created_by=ACTOR_TEACHER_ID,
            created_at=now,
            updated_at=now,
            class_name=room,
        )
    )


def _publish(client: TestClient, token: str) -> None:
    published = client.post("/api/catalog/q-v1/publish", headers=_csrf(token))
    if published.status_code != 200:
        raise AssertionError(published.text)


def _catalog(app: object) -> None:
    approvals = app.state.loop.approvals  # type: ignore[attr-defined]
    publications = app.state.loop.publications  # type: ignore[attr-defined]
    base = approvals.read_snapshot("q-v1")
    specs = (
        ("q-rational", "a-rational", BOOK, 2),
        ("q-equation", "a-equation", BOOK, 7),
        ("q-loose", "a-loose", None, None),
    )
    for version, answer, book_id, page in specs:
        approvals.put(
            replace(
                base,
                question_version_id=version,
                answer_version_id=answer,
                book_id=book_id,
                pdf_page=page,
                question_approved=True,
                answer_approved=True,
                retired=False,
            )
        )
        publications.put(
            Publication(
                publication_id="pub-" + version,
                question_version_id=version,
                answer_version_id=answer,
                subject_id="math",
                status="active",
            )
        )
    app.state.loop.books.replace_lessons(  # type: ignore[attr-defined]
        BOOK,
        "math",
        (
            BookLesson(1, "数", None, 1, "有理数", 1, 5),
            BookLesson(1, "数", None, 2, "方程", 6, 10),
        ),
    )


def _issued(client: TestClient, token: str, student_id: str, versions: list[str]) -> str:
    body: dict[str, object] = {
        "student_id": student_id,
        "subject_id": "math",
        "question_version_id": versions[0],
        "review_version_id": "rev-1",
    }
    if len(versions) >= 2:
        body["items"] = [{"question_version_id": version} for version in versions]
    opened = client.post("/api/practice/papers", json=body, headers=_csrf(token))
    if opened.status_code != 200:
        raise AssertionError(opened.text)
    return str(opened.json()["paper_id"])


def _receive(client: TestClient, token: str, paper_id: str) -> None:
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


def _decide(client: TestClient, token: str, paper_id: str, order_no: int, verdict: str) -> None:
    _receive(client, token, paper_id)
    saved = client.put(
        "/api/practice/papers/" + paper_id + "/items/" + str(order_no) + "/decision",
        json={"action": "manual", "verdict": verdict},
        headers=_csrf(token),
    )
    if saved.status_code != 200:
        raise AssertionError(saved.text)


def _suggest(app: object, paper_id: str) -> None:
    app.state.loop.ai_runs.insert(  # type: ignore[attr-defined]
        Run(
            run_id="run-synth-b3",
            intake_id="intake-synth-b3",
            provider="mock",
            model="mock",
            prompt_version="transcribe-v1/judge-v1",
            status="succeeded",
            started_at="2026-12-01T00:00:00Z",
            finished_at="2026-12-01T00:00:01Z",
            external_match="unread",
            page_match="unread",
            suggestions=(
                Suggestion(
                    run_id="run-synth-b3",
                    paper_id=paper_id,
                    order_no=5,
                    transcription="synth-transcript",
                    unreadable=False,
                    confidence=0.2,
                    verdict="incorrect",
                    reason="synth-reason",
                    judged_by="model",
                ),
            ),
        )
    )


def _date(app: object, paper_id: str, issued_on: str) -> None:
    practice = app.state.loop.practice  # type: ignore[attr-defined]
    practice.replace_paper(replace(practice.get_paper(paper_id), issued_on=issued_on))


def _audit_blob(app: object) -> list[str]:
    book = app.state.loop.identity.audits  # type: ignore[attr-defined]
    return [str(row.detail_json or "") for row in book.rows]
