"""An empty paper can be deleted. A received page or a grade cannot."""

from __future__ import annotations

import os
import unittest
from dataclasses import replace

from backend.kernel.log_event import LogEvent
from backend.kernel.result import Err, Ok, StoreFault
from backend.practice.adapters.memory import MemoryAuth, MemoryPractice
from backend.practice.adapters.memory_decision import MemoryDecisions
from backend.practice.adapters.memory_intake import MemoryIntake
from backend.practice.adapters.memory_items import MemoryPracticeItems
from backend.practice.application.delete_paper import delete_unused_paper
from backend.practice.domain.confirm import Confirmation, OperationKey, PendingAnswer
from backend.practice.domain.decision import TeacherDecision
from backend.practice.domain.intake_page import IntakePage
from backend.practice.domain.item import ItemBox, PracticeItem
from backend.practice.domain.paper import Paper
from http_client import signed_client

_IN_USE = "已收卷或已有批改记录的卷不能删除"
_ACTOR = "teacher-synth"
_STUDENT = "student-synth-p3a"


class _Log:
    def __init__(self) -> None:
        self.events: list[LogEvent] = []

    def log(self, event: LogEvent) -> None:
        self.events.append(event)


def _paper(paper_id: str, teacher_id: str = _ACTOR, student_id: str = _STUDENT) -> Paper:
    return Paper(
        paper_id=paper_id,
        teacher_id=teacher_id,
        student_id=student_id,
        subject_id="math",
        question_version_id="q-v1",
        answer_version_id="a-v1",
        asset_ids=(),
        layout_template_id="",
        review_version_id="rev-1",
        file_id=None,
        status="已发放",
        item_order=("sq-1",),
        formula="",
        issued_on="2026-11-24",
    )


class DeletePaperTest(unittest.TestCase):
    def setUp(self) -> None:
        self.store = MemoryPractice()
        self.items = MemoryPracticeItems()
        self.intake = MemoryIntake()
        self.decisions = MemoryDecisions()
        self.auth = MemoryAuth()
        self.auth.grant(_ACTOR, _STUDENT, "math")
        self.logger = _Log()

    def test_an_empty_paper_is_deleted_without_the_student_id(self) -> None:
        paper = _paper("paper-synth-p3a-empty")
        self.store.add_paper(paper)
        self.store.put_answer(
            PendingAnswer(
                fixture_answer_id="ans-synth-p3a",
                paper_id=paper.paper_id,
                sub_question_id="sq-1",
                review_version_id="rev-1",
                student_id=paper.student_id,
                status="pending",
                answer_text="2",
            )
        )
        self.items.set_items(
            paper.paper_id,
            (
                PracticeItem(
                    paper_id=paper.paper_id,
                    order_no=1,
                    question_version_id="q-v1",
                    answer_version_id="a-v1",
                    stem_text="synth",
                    answer_text="2",
                    boxes=(ItemBox(1, 1, 10, 20, 30, 8, "blank"),),
                ),
            ),
        )
        result = self._delete(paper.paper_id)
        self.assertIsInstance(result, Ok)
        assert isinstance(result, Ok)
        self.assertEqual(result.value, {"paper_id": paper.paper_id, "deleted": True})
        self.assertIsNone(self.store.get_paper(paper.paper_id))
        self.assertIsNone(self.store.find_answer_for_paper(paper.paper_id))
        self.assertEqual(self.items.items_of(paper.paper_id), ())
        deleted = [event for event in self.logger.events if event.event == "paper_deleted"]
        self.assertEqual(len(deleted), 1)
        event = deleted[0]
        self.assertEqual(event.level, "INFO")
        self.assertTrue(event.audit)
        self.assertEqual(event.outcome, paper.paper_id)
        self.assertEqual(event.target_id, paper.paper_id)
        self.assertNotIn(paper.student_id, str(event.fields()))

    def test_a_received_page_refuses_and_keeps_the_paper(self) -> None:
        paper = _paper("paper-synth-p3a-intake")
        self.store.add_paper(paper)
        self.intake.place(
            IntakePage(
                intake_id="intake-synth-p3a",
                paper_id=paper.paper_id,
                page_no=1,
                file_id="file-synth-p3a",
                checksum="abc",
                uploaded_by=_ACTOR,
                uploaded_at="2026-11-24T00:00:00Z",
                located_by="manual",
            ),
            replace=False,
        )
        result = self._delete(paper.paper_id)
        self.assertIsInstance(result, Err)
        assert isinstance(result, Err)
        self.assertEqual(result.code, "paper_in_use")
        self.assertEqual(result.message, _IN_USE)
        self.assertIsNotNone(self.store.get_paper(paper.paper_id))

    def test_a_teacher_decision_refuses(self) -> None:
        paper = _paper("paper-synth-p3a-grade")
        self.store.add_paper(paper)
        self.decisions.replace(
            TeacherDecision(
                decision_id="dec-synth-p3a",
                paper_id=paper.paper_id,
                order_no=1,
                verdict="incorrect",
                source="manual",
                decided_by=_ACTOR,
                decided_at="2026-11-24T00:00:00Z",
            )
        )
        result = self._delete(paper.paper_id)
        self.assertIsInstance(result, Err)
        assert isinstance(result, Err)
        self.assertEqual(result.code, "paper_in_use")
        self.assertEqual(result.message, _IN_USE)
        self.assertEqual(len(self.decisions.history(paper.paper_id)), 1)

    def test_an_old_confirmation_refuses(self) -> None:
        paper = _paper("paper-synth-p3a-confirm")
        self.store.add_paper(paper)
        self.store.insert_confirmation(
            Confirmation(
                confirmation_id="conf-synth-p3a",
                operation_key=OperationKey("key-web-1"),
                paper_id=paper.paper_id,
                sub_question_id="sq-1",
                teacher_id=_ACTOR,
                review_version_id="rev-1",
                decision="adopt",
                fixture_answer_id="ans-synth-p3a",
            )
        )
        result = self._delete(paper.paper_id)
        self.assertIsInstance(result, Err)
        assert isinstance(result, Err)
        self.assertEqual(result.code, "paper_in_use")
        self.assertEqual(self.store.confirmation_count(), 1)

    def test_another_teacher_and_a_missing_grant_are_unauthorized(self) -> None:
        own = _paper("paper-synth-p3a-own")
        other = _paper("paper-synth-p3a-other", teacher_id="teacher-other-p3a")
        stranger = _paper("paper-synth-p3a-stranger", student_id="student-other-p3a")
        self.store.add_paper(own)
        self.store.add_paper(other)
        self.store.add_paper(stranger)
        refused = self._delete(other.paper_id)
        hidden = self._delete(stranger.paper_id)
        self.assertIsInstance(refused, Err)
        self.assertIsInstance(hidden, Err)
        assert isinstance(refused, Err)
        assert isinstance(hidden, Err)
        self.assertEqual(refused.code, "unauthorized")
        self.assertEqual(hidden.code, "unauthorized")
        self.assertIsNotNone(self.store.get_paper(other.paper_id))
        self.assertIsNotNone(self.store.get_paper(stranger.paper_id))

    def test_a_missing_paper_is_not_found(self) -> None:
        result = self._delete("paper-synth-p3a-missing")
        self.assertIsInstance(result, Err)
        assert isinstance(result, Err)
        self.assertEqual(result.code, "not_found")

    def _delete(self, paper_id: str) -> Ok[dict[str, object]] | Err:
        return delete_unused_paper(
            _ACTOR,
            paper_id,
            self.auth,
            self.store,
            self.items,
            self.intake,
            self.decisions,
            self.logger,
            "req-synth-p3a",
        )


class HttpDeletePaperTest(unittest.TestCase):
    def test_http_deletes_an_empty_paper_and_refuses_the_rest(self) -> None:
        issue = {
            "teacher_id": "teacher-synth",
            "student_id": "student-synth",
            "subject_id": "math",
            "question_version_id": "q-v1",
            "review_version_id": "rev-1",
        }
        with signed_client() as client:
            self.assertEqual(client.post("/api/catalog/q-v1/publish").status_code, 200)
            opened = client.post("/api/practice/papers", json=issue)
            self.assertEqual(opened.status_code, 200, opened.text)
            paper_id = opened.json()["paper_id"]
            self.assertIsNotNone(client.app.state.loop.practice.find_answer_for_paper(paper_id))
            deleted = client.delete("/api/practice/papers/" + paper_id)
            self.assertEqual(deleted.status_code, 200, deleted.text)
            self.assertEqual(deleted.json(), {"paper_id": paper_id, "deleted": True})
            self.assertIsNone(client.app.state.loop.practice.get_paper(paper_id))
            self.assertIsNone(client.app.state.loop.practice.find_answer_for_paper(paper_id))
            missing = client.delete("/api/practice/papers/paper-synth-p3a-missing")
            self.assertEqual(missing.status_code, 404)
            self.assertEqual(missing.json()["code"], "not_found")

            again = client.post("/api/practice/papers", json=issue)
            self.assertEqual(again.status_code, 200, again.text)
            kept = client.app.state.loop.practice.get_paper(again.json()["paper_id"])
            assert kept is not None
            other = replace(kept, paper_id="paper-synth-p3a-other", teacher_id="teacher-other-p3a")
            client.app.state.loop.practice.add_paper(other)
            refused = client.delete("/api/practice/papers/paper-synth-p3a-other")
            self.assertEqual(refused.status_code, 403)
            self.assertEqual(refused.json()["code"], "unauthorized")
            self.assertIsNotNone(client.app.state.loop.practice.get_paper(other.paper_id))

            client.app.state.loop.intake.place(
                IntakePage(
                    intake_id="intake-synth-p3a-http",
                    paper_id=kept.paper_id,
                    page_no=1,
                    file_id="file-synth-p3a-http",
                    checksum="abc",
                    uploaded_by="teacher-synth",
                    uploaded_at="2026-11-24T00:00:00Z",
                    located_by="manual",
                ),
                replace=False,
            )
            busy = client.delete("/api/practice/papers/" + kept.paper_id)
            self.assertEqual(busy.status_code, 409)
            self.assertEqual(busy.json()["code"], "paper_in_use")
            self.assertEqual(busy.json()["message"], _IN_USE)

            graded = client.post("/api/practice/papers", json=issue)
            self.assertEqual(graded.status_code, 200, graded.text)
            graded_id = graded.json()["paper_id"]
            client.app.state.loop.decisions.replace(
                TeacherDecision(
                    decision_id="dec-synth-p3a-http",
                    paper_id=graded_id,
                    order_no=1,
                    verdict="correct",
                    source="manual",
                    decided_by="teacher-synth",
                    decided_at="2026-11-24T00:00:00Z",
                )
            )
            blocked = client.delete("/api/practice/papers/" + graded_id)
            self.assertEqual(blocked.status_code, 409)
            self.assertEqual(blocked.json()["code"], "paper_in_use")
            self.assertIsNotNone(client.app.state.loop.practice.get_paper(graded_id))


class PgDeletePaperTest(unittest.TestCase):
    def setUp(self) -> None:
        self.pool = None
        if not os.environ.get("K12_PG_DSN", "").strip():
            self.skipTest("K12_PG_DSN is not set")
        from psycopg_pool import ConnectionPool

        from backend.bootstrap.compose import repo_root
        from backend.bootstrap.migrate import migrate
        from backend.practice.adapters.pg_decision import PgDecisions
        from backend.practice.adapters.pg_intake import PgIntake
        from backend.practice.adapters.pg_items import PgPracticeItems
        from backend.practice.adapters.pg_practice import PgPractice

        migrate(os.environ["K12_PG_DSN"], repo_root(), "up")
        self.pool = ConnectionPool(os.environ["K12_PG_DSN"], min_size=1, max_size=1, open=True)
        self.store = PgPractice(self.pool)
        self.items = PgPracticeItems(self.pool)
        self.intake = PgIntake(self.pool)
        self.decisions = PgDecisions(self.pool)
        self.auth = MemoryAuth()
        self.auth.grant(_ACTOR, _STUDENT, "math")
        self.logger = _Log()
        self._wipe()

    def tearDown(self) -> None:
        if self.pool is None:
            return
        self._wipe()
        self.pool.close()

    def test_postgres_deletes_an_empty_paper_and_keeps_a_used_one(self) -> None:
        paper = _paper("paper-synth-p3a-pg")
        item = PracticeItem(
            paper_id=paper.paper_id,
            order_no=1,
            question_version_id="q-v1",
            answer_version_id="a-v1",
            stem_text="synth",
            answer_text="2",
            boxes=(ItemBox(1, 1, 10, 20, 30, 8, "blank"),),
        )
        self.items.place_composed(paper, (item,))
        self.store.put_answer(
            PendingAnswer(
                fixture_answer_id="ans-synth-p3a-pg",
                paper_id=paper.paper_id,
                sub_question_id="sq-1",
                review_version_id="rev-1",
                student_id=paper.student_id,
                status="pending",
                answer_text="2",
            )
        )
        self.assertEqual(self._count("practice_item", paper.paper_id), 1)
        self.assertEqual(self._count("practice_item_box", paper.paper_id), 1)
        self.assertGreaterEqual(self._count("paper_pages", paper.paper_id), 1)
        self.assertEqual(self._count("attempts", paper.paper_id), 1)
        result = delete_unused_paper(
            _ACTOR,
            paper.paper_id,
            self.auth,
            self.store,
            self.items,
            self.intake,
            self.decisions,
            self.logger,
            "req-synth-p3a-pg",
        )
        self.assertIsInstance(result, Ok)
        for table in ("papers", "paper_pages", "attempts", "practice_item", "practice_item_box"):
            self.assertEqual(self._count(table, paper.paper_id), 0, table)
        self.assertTrue(any(event.event == "paper_deleted" for event in self.logger.events))
        self.assertNotIn(_STUDENT, " ".join(str(event.fields()) for event in self.logger.events))

        used = _paper("paper-synth-p3a-pg-used")
        self.items.place_composed(used, (replace(item, paper_id=used.paper_id),))
        self._insert_use(used.paper_id)
        with self.assertRaises(StoreFault) as caught:
            self.store.remove_unused(used.paper_id)
        self.assertEqual(caught.exception.code, "paper_in_use")
        refused = delete_unused_paper(
            _ACTOR,
            used.paper_id,
            self.auth,
            self.store,
            self.items,
            self.intake,
            self.decisions,
            self.logger,
            "req-synth-p3a-pg-used",
        )
        self.assertIsInstance(refused, Err)
        assert isinstance(refused, Err)
        self.assertEqual(refused.code, "paper_in_use")
        self.assertEqual(refused.message, _IN_USE)
        self.assertEqual(self._count("papers", used.paper_id), 1)
        self.assertEqual(self._count("confirmations", used.paper_id), 1)
        self.assertEqual(self._count("intake_page", used.paper_id), 1)
        self.assertEqual(self._count("teacher_decision", used.paper_id), 1)

    def _insert_use(self, paper_id: str) -> None:
        assert self.pool is not None
        with self.pool.connection() as conn:  # type: ignore[attr-defined]
            with conn.transaction():
                conn.execute(
                    "INSERT INTO files (file_id, purpose, checksum) VALUES (%s, 'intake', 'abc')",
                    ("file-synth-p3a-pg",),
                )
                conn.execute(
                    """
                    INSERT INTO intake_page (
                        intake_id, paper_id, page_no, file_id, uploaded_by, uploaded_at, located_by
                    ) VALUES (%s, %s, 1, %s, %s, %s, 'manual')
                    """,
                    (
                        "intake-synth-p3a-pg",
                        paper_id,
                        "file-synth-p3a-pg",
                        _ACTOR,
                        "2026-11-24T00:00:00Z",
                    ),
                )
                conn.execute(
                    """
                    INSERT INTO teacher_decision (
                        decision_id, paper_id, order_no, verdict, source, decided_by, decided_at
                    ) VALUES (%s, %s, 1, 'incorrect', 'manual', %s, %s)
                    """,
                    ("dec-synth-p3a-pg", paper_id, _ACTOR, "2026-11-24T00:00:00Z"),
                )
                conn.execute(
                    """
                    INSERT INTO confirmations (
                        confirmation_id, operation_key, paper_id, sub_question_id, teacher_id,
                        review_version_id, decision, fixture_answer_id
                    ) VALUES (%s, %s, %s, 'sq-1', %s, 'rev-1', 'adopt', 'ans-synth-p3a-pg-used')
                    """,
                    ("conf-synth-p3a-pg", "key-web-1", paper_id, _ACTOR),
                )

    def _count(self, table: str, paper_id: str) -> int:
        assert self.pool is not None
        if table not in {
            "papers",
            "paper_pages",
            "attempts",
            "practice_item",
            "practice_item_box",
            "confirmations",
            "intake_page",
            "teacher_decision",
        }:
            raise AssertionError(table)
        with self.pool.connection() as conn:  # type: ignore[attr-defined]
            row = conn.execute(f"SELECT count(*) FROM {table} WHERE paper_id = %s", (paper_id,)).fetchone()
        return int(row[0])

    def _wipe(self) -> None:
        assert self.pool is not None
        statements = (
            "DELETE FROM ai_suggestion WHERE paper_id LIKE 'paper-synth-p3a-%'",
            "DELETE FROM teacher_decision WHERE paper_id LIKE 'paper-synth-p3a-%'",
            "DELETE FROM intake_page WHERE paper_id LIKE 'paper-synth-p3a-%'",
            "DELETE FROM practice_item_box WHERE paper_id LIKE 'paper-synth-p3a-%'",
            "DELETE FROM practice_item WHERE paper_id LIKE 'paper-synth-p3a-%'",
            "DELETE FROM paper_pages WHERE paper_id LIKE 'paper-synth-p3a-%'",
            "DELETE FROM attempts WHERE paper_id LIKE 'paper-synth-p3a-%'",
            "DELETE FROM confirmations WHERE paper_id LIKE 'paper-synth-p3a-%'",
            "DELETE FROM papers WHERE paper_id LIKE 'paper-synth-p3a-%'",
            "DELETE FROM files WHERE file_id LIKE 'file-synth-p3a-%'",
        )
        with self.pool.connection() as conn:  # type: ignore[attr-defined]
            with conn.transaction():
                for statement in statements:
                    conn.execute(statement)
