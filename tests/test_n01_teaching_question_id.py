"""N01: a lesson plan accepts the ids that book import really writes."""

from __future__ import annotations

import unittest

from backend.catalog.domain.book_key import namespaced_key
from backend.practice.domain.teaching import clean_steps


def _step(question_id: str) -> dict[str, object]:
    return {"step_type": "question", "title": "例题", "question_version_id": question_id, "reveal_answer": False}


class TeachingQuestionIdTest(unittest.TestCase):
    def test_step_is_kept_when_question_comes_from_an_imported_book(self) -> None:
        stored = "qv-" + namespaced_key("demo-g7a-rational", 1, "1:1").replace(":", "-")
        self.assertIn(".", stored)
        steps, problem = clean_steps([_step(stored)])
        self.assertEqual(problem, "")
        self.assertEqual(steps[0]["question_version_id"], stored)  # type: ignore[index]

    def test_step_is_refused_when_question_id_has_a_path_or_space(self) -> None:
        for bad in ("../q-v1", "q v1", "", "q" * 81):
            with self.subTest(bad=bad):
                steps, problem = clean_steps([_step(bad)])
                self.assertIsNone(steps)
                self.assertEqual(problem, "步骤不合法")


if __name__ == "__main__":
    unittest.main()
