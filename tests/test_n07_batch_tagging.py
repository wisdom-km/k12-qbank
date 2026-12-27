"""N07: a batch of questions gets points, difficulty, and one ability. Nothing is stored before a teacher confirms."""

from __future__ import annotations

import json
import os
import unittest
import uuid
from types import SimpleNamespace
from unittest import mock
from urllib.parse import urlsplit

from fastapi.testclient import TestClient

from backend.bootstrap.synthetic import ACTOR_TEACHER_ID
from backend.kernel.abilities import SUBJECT_ABILITIES, ability_known
from backend.knowledge.models import KnowledgeFault, KnowledgePoint, TextbookNode
from backend.knowledge.tagging import TagAsk, suggest_by_rule, suggestions_from_model, tagging_messages
from tests.test_m05a_mistake_center import _app, _clone, _csrf, _login, _pg_app

_POINTS = (
    KnowledgePoint("kp-a", "math", "有理数", "第一章"),
    KnowledgePoint("kp-b", "math", "有理数加法", "第一章"),
    KnowledgePoint("kp-c", "math", "绝对值", "第一章"),
)


class AbilityTableTest(unittest.TestCase):
    def test_every_subject_has_six_and_no_key_is_shared(self) -> None:
        keys = [key for rows in SUBJECT_ABILITIES.values() for key, _label in rows]
        self.assertEqual({len(rows) for rows in SUBJECT_ABILITIES.values()}, {6})
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual(
            set(SUBJECT_ABILITIES), {"math", "chinese", "english", "physics", "chemistry", "biology", "geography"}
        )
        self.assertTrue(ability_known("math", "logical_reasoning"))
        self.assertFalse(ability_known("english", "logical_reasoning"))


class SuggestionRulesTest(unittest.TestCase):
    def test_lesson_link_wins_then_the_longest_name(self) -> None:
        node = TextbookNode("n-1", "math", "人教版", "七上", "", "lesson", "数轴 与绝对值")
        asks = (
            TagAsk("q-1", "math", "计算", lesson_title="数轴与绝对值"),
            TagAsk("q-2", "math", "用有理数加法计算 (-3)+5"),
            TagAsk("q-3", "math", "没有线索"),
        )
        found = suggest_by_rule(asks, _POINTS, ((node, ("kp-c", "kp-gone")),))
        self.assertEqual([row.point_ids for row in found], [("kp-c",), ("kp-b",), ()])
        self.assertEqual({(row.difficulty, row.ability_key) for row in found}, {("", "")})

    def test_invented_codes_never_reach_the_teacher(self) -> None:
        asks = (TagAsk("q-1", "math", "一"), TagAsk("q-2", "math", "二"))
        parsed = {
            "items": [
                {"no": 1, "points": ["P2", "P99", "kp-a", "P2"], "difficulty": "easy", "ability": "english_grammar"},
                {"no": 7, "points": ["P1"]},
                "noise",
            ]
        }
        found = suggestions_from_model("math", asks, _POINTS, parsed)
        assert found is not None
        self.assertEqual((found[0].point_ids, found[0].difficulty, found[0].ability_key), (("kp-b",), "", ""))
        self.assertEqual((found[1].question_version_id, found[1].point_ids), ("q-2", ()))
        self.assertIsNone(suggestions_from_model("math", asks, _POINTS, {"items": []}))
        self.assertIsNone(suggestions_from_model("math", asks, _POINTS, {}))

    def test_prompt_uses_codes_instead_of_internal_ids(self) -> None:
        text = json.dumps(tagging_messages("math", (TagAsk("q-hidden", "math", "题干"),), _POINTS), ensure_ascii=False)
        self.assertNotIn("q-hidden", text)
        self.assertNotIn("kp-a", text)
        self.assertIn("有理数加法", text)


class BatchTaggingTest(unittest.TestCase):
    def test_memory(self) -> None:
        _cover(self, _app())

    def test_only_staff_may_use_the_desk(self) -> None:
        with TestClient(_app()) as client:
            self.assertEqual(client.get("/api/tagging/questions").status_code, 401)
            token = _login(client, ACTOR_TEACHER_ID)
            with mock.patch(
                "backend.bootstrap.routes_tagging.signed_in",
                side_effect=lambda _actor: _real_guard(SimpleNamespace(role="student")),
            ):
                self.assertEqual(client.get("/api/tagging/questions").status_code, 403)
                body = {"items": [{"question_version_id": "q-v1"}]}
                self.assertEqual(client.put("/api/tagging/questions", json=body, headers=_csrf(token)).status_code, 403)
                ask = {"subject_id": "math", "question_version_ids": ["q-v1"]}
                self.assertEqual(client.post("/api/tagging/suggest", json=ask, headers=_csrf(token)).status_code, 403)


class BatchTaggingPgTest(unittest.TestCase):
    def setUp(self) -> None:
        self.dsn = os.environ.get("K12_PG_DSN", "").strip()
        if not self.dsn:
            self.skipTest("K12_PG_DSN is not set")
        name = urlsplit(self.dsn).path.strip("/").split("/")[-1]
        if name in {"k12", "k12_trial"} and os.environ.get("GITHUB_ACTIONS", "") == "":
            self.fail("refusing a local database")

    def test_postgres(self) -> None:
        _cover(self, _pg_app())

    def test_v041_down_then_up(self) -> None:
        import psycopg

        from backend.bootstrap.compose import repo_root
        from backend.bootstrap.migrate import discover, migrate

        migrate(self.dsn, repo_root(), "up")
        item = next(row for row in discover(repo_root()) if row.version == "V041")
        with psycopg.connect(self.dsn, autocommit=True) as conn:
            for _ in range(2):
                conn.execute(item.down.read_text(encoding="utf-8"))
                conn.execute("DELETE FROM schema_migrations WHERE version = 'V041'")
                self.assertEqual(list(migrate(self.dsn, repo_root(), "up")), ["V041"])


def _real_guard(actor: object) -> object:
    from backend.identity.application.guard import signed_in

    return signed_in(actor)


def _cover(test: unittest.TestCase, app: object) -> None:
    mark = uuid.uuid4().hex[:8]
    first, second = f"q-n07-a-{mark}", f"q-n07-b-{mark}"
    point, other, foreign = f"kp-n07-{mark}", f"kp-n07-o-{mark}", f"kp-n07-en-{mark}"
    _clone(app, first, f"a-n07-a-{mark}", f"计算相遇{mark}：1+1")
    _clone(app, second, f"a-n07-b-{mark}", "没有线索")
    loop = app.state.loop  # type: ignore[attr-defined]
    loop.knowledge_points.insert(KnowledgePoint(point, "math", f"相遇{mark}", "章"))
    loop.knowledge_points.insert(KnowledgePoint(other, "math", f"追及{mark}", "章"))
    loop.knowledge_points.insert(KnowledgePoint(foreign, "english", "时态", "章"))
    with TestClient(app) as client:
        headers = _csrf(_login(client, ACTOR_TEACHER_ID))
        _desk_and_rule(test, client, headers, first, second, point)
        _refusals_write_nothing(test, client, headers, first, second, point, foreign)
        _confirm(test, client, headers, first, second, point, other)
        _new_version_keeps_labels(test, client, headers, first, point)
        _model(test, app, client, headers, first, second, point)
    with test.assertRaises(KnowledgeFault):
        loop.knowledge_tagger.set_ability(first, "english", "math_computation")


def _row(client: TestClient, version: str) -> dict[str, object]:
    rows = client.get("/api/tagging/questions?subject_id=math").json()["items"]
    return next(row for row in rows if row["question_version_id"] == version)


def _desk_and_rule(test, client, headers, first: str, second: str, point: str) -> None:
    desk = client.get("/api/tagging/questions?subject_id=math").json()
    test.assertEqual([row["label"] for row in desk["abilities"]][0], "数学运算")
    test.assertEqual((_row(client, first)["point_ids"], _row(client, first)["ability_key"]), ([], ""))
    test.assertEqual(client.get("/api/tagging/questions?subject_id=art").status_code, 400)
    ask = {"subject_id": "math", "question_version_ids": [first, second]}
    body = client.post("/api/tagging/suggest", json=ask, headers=headers).json()
    test.assertEqual(body["source"], "rule")
    test.assertIn("AI", body["notice"])
    test.assertEqual([row["point_ids"] for row in body["items"]], [[point], []])
    test.assertEqual(_row(client, first)["point_ids"], [], "a suggestion must not be stored")


def _refusals_write_nothing(test, client, headers, first, second, point, foreign) -> None:
    good = {"question_version_id": first, "point_ids": [point], "difficulty": "basic", "ability_key": "math_computation"}
    bad_rows = (
        {"question_version_id": "q-gone"},
        {"question_version_id": second, "point_ids": [foreign]},
        {"question_version_id": second, "point_ids": ["kp-gone"]},
        {"question_version_id": second, "difficulty": "easy"},
        {"question_version_id": second, "ability_key": "english_grammar"},
        good,
    )
    for bad in bad_rows:
        refused = client.put("/api/tagging/questions", json={"items": [good, bad]}, headers=headers)
        test.assertIn(refused.status_code, {400, 404, 409}, refused.text)
    test.assertEqual((_row(client, first)["point_ids"], _row(client, first)["difficulty"]), ([], ""))
    test.assertEqual(client.put("/api/tagging/questions", json={"items": []}, headers=headers).status_code, 400)
    many = {"subject_id": "math", "question_version_ids": [f"q-{index}" for index in range(11)]}
    test.assertEqual(client.post("/api/tagging/suggest", json=many, headers=headers).status_code, 400)


def _confirm(test, client, headers, first, second, point, other) -> None:
    items = [
        {"question_version_id": first, "point_ids": [point, other], "difficulty": "basic", "ability_key": "math_computation"},
        {"question_version_id": second, "point_ids": [other], "difficulty": "hard", "ability_key": "logical_reasoning"},
    ]
    for _ in range(2):
        saved = client.put("/api/tagging/questions", json={"items": items}, headers=headers)
        test.assertEqual((saved.status_code, saved.json()), (200, {"saved": 2}), saved.text)
    row = _row(client, first)
    test.assertEqual((sorted(row["point_ids"]), row["difficulty"], row["ability_key"]), (sorted([point, other]), "basic", "math_computation"))
    listed = client.get("/api/catalog?subject_id=math").json()["items"]
    shown = next(item for item in listed if item["question_version_id"] == second)
    test.assertEqual((shown["point_ids"], shown["ability_key"]), ([other], "logical_reasoning"))
    cleared = {"items": [{"question_version_id": second}]}
    test.assertEqual(client.put("/api/tagging/questions", json=cleared, headers=headers).status_code, 200)
    test.assertEqual((_row(client, second)["point_ids"], _row(client, second)["ability_key"]), ([], ""))


def _new_version_keeps_labels(test, client, headers, first: str, point: str) -> None:
    for method, extra in (("PUT", {}), ("POST", {"answer_text": "2"})):
        body = {"stem": f"改过题干 {method}", **extra}
        made = client.request(method, f"/api/catalog/{first}/revise", json=body, headers=headers)
        test.assertEqual(made.status_code, 200, made.text)
        version = made.json()["question_version_id"]
        test.assertNotEqual(version, first)
        row = _row(client, version)
        test.assertIn(point, row["point_ids"])
        test.assertEqual((row["difficulty"], row["ability_key"]), ("basic", "math_computation"))
    detail = client.get(f"/api/catalog/{first}").json()
    test.assertEqual((detail["ability_key"], len(detail["abilities"])), ("math_computation", 6))


def _model(test, app, client, headers, first: str, second: str, point: str) -> None:
    seen: dict[str, object] = {}

    def reply(_channel: dict[str, object], messages: list[dict[str, str]]) -> str:
        sent = json.loads(messages[1]["content"])
        seen.update(sent)
        code = next(row["code"] for row in sent["knowledge_points"] if row["name"].startswith("相遇"))
        rows = [
            {"no": 1, "points": [code], "difficulty": "basic", "ability": "math_computation", "reason": "直接计算"},
            {"no": 2, "points": [], "difficulty": "hard", "ability": "logical_reasoning", "reason": "要推理"},
        ]
        return "```json\n" + json.dumps({"items": rows}, ensure_ascii=False) + "\n```"

    ready = {"mode": "ready", "base_url": "https://x", "model_name": "m", "api_key": "k", "timeout_sec": 5}
    ask = {"subject_id": "math", "question_version_ids": [first, second]}
    with mock.patch("backend.bootstrap.routes_tagging.choose_text_channel", return_value=ready):
        app.state.tagging_complete = reply
        body = client.post("/api/tagging/suggest", json=ask, headers=headers).json()
        test.assertEqual(body["source"], "model")
        test.assertEqual(body["items"][0]["reason"], "直接计算")
        test.assertEqual(body["items"][1]["ability_key"], "logical_reasoning")
        test.assertEqual(len(seen["questions"]), 2)
        test.assertEqual(_row(client, second)["ability_key"], "", "a suggestion must not be stored")
        app.state.tagging_complete = lambda _channel, _messages: "抱歉"
        failed = client.post("/api/tagging/suggest", json=ask, headers=headers)
        test.assertEqual((failed.status_code, failed.json()["code"]), (409, "model_output_invalid"))
        test.assertIn("手动", failed.json()["message"])


if __name__ == "__main__":
    unittest.main()
