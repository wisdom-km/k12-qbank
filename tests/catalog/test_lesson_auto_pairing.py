"""Lesson titles from the sidecar pair answers. Memory only. The script reads the file."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from backend.catalog.adapters.answer_memory import MemoryAnswers
from backend.catalog.adapters.draft_memory import MemoryDrafts
from backend.catalog.adapters.memory import MemoryApprovals
from backend.catalog.application.import_book import import_book
from backend.kernel.log_event import LogEvent
from scripts.import_book import build_request


class _Log:
    def __init__(self) -> None:
        self.events: list[LogEvent] = []

    def log(self, event: LogEvent) -> None:
        self.events.append(event)


def _toc(text: str) -> list[dict[str, object]]:
    return [{"pdf_page": 1, "text": text}]


def _question(key: str, number: str, stem: str) -> dict[str, object]:
    return {
        "key": key,
        "section": "一",
        "number": number,
        "type": "single_choice",
        "structure": "choice",
        "status": "confirmed",
        "stem": [{"type": "text", "value": stem}],
        "options": [{"key": "A", "content": [{"type": "text", "value": "2"}]}],
        "subquestions": [],
        "assets": [],
        "geometry": None,
    }


def _file(page: int, questions: list[object]) -> dict[str, object]:
    return {
        "contract": "k12-question-draft",
        "contract_version": 1,
        "schema_version": 1,
        "ok": True,
        "reason": "",
        "preface": "",
        "source": {"pdf_page": page},
        "questions": questions,
    }


def _answer(question_key: str, page: int, text: str, ordinal: str = "1") -> dict[str, object]:
    return {
        "contract": "k12-answer-draft",
        "contract_version": 1,
        "schema_version": 1,
        "ok": True,
        "reason": "",
        "question_key": question_key,
        "key": question_key + ":ocr:" + ordinal,
        "origin": "ocr",
        "status": "confirmed",
        "applicable": True,
        "source": {"pdf_page": page},
        "content": [{"type": "text", "value": text}],
        "parts": [],
        "assets": [],
    }


def _qpage(page: int, key: str, stem: str) -> dict[str, object]:
    number = key.split(":")[-1]
    return {
        "pdf_page": page,
        "role": "questions",
        "questions": _file(page, [_question(key, number, stem)]),
        "answers": [],
    }


def _apage(page: int, answers: list[object], meta: object | None = None) -> dict[str, object]:
    page_body: dict[str, object] = {
        "pdf_page": page,
        "role": "answers",
        "questions": None,
        "answers": answers,
    }
    if meta is not None:
        page_body["answer_meta"] = meta
    return page_body


def _meta(page: int, rows: list[dict[str, str]]) -> dict[str, object]:
    return {
        "schema_version": 1,
        "pdf_page": page,
        "default_lesson": rows[0]["lesson_title"] if rows else "",
        "answers": rows,
    }


class LessonAutoPairingTest(unittest.TestCase):
    def setUp(self) -> None:
        self.questions = MemoryDrafts()
        self.answers = MemoryAnswers()
        self.approvals = MemoryApprovals()
        self.log = _Log()

    def call(
        self,
        book_id: str,
        pages: list[object],
        pairing: list[object] | None = None,
        toc: object = None,
    ) -> object:
        return import_book(
            book_id,
            "math",
            pages,
            [] if pairing is None else pairing,
            self.questions,
            self.answers,
            self.approvals,
            self.log,
            "req-synth",
            actor_user_id="actor-synth",
            toc=toc,
        )

    def test_two_lessons_with_the_same_number_pair_to_their_own_pages(self) -> None:
        meta = _meta(
            9,
            [
                {"key": "1:1:ocr:1", "question_key": "1:1", "lesson_title": "synth-les-a"},
                {"key": "1:1:ocr:2", "question_key": "1:1", "lesson_title": "synth-les-b"},
            ],
        )
        pages = [
            _qpage(1, "1:1", "synth-q-a"),
            _qpage(3, "1:1", "synth-q-b"),
            _apage(
                9,
                [_answer("1:1", 9, "synth-from-a", "1"), _answer("1:1", 9, "synth-from-b", "2")],
                meta,
            ),
        ]
        report = self.call(
            "synth-p2-two",
            pages,
            [],
            _toc("## 一、synth-ch\nsynth-les-a … 1\nsynth-les-b … 3\n"),
        )
        self.assertTrue(report.written)  # type: ignore[attr-defined]
        self.assertEqual(report.auto_paired, 2)  # type: ignore[attr-defined]
        self.assertEqual(report.staged, 2)  # type: ignore[attr-defined]
        texts = {}
        for row in report.questions:  # type: ignore[attr-defined]
            stored = self.approvals.read_snapshot(row.question_version_id)
            assert stored is not None
            texts[stored.pdf_page] = stored.answer_text
        self.assertEqual(texts, {1: "synth-from-a", 3: "synth-from-b"})

    def test_spaces_fullwidth_parentheses_and_a_leading_lesson_label_match(self) -> None:
        title = "课时 1 有理数（一）"
        pages = [
            _qpage(1, "1:1", "synth-fold"),
            _apage(8, [_answer("1:1", 8, "synth-folded")], _meta(8, [{"key": "1:1:ocr:1", "question_key": "1:1", "lesson_title": title}])),
        ]
        report = self.call(
            "synth-p2-fold",
            pages,
            [],
            _toc("## 一、synth-ch\n有理数 （一） … 1\n"),
        )
        self.assertTrue(report.written)  # type: ignore[attr-defined]
        self.assertEqual(report.auto_paired, 1)  # type: ignore[attr-defined]
        self.assertEqual(report.staged, 1)  # type: ignore[attr-defined]
        stored = self.approvals.read_snapshot(report.questions[0].question_version_id)  # type: ignore[attr-defined]
        assert stored is not None
        self.assertEqual(stored.answer_text, "synth-folded")
        self.assertEqual(stored.pdf_page, 1)

    def test_an_explicit_pair_wins_over_the_lesson(self) -> None:
        pages = [
            _qpage(1, "1:1", "synth-early"),
            _qpage(3, "1:1", "synth-late"),
            _apage(
                9,
                [_answer("1:1", 9, "synth-hand")],
                _meta(9, [{"key": "1:1:ocr:1", "question_key": "1:1", "lesson_title": "synth-late"}]),
            ),
        ]
        report = self.call(
            "synth-p2-hand",
            pages,
            [{"answer_page": 9, "question_page": 1}],
            _toc("## 一、synth-ch\nsynth-early … 1\nsynth-late … 3\n"),
        )
        self.assertTrue(report.written)  # type: ignore[attr-defined]
        self.assertEqual(report.auto_paired, 0)  # type: ignore[attr-defined]
        self.assertEqual(report.staged, 1)  # type: ignore[attr-defined]
        stored = {
            self.approvals.read_snapshot(row.question_version_id).pdf_page: self.approvals.read_snapshot(row.question_version_id).answer_text  # type: ignore[union-attr]
            for row in report.questions  # type: ignore[attr-defined]
            if row.outcome == "staged"
        }
        self.assertEqual(stored, {1: "synth-hand"})

    def test_a_hand_miss_does_not_fall_through_to_the_lesson(self) -> None:
        pages = [
            _qpage(1, "2:2", "synth-other"),
            _qpage(3, "1:1", "synth-real"),
            _apage(
                9,
                [_answer("1:1", 9, "synth-miss")],
                _meta(9, [{"key": "1:1:ocr:1", "question_key": "1:1", "lesson_title": "synth-real"}]),
            ),
        ]
        before = len(self.approvals._items)
        report = self.call(
            "synth-p2-miss",
            pages,
            [{"answer_page": 9, "question_page": 1}],
            _toc("## 一、synth-ch\nsynth-other … 1\nsynth-real … 3\n"),
        )
        self.assertFalse(report.written)  # type: ignore[attr-defined]
        self.assertEqual(report.auto_paired, 0)  # type: ignore[attr-defined]
        self.assertIn("no_question", [page.reason for page in report.pages])  # type: ignore[attr-defined]
        self.assertEqual(len(self.approvals._items), before)

    def test_an_ambiguous_title_writes_nothing(self) -> None:
        pages = [
            _qpage(1, "1:1", "synth-a"),
            _qpage(3, "1:1", "synth-b"),
            _apage(
                9,
                [_answer("1:1", 9, "synth-which")],
                _meta(9, [{"key": "1:1:ocr:1", "question_key": "1:1", "lesson_title": "synth-same"}]),
            ),
        ]
        report = self.call(
            "synth-p2-amb",
            pages,
            [],
            _toc("## 一、synth-ch\nsynth-same … 1\nsynth-same … 3\n"),
        )
        self.assertFalse(report.written)  # type: ignore[attr-defined]
        self.assertEqual(report.auto_paired, 0)  # type: ignore[attr-defined]
        self.assertIn("ambiguous_lesson_pair", [page.reason for page in report.pages])  # type: ignore[attr-defined]
        self.assertEqual(len(self.approvals._items), 0)
        self.assertEqual(len(self.questions._items), 0)

    def test_the_same_key_on_two_pages_of_one_lesson_writes_nothing(self) -> None:
        pages = [
            _qpage(1, "1:1", "synth-left"),
            _qpage(2, "1:1", "synth-right"),
            _apage(
                9,
                [_answer("1:1", 9, "synth-both")],
                _meta(9, [{"key": "1:1:ocr:1", "question_key": "1:1", "lesson_title": "synth-span"}]),
            ),
        ]
        report = self.call(
            "synth-p2-over",
            pages,
            [],
            _toc("## 一、synth-ch\nsynth-span … 1\nsynth-next … 4\n"),
        )
        self.assertFalse(report.written)  # type: ignore[attr-defined]
        self.assertEqual(report.auto_paired, 0)  # type: ignore[attr-defined]
        self.assertIn("pairing_overlap", [page.reason for page in report.pages])  # type: ignore[attr-defined]
        self.assertEqual(len(self.approvals._items), 0)
        self.assertEqual(len(self.questions._items), 0)

    def test_a_book_without_answer_meta_stays_unpaired(self) -> None:
        pages = [
            _qpage(1, "1:1", "synth-q"),
            _apage(9, [_answer("1:1", 9, "synth-loose")]),
        ]
        report = self.call("synth-p2-none", pages, [], _toc("## 一、synth-ch\nsynth-les … 1\n"))
        self.assertFalse(report.written)  # type: ignore[attr-defined]
        self.assertEqual(report.auto_paired, 0)  # type: ignore[attr-defined]
        self.assertIn("unpaired_answer", [page.reason for page in report.pages])  # type: ignore[attr-defined]
        self.assertEqual(len(self.approvals._items), 0)

    def test_a_bad_sidecar_rejects_the_page(self) -> None:
        bare = _apage(9, [_answer("1:1", 9, "synth-bad")], [])
        unknown = self.call("synth-p2-bad", [_qpage(1, "1:1", "synth-q"), bare], [], _toc("## 一、synth-ch\nsynth-les … 1\n"))
        self.assertFalse(unknown.written)  # type: ignore[attr-defined]
        self.assertIn("unknown_field", [page.reason for page in unknown.pages])  # type: ignore[attr-defined]
        broken = _apage(
            9,
            [_answer("1:1", 9, "synth-bad")],
            {"answers": [{"key": 1, "lesson_title": "synth-les"}]},
        )
        refused = self.call("synth-p2-bad2", [_qpage(1, "1:1", "synth-q"), broken], [], _toc("## 一、synth-ch\nsynth-les … 1\n"))
        self.assertFalse(refused.written)  # type: ignore[attr-defined]
        self.assertIn("not_draft", [page.reason for page in refused.pages])  # type: ignore[attr-defined]
        self.assertEqual(len(self.approvals._items), 0)


class AnswerMetaScriptTest(unittest.TestCase):
    def test_build_request_reads_the_sibling_sidecar(self) -> None:
        meta = {
            "schema_version": 1,
            "pdf_page": 1,
            "default_lesson": "synth-les",
            "answers": [{"key": "a1", "question_key": "1:1", "lesson_title": "synth-les"}],
        }
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            questions = root / "questions"
            answers = root / "answers"
            folder = answers / "page_1.answers"
            questions.mkdir()
            folder.mkdir(parents=True)
            (questions / "page_1.questions.json").write_text(
                json.dumps({"stem": "synth-q"}),
                encoding="utf-8",
            )
            (questions / "page_1.answers-meta.json").write_text(
                json.dumps({"note": "synth-sidecar"}),
                encoding="utf-8",
            )
            (folder / "a.json").write_text(json.dumps({"text": "synth-a"}), encoding="utf-8")
            (folder / "page_1.answers-meta.json").write_text(
                json.dumps({"note": "synth-inside"}),
                encoding="utf-8",
            )
            (answers / "page_1.answers-meta.json").write_text(json.dumps(meta), encoding="utf-8")
            (root / "import-book.json").write_text(
                json.dumps(
                    {
                        "book_id": "synth-p2-meta",
                        "subject_id": "math",
                        "question_dir": "questions",
                        "answer_dir": "answers",
                        "pairs": [],
                    }
                ),
                encoding="utf-8",
            )
            book_id, body = build_request(str(root))
            self.assertEqual(book_id, "synth-p2-meta")
            pages = body["pages"]
            assert isinstance(pages, list)
            answer_page = next(page for page in pages if page["role"] == "answers")
            question_page = next(page for page in pages if page["role"] == "questions")
            self.assertEqual(answer_page["answers"], [{"text": "synth-a"}])
            self.assertEqual(answer_page["answer_meta"], meta)
            self.assertNotIn("answer_meta", question_page)
            text = json.dumps(body, ensure_ascii=False)
            self.assertNotIn("synth-inside", text)
            self.assertNotIn("synth-sidecar", text)
            (answers / "page_2.answers").mkdir()
            (answers / "page_2.answers" / "a.json").write_text(json.dumps({"text": "synth-b"}), encoding="utf-8")
            (answers / "page_2.answers-meta.json").write_text("{", encoding="utf-8")
            with self.assertRaises(ValueError) as caught:
                build_request(str(root))
            self.assertIn("无法读取", str(caught.exception))
            self.assertIn("没有发送请求", str(caught.exception))
