"""Stage reports use confirmed decisions only, and only for a granted student."""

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
from backend.bootstrap.migrate import discover, sql_statements
from backend.bootstrap.synthetic import ACTOR_ADMIN_ID, ACTOR_TEACHER_ID, SYNTH_SECRET
from backend.catalog.domain.book_lesson import BookLesson
from backend.catalog.domain.publication import Publication
from backend.identity.domain.records import Grant, Student
from backend.kernel.result import Err
from backend.practice.application.learning_report import read_learning_report

STUDENT = "student-rep-b4"
HIDDEN = "student-hidden-b4"
BOOK = "book-synth-b4"
NAME = "name-rep-b4"
NAME_HIDDEN = "name-hidden-b4"
ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]


class LearningReportHttpTest(unittest.TestCase):
    def test_v025_sql_creates_and_drops_both_tables(self) -> None:
        item = next(row for row in discover(ROOT) if row.version == "V025")
        up = item.up.read_text(encoding="utf-8")
        down = item.down.read_text(encoding="utf-8")
        joined = "\n".join(sql_statements(up))
        self.assertIn("student_exam_scores", joined)
        self.assertIn("student_report_reviews", joined)
        self.assertNotIn("pg_advisory", joined)
        self.assertIn("DROP TABLE IF EXISTS student_report_reviews", down)
        self.assertIn("DROP TABLE IF EXISTS student_exam_scores", down)

    def test_report_merges_confirmed_papers_and_manual_scores(self) -> None:
        app = _app()
        hidden_grant = _plant(app)
        with TestClient(app) as client:
            token = _login(client, ACTOR_TEACHER_ID)
            _publish(client, token)
            _catalog(app)
            paper_id = _issued(client, token, STUDENT, ["q-fill-b4", "q-solve-b4", "q-open-b4"])
            _decide(client, token, paper_id, 1, "correct")
            _decide(client, token, paper_id, 2, "incorrect")
            _suggest(app, paper_id)
            _date(app, paper_id, "2026-11-15")
            app.state.loop.identity.grants.revoke(hidden_grant, datetime.now(timezone.utc))  # type: ignore[attr-defined]

            denied = client.get("/api/practice/students/" + HIDDEN + "/report?subject_id=math")
            self.assertEqual(denied.status_code, 403)
            self.assertEqual(denied.json()["code"], "permission_denied")
            bad_subject = client.get("/api/practice/students/" + STUDENT + "/report?subject_id=history")
            self.assertEqual(bad_subject.status_code, 400)

            before = client.get("/api/practice/students/" + STUDENT + "/report?subject_id=math")
            self.assertEqual(before.status_code, 200)
            body = before.json()
            self.assertEqual(body["summary"]["confirmed_items"], 2)
            self.assertIsNone(body["summary"]["avg_paper_rate"])
            self.assertEqual(body["summary"]["full_correct_rate"], 50.0)
            self.assertEqual(body["summary"]["complete_paper_count"], 0)
            self.assertEqual(body["summary"]["incomplete_paper_count"], 1)
            self.assertEqual([row["source"] for row in body["trajectory"]], [])
            self.assertEqual(body["abilities"]["source"], "derived")
            self.assertFalse(body["abilities"]["ready_for_radar"])
            scores = {row["key"]: row["score"] for row in body["abilities"]["dimensions"]}
            self.assertEqual(scores["calculation"], 100)
            self.assertEqual(scores["reasoning"], 0)
            self.assertIsNone(scores["concept"])
            self.assertIsNone(scores["application"])
            self.assertIsNone(scores["presentation"])
            self.assertIsNone(scores["reading"])
            self.assertIn("方程", body["auto_summary"]["weaknesses"])
            self.assertNotIn(NAME, json.dumps(body["auto_summary"], ensure_ascii=False))

            first = client.post(
                "/api/practice/students/" + STUDENT + "/exam-scores",
                json=_score("机构阶段测", "institution", 60, "2026-11-01"),
                headers=_csrf(token),
            )
            second = client.post(
                "/api/practice/students/" + STUDENT + "/exam-scores",
                json=_score("学校统考", "school", 80, "2026-12-01"),
                headers=_csrf(token),
            )
            self.assertEqual(first.status_code, 200, first.text)
            self.assertEqual(second.status_code, 200, second.text)
            self.assertEqual(first.json()["source"], "institution")
            self.assertEqual(second.json()["pct_score"], 80.0)

            report = client.get("/api/practice/students/" + STUDENT + "/report?subject_id=math")
            merged = report.json()
            self.assertEqual([row["source"] for row in merged["trajectory"]], ["institution", "school"])
            self.assertEqual(merged["summary"]["first_score"], 60.0)
            self.assertEqual(merged["summary"]["latest_score"], 80.0)
            self.assertEqual(merged["summary"]["delta"], 20.0)
            self.assertEqual(merged["summary"]["record_count"], 2)
            self.assertIsNone(merged["summary"]["avg_paper_rate"])
            self.assertEqual(len(merged["scores"]), 2)
            self.assertEqual(merged["summary"]["confirmed_items"], 2)

            saved = client.put(
                "/api/practice/students/" + STUDENT + "/report-review",
                json={
                    "subject_id": "math",
                    "teacher_rating": 78,
                    "ability_scores": {
                        "concept": 80,
                        "calculation": 90,
                        "reasoning": 40,
                        "presentation": 70,
                        "reading": 75,
                        "application": 66,
                    },
                    "strengths": "计算稳定",
                    "weaknesses": "推理跳步",
                    "suggestions": "先写条件",
                },
                headers=_csrf(token),
            )
            self.assertEqual(saved.status_code, 200, saved.text)
            self.assertEqual(saved.json()["review"]["teacher_rating"], 78)
            self.assertEqual(saved.json()["abilities"]["source"], "teacher")
            again = client.get("/api/practice/students/" + STUDENT + "/report?subject_id=math").json()
            self.assertEqual(again["review"]["strengths"], "计算稳定")
            self.assertEqual(again["abilities"]["dimensions"][2]["score"], 40)

            removed = client.delete(
                "/api/practice/students/" + STUDENT + "/exam-scores/" + first.json()["score_id"] + "?subject_id=math",
                headers=_csrf(token),
            )
            self.assertEqual(removed.status_code, 200)
            self.assertTrue(removed.json()["deleted"])
            leftover = client.get("/api/practice/students/" + STUDENT + "/report?subject_id=math").json()
            self.assertEqual(len(leftover["scores"]), 1)

            pdf = client.get("/api/practice/students/" + STUDENT + "/report.pdf?subject_id=math")
            self.assertEqual(pdf.status_code, 200)
            self.assertTrue(pdf.headers["content-type"].startswith("application/pdf"))
            self.assertTrue(pdf.content.startswith(b"%PDF-"))
            self.assertEqual(pdf.headers["x-content-type-options"], "nosniff")
            self.assertIn("report-ext-rep-b4-math.pdf", pdf.headers["content-disposition"])
            self.assertNotIn(NAME.encode("ascii"), pdf.content)

            listing = client.get("/api/practice/reports/students?subject_id=math")
            ids = [row["student_id"] for row in listing.json()["students"]]
            self.assertIn(STUDENT, ids)
            self.assertNotIn(HIDDEN, ids)
            blob = json.dumps(_audit_blob(app), ensure_ascii=False)
            self.assertNotIn(NAME, blob)
            self.assertNotIn(NAME_HIDDEN, blob)

        with TestClient(app) as admin_client:
            _login(admin_client, ACTOR_ADMIN_ID)
            admin_ids = [
                row["student_id"]
                for row in admin_client.get("/api/practice/reports/students?subject_id=math").json()["students"]
            ]
            self.assertIn(HIDDEN, admin_ids)

        student_actor = SimpleNamespace(role="student", user_id="student-role")
        loop = app.state.loop
        blocked = read_learning_report(
            student_actor,
            STUDENT,
            "math",
            loop.auth,
            loop.practice,
            loop.approvals,
            students=loop.identity.students,
            grants=loop.identity.grants,
            items=loop.items,
            decisions=loop.decisions,
            books=loop.books,
            reports=loop.reports,
        )
        self.assertIsInstance(blocked, Err)
        self.assertEqual(blocked.code, "permission_denied")

    def test_score_and_review_validation(self) -> None:
        app = _app()
        _plant(app)
        with TestClient(app) as client:
            token = _login(client, ACTOR_TEACHER_ID)
            url = "/api/practice/students/" + STUDENT + "/exam-scores"
            rejected = (
                _score("阶段测", "quiz", 60, "2026-11-01"),
                _score("", "institution", 60, "2026-11-01"),
                _score("x" * 41, "institution", 60, "2026-11-01"),
                _score("阶段测", "institution", 101, "2026-11-01"),
                {**_score("阶段测", "institution", 10, "2026-11-01"), "max_score": 301},
                _score("阶段测", "institution", 78.64, "2026-11-01"),
                _score("阶段测", "institution", 60, "2026-13-01"),
                {**_score("阶段测", "school", 60, "2026-11-01"), "subject_id": "history"},
            )
            for payload in rejected:
                response = client.post(url, json=payload, headers=_csrf(token))
                self.assertEqual(response.status_code, 400, response.text)
            missing = client.delete(
                "/api/practice/students/" + STUDENT + "/exam-scores/score-missing?subject_id=math",
                headers=_csrf(token),
            )
            self.assertEqual(missing.status_code, 404)
            review = client.put(
                "/api/practice/students/" + STUDENT + "/report-review",
                json={
                    "subject_id": "math",
                    "teacher_rating": 101,
                    "ability_scores": {"concept": 10, "extra": 1},
                    "strengths": "好",
                    "weaknesses": "",
                    "suggestions": "",
                },
                headers=_csrf(token),
            )
            self.assertEqual(review.status_code, 400)
            chinese = client.get("/api/practice/students/" + STUDENT + "/report?subject_id=chinese")
            self.assertEqual(chinese.status_code, 403)
            self.assertEqual(chinese.json()["code"], "permission_denied")
            math = client.get("/api/practice/students/" + STUDENT + "/report?subject_id=math")
            self.assertEqual(math.status_code, 200)
            self.assertEqual(math.json()["abilities"]["source"], "empty")
            self.assertEqual(math.json()["summary"]["record_count"], 0)
            codes = [row["id"] for row in math.json()["subjects"]]
            self.assertEqual(codes, ["math", "chinese", "english", "physics", "chemistry", "biology", "geography"])

    def test_blank_term_key_follows_the_issued_date(self) -> None:
        app = _app()
        _plant(app)
        with TestClient(app) as client:
            token = _login(client, ACTOR_TEACHER_ID)
            _publish(client, token)
            _catalog(app)
            fall_id = _issued(client, token, STUDENT, ["q-fill-b4", "q-solve-b4", "q-open-b4"])
            spring_id = _issued(client, token, STUDENT, ["q-fill-b4"])
            _decide(client, token, fall_id, 1, "correct")
            _decide(client, token, fall_id, 2, "incorrect")
            _decide(client, token, fall_id, 3, "blank")
            _decide(client, token, spring_id, 1, "incorrect")
            _blank_term(app, fall_id, "2026-11-15")
            _blank_term(app, spring_id, "2025-03-01")

            fall = client.get(
                "/api/practice/students/" + STUDENT + "/report?subject_id=math&scope=term&term_key=2026-fall"
            )
            whole = client.get("/api/practice/students/" + STUDENT + "/report?subject_id=math&scope=all")
        self.assertEqual(fall.status_code, 200, fall.text)
        self.assertEqual(whole.status_code, 200, whole.text)
        fall_body = fall.json()
        whole_body = whole.json()
        fall_ids = [row["id"] for row in fall_body["trajectory"] if row["source"] == "paper"]
        whole_ids = [row["id"] for row in whole_body["trajectory"] if row["source"] == "paper"]
        self.assertEqual(fall_ids, [fall_id])
        self.assertGreaterEqual(fall_body["summary"]["confirmed_items"], 1)
        self.assertEqual(fall_body["trajectory"][0]["term_key"], "2026-fall")
        self.assertCountEqual(whole_ids, [fall_id, spring_id])
        self.assertGreaterEqual(whole_body["summary"]["confirmed_items"], 2)
        terms = [row["term_key"] for row in fall_body["available_terms"]]
        self.assertIn("2026-fall", terms)
        self.assertIn("2025-spring", terms)
        self.assertNotIn("", terms)
        stored = app.state.loop.practice.get_paper(fall_id)  # type: ignore[attr-defined]
        self.assertEqual(stored.term_key, "")
        self.assertEqual(stored.issued_on, "2026-11-15")


def _score(title: str, source: str, score: float, day: str) -> dict[str, object]:
    return {
        "subject_id": "math",
        "source": source,
        "title": title,
        "score": score,
        "max_score": 100,
        "taken_on": day,
    }


def _app() -> object:
    env = {"K12_LOG_FILE": "0", "K12_PG_DSN": "", "K12_ENV": "development", "K12_AI_PROVIDER": "mock"}
    with mock.patch.dict(os.environ, env, clear=False):
        return create_app(seed=True)


def _login(client: TestClient, username: str) -> str:
    response = client.post("/api/login", json={"username": username, "secret": SYNTH_SECRET})
    if response.status_code != 200:
        raise AssertionError(response.status_code)
    return str(response.json()["csrf_token"])


def _csrf(token: str) -> dict[str, str]:
    return {"X-K12-CSRF": token}


def _plant(app: object) -> str:
    identity = app.state.loop.identity  # type: ignore[attr-defined]
    now = datetime.now(timezone.utc)
    _insert(identity, STUDENT, "ext-rep-b4", NAME, "七年级", "1班", now)
    _insert(identity, HIDDEN, "ext-hidden-b4", NAME_HIDDEN, "九年级", "9班", now)
    hidden_grant = str(uuid.uuid4())
    for student_id, grant_id in ((STUDENT, str(uuid.uuid4())), (HIDDEN, hidden_grant)):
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
        raise AssertionError(published.status_code)


def _catalog(app: object) -> None:
    approvals = app.state.loop.approvals  # type: ignore[attr-defined]
    publications = app.state.loop.publications  # type: ignore[attr-defined]
    base = approvals.read_snapshot("q-v1")
    specs = (
        ("q-fill-b4", "a-fill-b4", "fill_blank", 2),
        ("q-solve-b4", "a-solve-b4", "solution", 7),
        ("q-open-b4", "a-open-b4", "single_choice", 2),
    )
    for version, answer, kind, page in specs:
        approvals.put(
            replace(
                base,
                question_version_id=version,
                answer_version_id=answer,
                book_id=BOOK,
                pdf_page=page,
                type=kind,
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
    opened = client.post(
        "/api/practice/papers",
        json={
            "student_id": student_id,
            "subject_id": "math",
            "question_version_id": versions[0],
            "review_version_id": "rev-1",
            "items": [{"question_version_id": version} for version in versions],
        },
        headers=_csrf(token),
    )
    if opened.status_code != 200:
        raise AssertionError(opened.status_code)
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
        raise AssertionError(saved.status_code)


def _suggest(app: object, paper_id: str) -> None:
    app.state.loop.ai_runs.insert(  # type: ignore[attr-defined]
        Run(
            run_id="run-synth-b4",
            intake_id="intake-synth-b4",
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
                    run_id="run-synth-b4",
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


def _date(app: object, paper_id: str, issued_on: str) -> None:
    practice = app.state.loop.practice  # type: ignore[attr-defined]
    practice.replace_paper(replace(practice.get_paper(paper_id), issued_on=issued_on))


def _blank_term(app: object, paper_id: str, issued_on: str) -> None:
    practice = app.state.loop.practice  # type: ignore[attr-defined]
    practice.replace_paper(replace(practice.get_paper(paper_id), term_key="", issued_on=issued_on))


def _audit_blob(app: object) -> list[str]:
    book = app.state.loop.identity.audits  # type: ignore[attr-defined]
    return [str(row.detail_json or "") for row in book.rows]
