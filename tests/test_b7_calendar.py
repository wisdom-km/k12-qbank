"""Offline academic calendar. No HTTP and no database."""

from __future__ import annotations

import unittest
from datetime import date
from types import SimpleNamespace

from backend.identity.domain.academic_calendar import (
    CNY,
    current_term,
    resolve_student_grade,
    spring_start,
)


class AcademicCalendarTest(unittest.TestCase):
    def test_chinese_new_year_anchors_and_spring_mondays(self) -> None:
        self.assertEqual(CNY[2025], date(2025, 1, 29))
        self.assertEqual(CNY[2026], date(2026, 2, 17))
        self.assertEqual(CNY[2027], date(2027, 2, 6))
        self.assertEqual(spring_start(2025), date(2025, 2, 17))
        self.assertEqual(spring_start(2026), date(2026, 3, 2))
        opened = spring_start(2027)
        self.assertEqual(opened.weekday(), 0)
        self.assertLessEqual(abs((opened - date(2027, 2, 22)).days), 3)

    def test_current_term_splits_spring_and_fall(self) -> None:
        before = current_term(date(2026, 3, 1))
        self.assertEqual(before.academic_year, 2025)
        self.assertEqual(before.semester, 1)
        self.assertEqual(before.term_key, "2025-fall")
        self.assertIn("上", before.term_label)
        spring = current_term(date(2026, 3, 2))
        self.assertEqual(spring.term_key, "2026-spring")
        self.assertEqual(spring.semester, 2)
        self.assertIn("下", spring.term_label)
        still_spring = current_term(date(2026, 8, 31))
        self.assertEqual(still_spring.term_key, "2026-spring")
        self.assertEqual(still_spring.semester, 2)
        fall = current_term(date(2026, 9, 1))
        self.assertEqual(fall.term_key, "2026-fall")
        self.assertEqual(fall.academic_year, 2026)
        self.assertEqual(fall.semester, 1)
        self.assertIn("上", fall.term_label)

    def test_spring_override_moves_the_term_boundary(self) -> None:
        overrides = {"2026-spring": "2026-02-20"}
        self.assertEqual(spring_start(2026, overrides), date(2026, 2, 20))
        before = current_term(date(2026, 2, 19), overrides)
        self.assertEqual(before.term_key, "2025-fall")
        self.assertEqual(before.semester, 1)
        opened = current_term(date(2026, 2, 20), overrides)
        self.assertEqual(opened.term_key, "2026-spring")
        self.assertEqual(opened.semester, 2)
        self.assertIn("下", opened.term_label)

    def test_grade_follows_entry_year_offset_and_legacy_rows(self) -> None:
        day = date(2026, 9, 1)
        base = _student()
        promoted = resolve_student_grade(base, day, 12)
        self.assertEqual(promoted.grade_code, 8)
        self.assertFalse(promoted.graduated)
        self.assertFalse(promoted.legacy)
        self.assertIn("八年级", promoted.label)
        self.assertIn("上", promoted.label)
        held = resolve_student_grade(_student(grade_offset=-1), day, 12)
        self.assertEqual(held.grade_code, promoted.grade_code - 1)
        self.assertIn("七年级", held.label)
        skipped = resolve_student_grade(_student(grade_offset=1), day, 12)
        self.assertEqual(skipped.grade_code, promoted.grade_code + 1)
        self.assertIn("九年级", skipped.label)
        alumni = resolve_student_grade(
            _student(entry_grade_code=12, entry_academic_year=2024, grade_offset=0),
            day,
            12,
        )
        self.assertTrue(alumni.graduated)
        self.assertGreater(alumni.grade_code or 0, 12)
        self.assertIn("已毕业", alumni.label)
        self.assertIn("原高三", alumni.label)
        young = resolve_student_grade(
            _student(entry_grade_code=1, entry_academic_year=2026, grade_offset=-1),
            day,
            12,
        )
        self.assertFalse(young.graduated)
        self.assertEqual(young.grade_code, 1)
        self.assertIn("一年级", young.label)
        self.assertNotIn("已毕业", young.label)
        frozen = resolve_student_grade(_student(auto_promote=False, grade="旧七年级"), day, 12)
        self.assertTrue(frozen.legacy)
        self.assertEqual(frozen.label, "旧七年级")
        self.assertFalse(frozen.graduated)
        missing = resolve_student_grade(_student(entry_grade_code=None, grade="旧七年级"), day, 12)
        self.assertTrue(missing.legacy)
        self.assertEqual(missing.label, "旧七年级")


def _student(**overrides: object) -> SimpleNamespace:
    values: dict[str, object] = {
        "auto_promote": True,
        "entry_grade_code": 6,
        "entry_academic_year": 2024,
        "grade_offset": 0,
        "grade": "七年级",
    }
    values.update(overrides)
    return SimpleNamespace(**values)
