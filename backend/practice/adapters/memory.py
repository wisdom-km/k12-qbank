"""In-memory papers and confirmations. Replacing a review version keeps the issued snapshot."""

from __future__ import annotations

import threading
from collections.abc import Sequence
from dataclasses import replace

from backend.kernel.result import Err, StoreFault
from backend.practice.domain.confirm import (
    Confirmation,
    ConfirmationScope,
    PendingAnswer,
    decide_commit,
    scope_of,
)
from backend.practice.domain.paper import Paper


class MemoryAuth:
    def __init__(self) -> None:
        self._allowed: set[tuple[str, str, str]] = set()

    def grant(self, teacher_id: str, student_id: str, subject_id: str) -> None:
        self._allowed.add((teacher_id, student_id, subject_id))

    def allow(self, teacher_id: str, student_id: str, subject_id: str) -> bool:
        return (teacher_id, student_id, subject_id) in self._allowed


class MemoryPractice:
    def __init__(self) -> None:
        self._papers: dict[str, Paper] = {}
        self._by_scope: dict[ConfirmationScope, Confirmation] = {}
        self._slots: dict[tuple[str, str, str], ConfirmationScope] = {}
        self._answers: dict[str, PendingAnswer] = {}
        self._commit_lock = threading.Lock()

    def add_paper(self, paper: Paper) -> None:
        with self._commit_lock:
            self._papers[paper.paper_id] = paper

    def replace_paper(self, paper: Paper) -> None:
        with self._commit_lock:
            current = self._papers.get(paper.paper_id)
            if current is None:
                raise StoreFault("paper_not_found")
            self._papers[paper.paper_id] = replace(paper, teacher_id=current.teacher_id)

    def get_paper(self, paper_id: str) -> Paper | None:
        with self._commit_lock:
            return self._papers.get(paper_id)

    def require_paper(self, paper_id: str) -> Paper:
        found = self.get_paper(paper_id)
        if found is None:
            raise StoreFault("paper_not_found")
        return found

    def paper_count(self) -> int:
        with self._commit_lock:
            return len(self._papers)

    def list_papers(self) -> tuple[Paper, ...]:
        with self._commit_lock:
            return tuple(self._papers.values())

    def has_papers(self, teacher_id: str = "") -> bool:
        """Any paper at all, or any paper of this teacher."""
        return any(not teacher_id or paper.teacher_id == teacher_id for paper in self.list_papers())

    def list_papers_for_students(self, student_ids: Sequence[str]) -> tuple[Paper, ...]:
        """Same insertion order as list_papers, limited to these students."""
        wanted = {str(item) for item in student_ids if str(item).strip()}
        with self._commit_lock:
            return tuple(paper for paper in self._papers.values() if paper.student_id in wanted)

    def reassign(self, paper_ids: Sequence[str], from_teacher_id: str, to_teacher_id: str) -> tuple[str, ...]:
        """Give these papers to another teacher. Saving a paper never changes its teacher, only this does."""
        moved: list[str] = []
        with self._commit_lock:
            for paper_id in paper_ids:
                paper = self._papers.get(paper_id)
                if paper is None or paper.teacher_id != from_teacher_id:
                    continue
                self._papers[paper_id] = replace(paper, teacher_id=to_teacher_id)
                moved.append(paper_id)
        return tuple(sorted(moved))

    def drop_student(self, student_id: str) -> tuple[str, ...]:
        with self._commit_lock:
            gone = [paper.paper_id for paper in self._papers.values() if paper.student_id == student_id]
            file_ids = [str(paper.file_id) for paper in self._papers.values() if paper.student_id == student_id and paper.file_id]
            self._papers = {key: paper for key, paper in self._papers.items() if paper.student_id != student_id}
            self._answers = {key: row for key, row in self._answers.items() if row.paper_id not in gone}
            self._by_scope = {key: row for key, row in self._by_scope.items() if key.paper_id not in gone}
            self._slots = {key: scope for key, scope in self._slots.items() if key[0] not in gone}
        return tuple(file_ids)

    def find_paper_by_file(self, file_id: str) -> Paper | None:
        with self._commit_lock:
            for paper in self._papers.values():
                if paper.file_id == file_id:
                    return paper
            return None

    def find_answer_for_paper(self, paper_id: str) -> PendingAnswer | None:
        with self._commit_lock:
            for answer in self._answers.values():
                if answer.paper_id == paper_id:
                    return answer
            return None

    def find_answer_for_review(
        self, paper_id: str, sub_question_id: str, review_version_id: str
    ) -> PendingAnswer | None:
        with self._commit_lock:
            for answer in self._answers.values():
                if (
                    answer.paper_id == paper_id
                    and answer.sub_question_id == sub_question_id
                    and answer.review_version_id == review_version_id
                ):
                    return answer
            return None

    def set_review_version(self, paper_id: str, review_version_id: str) -> None:
        with self._commit_lock:
            current = self._papers.get(paper_id)
            if current is None:
                raise StoreFault("paper_not_found")
            self._papers[paper_id] = replace(current, review_version_id=review_version_id)

    def insert_confirmation(self, record: Confirmation) -> None:
        """Insert one row. A taken review slot raises slot_conflict."""
        slot = (record.paper_id, record.sub_question_id, record.review_version_id)
        scope = scope_of(record)
        with self._commit_lock:
            held = self._slots.get(slot)
            if held is not None and held != scope:
                raise StoreFault("slot_conflict")
            self._by_scope[scope] = record
            self._slots[slot] = scope

    def get_confirmation(self, scope: ConfirmationScope) -> Confirmation | None:
        with self._commit_lock:
            return self._by_scope.get(scope)

    def find_slot(self, paper_id: str, sub_question_id: str, review_version_id: str) -> ConfirmationScope | None:
        with self._commit_lock:
            return self._slots.get((paper_id, sub_question_id, review_version_id))

    def put_answer(self, answer: PendingAnswer) -> None:
        with self._commit_lock:
            self._answers[answer.fixture_answer_id] = answer

    def place_issued(self, paper: Paper, answer: PendingAnswer) -> None:
        """Write the paper and the answer under the same lock, or write neither."""
        with self._commit_lock:
            if not _issue_inputs_ok(paper, answer):
                raise ValueError("incomplete issue")
            self._papers[paper.paper_id] = paper
            self._answers[answer.fixture_answer_id] = answer

    def place_paper(self, paper: Paper) -> None:
        with self._commit_lock:
            if not paper.item_order:
                raise ValueError("incomplete issue")
            self._papers[paper.paper_id] = paper

    def commit_confirmation(self, record: Confirmation) -> Confirmation | Err:
        """One lock covers the replay, the answer, the review version, the slot, and the insert."""
        with self._commit_lock:
            paper = self._papers.get(record.paper_id)
            scope = scope_of(record)
            existing = self._by_scope.get(scope)
            answer = self._answers.get(record.fixture_answer_id)
            slot = (record.paper_id, record.sub_question_id, record.review_version_id)
            held = self._slots.get(slot)
            slot_taken = held is not None and held != scope
            placed = decide_commit(
                paper=paper,
                existing=existing,
                answer=answer,
                slot_taken=slot_taken,
                record=record,
            )
            if isinstance(placed, Err):
                return placed
            placed_scope = scope_of(placed)
            if placed_scope not in self._by_scope:
                self._by_scope[placed_scope] = placed
                self._slots[slot] = placed_scope
            return placed

    def confirmation_count(self) -> int:
        with self._commit_lock:
            return len(self._by_scope)

    def list_confirmations(self) -> tuple[Confirmation, ...]:
        with self._commit_lock:
            return tuple(self._by_scope.values())

    def remove_unused(self, paper_id: str) -> None:
        """Drop the paper and its attempts. A confirmation keeps both."""
        with self._commit_lock:
            if paper_id not in self._papers:
                raise StoreFault("paper_not_found")
            if any(row.paper_id == paper_id for row in self._by_scope.values()):
                raise StoreFault("paper_in_use")
            del self._papers[paper_id]
            self._answers = {
                key: answer for key, answer in self._answers.items() if answer.paper_id != paper_id
            }


def _issue_inputs_ok(paper: Paper, answer: PendingAnswer) -> bool:
    return bool(
        paper.item_order
        and answer.fixture_answer_id
        and answer.sub_question_id
        and answer.paper_id == paper.paper_id
        and answer.sub_question_id in paper.item_order
        and answer.student_id == paper.student_id
        and answer.review_version_id == paper.review_version_id
    )
