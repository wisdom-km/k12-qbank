"""M02-B locks. Incomplete papers are not perfect scores. Rates follow the analytics dictionary."""

from __future__ import annotations

import os
import unittest
import uuid
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from unittest import mock

from fastapi.testclient import TestClient

from backend.bootstrap.http_app import create_app
from backend.bootstrap.synthetic import ACTOR_ADMIN_ID, ACTOR_TEACHER_ID, SYNTH_SECRET
from backend.catalog.domain.book_lesson import BookLesson
from backend.catalog.domain.publication import Publication
from backend.identity.domain.records import Grant, Student
from backend.practice.adapters.report_pdf import _lines

ROOM = "m2班"
NEXT = "n2班"
GRADE = "七年级"


class M02BReportTruthTest(unittest.TestCase):
    def test_one_of_three_is_not_a_perfect_paper(self) -> None:
        app = _app()
        student = "m02b-one"
        _people(app, [(student, "ext-m02b-one", "M02bJia", ROOM)])
        with TestClient(app) as client:
            token = _login(client, ACTOR_TEACHER_ID)
            _publish(client, token)
            _kinds(app, (("q-m02b-fill", "fill_blank", 2), ("q-m02b-solve", "solution", 7), ("q-m02b-choice", "single_choice", 2)))
            paper_id = _issued(client, token, student, ["q-m02b-fill", "q-m02b-solve", "q-m02b-choice"])
            _decide(client, token, paper_id, 1, "correct")
            report = client.get("/api/practice/students/" + student + "/report?subject_id=math")
            pdf = client.get("/api/practice/students/" + student + "/report.pdf?subject_id=math")
        self.assertEqual(report.status_code, 200, report.text)
        body = report.json()
        summary = body["summary"]
        paper_points = [row for row in body["trajectory"] if row.get("source") == "paper"]
        self.assertEqual(paper_points, [])
        self.assertIsNone(summary["latest_score"])
        self.assertIsNone(summary["first_score"])
        self.assertIsNone(summary["delta"])
        self.assertIsNone(summary["avg_paper_rate"])
        self.assertEqual(summary["full_correct_rate"], 100.0)
        self.assertEqual(summary["confirmed_items"], 1)
        self.assertEqual(summary["correct_items"], 1)
        self.assertEqual(summary["complete_paper_count"], 0)
        self.assertEqual(summary["incomplete_paper_count"], 1)
        held = body["incomplete_papers"][0]
        self.assertEqual(held["paper_id"], paper_id)
        self.assertEqual(held["confirmed_items"], 1)
        self.assertEqual(held["total_items"], 3)
        self.assertNotEqual(held.get("status"), "complete")
        lines = _lines(body, "机构", include_name=False)
        self.assertIn("暂无有效完整卷成绩", lines)
        self.assertNotIn("100.0/100.0", " ".join(lines))
        self.assertNotIn("M02bJia", "\n".join(lines))
        self.assertEqual(pdf.status_code, 200, pdf.text)
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        self.assertNotIn(b"M02bJia", pdf.content)

    def test_recheck_pauses_the_formal_trend_and_the_share(self) -> None:
        app = _app()
        student = "m02b-recheck"
        _people(app, [(student, "ext-m02b-re", "M02bYi", ROOM)])
        with TestClient(app) as client:
            token = _login(client, ACTOR_TEACHER_ID)
            _publish(client, token)
            _kinds(app, (("q-m02b-a", "fill_blank", 2), ("q-m02b-b", "solution", 7), ("q-m02b-c", "single_choice", 3)))
            paper_id = _issued(client, token, student, ["q-m02b-a", "q-m02b-b", "q-m02b-c"])
            _decide(client, token, paper_id, 1, "correct")
            _decide(client, token, paper_id, 2, "correct")
            _decide(client, token, paper_id, 3, "correct")
            _recheck(app, paper_id, 2)
            report = client.get("/api/practice/students/" + student + "/report?subject_id=math")
            created = client.post(
                "/api/practice/students/" + student + "/report/shares",
                json={"subject_id": "math", "scope": "all", "include_name": False, "expires_days": 7},
                headers=_csrf(token),
            )
        self.assertEqual(report.status_code, 200, report.text)
        body = report.json()
        self.assertEqual([row for row in body["trajectory"] if row.get("source") == "paper"], [])
        self.assertIsNone(body["summary"]["avg_paper_rate"])
        self.assertGreaterEqual(body["summary"]["recheck_paper_count"], 1)
        self.assertEqual(created.status_code, 200, created.text)
        share = created.json()
        token_text = str(share["share_url"]).removeprefix("/share/")
        with TestClient(app) as public:
            opened = public.post("/api/public/shares/" + token_text + "/unlock", json={"passcode": share["passcode"]})
        self.assertEqual(opened.status_code, 200, opened.text)
        self.assertIn("部分试卷正在复核，暂不计入正式成绩", opened.text)
        self.assertNotIn("M02bYi", opened.text)
        self.assertNotIn("100.0", opened.text)

    def test_complete_wrong_and_blank_stay_zero(self) -> None:
        app = _app()
        student = "m02b-zero"
        _people(app, [(student, "ext-m02b-zero", "M02bLing", ROOM)])
        with TestClient(app) as client:
            token = _login(client, ACTOR_TEACHER_ID)
            _publish(client, token)
            _kinds(app, (("q-m02b-z", "fill_blank", 2),))
            wrong = _issued(client, token, student, ["q-m02b-z", "q-m02b-z", "q-m02b-z"])
            blank = _issued(client, token, student, ["q-m02b-z", "q-m02b-z", "q-m02b-z"])
            for order in (1, 2, 3):
                _decide(client, token, wrong, order, "incorrect")
                _decide(client, token, blank, order, "blank")
            report = client.get("/api/practice/students/" + student + "/report?subject_id=math")
        self.assertEqual(report.status_code, 200, report.text)
        body = report.json()
        scores = sorted(float(row["pct_score"]) for row in body["trajectory"] if row.get("source") == "paper")
        self.assertEqual(scores, [0.0, 0.0])
        summary = body["summary"]
        self.assertEqual(summary["avg_paper_rate"], 0.0)
        self.assertEqual(summary["full_correct_rate"], 0.0)
        self.assertEqual(summary["incorrect_items"], 3)
        self.assertEqual(summary["blank_items"], 3)
        self.assertEqual(summary["partial_items"], 0)
        self.assertEqual(summary["complete_paper_count"], 2)
        self.assertIsNotNone(summary["latest_score"])
        self.assertEqual(summary["latest_score"], 0.0)

    def test_empty_student_rates_are_none(self) -> None:
        app = _app()
        student = "m02b-empty"
        _people(app, [(student, "ext-m02b-empty", "M02bKong", ROOM)])
        with TestClient(app) as client:
            token = _login(client, ACTOR_TEACHER_ID)
            report = client.get("/api/practice/students/" + student + "/report?subject_id=math")
        self.assertEqual(report.status_code, 200, report.text)
        summary = report.json()["summary"]
        for key in ("latest_score", "first_score", "delta", "avg_paper_rate", "full_correct_rate"):
            self.assertIsNone(summary[key], key)
        self.assertEqual(summary["confirmed_items"], 0)

    def test_one_choice_and_one_teacher_score_do_not_fill_six_axes(self) -> None:
        app = _app()
        student = "m02b-radar"
        _people(app, [(student, "ext-m02b-radar", "M02bRadar", ROOM)])
        with TestClient(app) as client:
            token = _login(client, ACTOR_TEACHER_ID)
            _publish(client, token)
            _kinds(app, (("q-m02b-only", "single_choice", 2),))
            paper_id = _issued(client, token, student, ["q-m02b-only"])
            _decide(client, token, paper_id, 1, "correct")
            before = client.get("/api/practice/students/" + student + "/report?subject_id=math")
            saved = client.put(
                "/api/practice/students/" + student + "/report-review",
                json={
                    "subject_id": "math",
                    "teacher_rating": 70,
                    "ability_scores": {"concept": 80},
                    "strengths": "",
                    "weaknesses": "",
                    "suggestions": "",
                },
                headers=_csrf(token),
            )
            after = client.get("/api/practice/students/" + student + "/report?subject_id=math")
        self.assertEqual(before.status_code, 200, before.text)
        lone = {row["key"]: row for row in before.json()["abilities"]["dimensions"]}
        self.assertEqual(lone["concept"]["score"], 100)
        self.assertEqual(lone["concept"]["evidence_status"], "item_evidence")
        for key in ("calculation", "reasoning", "presentation", "reading", "application"):
            self.assertIsNone(lone[key]["score"], key)
            self.assertEqual(lone[key]["evidence_status"], "insufficient")
        self.assertFalse(before.json()["abilities"]["ready_for_radar"])
        self.assertEqual(saved.status_code, 200, saved.text)
        rated = {row["key"]: row for row in after.json()["abilities"]["dimensions"]}
        self.assertEqual(rated["concept"]["score"], 80)
        self.assertEqual(rated["concept"]["source"], "teacher")
        self.assertEqual(rated["concept"]["evidence_status"], "teacher_rated")
        for key in ("calculation", "reasoning", "presentation", "reading", "application"):
            self.assertIsNone(rated[key]["score"], key)
        self.assertFalse(after.json()["abilities"]["ready_for_radar"])
        self.assertEqual(after.json()["abilities"]["rated_count"], 1)

    def test_revoked_and_expired_shares_stay_closed(self) -> None:
        app = _app()
        student = "m02b-share"
        _people(app, [(student, "ext-m02b-share", "M02bShare", ROOM)])
        with TestClient(app) as client:
            token = _login(client, ACTOR_TEACHER_ID)
            created = client.post(
                "/api/practice/students/" + student + "/report/shares",
                json={"subject_id": "math", "scope": "all", "include_name": False, "expires_days": 7},
                headers=_csrf(token),
            )
            self.assertEqual(created.status_code, 200, created.text)
            share = created.json()
            share_token = str(share["share_url"]).removeprefix("/share/")
            revoked = client.post("/api/practice/shares/" + share["share_id"] + "/revoke", headers=_csrf(token))
            self.assertEqual(revoked.status_code, 200, revoked.text)
        with TestClient(app) as public:
            gone = public.post("/api/public/shares/" + share_token + "/unlock", json={"passcode": share["passcode"]})
            self.assertEqual(gone.status_code, 410, gone.text)
            self.assertEqual(gone.json()["code"], "share_unavailable")
            self.assertNotIn("M02bShare", gone.text)
            stored = app.state.loop.parent_shares.find_id(share["share_id"])  # type: ignore[attr-defined]
            app.state.loop.parent_shares.save(  # type: ignore[attr-defined]
                replace(stored, revoked_at=None, expires_at=datetime.now(timezone.utc) - timedelta(minutes=1))
            )
            expired = public.post("/api/public/shares/" + share_token + "/unlock", json={"passcode": share["passcode"]})
        self.assertEqual(expired.status_code, 410, expired.text)
        self.assertEqual(expired.json()["code"], "share_unavailable")
        self.assertNotIn("M02bShare", expired.text)


class M02BAnalyticsDictionaryTest(unittest.TestCase):
    def test_partial_credit_is_not_full_credit(self) -> None:
        app = _app()
        student = "m02b-ten"
        _people(app, [(student, "ext-m02b-ten", "M02bTen", ROOM)])
        with TestClient(app) as client:
            token = _login(client, ACTOR_TEACHER_ID)
            _publish(client, token)
            paper_id = _issued(client, token, student, ["q-v1"] * 10)
            for order in range(1, 8):
                _decide(client, token, paper_id, order, "correct")
            _decide(client, token, paper_id, 8, "partial")
            _decide(client, token, paper_id, 9, "partial")
            _decide(client, token, paper_id, 10, "incorrect")
            found = client.get("/api/practice/analytics/class", params={"group": GRADE + "|" + ROOM})
            history = client.get("/api/practice/students/" + student + "/history")
        self.assertEqual(found.status_code, 200, found.text)
        summary = found.json()["summary"]
        self.assertEqual(summary["overall_correct_rate"], 70.0)
        self.assertEqual(summary["class_avg_correct_rate"], 70.0)
        self.assertEqual(summary["needs_improvement_rate"], 30.0)
        self.assertEqual(summary["grading_completion_rate"], 100.0)
        self.assertEqual(summary["partial_rate"], 20.0)
        self.assertEqual(summary["incorrect_rate"], 10.0)
        self.assertEqual(summary["blank_rate"], 0.0)
        self.assertEqual(summary["correct_items"], 7)
        self.assertEqual(summary["partial_items"], 2)
        self.assertEqual(summary["incorrect_items"], 1)
        self.assertEqual(summary["blank_items"], 0)
        self.assertNotEqual(summary.get("avg_score"), 80.0)
        self.assertEqual(history.status_code, 200, history.text)
        walked = history.json()["summary"]
        self.assertEqual(walked["full_correct_rate"], 70.0)
        self.assertEqual(walked["needs_improvement_rate"], 30.0)
        self.assertEqual(walked["confirmed_papers"], 1)
        self.assertNotIn("50%", str(walked.get("score_note")))

    def test_equal_weight_differs_from_the_pooled_rate(self) -> None:
        app = _app()
        _people(
            app,
            [
                ("m02b-jia", "ext-m02b-jia", "M02bJia2", ROOM),
                ("m02b-yi", "ext-m02b-yi", "M02bYi2", ROOM),
                ("m02b-bing", "ext-m02b-bing", "M02bBing", ROOM),
            ],
        )
        with TestClient(app) as client:
            token = _login(client, ACTOR_TEACHER_ID)
            _publish(client, token)
            first = _issued(client, token, "m02b-jia", ["q-v1"])
            second = _issued(client, token, "m02b-yi", ["q-v1"] * 9)
            _decide(client, token, first, 1, "correct")
            for order in range(1, 10):
                _decide(client, token, second, order, "incorrect")
            found = client.get("/api/practice/analytics/class", params={"group": GRADE + "|" + ROOM})
        self.assertEqual(found.status_code, 200, found.text)
        summary = found.json()["summary"]
        self.assertEqual(summary["class_avg_correct_rate"], 50.0)
        self.assertEqual(summary["overall_correct_rate"], 10.0)
        self.assertEqual(summary["participated_students"], 2)
        self.assertEqual(summary["unparticipated_students"], 1)

    def test_same_title_lessons_stay_separate(self) -> None:
        app = _app()
        student = "m02b-lesson"
        _people(app, [(student, "ext-m02b-lesson", "M02bLesson", ROOM)])
        with TestClient(app) as client:
            token = _login(client, ACTOR_TEACHER_ID)
            _publish(client, token)
            _same_title_books(app)
            paper_id = _issued(
                client,
                token,
                student,
                ["q-m02b-book-a1", "q-m02b-book-a2", "q-m02b-book-b"],
            )
            for order in (1, 2, 3):
                _decide(client, token, paper_id, order, "correct")
            found = client.get("/api/practice/analytics/class", params={"group": GRADE + "|" + ROOM})
        self.assertEqual(found.status_code, 200, found.text)
        lessons = found.json()["lessons"]
        titles = [row["lesson_title"] for row in lessons]
        self.assertEqual(titles.count("正数和负数"), 3)
        keys = [row["group_key"] for row in lessons]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertTrue(any("book-m02b-a" in row["group_key"] and "book-m02b-b" not in row["group_key"] for row in lessons))

    def test_moved_student_uses_the_requested_class_view(self) -> None:
        app = _app()
        student = "m02b-move"
        _people(app, [(student, "ext-m02b-move", "M02bMove", ROOM)])
        with TestClient(app) as client:
            teacher = _login(client, ACTOR_TEACHER_ID)
            _publish(client, teacher)
            paper_id = _issued(client, teacher, student, ["q-v1"])
            _decide(client, teacher, paper_id, 1, "correct")
            admin = _login(client, ACTOR_ADMIN_ID)
            moved = client.put(
                "/api/admin/students/" + student,
                json={
                    "external_id": "ext-m02b-move",
                    "grade": GRADE,
                    "subject_id": "math",
                    "name": "M02bMove",
                    "class_name": NEXT,
                },
                headers=_csrf(admin),
            )
            self.assertEqual(moved.status_code, 200, moved.text)
            _login(client, ACTOR_TEACHER_ID)
            old_snap = client.get(
                "/api/practice/analytics/class",
                params={"group": GRADE + "|" + ROOM, "view": "snapshot"},
            )
            new_snap = client.get(
                "/api/practice/analytics/class",
                params={"group": GRADE + "|" + NEXT, "view": "snapshot"},
            )
            new_now = client.get(
                "/api/practice/analytics/class",
                params={"group": GRADE + "|" + NEXT, "view": "current"},
            )
            old_now = client.get(
                "/api/practice/analytics/class",
                params={"group": GRADE + "|" + ROOM, "view": "current"},
            )
        self.assertEqual(old_snap.status_code, 200, old_snap.text)
        self.assertEqual(old_snap.json()["summary"]["confirmed_items"], 1)
        self.assertEqual(old_snap.json()["summary"]["overall_correct_rate"], 100.0)
        self.assertEqual(new_snap.json()["summary"]["confirmed_items"], 0)
        self.assertIsNone(new_snap.json()["summary"]["overall_correct_rate"])
        self.assertEqual(new_now.json()["summary"]["student_total"], 1)
        self.assertEqual(new_now.json()["summary"]["confirmed_items"], 0)
        self.assertIsNone(new_now.json()["summary"]["overall_correct_rate"])
        self.assertEqual(new_now.json()["summary"]["unparticipated_students"], 1)
        self.assertEqual(old_now.json()["summary"]["student_total"], 0)
        self.assertEqual(old_now.json()["summary"]["confirmed_items"], 0)

    def test_zero_denominator_and_hidden_student_add_nothing(self) -> None:
        app = _app()
        _people(app, [("m02b-idle", "ext-m02b-idle", "M02bIdle", ROOM)])
        _insert(app, "m02b-hidden", "ext-m02b-hidden", "M02bHide", ROOM, grant=True)
        with TestClient(app) as client:
            token = _login(client, ACTOR_TEACHER_ID)
            _publish(client, token)
            # Two short stems share one flow page. A full answer box keeps each item on its own page.
            app.state.loop.approvals.set_answer_space("q-v1", "full")  # type: ignore[attr-defined]
            idle_paper = _issued(client, token, "m02b-idle", ["q-v1", "q-v1"])
            _receive_one(client, token, idle_paper)
            hidden_paper = _issued(client, token, "m02b-hidden", ["q-v1"])
            _decide(client, token, hidden_paper, 1, "correct")
            _revoke_grant(app, "m02b-hidden")
            found = client.get("/api/practice/analytics/class", params={"group": GRADE + "|" + ROOM})
        self.assertEqual(found.status_code, 200, found.text)
        summary = found.json()["summary"]
        self.assertEqual(summary["student_total"], 1)
        self.assertEqual(summary["confirmed_items"], 0)
        self.assertIsNone(summary["overall_correct_rate"])
        self.assertIsNone(summary["class_avg_correct_rate"])
        self.assertIsNone(summary["grading_completion_rate"])
        self.assertIsNone(summary["needs_improvement_rate"])
        self.assertIsNone(summary["partial_rate"])
        self.assertEqual(summary["received_pages"], 1)
        self.assertGreaterEqual(summary["expected_pages"], 2)
        self.assertEqual(summary["received_rate"], round(summary["received_pages"] / summary["expected_pages"] * 100, 1))
        self.assertNotIn("m02b-hidden", found.text)
        self.assertNotIn("M02bHide", found.text)


def _app() -> object:
    env = {"K12_LOG_FILE": "0", "K12_PG_DSN": "", "K12_ENV": "development", "K12_AI_PROVIDER": "mock"}
    with mock.patch.dict(os.environ, env, clear=False):
        os.environ.pop("K12_SYNTH_SECRET", None)
        return create_app(seed=True)


def _login(client: TestClient, username: str) -> str:
    response = client.post("/api/login", json={"username": username, "secret": SYNTH_SECRET})
    if response.status_code != 200:
        raise AssertionError(response.status_code)
    return str(response.json()["csrf_token"])


def _csrf(token: str) -> dict[str, str]:
    return {"X-K12-CSRF": token}


def _people(app: object, rows: list[tuple[str, str, str, str]]) -> None:
    for student_id, external_id, name, room in rows:
        _insert(app, student_id, external_id, name, room, grant=True)


def _insert(app: object, student_id: str, external_id: str, name: str, room: str, *, grant: bool) -> None:
    identity = app.state.loop.identity  # type: ignore[attr-defined]
    now = datetime.now(timezone.utc)
    identity.students.insert(
        Student(
            student_id=student_id,
            external_id=external_id,
            name=name,
            grade=GRADE,
            subject_id="math",
            status="active",
            created_by=ACTOR_TEACHER_ID,
            created_at=now,
            updated_at=now,
            class_name=room,
        )
    )
    if not grant:
        return
    identity.grants.insert(
        Grant(
            grant_id=str(uuid.uuid4()),
            teacher_id=ACTOR_TEACHER_ID,
            student_id=student_id,
            subject_id="math",
            granted_by=ACTOR_TEACHER_ID,
            granted_at=now,
        )
    )


def _publish(client: TestClient, token: str) -> None:
    published = client.post("/api/catalog/q-v1/publish", headers=_csrf(token))
    if published.status_code != 200:
        raise AssertionError(published.text)


def _kinds(app: object, specs: tuple[tuple[str, str, int], ...]) -> None:
    approvals = app.state.loop.approvals  # type: ignore[attr-defined]
    publications = app.state.loop.publications  # type: ignore[attr-defined]
    base = approvals.read_snapshot("q-v1")
    for version, kind, page in specs:
        approvals.put(
            replace(
                base,
                question_version_id=version,
                answer_version_id="a-" + version,
                book_id="book-m02b",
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
                answer_version_id="a-" + version,
                subject_id="math",
                status="active",
            )
        )
    app.state.loop.books.replace_lessons(  # type: ignore[attr-defined]
        "book-m02b",
        "math",
        (BookLesson(1, "数", None, 1, "有理数", 1, 5), BookLesson(1, "数", None, 2, "方程", 6, 10)),
    )


def _same_title_books(app: object) -> None:
    approvals = app.state.loop.approvals  # type: ignore[attr-defined]
    publications = app.state.loop.publications  # type: ignore[attr-defined]
    base = approvals.read_snapshot("q-v1")
    specs = (
        ("q-m02b-book-a1", "book-m02b-a", 1),
        ("q-m02b-book-a2", "book-m02b-a", 4),
        ("q-m02b-book-b", "book-m02b-b", 1),
    )
    for version, book_id, page in specs:
        approvals.put(
            replace(
                base,
                question_version_id=version,
                answer_version_id="a-" + version,
                book_id=book_id,
                pdf_page=page,
                type="fill_blank",
                question_approved=True,
                answer_approved=True,
                retired=False,
            )
        )
        publications.put(
            Publication(
                publication_id="pub-" + version,
                question_version_id=version,
                answer_version_id="a-" + version,
                subject_id="math",
                status="active",
            )
        )
    title = "正数和负数"
    app.state.loop.books.replace_lessons(  # type: ignore[attr-defined]
        "book-m02b-a",
        "math",
        (
            BookLesson(1, "第一章", None, 1, title, 1, 2),
            BookLesson(2, "第二章", None, 1, title, 3, 5),
        ),
    )
    app.state.loop.books.replace_lessons(  # type: ignore[attr-defined]
        "book-m02b-b",
        "math",
        (BookLesson(1, "另一册", None, 1, title, 1, 3),),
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
        raise AssertionError(opened.text)
    return str(opened.json()["paper_id"])


def _receive(client: TestClient, token: str, paper_id: str) -> None:
    status = client.get("/api/practice/papers/" + paper_id + "/intake")
    if status.status_code != 200:
        raise AssertionError(status.text)
    for row in status.json().get("pages") or []:
        if row.get("received"):
            continue
        _upload(client, token, paper_id, int(row.get("page_no") or 0))


def _receive_one(client: TestClient, token: str, paper_id: str) -> None:
    _upload(client, token, paper_id, 1)


def _upload(client: TestClient, token: str, paper_id: str, page_no: int) -> None:
    uploaded = client.put(
        "/api/practice/papers/" + paper_id + "/pages/" + str(page_no) + "/intake?located_by=manual",
        content=b"\xff\xd8" + paper_id.encode("ascii") + b"-" + str(page_no).encode("ascii") + b"\xff\xd9",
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


def _revoke_grant(app: object, student_id: str) -> None:
    grants = app.state.loop.identity.grants  # type: ignore[attr-defined]
    now = datetime.now(timezone.utc)
    for grant in grants.list_all():
        if grant.student_id == student_id and grant.teacher_id == ACTOR_TEACHER_ID and grant.revoked_at is None:
            grants.revoke(grant.grant_id, now)


def _recheck(app: object, paper_id: str, order_no: int) -> None:
    store = app.state.loop.decisions  # type: ignore[attr-defined]
    current = store.current(paper_id, order_no)
    if current is None:
        raise AssertionError("missing decision")
    store.replace(
        replace(
            current,
            decision_id=current.decision_id + "r",
            needs_recheck=True,
            recheck_reason="photo_replaced",
            recheck_marked_at="2026-12-14T00:00:00Z",
        )
    )
