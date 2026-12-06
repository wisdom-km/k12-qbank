"""Catalog difficulty and combined search. Issued papers are not rewritten."""

from __future__ import annotations

import unittest

from fastapi.testclient import TestClient

from backend.bootstrap.http_app import create_app
from backend.bootstrap.synthetic import ACTOR_TEACHER_ID, SYNTH_SECRET
from backend.catalog.adapters.memory import MemoryApprovals
from backend.catalog.application.catalog_search import CatalogFilter, difficulty_rejected, kept
from backend.catalog.domain.book_lesson import BookLesson
from backend.catalog.domain.snapshot import ApprovalSnapshot, IssueSnapshot
from backend.knowledge.models import KnowledgePoint


def _snapshot(**overrides: object) -> ApprovalSnapshot:
    values: dict[str, object] = {
        "question_version_id": "q-b15",
        "answer_version_id": "a-b15",
        "asset_ids": (),
        "layout_template_id": "builtin-default",
        "question_approved": True,
        "answer_approved": True,
        "retired": False,
        "subject_id": "math",
        "stem": "合成题干",
        "type": "single_choice",
        "structure": "choice",
        "difficulty": "",
    }
    values.update(overrides)
    return ApprovalSnapshot(**values)  # type: ignore[arg-type]


class CatalogSearchRulesTest(unittest.TestCase):
    def test_point_filter_drops_untagged_unapproved_and_retired(self) -> None:
        tagged = frozenset({"q-ok", "q-draft", "q-retired"})
        query = CatalogFilter(point_id="kp-1")
        ok = _snapshot(question_version_id="q-ok")
        draft = _snapshot(question_version_id="q-draft", question_approved=False, answer_approved=False)
        retired = _snapshot(question_version_id="q-retired", retired=True)
        plain = _snapshot(question_version_id="q-plain")
        self.assertTrue(kept(ok, "", query, tagged))
        self.assertFalse(kept(draft, "", query, tagged))
        self.assertFalse(kept(retired, "", query, tagged))
        self.assertFalse(kept(plain, "", query, tagged))
        self.assertTrue(kept(plain, "", CatalogFilter(), None))

    def test_filters_intersect_and_chapter_accepts_a_substring(self) -> None:
        row = _snapshot(type="fill_blank", structure="blank", difficulty="hard", subject_id="math")
        query = CatalogFilter(chapter=" 有理数 ", question_type="fill_blank", difficulty="hard", subject_id="math")
        self.assertTrue(kept(row, " 第一章 有理数 ", query, None))
        self.assertTrue(kept(row, "有理数", query, None))
        self.assertFalse(kept(row, "整式", query, None))
        self.assertFalse(kept(row, "有理数", CatalogFilter(question_type="solution"), None))
        self.assertFalse(kept(row, "有理数", CatalogFilter(difficulty="basic"), None))
        self.assertFalse(kept(row, "有理数", CatalogFilter(subject_id="chinese"), None))

    def test_only_labeled_difficulties_are_a_filter(self) -> None:
        self.assertFalse(difficulty_rejected(""))
        self.assertFalse(difficulty_rejected("basic"))
        self.assertTrue(difficulty_rejected("easy"))

    def test_new_field_defaults_and_issue_copy_has_no_difficulty(self) -> None:
        self.assertEqual(ApprovalSnapshot("q", "a", (), "layout", False, False, False, "math").difficulty, "")
        issued = IssueSnapshot("q", "a", (), "layout", "math")
        self.assertFalse(hasattr(issued, "difficulty"))

    def test_memory_set_difficulty_keeps_the_other_fields(self) -> None:
        store = MemoryApprovals()
        store.put(_snapshot(stem="保持"))
        store.set_difficulty("q-b15", "medium")
        found = store.read_snapshot("q-b15")
        self.assertIsNotNone(found)
        assert found is not None
        self.assertEqual(found.difficulty, "medium")
        self.assertEqual(found.stem, "保持")
        store.set_difficulty("missing", "hard")
        self.assertIsNone(store.read_snapshot("missing"))


class CatalogSearchHttpTest(unittest.TestCase):
    def test_list_stays_complete_without_filters(self) -> None:
        app = create_app(seed=True)
        _seed(app)
        with TestClient(app) as client:
            token = _login(client)
            listed = client.get("/api/catalog", headers={"X-K12-CSRF": token})
        self.assertEqual(listed.status_code, 200, listed.text)
        ids = {row["question_version_id"] for row in listed.json()["items"]}
        self.assertIn("q-b15-tagged", ids)
        self.assertIn("q-b15-plain", ids)
        self.assertIn("q-b15-draft", ids)
        self.assertIn("q-b15-retired", ids)
        tagged = next(row for row in listed.json()["items"] if row["question_version_id"] == "q-b15-tagged")
        self.assertEqual(tagged["type"], "single_choice")
        self.assertEqual(tagged["difficulty"], "basic")
        self.assertEqual(tagged["point_ids"], ["kp-b15"])
        self.assertEqual(tagged["chapter_title"], "有理数")

    def test_point_search_hides_untagged_unapproved_and_retired(self) -> None:
        app = create_app(seed=True)
        _seed(app)
        with TestClient(app) as client:
            _login(client)
            listed = client.get("/api/catalog", params={"point_id": "kp-b15"})
        self.assertEqual(listed.status_code, 200, listed.text)
        ids = [row["question_version_id"] for row in listed.json()["items"]]
        self.assertEqual(ids, ["q-b15-tagged"])

    def test_combined_filters_are_an_intersection(self) -> None:
        app = create_app(seed=True)
        _seed(app)
        with TestClient(app) as client:
            _login(client)
            matched = client.get(
                "/api/catalog",
                params={
                    "point_id": "kp-b15",
                    "chapter": "有理",
                    "question_type": "single_choice",
                    "difficulty": "basic",
                    "subject_id": "math",
                },
            )
            missed = client.get(
                "/api/catalog",
                params={"point_id": "kp-b15", "chapter": "有理数", "question_type": "solution"},
            )
            other_subject = client.get("/api/catalog", params={"subject_id": "chinese", "difficulty": "hard"})
        self.assertEqual([row["question_version_id"] for row in matched.json()["items"]], ["q-b15-tagged"])
        self.assertEqual(missed.json()["items"], [])
        self.assertEqual([row["question_version_id"] for row in other_subject.json()["items"]], ["q-b15-hard"])

    def test_each_filter_can_stand_alone(self) -> None:
        app = create_app(seed=True)
        _seed(app)
        with TestClient(app) as client:
            _login(client)
            by_type = client.get("/api/catalog", params={"question_type": "solution"})
            by_chapter = client.get("/api/catalog", params={"chapter": "方程"})
            by_difficulty = client.get("/api/catalog", params={"difficulty": "medium"})
        self.assertEqual([row["question_version_id"] for row in by_type.json()["items"]], ["q-b15-hard"])
        self.assertEqual([row["question_version_id"] for row in by_chapter.json()["items"]], ["q-b15-hard"])
        self.assertEqual(by_difficulty.json()["items"], [])

    def test_unknown_difficulty_is_rejected(self) -> None:
        app = create_app(seed=True)
        with TestClient(app) as client:
            token = _login(client)
            listed = client.get("/api/catalog", params={"difficulty": "easy"})
            revised = client.put(
                "/api/catalog/q-v1/revise",
                json={"difficulty": "easy"},
                headers={"X-K12-CSRF": token},
            )
        self.assertEqual(listed.status_code, 400)
        self.assertEqual(listed.json()["code"], "validation_failed")
        self.assertEqual(revised.status_code, 400)
        self.assertEqual(revised.json()["code"], "validation_failed")
        self.assertEqual(app.state.loop.approvals.read_snapshot("q-v1").difficulty, "")

    def test_revise_saves_difficulty_and_points_for_the_next_search(self) -> None:
        app = create_app(seed=True)
        _seed(app)
        with TestClient(app) as client:
            token = _login(client)
            saved = client.put(
                "/api/catalog/q-b15-plain/revise",
                json={"difficulty": "hard", "point_ids": ["kp-b15"]},
                headers={"X-K12-CSRF": token},
            )
            self.assertEqual(saved.status_code, 200, saved.text)
            body = saved.json()
            self.assertEqual(body["difficulty"], "hard")
            self.assertEqual(body["point_ids"], ["kp-b15"])
            self.assertEqual(body["question_version_id"], "q-b15-plain")
            kept_stem = client.put(
                "/api/catalog/q-b15-plain/revise",
                json={"stem": "合成题干"},
                headers={"X-K12-CSRF": token},
            )
            listed = client.get("/api/catalog", params={"point_id": "kp-b15", "difficulty": "hard"})
            detail = client.get("/api/catalog/q-b15-plain")
        self.assertEqual(kept_stem.status_code, 200, kept_stem.text)
        self.assertEqual(kept_stem.json()["difficulty"], "hard")
        self.assertEqual(kept_stem.json()["question_version_id"], "q-b15-plain")
        ids = [row["question_version_id"] for row in listed.json()["items"]]
        self.assertIn("q-b15-plain", ids)
        self.assertNotIn("q-b15-draft", ids)
        self.assertEqual(detail.json()["difficulty"], "hard")
        self.assertEqual(detail.json()["type"], "fill_blank")

    def test_text_change_copies_difficulty_onto_the_new_version(self) -> None:
        app = create_app(seed=True)
        _seed(app)
        with TestClient(app) as client:
            token = _login(client)
            client.put(
                "/api/catalog/q-b15-plain/revise",
                json={"difficulty": "medium"},
                headers={"X-K12-CSRF": token},
            )
            revised = client.put(
                "/api/catalog/q-b15-plain/revise",
                json={"stem": "改过的题干"},
                headers={"X-K12-CSRF": token},
            )
        self.assertEqual(revised.status_code, 200, revised.text)
        new_id = revised.json()["question_version_id"]
        self.assertNotEqual(new_id, "q-b15-plain")
        self.assertEqual(revised.json()["difficulty"], "medium")
        self.assertEqual(app.state.loop.approvals.read_snapshot("q-b15-plain").difficulty, "medium")
        self.assertEqual(app.state.loop.approvals.read_snapshot("q-b15-plain").stem, "合成题干")


def _seed(app: object) -> None:
    loop = app.state.loop  # type: ignore[attr-defined]
    loop.books.replace_lessons(
        "book-b15",
        "math",
        (
            BookLesson(1, "有理数", None, 1, "加法", 1, 2),
            BookLesson(2, "方程", None, 2, "一元一次", 3, 4),
        ),
    )
    loop.knowledge_points.save(KnowledgePoint("kp-b15", "math", "有理数加法", "有理数"))
    rows = (
        _snapshot(
            question_version_id="q-b15-tagged",
            answer_version_id="a-b15-tagged",
            stem="已标知识点",
            difficulty="basic",
            book_id="book-b15",
            pdf_page=1,
        ),
        _snapshot(
            question_version_id="q-b15-plain",
            answer_version_id="a-b15-plain",
            stem="合成题干",
            type="fill_blank",
            structure="blank",
            book_id="book-b15",
            pdf_page=1,
        ),
        _snapshot(
            question_version_id="q-b15-draft",
            answer_version_id="a-b15-draft",
            stem="未核准但打了标签",
            question_approved=False,
            answer_approved=False,
            book_id="book-b15",
            pdf_page=1,
        ),
        _snapshot(
            question_version_id="q-b15-retired",
            answer_version_id="a-b15-retired",
            stem="已停用但打了标签",
            retired=True,
            book_id="book-b15",
            pdf_page=1,
        ),
        _snapshot(
            question_version_id="q-b15-hard",
            answer_version_id="a-b15-hard",
            stem="另一章",
            subject_id="chinese",
            type="solution",
            structure="worked",
            difficulty="hard",
            book_id="book-b15",
            pdf_page=3,
        ),
    )
    for row in rows:
        loop.approvals.put(row)
    loop.knowledge_tagger.force_points("q-b15-tagged", ("kp-b15",), "math")
    loop.knowledge_tagger.force_points("q-b15-draft", ("kp-b15",), "math")
    loop.knowledge_tagger.force_points("q-b15-retired", ("kp-b15",), "math")


def _login(client: TestClient) -> str:
    response = client.post("/api/login", json={"username": ACTOR_TEACHER_ID, "secret": SYNTH_SECRET})
    if response.status_code != 200:
        raise AssertionError(response.text)
    token = response.json()["csrf_token"]
    if not isinstance(token, str):
        raise AssertionError("csrf token missing")
    return token
