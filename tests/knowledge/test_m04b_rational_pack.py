"""Grade 7 rational-number pack. Memory and PostgreSQL share one lossless round trip."""

from __future__ import annotations

import csv
import io
import os
import unittest
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

from backend.knowledge.memory import MemoryKnowledgePoints, MemoryMethods, MemoryTagger
from backend.knowledge.memory_bank import MemoryKnowledgeBank
from backend.knowledge.models import KnowledgeFault

_ROOT = Path(__file__).resolve().parents[2] / "docs" / "fixtures" / "knowledge-packs" / "math-g7a-rational"
_KINDS = ("points", "methods", "textbook_nodes", "cards", "question_tags")
_FORMULA = r"\begin{cases}"


class _Quiet:
    def approved(self, question_version_id: str):
        return None


def _zip_dir(root: Path) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for path in sorted(item for item in root.rglob("*") if item.is_file()):
            archive.writestr(path.relative_to(root).as_posix(), path.read_bytes())
    return buffer.getvalue()


def _rows(path: Path) -> list[dict[str, str]]:
    return list(csv.DictReader(path.read_text(encoding="utf-8").splitlines()))


def _expected() -> dict[str, int]:
    return {
        "points": len(_rows(_ROOT / "points.csv")),
        "methods": len(_rows(_ROOT / "methods.csv")),
        "textbook_nodes": len(_rows(_ROOT / "textbook_lessons.csv")),
        "cards": len(list((_ROOT / "cards").glob("*.md"))),
        "question_tags": 0,
    }


def _binding(preview: dict[str, object], operation_key: str) -> dict[str, str]:
    return {
        "preview_token": str(preview["preview_token"]),
        "expected_pack_sha256": str(preview["pack_sha256"]),
        "expected_knowledge_revision": str(preview["knowledge_revision"]),
        "expected_plan_digest": str(preview["plan_digest"]),
        "operation_key": operation_key,
    }


def _silence_dangling(points, bank) -> None:
    rows = [row for row in points.list_points("math")]
    known = {row.knowledge_point_id for row in rows}
    for row in rows:
        parent_missing = bool(row.parent_id) and row.parent_id not in known
        prior_missing = any(item not in known for item in row.prerequisite_ids)
        if not parent_missing and not prior_missing:
            continue
        try:
            bank.delete_point(row.knowledge_point_id, "admin")
        except KnowledgeFault:
            bank.retire_point(row.knowledge_point_id, "admin")


def exercise(test: unittest.TestCase, points, bank) -> None:
    raw = _zip_dir(_ROOT)
    expected = _expected()
    preview = bank.preview_pack("admin", raw)
    test.assertTrue(preview["valid"], preview["errors"])
    test.assertEqual(preview["errors"], [])
    for name in _KINDS:
        test.assertEqual(preview["diff"][name]["create"], expected[name], name)
        test.assertEqual(preview["diff"][name]["update"], 0, name)
    bank.apply_pack("admin", "admin-m04b", raw, _binding(preview, "m04b-rational-publish"), True)

    stored = {row.knowledge_point_id: row for row in points.list_points("math")}
    test.assertIn("g7a-absolute", stored)
    test.assertEqual(stored["g7a-absolute"].display_name, "绝对值")
    test.assertEqual(stored["g7a-absolute"].parent_id, "g7a-rational")
    test.assertEqual(stored["g7a-absolute"].prerequisite_ids, ("g7a-opposite",))
    test.assertEqual(stored["g7a-sub"].prerequisite_ids, ("g7a-add",))
    test.assertGreaterEqual(len([row for row in stored.values() if row.knowledge_point_id.startswith("g7a-")]), 8)

    methods = {row.method_id: row for row in bank.list_methods("math")}
    test.assertEqual(methods["g7a-number-shape"].display_name, "数形结合法")
    test.assertEqual(methods["g7a-case-split"].display_name, "分类讨论法")

    lessons = {}
    axis_points = ()
    for node, linked in bank.tree("math"):
        if node.title == "习题课":
            lessons[node.node_id] = linked
        if node.node_id == "les-12-axis":
            axis_points = linked
    test.assertGreaterEqual(len(lessons), 2)
    test.assertIn("les-12-ex", lessons)
    test.assertIn("les-13-ex", lessons)
    test.assertNotEqual(lessons["les-12-ex"], lessons["les-13-ex"])
    test.assertIn("g7a-absolute", axis_points)

    found_types = set()
    formula = ""
    for card in bank.list_cards("admin", "admin-m04b", "math"):
        if not card.card_id.startswith("g7a-card-"):
            continue
        found_types.add(card.card_type)
        test.assertEqual(card.scope, "org_standard")
        test.assertEqual(card.status, "approved")
        _row, versions = bank.get_card("admin", "admin-m04b", card.card_id)
        test.assertTrue(versions)
        text = "\n".join(body for _heading, body in versions[0].sections)
        if card.card_id == "g7a-card-abs":
            formula = text
            test.assertEqual(card.title, "绝对值")
    test.assertEqual(found_types, {"concept", "formula", "method", "confusion", "example"})
    test.assertIn(_FORMULA, formula)
    test.assertIn(r"-\frac{3}{4}", formula)
    test.assertIn("(-2)^3 = -8", formula)
    test.assertIn("绝对值", formula)

    _silence_dangling(points, bank)
    exported = bank.export_pack("admin", "math", False)
    again = bank.preview_pack("admin", exported)
    test.assertTrue(again["valid"], again["errors"])
    test.assertEqual(again["errors"], [])
    for name in _KINDS:
        test.assertEqual(again["diff"][name]["create"], 0, name)
        test.assertEqual(again["diff"][name]["update"], 0, name)


class MemoryRationalPackTest(unittest.TestCase):
    def test_memory_round_trip(self) -> None:
        points = MemoryKnowledgePoints()
        methods = MemoryMethods()
        tagger = MemoryTagger(points, methods, _Quiet())
        bank = MemoryKnowledgeBank(points, methods, tagger)
        exercise(self, points, bank)


class PgRationalPackTest(unittest.TestCase):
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

    def test_postgres_round_trip(self) -> None:
        exercise(self, self.points, self.bank)
