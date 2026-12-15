"""M05-B personalized preview and per-student batch issue."""

from __future__ import annotations

import os
import unittest
import uuid
from dataclasses import replace
from datetime import datetime, timezone
from unittest import mock
from urllib.parse import urlsplit

from fastapi.testclient import TestClient

from backend.bootstrap.synthetic import ACTOR_TEACHER_ID, SYNTH_SECRET
from backend.identity.application.run import execute
from backend.identity.domain.records import Grant, Student
from backend.kernel.result import Err, Ok
from backend.knowledge.models import KnowledgePoint, Method, QuestionKnowledge

_NO_EVIDENCE = "暂无已确认作答证据，按通用均衡候选推荐"
_WEAK = "针对薄弱知识点：绝对值"
_CLASS = "班级共性薄弱知识点：绝对值"
_GENERAL = "同类已核准新题不足，按通用均衡候选补齐"


class M05BPersonalizedComposeTest(unittest.TestCase):
    def test_three_modes_are_read_only_and_keep_reasons(self) -> None:
        app = _app()
        with TestClient(app) as client:
            _modes(self, app, client)

    def test_gaps_locks_and_unauthorized_student_write_nothing(self) -> None:
        app = _app()
        with TestClient(app) as client:
            _gaps_and_locks(self, app, client)

    def test_varied_batch_recovers_and_legacy_batch_stays(self) -> None:
        app = _app()
        with TestClient(app) as client:
            _varied(self, app, client)


class M05BPersonalizedComposePgTest(unittest.TestCase):
    def setUp(self) -> None:
        dsn = os.environ.get("K12_PG_DSN", "").strip()
        if not dsn:
            self.skipTest("K12_PG_DSN is not set")
        name = urlsplit(dsn).path.strip("/").split("/")[-1]
        if name in {"k12", "k12_trial"} and os.environ.get("GITHUB_ACTIONS", "") == "":
            self.fail("refusing a local database")

    def test_postgres_preview_issue_and_recovery(self) -> None:
        app = _pg_app()
        with TestClient(app) as client:
            _modes(self, app, client)
            _gaps_and_locks(self, app, client)
            _varied(self, app, client)


def _modes(test: unittest.TestCase, app: object, client: TestClient) -> None:
    token = _login(client)
    world = _world(app, client, token)
    points = [world["point_abs"], world["point_other"]]
    students = [world["student_a"], world["student_b"], world["student_c"]]
    before = _counts(app)
    shared = _preview(client, token, _body(world, "shared", 3, students, point_ids=points))
    test.assertEqual(shared.status_code, 200, shared.text)
    test.assertEqual(_counts(app), before)
    shared_body = shared.json()
    test.assertEqual(shared_body["common_count"], 3)
    test.assertEqual(shared_body["summary"]["untagged_candidate_count"], 0)
    test.assertEqual(shared_body["summary"]["untagged_hint"], "")
    test.assertEqual({row["id"] for row in shared_body["candidate_pool"]}, set(world["legal"]))
    same = _ids(shared_body["drafts"][0])
    test.assertEqual(same, [world["abs"], world["abs2"], world["abs3"]])
    for draft in shared_body["drafts"]:
        test.assertEqual(_ids(draft), same)
        test.assertEqual(draft["common_count"], 3)
        test.assertEqual(draft["personalized_count"], 0)
        test.assertEqual(draft["gaps"], [])
        test.assertEqual(len(_ids(draft)), len(set(_ids(draft))))
        test.assertTrue(all(item["slot_kind"] == "common" for item in draft["items"]))
        test.assertTrue(all(item["reason"] == _CLASS for item in draft["items"]))
    personal = _preview(client, token, _body(world, "personalized", 3, students, point_ids=points))
    test.assertEqual(personal.status_code, 200, personal.text)
    test.assertEqual(_counts(app), before)
    personal_body = personal.json()
    test.assertEqual(personal_body["common_count"], 0)
    by_student = {row["student_id"]: row for row in personal_body["drafts"]}
    test.assertEqual(_ids(by_student[world["student_a"]]), [world["abs"], world["abs2"], world["abs3"]])
    test.assertTrue(all(item["reason"] == _WEAK for item in by_student[world["student_a"]]["items"]))
    test.assertNotIn(world["source"], _ids(by_student[world["student_a"]]))
    for student_id in (world["student_b"], world["student_c"]):
        test.assertEqual(_ids(by_student[student_id]), [world["gen1"], world["gen2"], world["abs"]])
        test.assertTrue(all(item["reason"] == _NO_EVIDENCE for item in by_student[student_id]["items"]))
    mixed = _preview(client, token, _body(world, "mixed", 3, students, point_ids=points, common_count=1))
    test.assertEqual(mixed.status_code, 200, mixed.text)
    test.assertEqual(_counts(app), before)
    mixed_body = mixed.json()
    test.assertEqual(mixed_body["common_count"], 1)
    mixed_students = {row["student_id"]: row for row in mixed_body["drafts"]}
    test.assertEqual(_ids(mixed_students[world["student_a"]]), [world["abs"], world["abs2"], world["abs3"]])
    test.assertEqual(mixed_students[world["student_a"]]["items"][0]["reason"], _CLASS)
    test.assertTrue(all(item["reason"] == _WEAK for item in mixed_students[world["student_a"]]["items"][1:]))
    for student_id in (world["student_b"], world["student_c"]):
        test.assertEqual(_ids(mixed_students[student_id]), [world["abs"], world["gen1"], world["gen2"]])
        test.assertTrue(all(item["reason"] == _NO_EVIDENCE for item in mixed_students[student_id]["items"][1:]))
    test.assertNotEqual(_ids(mixed_students[world["student_a"]]), _ids(mixed_students[world["student_b"]]))
    ratio = _preview(client, token, _body(world, "mixed", 5, students, point_ids=points, common_ratio=0.5))
    test.assertEqual(ratio.status_code, 200, ratio.text)
    test.assertEqual(ratio.json()["common_count"], 3)
    ratio_a = next(row for row in ratio.json()["drafts"] if row["student_id"] == world["student_a"])
    test.assertEqual(ratio_a["common_count"], 3)
    test.assertEqual(ratio_a["personalized_count"], 2)
    test.assertEqual(ratio_a["gaps"], [])
    test.assertTrue(all(item["reason"] == _GENERAL for item in ratio_a["items"] if item["slot_kind"] == "personalized"))
    both = _preview(
        client,
        token,
        _body(world, "mixed", 5, students, point_ids=points, common_count=1, common_ratio=0.9),
    )
    test.assertEqual(both.status_code, 200, both.text)
    test.assertEqual(both.json()["common_count"], 1)
    missing = _preview(client, token, _body(world, "mixed", 3, students, point_ids=points))
    test.assertEqual(missing.status_code, 400, missing.text)
    test.assertEqual(missing.json()["code"], "validation_failed")
    open_pool = _preview(client, token, _body(world, "shared", 1, [world["student_b"]]))
    test.assertEqual(open_pool.status_code, 200, open_pool.text)
    pool_ids = {row["id"] for row in open_pool.json()["candidate_pool"]}
    test.assertIn(world["untagged"], pool_ids)
    test.assertNotIn(world["half"], pool_ids)
    test.assertNotIn(world["retired"], pool_ids)
    test.assertNotIn(world["other"], pool_ids)
    test.assertGreaterEqual(open_pool.json()["summary"]["untagged_candidate_count"], 1)
    test.assertIn("没有知识点或方法标注", open_pool.json()["summary"]["untagged_hint"])
    test.assertEqual(_counts(app), before)


def _gaps_and_locks(test: unittest.TestCase, app: object, client: TestClient) -> None:
    token = _login(client)
    world = _world(app, client, token)
    students = [world["student_a"], world["student_b"]]
    before = _counts(app)
    short = _preview(
        client,
        token,
        _body(world, "mixed", 3, students, point_ids=[world["point_gap"]], common_count=2),
    )
    test.assertEqual(short.status_code, 200, short.text)
    test.assertEqual(_counts(app), before)
    draft = short.json()["drafts"][0]
    test.assertEqual(_ids(draft), [world["gap_only"]])
    test.assertEqual(draft["actual_total"], 1)
    test.assertEqual(
        draft["gaps"],
        [
            {"slot_kind": "common", "missing_count": 1, "reason": "共同题的已核准候选不足"},
            {"slot_kind": "personalized", "missing_count": 1, "reason": "该生个性题的已核准候选不足"},
        ],
    )
    test.assertNotIn(world["gap_half"], {row["id"] for row in short.json()["candidate_pool"]})
    test.assertNotIn(world["gap_retired"], {row["id"] for row in short.json()["candidate_pool"]})
    locked_body = _body(world, "mixed", 3, students, point_ids=[world["point_abs"], world["point_other"]], common_count=1)
    locked_body["locked_common_ids"] = [world["gen1"]]
    locked_body["locked_student_items"] = {world["student_a"]: [world["source"]]}
    locked = _preview(client, token, locked_body)
    test.assertEqual(locked.status_code, 200, locked.text)
    again = _preview(client, token, locked_body)
    test.assertEqual(again.status_code, 200, again.text)
    for payload in (locked.json(), again.json()):
        student_a = next(row for row in payload["drafts"] if row["student_id"] == world["student_a"])
        test.assertEqual(student_a["items"][0]["question_version_id"], world["gen1"])
        test.assertTrue(student_a["items"][0]["locked"])
        test.assertEqual(student_a["items"][0]["reason"], "教师锁定的共同题")
        owned = next(item for item in student_a["items"] if item["question_version_id"] == world["source"])
        test.assertTrue(owned["locked"])
        test.assertEqual(owned["slot_kind"], "personalized")
    refused = dict(locked_body)
    refused["locked_common_ids"] = [world["half"]]
    denied = _preview(client, token, refused)
    test.assertEqual(denied.status_code, 409, denied.text)
    test.assertEqual(denied.json()["code"], "not_approved")
    personal_lock = _body(world, "personalized", 1, [world["student_a"]], point_ids=[world["point_abs"]])
    personal_lock["locked_common_ids"] = [world["abs"]]
    blocked = _preview(client, token, personal_lock)
    test.assertEqual(blocked.status_code, 400, blocked.text)
    overflow = _body(world, "personalized", 1, [world["student_a"]], point_ids=[world["point_abs"]])
    overflow["locked_student_items"] = {world["student_a"]: [world["abs"], world["abs2"]]}
    too_many = _preview(client, token, overflow)
    test.assertEqual(too_many.status_code, 400, too_many.text)
    test.assertIn("个性题", too_many.json()["message"])
    stranger = world["stranger"]
    hidden = _preview(client, token, _body(world, "shared", 1, [world["student_a"], stranger], point_ids=[world["point_abs"]]))
    test.assertEqual(hidden.status_code, 403, hidden.text)
    test.assertEqual(hidden.json()["code"], "unauthorized")
    test.assertNotIn(stranger, hidden.text)
    test.assertEqual(_counts(app), before)
    issue = _issue(client, token, _varied_body(world, "op-deny-" + world["suffix"], [world["student_a"], stranger], {
        world["student_a"]: [world["abs"]],
        stranger: [world["abs"]],
    }))
    test.assertEqual(issue.status_code, 403, issue.text)
    test.assertEqual(issue.json()["code"], "unauthorized")
    test.assertNotIn(stranger, issue.text)
    test.assertEqual(_counts(app), before)


def _varied(test: unittest.TestCase, app: object, client: TestClient) -> None:
    token = _login(client)
    world = _world(app, client, token)
    students = [world["student_a"], world["student_b"], world["student_c"]]
    points = [world["point_abs"], world["point_other"]]
    preview = _preview(client, token, _body(world, "mixed", 3, students, point_ids=points, common_count=1))
    test.assertEqual(preview.status_code, 200, preview.text)
    lists = {row["student_id"]: _ids(row) for row in preview.json()["drafts"]}
    before = _counts(app)
    key = "op-m05b-" + world["suffix"]
    issued = _issue(client, token, _varied_body(world, key, students, lists))
    test.assertEqual(issued.status_code, 200, issued.text)
    test.assertEqual(issued.json()["succeeded_count"], 3)
    test.assertEqual(issued.json()["status"], "completed")
    papers = {row["student_id"]: str(row["paper_id"]) for row in issued.json()["results"]}
    frozen = {student_id: _frozen(app, paper_id) for student_id, paper_id in papers.items()}
    test.assertEqual(frozen[world["student_a"]], lists[world["student_a"]])
    test.assertEqual(frozen[world["student_b"]], lists[world["student_b"]])
    test.assertNotEqual(frozen[world["student_a"]], frozen[world["student_b"]])
    batch_ids = set()
    for student_id, paper_id in papers.items():
        paper = app.state.loop.practice.get_paper(paper_id)  # type: ignore[attr-defined]
        test.assertEqual(paper.printed_external_id, world["external"][student_id])
        test.assertEqual(paper.class_name_snapshot, "c-m05b")
        test.assertTrue(paper.term_key)
        batch_ids.add(paper.batch_id)
    test.assertEqual(len(batch_ids), 1)
    bundled = client.post(
        "/api/practice/papers/print-bundle",
        json={"paper_ids": list(papers.values())},
        headers=_csrf(token),
    )
    test.assertEqual(bundled.status_code, 200, bundled.text[:120])
    test.assertTrue(bundled.content.startswith(b"%PDF"))
    legacy_key = "op-legacy-" + world["suffix"]
    legacy = _issue(client, token, {
        "student_ids": [world["student_a"], world["student_b"]],
        "subject_id": "math",
        "review_version_id": "rev-1",
        "template_id": "builtin-default",
        "operation_key": legacy_key,
        "items": [{"question_version_id": world["abs"]}, {"question_version_id": world["abs2"]}],
    })
    test.assertEqual(legacy.status_code, 200, legacy.text)
    legacy_papers = [str(row["paper_id"]) for row in legacy.json()["results"]]
    test.assertEqual(_frozen(app, legacy_papers[0]), [world["abs"], world["abs2"]])
    test.assertEqual(_frozen(app, legacy_papers[1]), [world["abs"], world["abs2"]])
    duplicate = _issue(client, token, _varied_body(world, "op-dup-" + world["suffix"], [world["student_a"]], {
        world["student_a"]: [world["abs"], world["abs"]],
    }))
    test.assertEqual(duplicate.status_code, 400, duplicate.text)
    test.assertIn("重复", duplicate.json()["message"])
    fault_key = "op-fault-" + world["suffix"]
    fault_lists = {
        world["student_a"]: [world["abs"]],
        world["student_b"]: [world["gen1"]],
    }
    fault_students = [world["student_a"], world["student_b"]]
    armed = _counts(app)
    _arm_second(app, world["student_b"])
    fault_body = _varied_body(world, fault_key, fault_students, fault_lists)
    first = _issue(client, token, fault_body)
    test.assertEqual(first.status_code, 200, first.text)
    first_rows = {row["student_id"]: row for row in first.json()["results"]}
    test.assertEqual(first_rows[world["student_a"]]["status"], "succeeded")
    test.assertEqual(first_rows[world["student_b"]]["status"], "failed")
    test.assertEqual(_counts(app)[0], armed[0] + 1)
    second = _issue(client, token, fault_body)
    test.assertEqual(second.status_code, 200, second.text)
    test.assertEqual(second.json()["succeeded_count"], 2)
    test.assertEqual(_counts(app)[0], armed[0] + 2)
    second_rows = {row["student_id"]: row for row in second.json()["results"]}
    test.assertEqual(_frozen(app, str(second_rows[world["student_a"]]["paper_id"])), fault_lists[world["student_a"]])
    test.assertEqual(_frozen(app, str(second_rows[world["student_b"]]["paper_id"])), fault_lists[world["student_b"]])
    test.assertEqual(first_rows[world["student_a"]]["paper_id"], second_rows[world["student_a"]]["paper_id"])
    looked = client.get("/api/practice/papers/batch/" + fault_key, headers=_csrf(token))
    test.assertEqual(looked.status_code, 200, looked.text)
    test.assertEqual(looked.json()["succeeded_count"], 2)
    changed = _varied_body(world, fault_key, fault_students, {
        world["student_a"]: [world["abs2"]],
        world["student_b"]: fault_lists[world["student_b"]],
    })
    conflict = _issue(client, token, changed)
    test.assertEqual(conflict.status_code, 409, conflict.text)
    test.assertEqual(conflict.json()["code"], "batch_intent_conflict")
    test.assertEqual(_counts(app)[0], armed[0] + 2)


def _world(app: object, client: TestClient, token: str) -> dict[str, object]:
    suffix = uuid.uuid4().hex[:10]
    base = "m05b" + suffix
    ids = {
        "gen1": "q-" + base + "-a",
        "gen2": "q-" + base + "-b",
        "abs": "q-" + base + "-c",
        "abs2": "q-" + base + "-d",
        "abs3": "q-" + base + "-e",
        "source": "q-" + base + "-f",
        "untagged": "q-" + base + "-u",
        "half": "q-" + base + "-h",
        "retired": "q-" + base + "-r",
        "other": "q-" + base + "-o",
        "gap_only": "q-" + base + "-g",
        "gap_half": "q-" + base + "-gh",
        "gap_retired": "q-" + base + "-gr",
    }
    for key, question_id in ids.items():
        _clone(app, question_id, "a-" + question_id[2:], "stem-" + key)
    other = app.state.loop.approvals.read_snapshot(ids["other"])  # type: ignore[attr-defined]
    app.state.loop.approvals.put(replace(other, subject_id="phys"))  # type: ignore[attr-defined]
    for question_id in ids.values():
        published = client.post("/api/catalog/" + question_id + "/publish", json={}, headers=_csrf(token))
        if published.status_code != 200:
            raise AssertionError(published.text)
        app.state.loop.approvals.set_difficulty(question_id, "medium")  # type: ignore[attr-defined]
    point_abs = "kp-" + base + "-abs"
    point_other = "kp-" + base + "-oth"
    point_gap = "kp-" + base + "-gap"
    method_id = "md-" + base
    points = app.state.loop.knowledge_points  # type: ignore[attr-defined]
    points.insert(KnowledgePoint(point_abs, "math", "绝对值", "章"))
    points.insert(KnowledgePoint(point_other, "math", "方程", "章"))
    points.insert(KnowledgePoint(point_gap, "math", "缺口", "章"))
    app.state.loop.knowledge_bank._methods.insert(Method(method_id, "math", "分类讨论"))  # type: ignore[attr-defined]
    tagger = app.state.loop.knowledge_tagger  # type: ignore[attr-defined]
    for question_id in (ids["source"], ids["abs"], ids["abs2"], ids["abs3"], ids["half"], ids["retired"]):
        tagger.tag_point(QuestionKnowledge(question_id, point_abs, "primary"))
    for question_id in (ids["gen1"], ids["gen2"]):
        tagger.tag_point(QuestionKnowledge(question_id, point_other, "primary"))
    tagger.tag_point(QuestionKnowledge(ids["gap_only"], point_gap, "primary"))
    tagger.tag_point(QuestionKnowledge(ids["gap_half"], point_gap, "primary"))
    tagger.tag_point(QuestionKnowledge(ids["gap_retired"], point_gap, "primary"))
    del method_id
    half = app.state.loop.approvals.read_snapshot(ids["half"])  # type: ignore[attr-defined]
    app.state.loop.approvals.put(replace(half, answer_approved=False))  # type: ignore[attr-defined]
    gap_half = app.state.loop.approvals.read_snapshot(ids["gap_half"])  # type: ignore[attr-defined]
    app.state.loop.approvals.put(replace(gap_half, answer_approved=False))  # type: ignore[attr-defined]
    for question_id in (ids["retired"], ids["gap_retired"]):
        retired = client.post("/api/catalog/" + question_id + "/retire", headers=_csrf(token))
        if retired.status_code != 200:
            raise AssertionError(retired.text)
    student_a = "stu-" + base + "-a"
    student_b = "stu-" + base + "-b"
    student_c = "stu-" + base + "-c"
    stranger = "stu-" + base + "-z"
    external = {}
    for student_id, mark in ((student_a, "a"), (student_b, "b"), (student_c, "c")):
        external[student_id] = "e" + base + mark
        _plant(app, student_id, external[student_id])
    for student_id in (student_a, student_c):
        opened = client.post(
            "/api/practice/papers",
            json={
                "student_id": student_id,
                "subject_id": "math",
                "question_version_id": ids["source"],
                "review_version_id": "rev-1",
            },
            headers=_csrf(token),
        )
        if opened.status_code != 200:
            raise AssertionError(opened.text)
        paper_id = str(opened.json()["paper_id"])
        decided = _decide(client, token, paper_id, {"action": "manual", "verdict": "incorrect"})
        if decided.status_code != 200:
            raise AssertionError(decided.text)
        if student_id == student_c:
            ids["paused_paper"] = paper_id
    for student_id in (student_a, student_c):
        listed = client.get("/api/practice/mistakes", params={"student_id": student_id, "subject_id": "math"})
        if listed.status_code != 200:
            raise AssertionError(listed.text)
    app.state.loop.decisions.locked_paper(  # type: ignore[attr-defined]
        str(ids["paused_paper"]),
        lambda view: view.mark(str(ids["paused_paper"]), (1,), "photo_replaced", "2026-12-16T01:00:00Z"),
    )
    return {
        "suffix": suffix,
        "student_a": student_a,
        "student_b": student_b,
        "student_c": student_c,
        "stranger": stranger,
        "external": external,
        "point_abs": point_abs,
        "point_other": point_other,
        "point_gap": point_gap,
        "legal": [ids["gen1"], ids["gen2"], ids["abs"], ids["abs2"], ids["abs3"], ids["source"]],
        **ids,
    }


def _body(
    world: dict[str, object],
    mode: str,
    total: int,
    students: list[str],
    point_ids: list[str] | None = None,
    common_count: int | None = None,
    common_ratio: float | None = None,
) -> dict[str, object]:
    return {
        "student_ids": students,
        "subject_id": "math",
        "mode": mode,
        "total_per_student": total,
        "common_count": common_count,
        "common_ratio": common_ratio,
        "point_ids": point_ids or [],
    }


def _varied_body(world: dict[str, object], key: str, students: list[str], lists: dict[str, list[str]]) -> dict[str, object]:
    del world
    return {
        "student_ids": students,
        "subject_id": "math",
        "review_version_id": "rev-1",
        "template_id": "builtin-default",
        "operation_key": key,
        "student_items": [
            {"student_id": student_id, "items": [{"question_version_id": question_id} for question_id in lists[student_id]]}
            for student_id in students
        ],
    }


def _preview(client: TestClient, token: str, body: dict[str, object]) -> object:
    return client.post("/api/practice/papers/personalized-preview", json=body, headers=_csrf(token))


def _issue(client: TestClient, token: str, body: dict[str, object]) -> object:
    return client.post("/api/practice/papers/batch", json=body, headers=_csrf(token))


def _ids(draft: dict[str, object]) -> list[str]:
    return [str(item["question_version_id"]) for item in draft["items"]]  # type: ignore[index]


def _frozen(app: object, paper_id: str) -> list[str]:
    rows = app.state.loop.items.items_of(paper_id)  # type: ignore[attr-defined]
    if rows:
        return [str(item.question_version_id) for item in rows]
    paper = app.state.loop.practice.get_paper(paper_id)  # type: ignore[attr-defined]
    return [] if paper is None else [str(paper.question_version_id)]


def _counts(app: object) -> tuple[int, int, int]:
    loop = app.state.loop  # type: ignore[attr-defined]
    papers = int(loop.practice.paper_count())
    item_rows = getattr(loop.items, "_rows", None)
    if item_rows is not None:
        item_count = len(item_rows)
    else:
        item_count = _sql_count(loop.items._pool, "SELECT count(*) FROM practice_item")
    headers = getattr(loop.issue_batches, "headers", None)
    if headers is not None:
        batch_count = len(headers)
    else:
        batch_count = _sql_count(loop.issue_batches._pool, "SELECT count(*) FROM paper_issue_batch")
    return papers, item_count, batch_count


def _sql_count(pool: object, sql: str) -> int:
    with pool.connection() as conn:  # type: ignore[attr-defined]
        with conn.transaction():
            row = conn.execute(sql).fetchone()
    return int(row[0])


def _arm_second(app: object, student_id: str) -> None:
    practice = app.state.loop.practice  # type: ignore[attr-defined]
    original = practice.place_issued
    state = {"armed": True}

    def place_issued(paper: object, answer: object) -> None:
        if state["armed"] and str(getattr(paper, "student_id", "")) == student_id:
            state["armed"] = False
            raise RuntimeError("disk")
        original(paper, answer)

    practice.place_issued = place_issued  # type: ignore[method-assign]


def _clone(app: object, question_id: str, answer_id: str, stem: str) -> None:
    current = app.state.loop.approvals.read_snapshot("q-v1")  # type: ignore[attr-defined]
    app.state.loop.approvals.put(  # type: ignore[attr-defined]
        replace(
            current,
            question_version_id=question_id,
            answer_version_id=answer_id,
            stem=stem,
            type="fill_blank",
            structure="blank",
            question_approved=False,
            answer_approved=False,
            retired=False,
        )
    )


def _plant(app: object, student_id: str, external_id: str) -> None:
    now = datetime.now(timezone.utc)

    def work(db: object) -> Ok[bool]:
        db.students.insert(  # type: ignore[attr-defined]
            Student(
                student_id=student_id,
                external_id=external_id,
                name="n-m05b",
                grade="g7",
                subject_id="math",
                status="active",
                created_by=ACTOR_TEACHER_ID,
                created_at=now,
                updated_at=now,
                class_name="c-m05b",
            )
        )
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

    result = execute(app.state.opener, work, app.state.deps.logger, "m05b-plant")  # type: ignore[attr-defined]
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


def _login(client: TestClient) -> str:
    response = client.post("/api/login", json={"username": ACTOR_TEACHER_ID, "secret": SYNTH_SECRET})
    if response.status_code != 200:
        raise AssertionError(response.status_code)
    return str(response.json()["csrf_token"])


def _csrf(token: str) -> dict[str, str]:
    return {"X-K12-CSRF": token}


def _decide(client: TestClient, token: str, paper_id: str, body: dict[str, str]) -> object:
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
    return client.put(
        "/api/practice/papers/" + paper_id + "/items/1/decision",
        json=body,
        headers=_csrf(token),
    )
