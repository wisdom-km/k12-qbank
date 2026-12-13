"""Student history counts only confirmed teacher decisions, and only for a visible student."""

from __future__ import annotations

import json
import os
import unittest
import uuid
from dataclasses import replace
from datetime import datetime, timezone
from unittest import mock

from fastapi.testclient import TestClient

from backend.ai.domain.records import Run, Suggestion
from backend.bootstrap.http_app import create_app
from backend.bootstrap.synthetic import ACTOR_ADMIN_ID, ACTOR_TEACHER_ID, SYNTH_SECRET
from backend.catalog.domain.book_lesson import BookLesson
from backend.catalog.domain.publication import Publication
from backend.identity.domain.records import Grant, Student

STUDENT_ID = "student-hidden-b2"
OTHER_ID = "student-hidden-b2-other"
EXTERNAL_ID = "ext-b2"
OTHER_EXTERNAL = "ext-b2-other"
NAME = "name-bait-b2"
STEM = r"计算 $\frac{1}{2}$"
BOOK = "book-synth-b2"


class StudentHistoryHttpTest(unittest.TestCase):
    def test_confirmed_rows_group_and_a_hidden_student_is_forbidden(self) -> None:
        app = _app()
        with TestClient(app) as client:
            token = _login(client, ACTOR_TEACHER_ID)
            _plant(app)
            _publish(client, token)
            _catalog(app)
            mixed = _issued(client, token, STUDENT_ID, ["q-live", "q-live", "q-live"])
            retired_paper = _issued(client, token, STUDENT_ID, ["q-stop"])
            correct_paper = _issued(client, token, STUDENT_ID, ["q-live"])
            loose_paper = _issued(client, token, STUDENT_ID, ["q-loose"])
            _paint_stem(app, mixed, 1)
            _seed_suggestion(app, mixed)
            saved = _decide(
                client,
                token,
                mixed,
                1,
                {"action": "manual", "verdict": "incorrect", "comment": "synth-note", "corrected_transcription": "synth-fix"},
            )
            partial = _decide(client, token, mixed, 2, {"action": "manual", "verdict": "partial"})
            blank = _decide(client, token, retired_paper, 1, {"action": "manual", "verdict": "blank"})
            correct = _decide(client, token, correct_paper, 1, {"action": "manual", "verdict": "correct"})
            loose = _decide(client, token, loose_paper, 1, {"action": "manual", "verdict": "incorrect"})
            _stamp(app, mixed, 1, "2026-12-01T00:00:01Z")
            _stamp(app, mixed, 2, "2026-12-01T00:00:02Z")
            _stamp(app, retired_paper, 1, "2026-12-01T00:00:03Z")
            _stamp(app, loose_paper, 1, "2026-12-01T00:00:04Z")
            _retire(app, "q-stop")
            _copy_foreign_paper(app, mixed)
            summary = client.get("/api/practice/students/summary")
            history = client.get("/api/practice/students/" + STUDENT_ID + "/history")
            hidden = client.get("/api/practice/students/" + OTHER_ID + "/history")
            missing = client.get("/api/practice/students/student-missing-b2/history")
            admin = _login(client, ACTOR_ADMIN_ID)
            admin_history = client.get("/api/practice/students/" + STUDENT_ID + "/history")
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(partial.status_code, 200, partial.text)
        self.assertEqual(blank.status_code, 200, blank.text)
        self.assertEqual(correct.status_code, 200, correct.text)
        self.assertEqual(loose.status_code, 200, loose.text)
        self.assertEqual(summary.status_code, 200, summary.text)
        self.assertEqual(history.status_code, 200, history.text)
        self.assertEqual(hidden.status_code, 403, hidden.text)
        self.assertEqual(hidden.json()["code"], "permission_denied")
        self.assertEqual(missing.status_code, 404, missing.text)
        self.assertEqual(missing.json()["code"], "not_found")
        rows = summary.json()["students"]
        self.assertIn(STUDENT_ID, [row["student_id"] for row in rows])
        self.assertNotIn(OTHER_ID, [row["student_id"] for row in rows])
        row = next(item for item in rows if item["student_id"] == STUDENT_ID)
        self.assertEqual(row["external_id"], EXTERNAL_ID)
        self.assertEqual(row["name"], NAME)
        self.assertEqual(row["confirmed_items"], 5)
        self.assertEqual(row["wrong_items"], 4)
        self.assertEqual(row["error_rate"], 0.8)
        self.assertEqual(row["paper_count"], 4)
        body = history.json()
        self.assertEqual(body["student"]["name"], NAME)
        self.assertEqual(body["summary"]["confirmed_items"], 5)
        self.assertEqual(body["summary"]["correct_items"], 1)
        self.assertEqual(body["summary"]["wrong_items"], 4)
        self.assertEqual(body["summary"]["error_rate"], 0.8)
        self.assertEqual(body["summary"]["confirmed_papers"], 3)
        self.assertEqual(body["summary"]["total_papers"], 4)
        self.assertEqual(body["summary"]["top_weak_lesson"], "有理数")
        self.assertEqual([group["lesson_title"] for group in body["weak_groups"]], ["有理数", "未归类"])
        lesson = body["weak_groups"][0]
        self.assertEqual(lesson["book_id"], BOOK)
        self.assertEqual(lesson["total_confirmed"], 4)
        self.assertEqual(lesson["wrong_count"], 3)
        self.assertEqual(lesson["error_rate"], 0.75)
        self.assertEqual(lesson["wrong_question_version_ids"], ["q-stop", "q-live"])
        self.assertEqual(lesson["similar_question_version_ids"], ["q-similar"])
        self.assertEqual(body["weak_groups"][1]["similar_question_version_ids"], [])
        wrong = body["wrong_questions"]
        self.assertEqual(
            [(row["question_version_id"], row["verdict"], row["order_no"]) for row in wrong],
            [("q-loose", "incorrect", 1), ("q-stop", "blank", 1), ("q-live", "partial", 2), ("q-live", "incorrect", 1)],
        )
        self.assertNotIn(3, [row["order_no"] for row in wrong if row["paper_id"] == mixed])
        self.assertEqual(wrong[-1]["stem"], STEM)
        self.assertEqual(wrong[-1]["comment"], "synth-note")
        self.assertEqual(wrong[-1]["corrected_transcription"], "synth-fix")
        self.assertTrue(wrong[-1]["can_retry"])
        stopped = next(row for row in wrong if row["question_version_id"] == "q-stop")
        self.assertTrue(stopped["retired"])
        self.assertFalse(stopped["can_retry"])
        self.assertEqual(len(body["papers"]), 4)
        self.assertTrue(all(row["paper_id"] != "paper-other-b2" for row in body["papers"]))
        mixed_row = next(row for row in body["papers"] if row["paper_id"] == mixed)
        self.assertEqual(mixed_row["item_count"], 3)
        self.assertEqual(mixed_row["confirmed_count"], 2)
        self.assertFalse(mixed_row["done"])
        self.assertEqual(admin_history.status_code, 200, admin_history.text)
        self.assertEqual(admin_history.json()["summary"]["total_papers"], 5)
        self.assertEqual(admin_history.json()["summary"]["confirmed_items"], 5)
        blob = json.dumps(_audit_blob(app), ensure_ascii=False)
        self.assertNotIn(NAME, blob)
        self.assertNotIn("synth-reason", json.dumps(wrong))
        self.assertNotIn(NAME, hidden.text)
        self.assertNotIn(NAME, missing.text)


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


def _publish(client: TestClient, token: str) -> None:
    published = client.post("/api/catalog/q-v1/publish", headers=_csrf(token))
    if published.status_code != 200:
        raise AssertionError(published.text)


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


def _decide(client: TestClient, token: str, paper_id: str, order_no: int, body: dict[str, str]) -> object:
    _receive(client, token, paper_id)
    return client.put(
        "/api/practice/papers/" + paper_id + "/items/" + str(order_no) + "/decision",
        json=body,
        headers=_csrf(token),
    )


def _plant(app: object) -> None:
    identity = app.state.loop.identity  # type: ignore[attr-defined]
    now = datetime.now(timezone.utc)
    _insert_student(identity, STUDENT_ID, EXTERNAL_ID, NAME, now)
    identity.grants.insert(
        Grant(
            grant_id=str(uuid.uuid4()),
            teacher_id=ACTOR_TEACHER_ID,
            student_id=STUDENT_ID,
            subject_id="math",
            granted_by=ACTOR_TEACHER_ID,
            granted_at=now,
        )
    )
    _insert_student(identity, OTHER_ID, OTHER_EXTERNAL, "other-bait-b2", now)


def _insert_student(identity: object, student_id: str, external_id: str, name: str, now: datetime) -> None:
    if identity.students.by_id(student_id) is not None:  # type: ignore[attr-defined]
        return
    identity.students.insert(  # type: ignore[attr-defined]
        Student(
            student_id=student_id,
            external_id=external_id,
            name=name,
            grade="g7",
            subject_id="math",
            status="active",
            created_by=ACTOR_TEACHER_ID,
            created_at=now,
            updated_at=now,
        )
    )


def _catalog(app: object) -> None:
    approvals = app.state.loop.approvals  # type: ignore[attr-defined]
    publications = app.state.loop.publications  # type: ignore[attr-defined]
    base = approvals.read_snapshot("q-v1")
    specs = (
        ("q-live", "a-live", BOOK, 2, True, False),
        ("q-stop", "a-stop", BOOK, 3, True, False),
        ("q-loose", "a-loose", None, None, True, False),
        ("q-similar", "a-similar", BOOK, 4, True, False),
        ("q-draft", "a-draft", BOOK, 2, False, False),
        ("q-far", "a-far", BOOK, 20, True, False),
    )
    for version, answer, book_id, page, approved, retired in specs:
        approvals.put(
            replace(
                base,
                question_version_id=version,
                answer_version_id=answer,
                book_id=book_id,
                pdf_page=page,
                question_approved=approved,
                answer_approved=approved,
                retired=retired,
            )
        )
        if version in {"q-live", "q-stop", "q-loose"}:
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
            BookLesson(1, "有理数", None, 1, "有理数", 1, 5),
            BookLesson(1, "有理数", None, 2, "下一课", 18, 22),
        ),
    )


def _paint_stem(app: object, paper_id: str, order_no: int) -> None:
    rows = app.state.loop.items.items_of(paper_id)  # type: ignore[attr-defined]
    painted = tuple(
        replace(row, stem_text=STEM, answer_text="1/2") if row.order_no == order_no else row for row in rows
    )
    app.state.loop.items.set_items(paper_id, painted)  # type: ignore[attr-defined]


def _seed_suggestion(app: object, paper_id: str) -> None:
    app.state.loop.ai_runs.insert(  # type: ignore[attr-defined]
        Run(
            run_id="run-synth-b2",
            intake_id="intake-synth-b2",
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
                    run_id="run-synth-b2",
                    paper_id=paper_id,
                    order_no=3,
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


def _stamp(app: object, paper_id: str, order_no: int, decided_at: str) -> None:
    current = app.state.loop.decisions.current(paper_id, order_no)  # type: ignore[attr-defined]
    app.state.loop.decisions.replace(replace(current, decided_at=decided_at, voided_at=""))  # type: ignore[attr-defined]


def _retire(app: object, version: str) -> None:
    approvals = app.state.loop.approvals  # type: ignore[attr-defined]
    approvals.put(replace(approvals.read_snapshot(version), retired=True))


def _copy_foreign_paper(app: object, paper_id: str) -> None:
    source = app.state.loop.practice.get_paper(paper_id)  # type: ignore[attr-defined]
    app.state.loop.practice.add_paper(replace(source, paper_id="paper-other-b2", teacher_id="teacher-other-b2"))  # type: ignore[attr-defined]


def _audit_blob(app: object) -> list[str]:
    book = app.state.loop.identity.audits  # type: ignore[attr-defined]
    return [str(row.detail_json or "") for row in book.rows]
