"""M04-A knowledge maintenance. Memory and PostgreSQL share one scenario."""

from __future__ import annotations

import io
import os
import unittest
import zipfile
from unittest import mock
from urllib.parse import urlsplit

from fastapi.testclient import TestClient

from backend.bootstrap.http_app import create_app
from backend.bootstrap.synthetic import ACTOR_ADMIN_ID, ACTOR_TEACHER_ID, SYNTH_SECRET
from backend.knowledge.memory import MemoryKnowledgePoints, MemoryMethods, MemoryTagger
from backend.knowledge.memory_bank import MemoryKnowledgeBank
from backend.knowledge.models import KnowledgeCard, KnowledgeFault, KnowledgePoint


def _fault(call) -> str:
    try:
        call()
    except KnowledgeFault as exc:
        if str(exc) != exc.code:
            raise AssertionError(exc.code) from exc
        return exc.code
    raise AssertionError("expected a knowledge fault")


def _zip(files: dict[str, str]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, text in files.items():
            archive.writestr(name, text)
    return buffer.getvalue()


def _manifest(subject: str) -> str:
    return (
        '{"format":"k12-knowledge-pack","schema_version":1,"subject_id":"'
        + subject
        + '","edition":"","volume":"","source":"test"}\n'
    )


def _headers() -> str:
    return "point_id,subject_id,grade_band,name,parent_id,prerequisite_ids,chapter_name,status\n"


class _Quiet:
    def approved(self, question_version_id: str):
        return None


def exercise(test: unittest.TestCase, points, methods, tagger, bank, prefix: str) -> None:
    subject = prefix + "sub"
    other = prefix + "other"

    def point(name: str, parent: str = "", priors: tuple[str, ...] = ()) -> KnowledgePoint:
        return KnowledgePoint(prefix + name, subject, name, "", "junior", prefix + parent if parent else "", tuple(prefix + item for item in priors))

    with test.subTest("self cycle"):
        test.assertEqual(_fault(lambda: points.save(point("self", "self"))), "knowledge_cycle_detected")
    with test.subTest("dangling prerequisite stays"):
        points.save(point("open", "", ("missing",)))
        test.assertEqual(points.by_id(prefix + "open").prerequisite_ids, (prefix + "missing",))
        points.remove(prefix + "open")
    with test.subTest("missing parent"):
        test.assertEqual(_fault(lambda: points.save(point("gone", "absent"))), "not_found")
    points.save(point("a"))
    points.save(point("b", "a"))
    points.save(point("c", "b"))
    with test.subTest("two hop"):
        test.assertEqual(_fault(lambda: points.save(point("a", "b"))), "knowledge_cycle_detected")
    with test.subTest("three hop"):
        test.assertEqual(_fault(lambda: points.save(point("a", "c"))), "knowledge_cycle_detected")
    with test.subTest("self prerequisite"):
        test.assertEqual(_fault(lambda: points.save(point("loop", "", ("loop",)))), "knowledge_cycle_detected")

    tagger.force_points(prefix + "q", (prefix + "b",), "")
    with test.subTest("question reference blocks delete"):
        test.assertEqual(_fault(lambda: bank.delete_point(prefix + "b")), "referenced")
    with test.subTest("parent reference blocks delete"):
        test.assertEqual(_fault(lambda: bank.delete_point(prefix + "a")), "referenced")

    with test.subTest("teacher cannot retire"):
        test.assertEqual(_fault(lambda: bank.retire_point(prefix + "c", "teacher")), "permission_denied")
    retired = bank.retire_point(prefix + "c", "admin")
    test.assertEqual(retired.status, "retired")
    points.save(KnowledgePoint(prefix + "c", subject, "renamed", "ch", "junior", prefix + "b"))
    kept = points.by_id(prefix + "c")
    test.assertEqual(kept.status, "retired")
    test.assertEqual(kept.display_name, "renamed")

    points.save(point("keep"))
    points.save(KnowledgePoint(prefix + "stop", subject, "stop", "", "junior"))
    bank.retire_point(prefix + "stop", "admin")
    points.save(KnowledgePoint(prefix + "other", other, "other", "", "junior"))
    with test.subTest("merge refusals"):
        test.assertEqual(_fault(lambda: bank.merge_point(prefix + "keep", prefix + "keep", "admin")), "invalid")
        test.assertEqual(_fault(lambda: bank.merge_point(prefix + "keep", prefix + "absent", "admin")), "not_found")
        test.assertEqual(_fault(lambda: bank.merge_point(prefix + "keep", prefix + "stop", "admin")), "invalid")
        test.assertEqual(_fault(lambda: bank.merge_point(prefix + "keep", prefix + "other", "admin")), "subject_mismatch")
    merged = bank.merge_point(prefix + "keep", prefix + "a", "admin")
    test.assertEqual(merged.status, "retired")
    test.assertEqual(merged.merged_into_id, prefix + "a")
    test.assertEqual(tagger.points_on(prefix + "q")[0].knowledge_point_id, prefix + "b")

    impact = bank.impact(prefix + "a")
    test.assertEqual(impact["point_id"], prefix + "a")
    test.assertGreaterEqual(impact["child_point_count"], 1)
    test.assertGreaterEqual(impact["question_count"], 0)

    from backend.knowledge.models import Method

    stored = bank.create_method(Method(prefix + "m", subject, "配方法"))
    test.assertEqual(stored.status, "approved")
    bank.retire_method(prefix + "m", "admin")
    test.assertEqual(bank.list_methods(subject)[0].status, "retired")
    renamed = bank.update_method(prefix + "m", subject, "配方法二")
    test.assertEqual(renamed.status, "retired")
    test.assertEqual(renamed.display_name, "配方法二")

    from backend.knowledge.models import TextbookNode

    first = bank.create_node(TextbookNode(prefix + "l1", subject, "pep", "7a", "", "lesson", "有理数", 1), "admin")
    second = bank.create_node(TextbookNode(prefix + "l2", subject, "pep", "7a", "", "lesson", "有理数", 2), "admin")
    test.assertNotEqual(first.node_id, second.node_id)
    bank.set_lesson_points(prefix + "l1", (prefix + "a", prefix + "b"), "admin")
    bank.set_lesson_points(prefix + "l2", (prefix + "a",), "admin")
    tree = {node.node_id: ids for node, ids in bank.tree(subject, "pep", "7a")}
    test.assertEqual(tree[prefix + "l1"], (prefix + "a", prefix + "b"))
    test.assertEqual(tree[prefix + "l2"], (prefix + "a",))
    test.assertEqual(_fault(lambda: bank.delete_node(prefix + "l1", "admin")), "referenced")
    with test.subTest("node cycle"):
        bank.create_node(TextbookNode(prefix + "ch", subject, "pep", "7a", "", "chapter", "章", 0), "admin")
        test.assertEqual(
            _fault(lambda: bank.update_node(TextbookNode(prefix + "ch", subject, "pep", "7a", prefix + "ch", "chapter", "章", 0), "admin")),
            "knowledge_cycle_detected",
        )
    touched = bank.impact(prefix + "a")
    test.assertGreaterEqual(touched["textbook_lesson_count"], 2)

    sections = (("定义", "有理数包括整数和分数。"),)
    draft, first_version = bank.create_card(
        "admin",
        ACTOR_ADMIN_ID,
        KnowledgeCard(prefix + "card", "concept", subject, "有理数", "org_standard", "", (prefix + "a",), "", "approved", origin="manual"),
        sections,
    )
    test.assertEqual(draft.status, "draft")
    test.assertEqual(draft.active_version_no, 0)
    test.assertEqual(first_version.version_no, 1)
    ocr, _ocr_version = bank.create_card(
        "admin",
        ACTOR_ADMIN_ID,
        KnowledgeCard(prefix + "ocr", "formula", subject, "公式", origin="ocr", status="approved"),
        (("公式", "$a+b$"),),
    )
    test.assertEqual(ocr.status, "pending_review")
    test.assertNotEqual(ocr.status, "approved")
    teacher_card, _teacher_version = bank.create_card(
        "teacher",
        ACTOR_TEACHER_ID,
        KnowledgeCard(prefix + "mine", "method", subject, "私有", "teacher_private"),
        (("步骤", "先通分。"),),
    )
    test.assertEqual(teacher_card.owner_user_id, ACTOR_TEACHER_ID)
    test.assertEqual(teacher_card.status, "draft")
    hidden = [row.card_id for row in bank.list_cards("teacher", "teacher-other")]
    test.assertNotIn(prefix + "mine", hidden)
    test.assertEqual(_fault(lambda: bank.get_card("teacher", "teacher-other", prefix + "mine")), "permission_denied")
    test.assertEqual(_fault(lambda: bank.add_version("teacher", "teacher-other", prefix + "mine", "改", (("步骤", "不行"),))), "permission_denied")
    _card, second_version = bank.add_version("admin", ACTOR_ADMIN_ID, prefix + "card", "有理数修订", (("定义", "修订后的定义。"),))
    detail_card, versions = bank.get_card("admin", ACTOR_ADMIN_ID, prefix + "card")
    test.assertEqual(second_version.version_no, 2)
    test.assertEqual(versions[0].sections, sections)
    test.assertEqual(detail_card.active_version_no, 0)
    test.assertEqual(_fault(lambda: bank.approve_version("teacher", ACTOR_TEACHER_ID, prefix + "card", 2)), "permission_denied")
    published, approved = bank.approve_version("admin", ACTOR_ADMIN_ID, prefix + "card", 2)
    test.assertEqual(published.status, "approved")
    test.assertEqual(published.active_version_no, 2)
    test.assertEqual(approved.review_status, "approved")
    _again, versions = bank.get_card("admin", ACTOR_ADMIN_ID, prefix + "card")
    test.assertEqual(versions[0].sections, sections)
    own, _own_version = bank.approve_version("teacher", ACTOR_TEACHER_ID, prefix + "mine", 1)
    test.assertEqual(own.status, "approved")
    test.assertEqual(_fault(lambda: bank.retire_card("teacher", "teacher-other", prefix + "mine")), "permission_denied")

    cycle = _zip(
        {
            "manifest.json": _manifest(subject),
            "points.csv": _headers() + prefix + "x," + subject + ",junior,X," + prefix + "y,,,approved\n" + prefix + "y," + subject + ",junior,Y," + prefix + "x,,,approved\n",
            "methods.csv": "method_id,subject_id,display_name,status\n",
            "textbook_lessons.csv": "node_id,subject_id,edition,volume,parent_id,node_type,title,sort_order,point_ids\n",
        }
    )
    cycle_body = bank.preview_pack("admin", cycle)
    test.assertFalse(cycle_body["valid"])
    test.assertTrue(any("cycle" in item for item in cycle_body["errors"]))
    broken = _zip(
        {
            "manifest.json": _manifest(subject),
            "points.csv": _headers(),
            "methods.csv": "method_id,subject_id,display_name,status\n",
            "textbook_lessons.csv": "node_id,subject_id,edition,volume,parent_id,node_type,title,sort_order,point_ids\n",
            "cards/" + prefix + "bad.md": "---\ncard_id: " + prefix + "bad\ncard_type: concept\nsubject_id: " + subject + "\ntitle: 坏公式\nscope: org_standard\norigin: manual\nstatus: draft\npoint_ids: []\nmethod_id: \nsource_book: \nsource_page: \n---\n## 公式\n$x\n",
        }
    )
    broken_body = bank.preview_pack("admin", broken)
    test.assertFalse(broken_body["valid"])
    test.assertTrue(any("formula" in item for item in broken_body["errors"]))
    slipped = io.BytesIO()
    with zipfile.ZipFile(slipped, "w") as archive:
        archive.writestr("../evil.txt", "nope")
    slip_body = bank.preview_pack("admin", slipped.getvalue())
    test.assertFalse(slip_body["valid"])
    test.assertTrue(any("blocked" in item for item in slip_body["errors"]))
    test.assertEqual(_fault(lambda: bank.apply_pack("admin", ACTOR_ADMIN_ID, cycle, {}, False)), "pack_preview_required")

    exported = bank.export_pack("admin", subject, False)
    preview = bank.preview_pack("admin", exported)
    test.assertTrue(preview["valid"])
    test.assertEqual(preview["errors"], [])
    for name in ("points", "methods", "textbook_nodes", "cards", "question_tags"):
        bucket = preview["diff"][name]
        test.assertEqual(bucket["create"], 0, name)
        test.assertEqual(bucket["update"], 0, name)
    binding = {
        "preview_token": str(preview["preview_token"]),
        "expected_pack_sha256": str(preview["pack_sha256"]),
        "expected_knowledge_revision": str(preview["knowledge_revision"]),
        "expected_plan_digest": str(preview["plan_digest"]),
        "operation_key": prefix + "op",
    }
    test.assertEqual(_fault(lambda: bank.apply_pack("admin", ACTOR_ADMIN_ID, exported, {**binding, "preview_token": ""}, False)), "pack_preview_required")
    first = bank.apply_pack("admin", ACTOR_ADMIN_ID, exported, binding, False)
    second = bank.apply_pack("admin", ACTOR_ADMIN_ID, exported, binding, True)
    test.assertEqual(first["preview_token"], second["preview_token"])
    _same, versions = bank.get_card("admin", ACTOR_ADMIN_ID, prefix + "card")
    test.assertEqual(len(versions), 2)
    test.assertEqual(
        _fault(lambda: bank.apply_pack("admin", ACTOR_ADMIN_ID, exported, {**binding, "preview_token": "other-token"}, False)),
        "pack_preview_changed",
    )


class MemoryCoreTest(unittest.TestCase):
    def test_memory_matches_the_contract(self) -> None:
        points = MemoryKnowledgePoints()
        methods = MemoryMethods()
        tagger = MemoryTagger(points, methods, _Quiet())
        bank = MemoryKnowledgeBank(points, methods, tagger)
        exercise(self, points, methods, tagger, bank, "m4")


class PgCoreTest(unittest.TestCase):
    def setUp(self) -> None:
        dsn = os.environ.get("K12_PG_DSN", "").strip()
        if not dsn:
            self.skipTest("K12_PG_DSN is not set")
        name = urlsplit(dsn).path.strip("/").split("/")[-1]
        if name in {"k12", "k12_trial"} and os.environ.get("GITHUB_ACTIONS", "") == "":
            self.fail("refusing a local database")
        from psycopg_pool import ConnectionPool

        from backend.knowledge.pg import PgKnowledgePoints, PgMethods, PgQuestionTagger
        from backend.knowledge.pg_bank import PgKnowledgeBank

        self.pool = ConnectionPool(dsn, min_size=1, max_size=1, open=True)
        self.points = PgKnowledgePoints(self.pool)
        self.methods = PgMethods(self.pool)
        self.tagger = PgQuestionTagger(self.pool, self.points, self.methods, _Quiet())
        self.bank = PgKnowledgeBank(self.pool, self.points, self.methods, self.tagger)

    def tearDown(self) -> None:
        pool = getattr(self, "pool", None)
        if pool is not None:
            pool.close()

    def test_postgres_matches_the_contract(self) -> None:
        exercise(self, self.points, self.methods, self.tagger, self.bank, "p4")


class HttpCoreTest(unittest.TestCase):
    def setUp(self) -> None:
        self._dsn = mock.patch.dict(os.environ, {"K12_PG_DSN": ""}, clear=False)
        self._dsn.start()
        self.addCleanup(self._dsn.stop)

    def test_http_status_and_round_trip(self) -> None:
        app = create_app(seed=True)
        with TestClient(app) as admin, TestClient(app) as teacher:
            admin_token = _login(admin, ACTOR_ADMIN_ID)
            teacher_token = _login(teacher, ACTOR_TEACHER_ID)
            created = admin.post(
                "/api/knowledge/points",
                json={"point_id": "http-self", "subject_id": "m04http", "name": "自环", "parent_id": "http-self"},
                headers={"X-K12-CSRF": admin_token},
            )
            self.assertEqual(created.status_code, 409)
            self.assertEqual(created.json()["code"], "knowledge_cycle_detected")
            parent = admin.post(
                "/api/knowledge/points",
                json={"point_id": "http-parent", "subject_id": "m04http", "name": "上级"},
                headers={"X-K12-CSRF": admin_token},
            )
            self.assertEqual(parent.status_code, 200)
            self.assertEqual(parent.json()["status"], "approved")
            self.assertEqual(parent.json()["current_version"], 1)
            self.assertEqual(parent.json()["merged_into_id"], "")
            child = admin.post(
                "/api/knowledge/points",
                json={"point_id": "http-child", "subject_id": "m04http", "name": "下级", "parent_id": "http-parent"},
                headers={"X-K12-CSRF": admin_token},
            )
            self.assertEqual(child.status_code, 200)
            blocked = admin.delete("/api/knowledge/points/http-parent", headers={"X-K12-CSRF": admin_token})
            self.assertEqual(blocked.status_code, 409)
            self.assertEqual(blocked.json()["code"], "referenced")
            refused = teacher.post("/api/knowledge/points/http-child/retire", headers={"X-K12-CSRF": teacher_token})
            self.assertEqual(refused.status_code, 403)
            retired = admin.post("/api/knowledge/points/http-child/retire", headers={"X-K12-CSRF": admin_token})
            self.assertEqual(retired.status_code, 200)
            self.assertEqual(retired.json()["status"], "retired")
            private = teacher.post(
                "/api/knowledge/cards",
                json={
                    "card_id": "http-private",
                    "card_type": "concept",
                    "subject_id": "m04http",
                    "title": "教师私有",
                    "scope": "teacher_private",
                    "owner_user_id": "admin-synth",
                    "origin": "manual",
                    "status": "approved",
                    "sections": [{"heading": "定义", "body": "只属于这位老师。"}],
                },
                headers={"X-K12-CSRF": teacher_token},
            )
            self.assertEqual(private.status_code, 200, private.text)
            self.assertEqual(private.json()["card"]["owner_user_id"], ACTOR_TEACHER_ID)
            self.assertEqual(private.json()["card"]["status"], "draft")
            leaked = admin.get("/api/knowledge/cards/http-private")
            self.assertEqual(leaked.status_code, 403)
            ocr = admin.post(
                "/api/knowledge/cards",
                json={
                    "card_id": "http-ocr",
                    "card_type": "formula",
                    "subject_id": "m04http",
                    "title": "识别稿",
                    "origin": "ai_draft",
                    "status": "approved",
                    "sections": [{"heading": "公式", "body": "$a$"}],
                },
                headers={"X-K12-CSRF": admin_token},
            )
            self.assertEqual(ocr.status_code, 200, ocr.text)
            self.assertEqual(ocr.json()["card"]["status"], "pending_review")
            exported = admin.get("/api/admin/knowledge/pack/export?subject_id=m04http")
            self.assertEqual(exported.status_code, 200)
            self.assertEqual(exported.headers["content-type"], "application/zip")
            preview = admin.post(
                "/api/admin/knowledge/pack/import?dry_run=1",
                files={"file": ("knowledge-m04http.zip", exported.content, "application/zip")},
                headers={"X-K12-CSRF": admin_token},
            )
            self.assertEqual(preview.status_code, 200, preview.text)
            body = preview.json()
            self.assertTrue(body["valid"])
            self.assertEqual(body["errors"], [])
            for name in ("points", "methods", "textbook_nodes", "cards", "question_tags"):
                self.assertEqual(body["diff"][name]["create"], 0)
                self.assertEqual(body["diff"][name]["update"], 0)
            missing = admin.post(
                "/api/admin/knowledge/pack/import?dry_run=0",
                files={"file": ("knowledge-m04http.zip", exported.content, "application/zip")},
                headers={"X-K12-CSRF": admin_token},
            )
            self.assertEqual(missing.status_code, 409)
            self.assertEqual(missing.json()["code"], "pack_preview_required")


def _login(client: TestClient, username: str) -> str:
    response = client.post("/api/login", json={"username": username, "secret": SYNTH_SECRET})
    if response.status_code != 200:
        raise AssertionError(response.text)
    return str(response.json()["csrf_token"])
