"""Per-type counts and the real-page gate. A short sample is not called passing."""

from __future__ import annotations

import unittest

from backend.ai.domain.accuracy import measure
from backend.ai.domain.records import Run, Suggestion
from backend.practice.domain.decision import TeacherDecision


class AccuracySampleTest(unittest.TestCase):
    def test_by_type_and_pending_validation_under_twenty_pages(self) -> None:
        runs = []
        decisions = []
        for index in range(3):
            run_id = "run-real-" + str(index)
            runs.append(_run(run_id, "intake-real-" + str(index), "volcengine", 1))
            decisions.append(_decision("decision-real-" + str(index), run_id, "paper-synth", 1, "incorrect"))
        runs.append(_run("run-mock", "intake-mock", "mock", 1))
        decisions.append(_decision("decision-mock", "run-mock", "paper-synth", 1, "correct"))
        report = measure(
            runs,
            decisions,
            provider="",
            model="",
            current_threshold=0.6,
            type_of=lambda paper_id, order_no: "fill_blank",
        )
        by_type = {row["question_type"]: row for row in report["by_type"]}
        self.assertEqual(set(by_type), {"single_choice", "multiple_choice", "fill_blank", "solution", "composite"})
        blank = by_type["fill_blank"]
        self.assertEqual(blank["suggested"], 4)
        self.assertEqual(blank["confirmed"], 4)
        self.assertEqual(blank["matched"], 1)
        self.assertEqual(blank["false_confident"], 3)
        self.assertEqual(blank["accuracy"], 0.25)
        self.assertEqual(by_type["solution"]["suggested"], 0)
        sample = report["sample_status"]
        self.assertEqual(sample["state"], "pending_validation")
        self.assertEqual(sample["real_pages"], 3)
        self.assertEqual(sample["mock_pages"], 1)
        self.assertEqual(sample["label"], "待验证（当前 3 / 20 页）")
        self.assertNotIn("达标", sample["label"])

    def test_twenty_pages_are_in_range_without_a_pass_claim(self) -> None:
        runs = []
        decisions = []
        for index in range(20):
            run_id = "run-ready-" + str(index)
            runs.append(_run(run_id, "intake-ready-" + str(index), "volcengine", 1))
            decisions.append(_decision("decision-ready-" + str(index), run_id, "paper-synth", 1, "correct"))
        report = measure(runs, decisions, provider="", model="", current_threshold=0.6, type_of=lambda _paper, _order: "solution")
        sample = report["sample_status"]
        self.assertEqual(sample["state"], "in_range")
        self.assertEqual(sample["real_pages"], 20)
        self.assertEqual(sample["label"], "已收集 20 页（目标 20–50）")
        self.assertNotIn("达标", sample["label"])

    def test_without_items_the_five_types_stay_zero(self) -> None:
        report = measure((), (), provider="", model="", current_threshold=0.6)
        self.assertTrue(all(row["suggested"] == 0 and row["false_confident"] == 0 for row in report["by_type"]))
        self.assertEqual(report["sample_status"]["state"], "pending_validation")
        self.assertEqual(report["sample_status"]["real_pages"], 0)


def _run(run_id: str, intake_id: str, provider: str, order_no: int) -> Run:
    return Run(
        run_id=run_id,
        intake_id=intake_id,
        provider=provider,
        model="synth-model",
        prompt_version="transcribe-v1/judge-v1",
        status="succeeded",
        suggestions=(
            Suggestion(
                run_id=run_id,
                paper_id="paper-synth",
                order_no=order_no,
                transcription="2",
                unreadable=False,
                confidence=0.9,
                verdict="correct",
                reason="一致",
                judged_by="model",
            ),
        ),
    )


def _decision(decision_id: str, run_id: str, paper_id: str, order_no: int, verdict: str) -> TeacherDecision:
    return TeacherDecision(
        decision_id=decision_id,
        paper_id=paper_id,
        order_no=order_no,
        verdict=verdict,
        source="revised",
        decided_by="teacher-synth",
        decided_at="2026-12-06T00:00:00Z",
        ai_run_id=run_id,
        ai_verdict="correct",
        ai_confidence=0.9,
    )
