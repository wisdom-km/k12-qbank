"""Offline school calendar. Stdlib only. No network and no third-party package.

Chinese New Year dates for 2000–2060 are the Gregorian day of 正月初一.
Years outside that table are not invented: spring falls back only so a
far-future clock still returns a term instead of crashing a read.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Mapping

# (year, month, day) of 正月初一. Source checked against the public 2000–2060 table.
_CNY_YMD: tuple[tuple[int, int, int], ...] = (
    (2000, 2, 5), (2001, 1, 24), (2002, 2, 12), (2003, 2, 1), (2004, 1, 22),
    (2005, 2, 9), (2006, 1, 29), (2007, 2, 18), (2008, 2, 7), (2009, 1, 26),
    (2010, 2, 14), (2011, 2, 3), (2012, 1, 23), (2013, 2, 10), (2014, 1, 31),
    (2015, 2, 19), (2016, 2, 8), (2017, 1, 28), (2018, 2, 16), (2019, 2, 5),
    (2020, 1, 25), (2021, 2, 12), (2022, 2, 1), (2023, 1, 22), (2024, 2, 10),
    (2025, 1, 29), (2026, 2, 17), (2027, 2, 6), (2028, 1, 26), (2029, 2, 13),
    (2030, 2, 3), (2031, 1, 23), (2032, 2, 11), (2033, 1, 31), (2034, 2, 19),
    (2035, 2, 8), (2036, 1, 28), (2037, 2, 15), (2038, 2, 4), (2039, 1, 24),
    (2040, 2, 12), (2041, 2, 1), (2042, 1, 22), (2043, 2, 10), (2044, 1, 30),
    (2045, 2, 17), (2046, 2, 6), (2047, 1, 26), (2048, 2, 14), (2049, 2, 2),
    (2050, 1, 23), (2051, 2, 11), (2052, 2, 1), (2053, 2, 19), (2054, 2, 8),
    (2055, 1, 28), (2056, 2, 15), (2057, 2, 4), (2058, 1, 24), (2059, 2, 12),
    (2060, 2, 2),
)
CNY: dict[int, date] = {year: date(year, month, day) for year, month, day in _CNY_YMD}

GRADE_NAMES: dict[int, str] = {
    1: "一年级",
    2: "二年级",
    3: "三年级",
    4: "四年级",
    5: "五年级",
    6: "六年级",
    7: "七年级",
    8: "八年级",
    9: "九年级",
    10: "高一",
    11: "高二",
    12: "高三",
}


@dataclass(frozen=True)
class Term:
    academic_year: int
    semester: int
    term_key: str
    term_label: str


@dataclass(frozen=True)
class GradeView:
    label: str
    graduated: bool
    legacy: bool
    grade_code: int | None
    academic_year: int
    semester: int
    term_key: str
    term_label: str


def nearest_monday(day: date) -> date:
    """Snap to the closer Monday. A Friday moves forward. A Thursday moves back."""
    weekday = day.weekday()
    if weekday == 0:
        return day
    forward = 7 - weekday
    back = weekday
    if forward < back:
        return day + timedelta(days=forward)
    return day - timedelta(days=back)


def spring_start(year: int, overrides: Mapping[str, str] | None = None) -> date:
    """Spring opening day. An override wins. Otherwise 正月初一 plus 16 days, then Monday."""
    chosen = _override(overrides, f"{year}-spring")
    if chosen is not None:
        return chosen
    lunar = CNY.get(year)
    if lunar is None:
        lunar = date(year, 2, 17)
    return nearest_monday(lunar + timedelta(days=16))


def fall_start(year: int, overrides: Mapping[str, str] | None = None) -> date:
    """Fall opening day. Default is 1 September. An override wins."""
    chosen = _override(overrides, f"{year}-fall")
    if chosen is not None:
        return chosen
    return date(year, 9, 1)


def current_term(today: date, overrides: Mapping[str, str] | None = None) -> Term:
    """Return the term that contains today.

    Fall is semester 1 and owns the academic year. Spring is semester 2 of the
    academic year that started the previous fall. January before spring is still
    that previous fall.
    """
    spring = spring_start(today.year, overrides)
    fall = fall_start(today.year, overrides)
    if today < spring:
        year = today.year - 1
        return Term(year, 1, f"{year}-fall", f"{year}-{today.year} 上")
    if today < fall:
        year = today.year - 1
        return Term(year, 2, f"{today.year}-spring", f"{year}-{today.year} 下")
    year = today.year
    return Term(year, 1, f"{year}-fall", f"{year}-{year + 1} 上")


def resolve_student_grade(
    student: object,
    today: date,
    max_grade_code: int,
    overrides: Mapping[str, str] | None = None,
) -> GradeView:
    """Live grade label. Missing entry data and auto_promote false keep student.grade."""
    term = current_term(today, overrides)
    auto = bool(getattr(student, "auto_promote", True))
    entry_grade = getattr(student, "entry_grade_code", None)
    entry_year = getattr(student, "entry_academic_year", None)
    if not auto or entry_grade is None or entry_year is None:
        return GradeView(
            label=str(getattr(student, "grade", "") or ""),
            graduated=False,
            legacy=True,
            grade_code=None,
            academic_year=term.academic_year,
            semester=term.semester,
            term_key=term.term_key,
            term_label=term.term_label,
        )
    offset = int(getattr(student, "grade_offset", 0) or 0)
    computed = int(entry_grade) + (term.academic_year - int(entry_year)) + offset
    if computed > max_grade_code:
        return GradeView(
            label=f"已毕业（原{grade_name(max_grade_code)}）",
            graduated=True,
            legacy=False,
            grade_code=computed,
            academic_year=term.academic_year,
            semester=term.semester,
            term_key=term.term_key,
            term_label=term.term_label,
        )
    shown = computed if computed >= 1 else 1
    half = "上" if term.semester == 1 else "下"
    return GradeView(
        label=f"{grade_name(shown)}{half}",
        graduated=False,
        legacy=False,
        grade_code=shown,
        academic_year=term.academic_year,
        semester=term.semester,
        term_key=term.term_key,
        term_label=term.term_label,
    )


def grade_name(code: int) -> str:
    return GRADE_NAMES.get(code, "一年级")


def entry_academic_year(enrolled_on: date, overrides: Mapping[str, str] | None = None) -> int:
    """The fall year of the term that contains the enrollment date."""
    return current_term(enrolled_on, overrides).academic_year


def _override(overrides: Mapping[str, str] | None, key: str) -> date | None:
    if not overrides:
        return None
    raw = overrides.get(key)
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None
