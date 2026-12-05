"""In-memory exam scores and reviews. Tests and the empty-DSN process use this."""

from __future__ import annotations

import threading

from backend.practice.domain.report import ExamScore, ReportReview


class MemoryReports:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._scores: dict[str, ExamScore] = {}
        self._reviews: dict[tuple[str, str, str], ReportReview] = {}

    def scores_of(self, student_id: str, subject_id: str) -> tuple[ExamScore, ...]:
        with self._lock:
            rows = [
                row
                for row in self._scores.values()
                if row.student_id == student_id and row.subject_id == subject_id
            ]
        rows.sort(key=lambda row: (row.taken_on, row.score_id))
        return tuple(rows)

    def score_of(self, student_id: str, score_id: str) -> ExamScore | None:
        with self._lock:
            found = self._scores.get(score_id)
            if found is None or found.student_id != student_id:
                return None
            return found

    def insert_score(self, row: ExamScore) -> None:
        with self._lock:
            self._scores[row.score_id] = row

    def delete_score(self, student_id: str, score_id: str) -> bool:
        with self._lock:
            found = self._scores.get(score_id)
            if found is None or found.student_id != student_id:
                return False
            del self._scores[score_id]
            return True

    def review_of(self, student_id: str, subject_id: str, term_key: str = "") -> ReportReview | None:
        with self._lock:
            return self._reviews.get((student_id, subject_id, term_key))

    def reviews_for(self, student_id: str, subject_id: str) -> tuple[ReportReview, ...]:
        with self._lock:
            rows = [
                row
                for (stored_student, stored_subject, _term), row in self._reviews.items()
                if stored_student == student_id and stored_subject == subject_id
            ]
        rows.sort(key=lambda row: (row.term_key, row.updated_at.isoformat()))
        return tuple(rows)

    def save_review(self, row: ReportReview) -> None:
        with self._lock:
            self._reviews[(row.student_id, row.subject_id, row.term_key)] = row

    def drop_student(self, student_id: str) -> None:
        with self._lock:
            self._scores = {key: row for key, row in self._scores.items() if row.student_id != student_id}
            self._reviews = {
                key: row for key, row in self._reviews.items() if row.student_id != student_id
            }
