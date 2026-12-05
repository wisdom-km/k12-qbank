"""PostgreSQL exam scores and reviews. SQL stays in this file."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import datetime
from typing import Any, TypeVar

from backend.practice.domain.report import ExamScore, ReportReview

T = TypeVar("T")


class PgReports:
    def __init__(self, pool: object) -> None:
        self._pool = pool

    def scores_of(self, student_id: str, subject_id: str) -> tuple[ExamScore, ...]:
        def work(conn: Any) -> tuple[ExamScore, ...]:
            rows = conn.execute(
                """
                SELECT score_id, student_id, subject_id, source, title, score, max_score,
                       taken_on, recorded_by, created_at, grade_snapshot, term_key
                FROM student_exam_scores
                WHERE student_id = %s AND subject_id = %s
                ORDER BY taken_on, score_id
                """,
                (student_id, subject_id),
            ).fetchall()
            return tuple(_score(row) for row in rows)

        return _run(self._pool, work)

    def score_of(self, student_id: str, score_id: str) -> ExamScore | None:
        def work(conn: Any) -> ExamScore | None:
            row = conn.execute(
                """
                SELECT score_id, student_id, subject_id, source, title, score, max_score,
                       taken_on, recorded_by, created_at, grade_snapshot, term_key
                FROM student_exam_scores
                WHERE student_id = %s AND score_id = %s
                """,
                (student_id, score_id),
            ).fetchone()
            if row is None:
                return None
            return _score(row)

        return _run(self._pool, work)

    def insert_score(self, row: ExamScore) -> None:
        def work(conn: Any) -> None:
            conn.execute(
                """
                INSERT INTO student_exam_scores (
                    score_id, student_id, subject_id, source, title, score, max_score,
                    taken_on, recorded_by, created_at, grade_snapshot, term_key
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    row.score_id,
                    row.student_id,
                    row.subject_id,
                    row.source,
                    row.title,
                    row.score,
                    row.max_score,
                    row.taken_on,
                    row.recorded_by,
                    row.created_at,
                    row.grade_snapshot,
                    row.term_key,
                ),
            )

        _run(self._pool, work)

    def delete_score(self, student_id: str, score_id: str) -> bool:
        def work(conn: Any) -> bool:
            deleted = conn.execute(
                """
                DELETE FROM student_exam_scores
                WHERE student_id = %s AND score_id = %s
                """,
                (student_id, score_id),
            )
            return int(deleted.rowcount) > 0

        return _run(self._pool, work)

    def review_of(self, student_id: str, subject_id: str, term_key: str = "") -> ReportReview | None:
        def work(conn: Any) -> ReportReview | None:
            row = conn.execute(
                """
                SELECT student_id, subject_id, teacher_rating, ability_scores, strengths,
                       weaknesses, suggestions, updated_by, updated_at, term_key
                FROM student_report_reviews
                WHERE student_id = %s AND subject_id = %s AND term_key = %s
                """,
                (student_id, subject_id, term_key),
            ).fetchone()
            if row is None:
                return None
            return _review(row)

        return _run(self._pool, work)

    def reviews_for(self, student_id: str, subject_id: str) -> tuple[ReportReview, ...]:
        def work(conn: Any) -> tuple[ReportReview, ...]:
            rows = conn.execute(
                """
                SELECT student_id, subject_id, teacher_rating, ability_scores, strengths,
                       weaknesses, suggestions, updated_by, updated_at, term_key
                FROM student_report_reviews
                WHERE student_id = %s AND subject_id = %s
                ORDER BY term_key, updated_at
                """,
                (student_id, subject_id),
            ).fetchall()
            return tuple(_review(row) for row in rows)

        return _run(self._pool, work)

    def save_review(self, row: ReportReview) -> None:
        def work(conn: Any) -> None:
            conn.execute(
                """
                INSERT INTO student_report_reviews (
                    student_id, subject_id, teacher_rating, ability_scores, strengths,
                    weaknesses, suggestions, updated_by, updated_at, term_key
                )
                VALUES (%s, %s, %s, %s::jsonb, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (student_id, subject_id, term_key) DO UPDATE SET
                    teacher_rating = EXCLUDED.teacher_rating,
                    ability_scores = EXCLUDED.ability_scores,
                    strengths = EXCLUDED.strengths,
                    weaknesses = EXCLUDED.weaknesses,
                    suggestions = EXCLUDED.suggestions,
                    updated_by = EXCLUDED.updated_by,
                    updated_at = EXCLUDED.updated_at
                """,
                (
                    row.student_id,
                    row.subject_id,
                    row.teacher_rating,
                    json.dumps(row.ability_scores, ensure_ascii=True, separators=(",", ":")),
                    row.strengths,
                    row.weaknesses,
                    row.suggestions,
                    row.updated_by,
                    row.updated_at,
                    row.term_key,
                ),
            )

        _run(self._pool, work)

    def drop_student(self, student_id: str) -> None:
        def work(conn: Any) -> None:
            conn.execute("DELETE FROM student_exam_scores WHERE student_id = %s", (student_id,))
            conn.execute("DELETE FROM student_report_reviews WHERE student_id = %s", (student_id,))

        _run(self._pool, work)


def _score(row: tuple[object, ...]) -> ExamScore:
    created = row[9]
    moment = created if isinstance(created, datetime) else datetime.fromisoformat(str(created))
    return ExamScore(
        score_id=str(row[0]),
        student_id=str(row[1]),
        subject_id=str(row[2]),
        source=str(row[3]),
        title=str(row[4]),
        score=float(row[5]),
        max_score=float(row[6]),
        taken_on=str(row[7]),
        recorded_by=str(row[8]),
        created_at=moment,
        grade_snapshot="" if len(row) < 11 or row[10] is None else str(row[10]),
        term_key="" if len(row) < 12 or row[11] is None else str(row[11]),
    )


def _review(row: tuple[object, ...]) -> ReportReview:
    raw = row[3]
    if isinstance(raw, str):
        parsed = json.loads(raw)
    elif isinstance(raw, dict):
        parsed = raw
    else:
        parsed = {}
    scores = {str(key): int(value) for key, value in parsed.items()}
    updated = row[8]
    moment = updated if isinstance(updated, datetime) else datetime.fromisoformat(str(updated))
    rating = None if row[2] is None else int(row[2])
    return ReportReview(
        student_id=str(row[0]),
        subject_id=str(row[1]),
        teacher_rating=rating,
        ability_scores=scores,
        strengths=str(row[4] or ""),
        weaknesses=str(row[5] or ""),
        suggestions=str(row[6] or ""),
        updated_by=str(row[7]),
        updated_at=moment,
        term_key="" if len(row) < 10 or row[9] is None else str(row[9]),
    )


def _run(pool: object, work: Callable[[Any], T]) -> T:
    with pool.connection() as conn:  # type: ignore[attr-defined]
        with conn.transaction():
            return work(conn)
