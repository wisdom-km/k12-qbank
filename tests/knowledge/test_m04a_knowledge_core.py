"""M04-A knowledge maintenance. Memory and PostgreSQL share one scenario."""

from __future__ import annotations

import io
import os
import unittest
import zipfile
from dataclasses import replace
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


def _manifest(subject: str, edition: str = "", volume: str = "") -> str:
    return (
        '{"format":"k12-knowledge-pack","schema_version":1,"subject_id":"'
        + subject
        + '","edition":"'
        + edition
        + '","volume":"'
        + volume
        + '","source":"test"}\n'
    )


def _headers() -> str:
    return "point_id,subject_id,grade_band,name,parent_id,prerequisite_ids,chapter_name,status\n"


def _binding(preview: dict, operation_key: str) -> dict[str, str]:
    return {
        "preview_token": str(preview["preview_token"]),
        "expected_pack_sha256": str(preview["pack_sha256"]),
        "expected_knowledge_revision": str(preview["knowledge_revision"]),
        "expected_plan_digest": str(preview["plan_digest"]),
        "operation_key": operation_key,
    }


def _card_file(
    card_id: str,
    subject: str,
    title: str,
    origin: str,
    status: str,
    body: str,
    scope: str = "org_standard",
) -> str:
    return (
        "---\n"
        "card_id: " + card_id + "\n"
        "card_type: concept\n"
        "subject_id: " + subject + "\n"
        "title: " + title + "\n"
        "scope: " + scope + "\n"
        "origin: " + origin + "\n"
        "status: " + status + "\n"
        "point_ids: []\n"
        "method_id: \n"
        "source_book: \n"
        "source_page: \n"
        "---\n## 正文\n"
        + body
        + "\n"
    )


def _import_fresh(test: unittest.TestCase, points, methods, bank, prefix: str) -> None:
    subject = prefix + "new"
    parent = prefix + "np"
    child = prefix + "nc"
    method_id = prefix + "nm"
    chapter = prefix + "nch"
    lesson = prefix + "nls"
    manual = prefix + "nman"
    ocr = prefix + "nocr"
    raw = _zip(
        {
            "manifest.json": _manifest(subject, "pep", "7a"),
            "points.csv": (
                _headers()
                + parent + "," + subject + ",junior,Parent,,,,approved\n"
                + child + "," + subject + ",junior,Child," + parent + "," + parent + ",,approved\n"
            ),
            "methods.csv": "method_id,subject_id,display_name,status\n" + method_id + "," + subject + ",新方法,approved\n",
            "textbook_lessons.csv": (
                "node_id,subject_id,edition,volume,parent_id,node_type,title,sort_order,point_ids\n"
                + chapter + "," + subject + ",pep,7a,,chapter,章,0,\n"
                + lesson + "," + subject + ",pep,7a," + chapter + ",lesson,课时,1," + parent + "\n"
            ),
            "cards/" + manual + ".md": _card_file(manual, subject, "手写", "manual", "approved", "手写正文。"),
            "cards/" + ocr + ".md": _card_file(ocr, subject, "识别", "ocr", "approved", "识别正文。"),
        }
    )
    preview = bank.preview_pack("admin", raw)
    test.assertTrue(preview["valid"], preview["errors"])
    test.assertGreater(preview["diff"]["points"]["create"], 0)
    binding = _binding(preview, prefix + "new-op")
    applied = bank.apply_pack("admin", ACTOR_ADMIN_ID, raw, binding, True)
    test.assertEqual(applied["publish"], 1)
    stored_child = points.by_id(child)
    test.assertEqual(points.by_id(parent).status, "approved")
    test.assertEqual(stored_child.parent_id, parent)
    test.assertEqual(stored_child.prerequisite_ids, (parent,))
    test.assertEqual(methods.by_id(method_id).status, "approved")
    tree = {node.node_id: ids for node, ids in bank.tree(subject, "pep", "7a")}
    test.assertEqual(tree[lesson], (parent,))
    manual_card, _manual_versions = bank.get_card("admin", ACTOR_ADMIN_ID, manual)
    ocr_card, _ocr_versions = bank.get_card("admin", ACTOR_ADMIN_ID, ocr)
    test.assertEqual(manual_card.status, "approved")
    test.assertGreater(manual_card.active_version_no, 0)
    test.assertEqual(ocr_card.origin, "ocr")
    test.assertEqual(ocr_card.status, "pending_review")
    test.assertEqual(ocr_card.active_version_no, 0)
    test.assertEqual(_fault(lambda: bank.apply_pack("admin", ACTOR_ADMIN_ID, raw, binding, False)), "pack_preview_changed")
    test.assertEqual(bank.get_card("admin", ACTOR_ADMIN_ID, ocr)[0].status, "pending_review")


def _rollback_pack(test: unittest.TestCase, points, bank, prefix: str) -> None:
    subject = prefix + "roll"
    point_id = prefix + "rollp"
    raw = _zip(
        {
            "manifest.json": _manifest(subject),
            "points.csv": _headers() + point_id + "," + subject + ",junior,Roll,,,,approved\n",
            "methods.csv": "method_id,subject_id,display_name,status\n",
            "textbook_lessons.csv": "node_id,subject_id,edition,volume,parent_id,node_type,title,sort_order,point_ids\n",
        }
    )
    preview = bank.preview_pack("admin", raw)
    test.assertTrue(preview["valid"], preview["errors"])
    with test.assertRaises(RuntimeError):
        _apply_boom(bank, raw, _binding(preview, prefix + "roll-op"))
    test.assertIsNone(points.by_id(point_id))


def _apply_boom(bank, raw: bytes, binding: dict[str, str]) -> None:
    if isinstance(bank, MemoryKnowledgeBank):
        original = bank._execute

        def failing(commands):
            original(commands[:1])
            raise RuntimeError("boom")

        bank._execute = failing
        try:
            bank.apply_pack("admin", ACTOR_ADMIN_ID, raw, binding, True)
        finally:
            bank._execute = original
        return
    import backend.knowledge.pg_bank as pg_bank

    original = pg_bank._execute

    def failing(conn, commands):
        original(conn, commands[:1])
        raise RuntimeError("boom")

    pg_bank._execute = failing
    try:
        bank.apply_pack("admin", ACTOR_ADMIN_ID, raw, binding, True)
    finally:
        pg_bank._execute = original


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
        test.assertEqual(_fault(lambda: bank.delete_point(prefix + "b", "admin")), "referenced")
    with test.subTest("parent reference blocks delete"):
        test.assertEqual(_fault(lambda: bank.delete_point(prefix + "a", "admin")), "referenced")
    points.save(point("free"))
    with test.subTest("teacher cannot delete a point"):
        test.assertEqual(_fault(lambda: bank.delete_point(prefix + "free", "teacher")), "permission_denied")
        test.assertIsNotNone(points.by_id(prefix + "free"))
    bank.delete_point(prefix + "free", "admin")
    test.assertIsNone(points.by_id(prefix + "free"))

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

    stored = bank.create_method(Method(prefix + "m", subject, "配方法"), "admin")
    test.assertEqual(stored.status, "approved")
    bank.retire_method(prefix + "m", "admin")
    test.assertEqual(bank.list_methods(subject)[0].status, "retired")
    renamed = bank.update_method(prefix + "m", subject, "配方法二", "admin")
    test.assertEqual(renamed.status, "retired")
    test.assertEqual(renamed.display_name, "配方法二")
    with test.subTest("teacher cannot write methods"):
        test.assertEqual(_fault(lambda: bank.create_method(Method(prefix + "hidden", subject, "隐藏"), "teacher")), "permission_denied")
        test.assertIsNone(methods.by_id(prefix + "hidden"))
        test.assertEqual(_fault(lambda: bank.update_method(prefix + "m", subject, "教师改名", "teacher")), "permission_denied")
        test.assertEqual(methods.by_id(prefix + "m").display_name, "配方法二")
        test.assertEqual(_fault(lambda: bank.delete_method(prefix + "m", "teacher")), "permission_denied")
        test.assertIsNotNone(methods.by_id(prefix + "m"))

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
    with test.subTest("teacher cannot write textbook nodes"):
        test.assertEqual(
            _fault(lambda: bank.create_node(TextbookNode(prefix + "no", subject, "pep", "7a", "", "lesson", "拒绝", 9), "teacher")),
            "permission_denied",
        )
        test.assertNotIn(prefix + "no", {node.node_id for node, _ids in bank.tree(subject)})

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
    published_title = published.title
    _suggested, suggested_version = bank.add_version(
        "teacher",
        ACTOR_TEACHER_ID,
        prefix + "card",
        "未审标题",
        (("定义", "未审正文。"),),
    )
    held, _held_versions = bank.get_card("admin", ACTOR_ADMIN_ID, prefix + "card")
    test.assertEqual(held.title, published_title)
    test.assertEqual(held.active_version_no, 2)
    _other, other_versions = bank.get_card("teacher", "teacher-other", prefix + "card")
    test.assertFalse(any(item.version_no == suggested_version.version_no for item in other_versions))
    _owner, owner_versions = bank.get_card("teacher", ACTOR_TEACHER_ID, prefix + "card")
    test.assertTrue(any(item.version_no == suggested_version.version_no for item in owner_versions))
    guarded = bank.export_pack("admin", subject, False)
    with zipfile.ZipFile(io.BytesIO(guarded)) as archive:
        guarded_names = archive.namelist()
        guarded_text = archive.read("cards/" + prefix + "card.md").decode("utf-8")
    test.assertNotIn("cards/" + prefix + "mine.md", guarded_names)
    test.assertIn("修订后的定义", guarded_text)
    test.assertNotIn("未审正文", guarded_text)
    promoted, _promoted_version = bank.approve_version("admin", ACTOR_ADMIN_ID, prefix + "card", suggested_version.version_no)
    test.assertEqual(promoted.title, "未审标题")
    test.assertEqual(promoted.active_version_no, suggested_version.version_no)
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
    private_pack = _zip(
        {
            "manifest.json": _manifest(subject),
            "points.csv": _headers(),
            "methods.csv": "method_id,subject_id,display_name,status\n",
            "textbook_lessons.csv": "node_id,subject_id,edition,volume,parent_id,node_type,title,sort_order,point_ids\n",
            "cards/" + prefix + "priv.md": _card_file(prefix + "priv", subject, "私有包", "manual", "draft", "不能进标准包。", "teacher_private"),
        }
    )
    private_body = bank.preview_pack("admin", private_pack)
    test.assertFalse(private_body["valid"])
    test.assertTrue(any("org_standard" in item for item in private_body["errors"]))
    huge = io.BytesIO()
    with zipfile.ZipFile(huge, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", "A" * (21 * 1024 * 1024))
    huge_body = bank.preview_pack("admin", huge.getvalue())
    test.assertFalse(huge_body["valid"])
    test.assertTrue(any("too large" in item for item in huge_body["errors"]))
    crowded = io.BytesIO()
    with zipfile.ZipFile(crowded, "w") as archive:
        for index in range(2001):
            archive.writestr("cards/c" + str(index) + ".md", "x")
    crowded_body = bank.preview_pack("admin", crowded.getvalue())
    test.assertFalse(crowded_body["valid"])
    test.assertTrue(any("too many" in item for item in crowded_body["errors"]))

    probe = bank.export_pack("admin", subject, False)
    before_private = bank.preview_pack("admin", probe)["knowledge_revision"]
    bank.add_version("teacher", ACTOR_TEACHER_ID, prefix + "mine", "私有修订", (("步骤", "再通分。"),))
    after_private = bank.preview_pack("admin", probe)
    test.assertEqual(after_private["knowledge_revision"], before_private)
    test.assertTrue(after_private["valid"])
    test.assertEqual(after_private["diff"]["cards"]["update"], 0)
    test.assertEqual(_fault(lambda: bank.export_pack("teacher", subject, False)), "permission_denied")
    test.assertEqual(_fault(lambda: bank.preview_pack("teacher", cycle)), "permission_denied")
    test.assertEqual(_fault(lambda: bank.apply_pack("teacher", ACTOR_TEACHER_ID, cycle, {}, False)), "permission_denied")

    exported = bank.export_pack("admin", subject, False)
    preview = bank.preview_pack("admin", exported)
    test.assertTrue(preview["valid"])
    test.assertEqual(preview["errors"], [])
    for name in ("points", "methods", "textbook_nodes", "cards", "question_tags"):
        bucket = preview["diff"][name]
        test.assertEqual(bucket["create"], 0, name)
        test.assertEqual(bucket["update"], 0, name)
    with zipfile.ZipFile(io.BytesIO(exported)) as archive:
        test.assertNotIn("cards/" + prefix + "mine.md", archive.namelist())
    binding = _binding(preview, prefix + "op")
    test.assertEqual(_fault(lambda: bank.apply_pack("admin", ACTOR_ADMIN_ID, exported, {**binding, "preview_token": ""}, False)), "pack_preview_required")
    _same, versions = bank.get_card("admin", ACTOR_ADMIN_ID, prefix + "card")
    version_count = len(versions)
    first = bank.apply_pack("admin", ACTOR_ADMIN_ID, exported, binding, False)
    second = bank.apply_pack("admin", ACTOR_ADMIN_ID, exported, binding, False)
    test.assertEqual(first["preview_token"], second["preview_token"])
    test.assertEqual(first["publish"], 0)
    test.assertEqual(
        _fault(lambda: bank.apply_pack("admin", ACTOR_ADMIN_ID, exported, binding, True)),
        "pack_preview_changed",
    )
    _same, versions = bank.get_card("admin", ACTOR_ADMIN_ID, prefix + "card")
    test.assertEqual(len(versions), version_count)
    test.assertEqual(
        _fault(lambda: bank.apply_pack("admin", ACTOR_ADMIN_ID, exported, {**binding, "preview_token": "other-token"}, False)),
        "pack_preview_changed",
    )
    _import_fresh(test, points, methods, bank, prefix)
    _rollback_pack(test, points, bank, prefix)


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
        with TestClient(app) as admin, TestClient(app) as teacher, TestClient(app) as other:
            _copy_teacher(app, "teacher-other")
            admin_token = _login(admin, ACTOR_ADMIN_ID)
            teacher_token = _login(teacher, ACTOR_TEACHER_ID)
            _other_token = _login(other, "teacher-other")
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
            teacher_delete = teacher.delete("/api/knowledge/points/http-parent", headers={"X-K12-CSRF": teacher_token})
            self.assertEqual(teacher_delete.status_code, 403)
            self.assertEqual(teacher_delete.json()["code"], "permission_denied")
            still_there = teacher.get("/api/knowledge/points?subject_id=m04http")
            self.assertIn("http-parent", [row["point_id"] for row in still_there.json()["points"]])
            teacher_point = teacher.post(
                "/api/knowledge/points",
                json={"point_id": "http-teacher", "subject_id": "m04http", "name": "教师仍可新建"},
                headers={"X-K12-CSRF": teacher_token},
            )
            self.assertEqual(teacher_point.status_code, 200, teacher_point.text)
            self.assertEqual(teacher_point.json()["status"], "approved")
            self.assertEqual(teacher_point.json()["current_version"], 1)
            self.assertEqual(teacher_point.json()["merged_into_id"], "")
            blocked = admin.delete("/api/knowledge/points/http-parent", headers={"X-K12-CSRF": admin_token})
            self.assertEqual(blocked.status_code, 409)
            self.assertEqual(blocked.json()["code"], "referenced")
            method = admin.post(
                "/api/knowledge/methods",
                json={"method_id": "http-method", "subject_id": "m04http", "display_name": "配方法"},
                headers={"X-K12-CSRF": admin_token},
            )
            self.assertEqual(method.status_code, 200, method.text)
            for call in (
                teacher.post(
                    "/api/knowledge/methods",
                    json={"method_id": "http-hidden", "subject_id": "m04http", "display_name": "隐藏"},
                    headers={"X-K12-CSRF": teacher_token},
                ),
                teacher.put(
                    "/api/knowledge/methods/http-method",
                    json={"method_id": "http-method", "subject_id": "m04http", "display_name": "教师改名"},
                    headers={"X-K12-CSRF": teacher_token},
                ),
                teacher.delete("/api/knowledge/methods/http-method", headers={"X-K12-CSRF": teacher_token}),
            ):
                self.assertEqual(call.status_code, 403)
                self.assertEqual(call.json()["code"], "permission_denied")
            methods = admin.get("/api/knowledge/methods?subject_id=m04http")
            saved = {row["method_id"]: row["display_name"] for row in methods.json()["methods"]}
            self.assertEqual(saved.get("http-method"), "配方法")
            self.assertNotIn("http-hidden", saved)
            node = admin.post(
                "/api/knowledge/textbook/nodes",
                json={"node_id": "http-node", "subject_id": "m04http", "node_type": "lesson", "title": "课时"},
                headers={"X-K12-CSRF": admin_token},
            )
            self.assertEqual(node.status_code, 200, node.text)
            for call in (
                teacher.post(
                    "/api/knowledge/textbook/nodes",
                    json={"node_id": "http-node-no", "subject_id": "m04http", "node_type": "lesson", "title": "拒绝"},
                    headers={"X-K12-CSRF": teacher_token},
                ),
                teacher.put(
                    "/api/knowledge/textbook/nodes/http-node",
                    json={"node_id": "http-node", "subject_id": "m04http", "node_type": "lesson", "title": "教师改"},
                    headers={"X-K12-CSRF": teacher_token},
                ),
                teacher.delete("/api/knowledge/textbook/nodes/http-node", headers={"X-K12-CSRF": teacher_token}),
                teacher.put(
                    "/api/knowledge/textbook/nodes/http-node/points",
                    json={"point_ids": ["http-parent"]},
                    headers={"X-K12-CSRF": teacher_token},
                ),
            ):
                self.assertEqual(call.status_code, 403)
                self.assertEqual(call.json()["code"], "permission_denied")
            tree = admin.get("/api/knowledge/textbook/tree?subject_id=m04http")
            node_ids = [row["node_id"] for row in tree.json()["nodes"]]
            self.assertIn("http-node", node_ids)
            self.assertNotIn("http-node-no", node_ids)
            denied_export = teacher.get("/api/admin/knowledge/pack/export?subject_id=m04http", headers={"X-K12-CSRF": teacher_token})
            self.assertEqual(denied_export.status_code, 403)
            denied_import = teacher.post(
                "/api/admin/knowledge/pack/import?dry_run=1",
                files={"file": ("pack.zip", b"not-a-zip", "application/zip")},
                headers={"X-K12-CSRF": teacher_token},
            )
            self.assertEqual(denied_import.status_code, 403)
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
            standard = admin.post(
                "/api/knowledge/cards",
                json={
                    "card_id": "http-std",
                    "card_type": "concept",
                    "subject_id": "m04http",
                    "title": "已发布标题",
                    "scope": "org_standard",
                    "origin": "manual",
                    "sections": [{"heading": "定义", "body": "已发布正文。"}],
                },
                headers={"X-K12-CSRF": admin_token},
            )
            self.assertEqual(standard.status_code, 200, standard.text)
            approved = admin.post("/api/knowledge/cards/http-std/versions/1/approve", headers={"X-K12-CSRF": admin_token})
            self.assertEqual(approved.status_code, 200, approved.text)
            self.assertEqual(approved.json()["card"]["title"], "已发布标题")
            revised = teacher.post(
                "/api/knowledge/cards/http-std/versions",
                json={"title": "建议标题", "sections": [{"heading": "定义", "body": "建议正文。"}]},
                headers={"X-K12-CSRF": teacher_token},
            )
            self.assertEqual(revised.status_code, 200, revised.text)
            self.assertEqual(revised.json()["card"]["title"], "已发布标题")
            listed = teacher.get("/api/knowledge/cards?subject_id=m04http")
            standard_row = next(row for row in listed.json()["cards"] if row["card_id"] == "http-std")
            self.assertEqual(standard_row["title"], "已发布标题")
            detail = teacher.get("/api/knowledge/cards/http-std")
            self.assertEqual(detail.json()["card"]["title"], "已发布标题")
            hidden = other.get("/api/knowledge/cards/http-std")
            self.assertEqual(hidden.status_code, 200, hidden.text)
            self.assertTrue(all(item["version_no"] != 2 for item in hidden.json()["versions"]))
            self.assertEqual(hidden.json()["latest_version"]["title"], "已发布标题")
            exported = admin.get("/api/admin/knowledge/pack/export?subject_id=m04http")
            self.assertEqual(exported.status_code, 200)
            self.assertEqual(exported.headers["content-type"], "application/zip")
            with zipfile.ZipFile(io.BytesIO(exported.content)) as archive:
                packed_names = archive.namelist()
                packed_card = archive.read("cards/http-std.md").decode("utf-8")
            self.assertNotIn("cards/http-private.md", packed_names)
            self.assertIn("已发布正文", packed_card)
            self.assertNotIn("建议正文", packed_card)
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
            revision = body["knowledge_revision"]
            edited = teacher.post(
                "/api/knowledge/cards/http-private/versions",
                json={"title": "私有修订", "sections": [{"heading": "定义", "body": "仍然私有。"}]},
                headers={"X-K12-CSRF": teacher_token},
            )
            self.assertEqual(edited.status_code, 200, edited.text)
            again = admin.post(
                "/api/admin/knowledge/pack/import?dry_run=1",
                files={"file": ("knowledge-m04http.zip", exported.content, "application/zip")},
                headers={"X-K12-CSRF": admin_token},
            )
            self.assertEqual(again.status_code, 200, again.text)
            self.assertEqual(again.json()["knowledge_revision"], revision)
            self.assertTrue(again.json()["valid"])
            self.assertEqual(again.json()["errors"], [])
            self.assertEqual(again.json()["diff"]["cards"]["create"], 0)
            self.assertEqual(again.json()["diff"]["cards"]["update"], 0)
            switched = admin.post("/api/knowledge/cards/http-std/versions/2/approve", headers={"X-K12-CSRF": admin_token})
            self.assertEqual(switched.status_code, 200, switched.text)
            self.assertEqual(switched.json()["card"]["title"], "建议标题")
            self.assertEqual(switched.json()["card"]["active_version_no"], 2)
            private_zip = _zip(
                {
                    "manifest.json": _manifest("m04http"),
                    "points.csv": _headers(),
                    "methods.csv": "method_id,subject_id,display_name,status\n",
                    "textbook_lessons.csv": "node_id,subject_id,edition,volume,parent_id,node_type,title,sort_order,point_ids\n",
                    "cards/http-secret.md": _card_file("http-secret", "m04http", "秘密", "manual", "draft", "不行。", "teacher_private"),
                }
            )
            rejected = admin.post(
                "/api/admin/knowledge/pack/import?dry_run=1",
                files={"file": ("secret.zip", private_zip, "application/zip")},
                headers={"X-K12-CSRF": admin_token},
            )
            self.assertEqual(rejected.status_code, 200, rejected.text)
            self.assertFalse(rejected.json()["valid"])


def _copy_teacher(app: object, username: str) -> None:
    users = app.state.loop.identity.users  # type: ignore[attr-defined]
    teacher = users.by_username(ACTOR_TEACHER_ID)
    users.insert(replace(teacher, user_id=username, username=username, role="teacher"))


def _login(client: TestClient, username: str) -> str:
    response = client.post("/api/login", json={"username": username, "secret": SYNTH_SECRET})
    if response.status_code != 200:
        raise AssertionError(response.text)
    return str(response.json()["csrf_token"])
