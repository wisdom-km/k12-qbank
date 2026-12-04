"""Local grading. Unreadable is not marked wrong."""

from __future__ import annotations

import unittest

from backend.ai.domain.grade import grade_local
from backend.ai.domain.payload import PAGE_H, parse_transcribe, relative_box


class LocalGradeTest(unittest.TestCase):
    def test_choice_ignores_case(self) -> None:
        graded = grade_local("single_choice", "A", "a", False, 0)
        self.assertIsNotNone(graded)
        assert graded is not None
        self.assertEqual(graded.verdict, "correct")

    def test_choice_folds_fullwidth(self) -> None:
        graded = grade_local("single_choice", "A", "Ａ", False, 0)
        self.assertIsNotNone(graded)
        assert graded is not None
        self.assertEqual(graded.verdict, "correct")

    def test_choice_ignores_spaces(self) -> None:
        graded = grade_local("multiple_choice", "AB", "A B", False, 0)
        self.assertIsNotNone(graded)
        assert graded is not None
        self.assertEqual(graded.verdict, "correct")

    def test_choice_sorts_multiple_letters(self) -> None:
        graded = grade_local("multiple_choice", "AC", "C,A", False, 0)
        self.assertIsNotNone(graded)
        assert graded is not None
        self.assertEqual(graded.verdict, "correct")

    def test_fill_negative(self) -> None:
        graded = grade_local("fill_blank", "-3", "－3", False, 1)
        self.assertIsNotNone(graded)
        assert graded is not None
        self.assertEqual(graded.verdict, "correct")
        self.assertEqual(graded.reason, "与标准答案一致")

    def test_fill_decimal(self) -> None:
        graded = grade_local("fill_blank", "3.14", "３．１４", False, 1)
        self.assertIsNotNone(graded)
        assert graded is not None
        self.assertEqual(graded.verdict, "correct")

    def test_unreadable_is_unsure_and_not_wrong(self) -> None:
        graded = grade_local("single_choice", "A", "", True, 0)
        self.assertIsNotNone(graded)
        assert graded is not None
        self.assertEqual(graded.verdict, "unsure")
        self.assertEqual(graded.reason, "看不清")

    def test_fill_partial_when_one_blank_matches(self) -> None:
        graded = grade_local("fill_blank", "1\n2", "1\n9", False, 2)
        self.assertIsNotNone(graded)
        assert graded is not None
        self.assertEqual(graded.verdict, "partial")
        self.assertEqual(graded.reason, "部分空与标准答案一致")

    def test_mixed_fill_goes_to_the_model(self) -> None:
        self.assertIsNone(grade_local("fill_blank", "3", "约 3", False, 1))
        self.assertIsNone(grade_local("solution", "2", "2", False, 0))

    def test_relative_box_uses_the_top_of_the_page(self) -> None:
        box = relative_box(0, 0, PAGE_H, 10)
        self.assertGreater(box.y, 0.9)

    def test_transcribe_parse_rejects_a_missing_item(self) -> None:
        from backend.ai.domain.model import ModelFault

        with self.assertRaises(ModelFault) as caught:
            parse_transcribe(
                {"items": [{"order_no": 1, "transcription": "2", "unreadable": False, "confidence": 0.5}]},
                (1, 2),
            )
        self.assertEqual(caught.exception.code, "model_output_invalid")

    def test_transcribe_accepts_extra_keys_and_numeric_strings(self) -> None:
        parsed = parse_transcribe(
            {
                "note": "extra",
                "items": [
                    {
                        "order_no": "1",
                        "transcription": "2",
                        "unreadable": False,
                        "confidence": "0.95",
                        "extra": "ok",
                    }
                ],
            },
            (1,),
        )
        self.assertEqual(parsed.items[0].order_no, 1)
        self.assertEqual(parsed.items[0].confidence, 0.95)
        self.assertEqual(parsed.items[0].transcription, "2")

    def test_transcribe_still_rejects_a_missing_field_or_a_bool(self) -> None:
        from backend.ai.domain.model import ModelFault

        with self.assertRaises(ModelFault) as missing:
            parse_transcribe(
                {"items": [{"order_no": "1", "transcription": "2", "confidence": "0.95"}]},
                (1,),
            )
        self.assertEqual(missing.exception.code, "model_output_invalid")
        with self.assertRaises(ModelFault) as flagged:
            parse_transcribe(
                {
                    "items": [
                        {"order_no": True, "transcription": "2", "unreadable": False, "confidence": 0.5}
                    ]
                },
                (1,),
            )
        self.assertEqual(flagged.exception.code, "model_output_invalid")
        with self.assertRaises(ModelFault) as wide:
            parse_transcribe(
                {
                    "items": [
                        {"order_no": 1, "transcription": "2", "unreadable": False, "confidence": "1.2"}
                    ]
                },
                (1,),
            )
        self.assertEqual(wide.exception.code, "model_output_invalid")

    def test_judge_accepts_an_extra_note_and_rejects_a_bad_verdict(self) -> None:
        from backend.ai.domain.model import ModelFault
        from backend.ai.domain.payload import parse_judge

        parsed = parse_judge(
            {
                "note": "extra",
                "items": [{"order_no": "1", "verdict": "partial", "reason": "步骤对了", "extra": "ok"}],
            },
            (1,),
        )
        self.assertEqual(parsed.items[0].order_no, 1)
        self.assertEqual(parsed.items[0].verdict, "partial")
        with self.assertRaises(ModelFault) as caught:
            parse_judge({"items": [{"order_no": 1, "verdict": "wrong", "reason": "步骤"}]}, (1,))
        self.assertEqual(caught.exception.code, "model_output_invalid")
        with self.assertRaises(ModelFault) as blank:
            parse_judge({"items": [{"order_no": 1, "verdict": "correct", "reason": "  "}]}, (1,))
        self.assertEqual(blank.exception.code, "model_output_invalid")
