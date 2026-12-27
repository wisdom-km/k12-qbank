"""N08: a lesson starts from content. The draft reads, orders, and proposes. Only the teacher stores anything."""

from __future__ import annotations

import os
import unittest
import uuid
from types import SimpleNamespace
from unittest import mock
from urllib.parse import urlsplit

from fastapi.testclient import TestClient

from backend.bootstrap.synthetic import ACTOR_ADMIN_ID, ACTOR_TEACHER_ID
from backend.identity.application.guard import signed_in
from backend.knowledge.models import KnowledgeCard, KnowledgePoint, QuestionKnowledge, TextbookNode
from backend.practice.application.lesson_draft import (
    MAX_STEPS,
    DraftCard,
    DraftPoint,
    DraftQuestion,
    draft_lesson,
    teaching_order,
    widget_for,
)
from backend.practice.domain.decision import TeacherDecision
from backend.practice.domain.teaching import clean_steps
from tests.test_m05a_mistake_center import _app, _clone, _copy_user, _csrf, _login, _pg_app, _world

_BASE = "/api/practice/teaching"


class DraftRulesTest(unittest.TestCase):
    def test_a_prerequisite_is_taught_first_and_a_cycle_does_not_hang(self) -> None:
        points = {
            "add": DraftPoint("add", "加法", ("abs",)),
            "abs": DraftPoint("abs", "绝对值", ("line",)),
            "line": DraftPoint("line", "数轴"),
            "x": DraftPoint("x", "甲", ("y",)),
            "y": DraftPoint("y", "乙", ("x",)),
        }
        self.assertEqual(teaching_order(["add", "abs"], points, ["add", "abs"]), ("abs", "add"))
        self.assertEqual(teaching_order(["add", "line"], points, ["line", "add"]), ("line", "add"))
        self.assertEqual(set(teaching_order(["x", "y"], points, [])), {"x", "y"})

    def test_cards_then_tool_then_examples_from_easy_to_hard(self) -> None:
        points = {"abs": DraftPoint("abs", "绝对值", ("line",)), "line": DraftPoint("line", "数轴")}
        cards = [DraftCard("c-2", "易错", "confusion", ("abs",)), DraftCard("c-1", "定义", "concept", ("abs",))]
        questions = [
            DraftQuestion("q-3", "难", "hard", ("abs",)),
            DraftQuestion("q-1", "易", "basic", ("abs",)),
            DraftQuestion("q-2", "易二", "basic", ("abs",)),
        ]
        plain = draft_lesson(["abs"], points, cards, questions, [], {})
        self.assertEqual(
            [step["card_id"] or step["widget"] or step["question_version_id"] for step in plain["steps"]],
            ["c-1", "c-2", "number_line", "q-1", "q-3"],
        )
        self.assertEqual(plain["prerequisites"], [{"point_id": "line", "name": "数轴", "student_count": 0}])
        weak = draft_lesson(["abs"], points, cards, questions, [], {"abs": 2, "line": 1})
        self.assertEqual(sum(1 for step in weak["steps"] if step["question_version_id"]), 3)
        self.assertEqual(weak["prerequisites"][0]["student_count"], 1)

    def test_nothing_is_invented_for_an_empty_point(self) -> None:
        built = draft_lesson(["p"], {"p": DraftPoint("p", "无理数")}, [], [], [], {})
        self.assertEqual([(step["step_type"], step["title"]) for step in built["steps"]], [("note", "无理数")])
        self.assertEqual(built["lacking"], [{"point_id": "p", "name": "无理数", "lacks": ["card", "question"]}])

    def test_a_long_lesson_stays_inside_the_limit_and_says_so(self) -> None:
        ids = [f"p{index}" for index in range(12)]
        points = {key: DraftPoint(key, key) for key in ids}
        cards = [DraftCard(f"c-{key}-{n}", "卡", "concept", (key,)) for key in ids for n in range(5)]
        questions = [DraftQuestion(f"q-{key}-{n}", "题", "basic", (key,)) for key in ids for n in range(5)]
        built = draft_lesson(ids, points, cards, questions, ids, {})
        self.assertLessEqual(len(built["steps"]), MAX_STEPS)
        self.assertTrue(built["trimmed"])
        for key in ids:
            kinds = {step["step_type"] for step in built["steps"] if step["point_id"] == key}
            self.assertEqual(kinds, {"card", "question"})

    def test_a_tool_must_be_known_and_only_fits_an_interactive_step(self) -> None:
        self.assertEqual((widget_for("绝对值"), widget_for("因式分解")), ("number_line", ""))
        good, problem = clean_steps([{"step_type": "interactive", "title": "数轴", "widget": "number_line"}])
        self.assertEqual(problem, "")
        assert good is not None
        self.assertEqual(good[0]["widget"], "number_line")
        for bad in ({"step_type": "interactive", "widget": "script"}, {"step_type": "note", "widget": "number_line"}):
            self.assertIsNone(clean_steps([{"title": "x", **bad}])[0])


class LessonContentTest(unittest.TestCase):
    def test_memory(self) -> None:
        _cover(self, _app())

    def test_only_staff_may_read_content(self) -> None:
        with TestClient(_app()) as client:
            self.assertEqual(client.get(_BASE + "/content").status_code, 401)
            token = _login(client, ACTOR_TEACHER_ID)
            with mock.patch(
                "backend.bootstrap.routes_lesson_content.signed_in",
                side_effect=lambda _actor: signed_in(SimpleNamespace(role="student")),
            ):
                self.assertEqual(client.get(_BASE + "/content").status_code, 403)
                for path in ("/weak-points", "/draft"):
                    body = {"subject_id": "math", "point_ids": ["x"]}
                    self.assertEqual(client.post(_BASE + path, json=body, headers=_csrf(token)).status_code, 403)


class LessonContentPgTest(unittest.TestCase):
    def test_postgres(self) -> None:
        dsn = os.environ.get("K12_PG_DSN", "").strip()
        if not dsn:
            self.skipTest("K12_PG_DSN is not set")
        name = urlsplit(dsn).path.strip("/").split("/")[-1]
        if name in {"k12", "k12_trial"} and os.environ.get("GITHUB_ACTIONS", "") == "":
            self.fail("refusing a local database")
        _cover(self, _pg_app())


def _cover(test: unittest.TestCase, app: object) -> None:
    mark = uuid.uuid4().hex[:8]
    loop = app.state.loop  # type: ignore[attr-defined]
    with TestClient(app) as client:  # type: ignore[arg-type]
        token = _login(client, ACTOR_TEACHER_ID)
        world = _world(app, client, token)
        weak_point, student = world["point_id"], world["student_id"]
        next_point = f"kp-n08-{mark}"
        loop.knowledge_points.insert(
            KnowledgePoint(next_point, "math", f"绝对值{mark}", "章", prerequisite_ids=(weak_point,))
        )
        bare = f"q-n08-{mark}"
        _clone(app, bare, f"a-n08-{mark}", "没有核准的题")
        loop.knowledge_bank.create_node(
            TextbookNode(f"n-{mark}", "math", "合成版", "一册", "", "lesson", f"课{mark}"), "admin"
        )
        loop.knowledge_bank.set_lesson_points(f"n-{mark}", (next_point,), "admin")
        for card_id, approve in ((f"card-n08-{mark}", True), (f"card-n08-wait-{mark}", False)):
            loop.knowledge_bank.create_card(
                "admin",
                ACTOR_ADMIN_ID,
                KnowledgeCard(card_id, "concept", "math", f"卡{mark}", "org_standard", "", (next_point,)),
                (("定义", "到原点的距离"),),
            )
            if approve:
                loop.knowledge_bank.approve_version("admin", ACTOR_ADMIN_ID, card_id, 1)
        loop.decisions.replace(
            TeacherDecision(
                decision_id="decision-n08-" + mark,
                paper_id=world["paper_id"],
                order_no=1,
                verdict="incorrect",
                source="manual",
                decided_by=ACTOR_TEACHER_ID,
                decided_at="2026-12-27T00:00:00Z",
            )
        )

        content = client.get(_BASE + "/content?subject_id=math").json()
        row = next(item for item in content["points"] if item["point_id"] == next_point)
        test.assertEqual((row["card_count"], row["question_count"], row["widget"]), (1, 0, "number_line"))
        node = next(item for item in content["nodes"] if item["node_id"] == f"n-{mark}")
        test.assertEqual((node["edition"], node["point_ids"]), ("合成版", [next_point]))
        test.assertEqual(client.get(_BASE + "/content?subject_id=history").status_code, 400)

        seen = _post(client, token, "/weak-points", {"subject_id": "math", "student_ids": [student]})
        test.assertEqual(seen.status_code, 200, seen.text)
        test.assertEqual([(p["point_id"], p["student_count"]) for p in seen.json()["points"]], [(weak_point, 1)])
        test.assertNotIn(student, seen.text)

        ask = {"subject_id": "math", "point_ids": [next_point], "student_ids": [student]}
        draft = _post(client, token, "/draft", ask)
        test.assertEqual(draft.status_code, 200, draft.text)
        body = draft.json()
        test.assertEqual([step["step_type"] for step in body["steps"]], ["card", "interactive"])
        test.assertEqual(body["prerequisites"][0]["point_id"], weak_point)
        test.assertEqual(body["prerequisites"][0]["student_count"], 1)
        test.assertEqual(body["lacking"][0]["lacks"], ["question"])
        test.assertNotIn(student, draft.text)
        for bad in ([], ["kp-gone"], [next_point] + [f"x{n}" for n in range(12)]):
            refused = _post(client, token, "/draft", {"subject_id": "math", "point_ids": bad})
            test.assertIn(refused.status_code, (404, 400))
        both = _post(client, token, "/draft", {"subject_id": "math", "point_ids": [next_point, weak_point]}).json()
        test.assertEqual(both["point_ids"], [weak_point, next_point])
        test.assertEqual(both["prerequisites"], [])

        _solo_lesson(test, app, client, token, body["steps"])
        _access(test, app, client, token, student, next_point)


def _solo_lesson(test: unittest.TestCase, app: object, client: TestClient, token: str, steps: list[dict]) -> None:
    """No class is needed to teach. Without students there is nothing to take attendance of or to score."""
    lesson = {"subject_id": "math", "title": "直接开讲", "scheduled_on": "2026-12-27", "planned_steps": steps}
    opened = _post(client, token, "/sessions", lesson)
    test.assertEqual(opened.status_code, 200, opened.text)
    session = opened.json()
    session_id = session["session_id"]
    test.assertEqual((session["course_id"], len(session["planned_steps"])), ("", 2))
    test.assertEqual(session["planned_steps"][0]["card_version_no"], 1)
    shown = _post(client, token, f"/sessions/{session_id}/presentation/start", {})
    test.assertEqual(shown.status_code, 200, shown.text)
    test.assertEqual([step["widget"] for step in shown.json()["steps"]], ["", "number_line"])
    listed = client.get(_BASE + "/sessions?course_id=&subject_id=math").json()["sessions"]
    test.assertIn(session_id, [item["session_id"] for item in listed])
    today = client.get(_BASE + "/agenda?from=2026-12-27&to=2026-12-27").json()["sessions"]
    test.assertIn(session_id, [item["session_id"] for item in today])
    marked = client.put(
        _BASE + f"/sessions/{session_id}/attendance",
        json={"items": [{"student_id": "anyone", "attendance_status": "present"}]},
        headers=_csrf(token),
    )
    test.assertEqual(marked.status_code, 400)
    test.assertEqual(_post(client, token, "/sessions", {**lesson, "planned_steps": []}).status_code, 400)
    test.assertEqual(_post(client, token, "/sessions", {**lesson, "subject_id": ""}).status_code, 400)

    other = "t-n08-" + uuid.uuid4().hex[:6]
    _copy_user(app, other)
    strange = _login(client, other)
    test.assertEqual(client.get(_BASE + "/sessions/" + session_id).status_code, 403)
    test.assertEqual(_post(client, strange, f"/sessions/{session_id}/presentation/start", {}).status_code, 403)
    theirs = client.get(_BASE + "/sessions?course_id=&subject_id=math").json()["sessions"]
    test.assertNotIn(session_id, [item["session_id"] for item in theirs])


def _access(test: unittest.TestCase, app: object, client: TestClient, token: str, student: str, point: str) -> None:
    token = _login(client, ACTOR_TEACHER_ID)
    course = _post(client, token, "/courses", {"subject_id": "math", "title": "小班", "student_ids": [student]}).json()
    group = {"subject_id": "math", "course_id": course["course_id"]}
    test.assertEqual(_post(client, token, "/weak-points", group).json()["student_count"], 1)
    test.assertEqual(_post(client, token, "/draft", {**group, "point_ids": [point]}).status_code, 200)
    test.assertEqual(_post(client, token, "/weak-points", {**group, "course_id": "tcrs-none"}).status_code, 404)
    test.assertEqual(_post(client, token, "/weak-points", {**group, "subject_id": "english"}).status_code, 403)
    alone = {"subject_id": "math", "student_ids": [student]}
    test.assertEqual(_post(client, token, "/weak-points", {**alone, "student_ids": ["student-none"]}).status_code, 403)

    # Access is withdrawn after the class was made.
    with mock.patch.object(app.state.loop.auth, "allow", return_value=False, create=True):  # type: ignore[attr-defined]
        gone = _post(client, token, "/weak-points", group).json()
        test.assertEqual((gone["student_count"], gone["points"]), (0, []))
        test.assertEqual(_post(client, token, "/weak-points", alone).status_code, 403)
        test.assertEqual(_post(client, token, "/draft", {**alone, "point_ids": [point]}).status_code, 403)

    strange = _login(client, _other_teacher(app))
    test.assertEqual(_post(client, strange, "/weak-points", group).status_code, 403)
    test.assertEqual(_post(client, strange, "/draft", {**group, "point_ids": [point]}).status_code, 403)


def _other_teacher(app: object) -> str:
    name = "t-n08-" + uuid.uuid4().hex[:6]
    _copy_user(app, name)
    return name


def _post(client: TestClient, token: str, path: str, body: dict) -> object:
    return client.post(_BASE + path, json=body, headers=_csrf(token))
