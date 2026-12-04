"""Batch issue and one print file. Memory always runs. PostgreSQL runs when K12_PG_DSN is set."""

from __future__ import annotations

import os
import re
import unittest

from backend.catalog.adapters.memory import MemoryApprovals
from backend.catalog.adapters.memory_publications import MemoryPublications
from backend.catalog.domain.publication import Publication
from backend.catalog.domain.snapshot import ApprovalSnapshot
from backend.kernel.log_event import LogEvent
from backend.kernel.result import Err, Ok
from backend.practice.adapters.files import MemoryFiles
from backend.practice.adapters.memory import MemoryAuth, MemoryPractice
from backend.practice.adapters.memory_items import MemoryComposedWriter, MemoryPracticeItems
from backend.practice.adapters.pdf_page import StdPdf
from backend.practice.application.batch_issue import open_batch_papers, render_print_bundle
from backend.practice.domain.paper import Paper

_TEACHER = "teacher-synth"
_SUBJECT = "math"
_STUDENTS = ("student-synth", "student-synth-2")
_EXTERNAL = {"student-synth": "synth-0001", "student-synth-2": "synth-0002"}
_PAGE = re.compile(rb"/Type /Page(?!s)")


class _Log:
    def __init__(self) -> None:
        self.events: list[LogEvent] = []

    def log(self, event: LogEvent) -> None:
        self.events.append(event)


class BatchIssueCases:
    approvals: object
    publications: object
    practice: object
    items: object
    writer: object
    auth: MemoryAuth
    files: MemoryFiles
    renderer: StdPdf
    logger: _Log

    def test_two_students_each_get_a_paper_and_a_file(self) -> None:
        self._ready()
        before = self.practice.paper_count()  # type: ignore[attr-defined]
        opened = self._open(_STUDENTS, ("q-batch-1", "q-batch-2"))
        self.assertIsInstance(opened, Ok)  # type: ignore[attr-defined]
        papers = opened.value  # type: ignore[union-attr]
        self.assertEqual(len(papers), 2)
        self.assertEqual(self.practice.paper_count(), before + 2)  # type: ignore[attr-defined]
        ids = [row.paper.paper_id for row in papers]
        files = [row.paper.file_id for row in papers]
        externals = [row.paper.printed_external_id for row in papers]
        self.assertEqual(len(set(ids)), 2)
        self.assertEqual(len(set(files)), 2)
        self.assertEqual(externals, ["synth-0001", "synth-0002"])
        self.assertEqual(papers[0].paper.layout_template_id, papers[1].paper.layout_template_id)
        self.assertEqual(papers[0].paper.layout_template_id, "layout-synth")
        self.assertTrue(all(row.paper.status == "可打印" for row in papers))
        for row in papers:
            stored = self.files.read(row.paper.file_id or "")
            self.assertIsNotNone(stored)
            assert stored is not None
            self.assertTrue(stored.startswith(b"%PDF-"))
            self.assertIn(row.paper.printed_external_id.encode("ascii"), stored)
            self.assertNotIn(row.paper.student_id.encode("ascii"), stored)
        created = [event for event in self.logger.events if event.event == "batch_paper_created"]
        self.assertEqual(len(created), 1)
        self.assertEqual(created[0].outcome, "2")
        self.assertEqual(created[0].level, "INFO")
        blob = " ".join(str(value) for event in self.logger.events for value in event.fields().values())
        self.assertNotIn("synth-0001", blob)
        self.assertNotIn("synth-0002", blob)

    def test_one_unauthorized_student_writes_nothing(self) -> None:
        self._ready()
        before = self.practice.paper_count()  # type: ignore[attr-defined]
        refused = self._open(("student-synth", "student-other"), ("q-batch-1", "q-batch-2"))
        self.assertIsInstance(refused, Err)  # type: ignore[attr-defined]
        self.assertEqual(refused.code, "unauthorized")  # type: ignore[union-attr]
        self.assertEqual(self.practice.paper_count(), before)  # type: ignore[attr-defined]

    def test_student_ids_must_be_present_unique_and_at_most_100(self) -> None:
        self._ready()
        before = self.practice.paper_count()  # type: ignore[attr-defined]
        empty = self._open((), ("q-batch-1",))
        blank = self._open((" ",), ("q-batch-1",))
        repeated = self._open(("student-synth", "student-synth"), ("q-batch-1",))
        too_many = self._open(tuple(f"student-batch-{index}" for index in range(101)), ("q-batch-1",))
        missing_question = self._open(("student-synth",), ())
        for refused in (empty, blank, repeated, too_many, missing_question):
            self.assertIsInstance(refused, Err)  # type: ignore[attr-defined]
            self.assertEqual(refused.code, "validation_failed")  # type: ignore[union-attr]
        self.assertEqual(self.practice.paper_count(), before)  # type: ignore[attr-defined]

    def test_print_bundle_joins_pages_and_refuses_bad_ids(self) -> None:
        self._ready()
        opened = self._open(_STUDENTS, ("q-batch-1", "q-batch-2"))
        self.assertIsInstance(opened, Ok)  # type: ignore[attr-defined]
        papers = opened.value  # type: ignore[union-attr]
        ids = tuple(row.paper.paper_id for row in papers)
        drawn = self._bundle(ids)
        self.assertIsInstance(drawn, Ok)  # type: ignore[attr-defined]
        payload = drawn.value  # type: ignore[union-attr]
        self.assertTrue(payload.startswith(b"%PDF-"))
        single = [self.files.read(row.paper.file_id or "") or b"" for row in papers]
        self.assertEqual(_pages(payload), sum(_pages(item) for item in single))
        self.assertGreaterEqual(_pages(payload), 2)
        self.practice.add_paper(_foreign_paper())  # type: ignore[attr-defined]
        denied = self._bundle((ids[0], "paper-other-synth"))
        self.assertIsInstance(denied, Err)  # type: ignore[attr-defined]
        self.assertEqual(denied.code, "unauthorized")  # type: ignore[union-attr]
        self.assertNotIsInstance(denied, Ok)  # type: ignore[attr-defined]
        waiting = _foreign_paper()
        waiting = Paper(
            paper_id="paper-waiting-synth",
            teacher_id=_TEACHER,
            student_id="student-synth",
            subject_id=_SUBJECT,
            question_version_id="q-batch-1",
            answer_version_id="a-batch-1",
            asset_ids=("page-synth",),
            layout_template_id="layout-synth",
            review_version_id="rev-batch",
            file_id=None,
            status="待渲染",
            item_order=("sq-1",),
        )
        self.practice.add_paper(waiting)  # type: ignore[attr-defined]
        blocked = self._bundle(("paper-waiting-synth",))
        self.assertIsInstance(blocked, Err)  # type: ignore[attr-defined]
        self.assertEqual(blocked.code, "not_printable")  # type: ignore[union-attr]
        for bad in ((), ("paper-a", "paper-a"), tuple(f"paper-{index}" for index in range(101))):
            refused = self._bundle(bad)
            self.assertIsInstance(refused, Err)  # type: ignore[attr-defined]
            self.assertEqual(refused.code, "validation_failed")  # type: ignore[union-attr]

    def _ready(self) -> None:
        self.approvals.put(_snapshot("q-batch-1", "a-batch-1", "计算：(-2)+4", "2"))  # type: ignore[attr-defined]
        self.approvals.put(_snapshot("q-batch-2", "a-batch-2", "计算：(-1)+6", "5"))  # type: ignore[attr-defined]
        self._activate("q-batch-1", "a-batch-1")
        self._activate("q-batch-2", "a-batch-2")

    def _activate(self, question_version_id: str, answer_version_id: str) -> None:
        self.publications.put(  # type: ignore[attr-defined]
            Publication(
                publication_id=f"pub-{question_version_id}-{answer_version_id}",
                question_version_id=question_version_id,
                answer_version_id=answer_version_id,
                subject_id=_SUBJECT,
                status="active",
            )
        )

    def _open(self, student_ids: tuple[str, ...], question_version_ids: tuple[str, ...]) -> Ok[object] | Err:
        return open_batch_papers(
            teacher_id=_TEACHER,
            student_ids=student_ids,
            subject_id=_SUBJECT,
            review_version_id="rev-batch",
            question_version_ids=question_version_ids,
            qr_printed=True,
            external_id_of=lambda student_id: _EXTERNAL.get(student_id, ""),
            template_id="builtin-default",
            approvals=self.approvals,  # type: ignore[arg-type]
            auth=self.auth,
            store=self.practice,  # type: ignore[arg-type]
            items=self.items,  # type: ignore[arg-type]
            writer=self.writer,  # type: ignore[arg-type]
            files=self.files,
            renderer=self.renderer,
            logger=self.logger,
            request_id="req-batch",
            attempt_text="学生写下了 9",
            publications=self.publications,  # type: ignore[arg-type]
            bind_attempt=True,
            layouts=None,
            templates=None,
        )

    def _bundle(self, paper_ids: tuple[str, ...]) -> Ok[bytes] | Err:
        return render_print_bundle(
            paper_ids=paper_ids,
            actor_teacher_id=_TEACHER,
            auth=self.auth,
            store=self.practice,  # type: ignore[arg-type]
            items=self.items,  # type: ignore[arg-type]
            renderer=self.renderer,
            logger=self.logger,
            request_id="req-bundle",
        )


class MemoryBatchIssueTest(BatchIssueCases, unittest.TestCase):
    def setUp(self) -> None:
        self.approvals = MemoryApprovals()
        self.publications = MemoryPublications()
        self.practice = MemoryPractice()
        self.items = MemoryPracticeItems()
        self.writer = MemoryComposedWriter(self.practice, self.items)
        self.auth = MemoryAuth()
        self.auth.grant(_TEACHER, "student-synth", _SUBJECT)
        self.auth.grant(_TEACHER, "student-synth-2", _SUBJECT)
        self.files = MemoryFiles()
        self.renderer = StdPdf()
        self.logger = _Log()


class PgBatchIssueTest(BatchIssueCases, unittest.TestCase):
    def setUp(self) -> None:
        if not os.environ.get("K12_PG_DSN", "").strip():
            self.skipTest("K12_PG_DSN is not set")
        from backend.catalog.adapters.pg_approvals import PgApprovals
        from backend.catalog.adapters.pg_publications import PgPublications
        from backend.practice.adapters.pg_items import PgPracticeItems
        from backend.practice.adapters.pg_practice import PgPractice

        self.pool = _pool()
        _truncate(self.pool)
        self.approvals = PgApprovals(self.pool)
        self.publications = PgPublications(self.pool)
        self.practice = PgPractice(self.pool)
        self.items = PgPracticeItems(self.pool)
        self.writer = self.items
        self.auth = MemoryAuth()
        self.auth.grant(_TEACHER, "student-synth", _SUBJECT)
        self.auth.grant(_TEACHER, "student-synth-2", _SUBJECT)
        self.files = MemoryFiles()
        self.renderer = StdPdf()
        self.logger = _Log()


class HttpBatchIssueTest(unittest.TestCase):
    def test_batch_returns_one_paper_per_student(self) -> None:
        from http_client import signed_client

        with signed_client() as client:
            second = self._publish_two(client)
            before = client.get("/api/practice/papers").json()["count"]
            denied = client.post("/api/practice/papers/batch", json=self._body(second, ["student-synth", "student-other"]))
            self.assertEqual(denied.status_code, 403, denied.text)
            self.assertEqual(denied.json()["code"], "unauthorized")
            self.assertEqual(client.get("/api/practice/papers").json()["count"], before)
            opened = client.post(
                "/api/practice/papers/batch",
                json=self._body(second, ["student-synth", "student-synth-2"], teacher_id="not-the-actor"),
            )
            self.assertEqual(opened.status_code, 200, opened.text)
            body = opened.json()
            self.assertEqual(body["count"], 2)
            papers = body["papers"]
            self.assertEqual({row["student_id"] for row in papers}, {"student-synth", "student-synth-2"})
            self.assertEqual({row["printed_external_id"] for row in papers}, {"synth-0001", "synth-0002"})
            self.assertEqual(len({row["paper_id"] for row in papers}), 2)
            self.assertEqual(len({row["file_id"] for row in papers}), 2)
            self.assertEqual(papers[0]["layout_template_id"], papers[1]["layout_template_id"])
            self.assertTrue(all(row["teacher_id"] == "teacher-synth" for row in papers))
            single_pages = []
            for row in papers:
                payload = client.get("/api/practice/files/" + row["file_id"]).content
                self.assertTrue(payload.startswith(b"%PDF-"))
                single_pages.append(_pages(payload))
            bundled = client.post(
                "/api/practice/papers/print-bundle",
                json={"paper_ids": [row["paper_id"] for row in papers]},
            )
            self.assertEqual(bundled.status_code, 200, bundled.text)
            self.assertEqual(bundled.headers["content-type"], "application/pdf")
            self.assertIn("papers-bundle.pdf", bundled.headers["content-disposition"])
            self.assertTrue(bundled.content.startswith(b"%PDF-"))
            self.assertEqual(_pages(bundled.content), sum(single_pages))
            self.assertGreaterEqual(_pages(bundled.content), 2)
            self.assertEqual(client.get("/api/practice/papers").json()["count"], before + 2)

    def test_batch_validation_and_bundle_refusal(self) -> None:
        from http_client import signed_client

        with signed_client() as client:
            second = self._publish_two(client)
            before = client.get("/api/practice/papers").json()["count"]
            cases = (
                self._body(second, []),
                self._body(second, ["student-synth", "student-synth"]),
                self._body(second, [f"student-batch-{index}" for index in range(101)]),
                self._body(second, [" "]),
            )
            for payload in cases:
                refused = client.post("/api/practice/papers/batch", json=payload)
                self.assertEqual(refused.status_code, 400, refused.text)
                self.assertEqual(refused.json()["code"], "validation_failed")
            self.assertEqual(client.get("/api/practice/papers").json()["count"], before)
            empty = client.post("/api/practice/papers/print-bundle", json={"paper_ids": []})
            repeated = client.post(
                "/api/practice/papers/print-bundle",
                json={"paper_ids": ["paper-synth", "paper-synth"]},
            )
            too_many = client.post(
                "/api/practice/papers/print-bundle",
                json={"paper_ids": [f"paper-{index}" for index in range(101)]},
            )
            for refused in (empty, repeated, too_many):
                self.assertEqual(refused.status_code, 400, refused.text)
                self.assertEqual(refused.json()["code"], "validation_failed")
                self.assertFalse(refused.content.startswith(b"%PDF-"))
            client.app.state.loop.practice.add_paper(_foreign_paper())
            denied = client.post(
                "/api/practice/papers/print-bundle",
                json={"paper_ids": ["paper-other-synth"]},
            )
            self.assertEqual(denied.status_code, 403, denied.text)
            self.assertEqual(denied.json()["code"], "unauthorized")
            self.assertFalse(denied.content.startswith(b"%PDF-"))

    def test_single_issue_response_does_not_reveal_the_external_id(self) -> None:
        from http_client import signed_client

        with signed_client() as client:
            client.post("/api/catalog/q-v1/publish")
            opened = client.post(
                "/api/practice/papers",
                json={
                    "student_id": "student-synth",
                    "subject_id": "math",
                    "question_version_id": "q-v1",
                    "review_version_id": "rev-1",
                    "teacher_id": "not-the-actor",
                    "template_id": "builtin-default",
                },
            )
            self.assertEqual(opened.status_code, 200, opened.text)
            self.assertNotIn("printed_external_id", opened.json())
            self.assertEqual(opened.json()["teacher_id"], "teacher-synth")

    def _publish_two(self, client: object) -> str:
        published = client.post("/api/catalog/q-v1/publish")  # type: ignore[attr-defined]
        self.assertEqual(published.status_code, 200, published.text)
        revised = client.post(  # type: ignore[attr-defined]
            "/api/catalog/q-v1/revise",
            json={"stem": "计算：(-2)+4", "answer_text": "6"},
        )
        self.assertEqual(revised.status_code, 200, revised.text)
        question_id = revised.json()["question_version_id"]
        self.assertNotEqual(question_id, "q-v1")
        again = client.post("/api/catalog/" + question_id + "/publish")  # type: ignore[attr-defined]
        self.assertEqual(again.status_code, 200, again.text)
        self.assertEqual(again.json()["question_approved"], True)
        self.assertEqual(again.json()["answer_approved"], True)
        return str(question_id)

    def _body(self, second: str, student_ids: list[str], teacher_id: str = "") -> dict[str, object]:
        return {
            "student_ids": student_ids,
            "subject_id": "math",
            "review_version_id": "rev-1",
            "template_id": "builtin-default",
            "teacher_id": teacher_id,
            "items": [
                {"question_version_id": "q-v1"},
                {"question_version_id": second},
            ],
        }


def _snapshot(question_version_id: str, answer_version_id: str, stem: str, answer_text: str) -> ApprovalSnapshot:
    return ApprovalSnapshot(
        question_version_id=question_version_id,
        answer_version_id=answer_version_id,
        asset_ids=("page-synth",),
        layout_template_id="layout-synth",
        question_approved=True,
        answer_approved=True,
        retired=False,
        subject_id=_SUBJECT,
        item_order=("sq-1",),
        stem=stem,
        answer_text=answer_text,
    )


def _foreign_paper() -> Paper:
    return Paper(
        paper_id="paper-other-synth",
        teacher_id=_TEACHER,
        student_id="student-other",
        subject_id=_SUBJECT,
        question_version_id="q-batch-1",
        answer_version_id="a-batch-1",
        asset_ids=("page-synth",),
        layout_template_id="layout-synth",
        review_version_id="rev-batch",
        file_id=None,
        status="可打印",
        item_order=("sq-1",),
    )


def _pages(data: bytes) -> int:
    return len(_PAGE.findall(data))


_POOL: object | None = None


def _pool() -> object:
    global _POOL
    if _POOL is not None:
        return _POOL
    from psycopg_pool import ConnectionPool

    from backend.bootstrap.compose import repo_root
    from backend.bootstrap.migrate import migrate

    dsn = os.environ["K12_PG_DSN"]
    migrate(dsn, repo_root(), "up")
    _POOL = ConnectionPool(dsn, min_size=1, max_size=2, open=True)
    return _POOL


def _truncate(pool: object) -> None:
    statement = """
        TRUNCATE TABLE
            publication, practice_item, confirmations, attempts, paper_pages, papers, approvals
        RESTART IDENTITY CASCADE
    """
    with pool.connection() as conn:  # type: ignore[attr-defined]
        with conn.transaction():
            conn.execute(statement)


if __name__ == "__main__":
    unittest.main()
