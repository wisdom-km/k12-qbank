"""Stored exam scores and one teacher review. No student name field."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class ExamScore:
    score_id: str
    student_id: str
    subject_id: str
    source: str
    title: str
    score: float
    max_score: float
    taken_on: str
    recorded_by: str
    created_at: datetime
    grade_snapshot: str = ""
    term_key: str = ""


@dataclass(frozen=True)
class ReportReview:
    student_id: str
    subject_id: str
    teacher_rating: int | None
    ability_scores: dict[str, int]
    strengths: str
    weaknesses: str
    suggestions: str
    updated_by: str
    updated_at: datetime
    term_key: str = ""
