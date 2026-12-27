"""Review exposes normalized answer boxes and keeps the existing item keys."""

from __future__ import annotations

import unittest
from types import SimpleNamespace

from backend.kernel.result import Ok
from backend.practice.application.decide import review_paper
from backend.practice.domain.item import ItemBox, PracticeItem


class ReviewBoxesTest(unittest.TestCase):
    def test_boxes_are_top_left_fractions_and_old_rows_stay_empty(self) -> None:
        paper_id = "paper-synth-b14"
        boxed = PracticeItem(
            paper_id=paper_id,
            order_no=1,
            question_version_id="q-v1",
            answer_version_id="a-v1",
            stem_text="stem-synth",
            answer_text="2",
            page_no=1,
            boxes=(ItemBox(1, 1, 59.5, 84.2, 119.0, 84.2, "large"),),
        )
        plain = PracticeItem(
            paper_id=paper_id,
            order_no=2,
            question_version_id="q-v1",
            answer_version_id="a-v1",
            stem_text="stem-old",
            answer_text="2",
            page_no=2,
        )
        result = review_paper(
            paper_id=paper_id,
            actor_id="teacher-synth",
            actor_role="teacher",
            store=_Store(paper_id),
            auth=SimpleNamespace(allow=lambda *_: True),
            items=_Items((boxed, plain)),
            approvals=_Approvals(),
            decisions=_Decisions(),
            facts={},
            logger=_Log(),
            request_id="req-b14",
        )
        self.assertIsInstance(result, Ok)
        body = result.value
        self.assertEqual(
            set(body),
            {
                "paper_id",
                "threshold",
                "confirmed",
                "total",
                "correct",
                "done",
                "recheck_count",
                "recheck_orders",
                "adopt_preview",
                "mismatch_pages",
                "items",
            },
        )
        first = body["items"][0]
        self.assertEqual(
            set(first),
            {
                "order_no",
                "question_type",
                "stem",
                "standard_answer",
                "page_no",
                "intake_status",
                "stale",
                "suggestion",
                "decision",
                "boxes",
                "needs_recheck",
                "recheck_reason",
                "current_intake_id",
            },
        )
        self.assertEqual(
            first["boxes"],
            [{"page_no": 1, "box_no": 1, "x": 0.1, "y": 0.8, "w": 0.2, "h": 0.1, "kind": "large"}],
        )
        self.assertEqual(body["items"][1]["boxes"], [])


class _Store:
    def __init__(self, paper_id: str) -> None:
        self._paper = SimpleNamespace(
            paper_id=paper_id, teacher_id="teacher-synth", student_id="student-synth", subject_id="math"
        )

    def get_paper(self, paper_id: str) -> object:
        return self._paper


class _Items:
    def __init__(self, rows: tuple[PracticeItem, ...]) -> None:
        self._rows = rows

    def items_of(self, paper_id: str) -> tuple[PracticeItem, ...]:
        return self._rows


class _Approvals:
    def read_snapshot(self, question_version_id: str) -> None:
        return None


class _Decisions:
    def currents(self, paper_id: str) -> tuple[object, ...]:
        return ()


class _Log:
    def log(self, event: object) -> None:
        return None
