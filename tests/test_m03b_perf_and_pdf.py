"""M03-B locks: differentiated PDF merge, same-request snapshot reuse, and list isolation."""

from __future__ import annotations

import re
import unittest
from types import SimpleNamespace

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
from backend.practice.application.intake_photo import read_intake_image
from backend.practice.domain.intake_page import IntakePage
from backend.practice.domain.paper import Paper

_TEACHER = "teacher-m03b"
_SUBJECT = "math"
_PAGE = re.compile(rb"/Type /Page(?!s)")
_PAIRS = (
    ("q-d1", "a-d1", "2x+3=7", "ext01"),
    ("q-d2", "a-d2", "4x-1=3", "ext02"),
    ("q-d3", "a-d3", "5x+2=12", "ext03"),
    ("q-d4", "a-d4", "3x-6=0", "ext04"),
    ("q-d5", "a-d5", "6x+1=13", "ext05"),
)


class _Log:
    def __init__(self) -> None:
        self.events: list[LogEvent] = []

    def log(self, event: LogEvent) -> None:
        self.events.append(event)


class _Counting:
    def __init__(self, inner: MemoryApprovals) -> None:
        self._inner = inner
        self.reads = 0

    def read_snapshot(self, version_id: str) -> object:
        self.reads += 1
        return self._inner.read_snapshot(version_id)

    def __getattr__(self, name: str) -> object:
        return getattr(self._inner, name)


class M03bPdfAndReuseTest(unittest.TestCase):
    def setUp(self) -> None:
        self.approvals = MemoryApprovals()
        self.publications = MemoryPublications()
        self.practice = MemoryPractice()
        self.items = MemoryPracticeItems()
        self.writer = MemoryComposedWriter(self.practice, self.items)
        self.auth = MemoryAuth()
        self.files = MemoryFiles()
        self.renderer = StdPdf()
        self.logger = _Log()
        self.externals = {f"stu{index}": external for index, (_q, _a, _stem, external) in enumerate(_PAIRS, start=1)}
        for index in range(1, 6):
            self.auth.grant(_TEACHER, f"stu{index}", _SUBJECT)

    def test_five_different_papers_merge_without_names_or_crossover(self) -> None:
        opened = []
        for index, (question_id, answer_id, stem, external) in enumerate(_PAIRS, start=1):
            self._ready(question_id, answer_id, stem, f"{stem}-b")
            result = self._open((f"stu{index}",), (question_id, f"{question_id}b"))
            self.assertIsInstance(result, Ok)
            assert isinstance(result, Ok)
            self.assertEqual(len(result.value), 1)
            paper = result.value[0].paper
            self.assertEqual(paper.printed_external_id, external)
            single = self.files.read(paper.file_id or "") or b""
            self.assertTrue(single.startswith(b"%PDF-"))
            self.assertIn(external.encode("ascii"), single)
            self.assertIn(stem.encode("ascii"), single)
            self.assertNotIn(paper.student_id.encode("ascii"), single)
            self.assertNotIn(b"NameBait", single)
            for other in _PAIRS:
                if other[3] != external:
                    self.assertNotIn(other[3].encode("ascii"), single)
            opened.append(paper)
        ids = tuple(paper.paper_id for paper in opened)
        drawn = render_print_bundle(
            paper_ids=ids,
            actor_teacher_id=_TEACHER,
            auth=self.auth,
            store=self.practice,
            items=self.items,
            renderer=self.renderer,
            logger=self.logger,
            request_id="req-m03b-bundle",
        )
        self.assertIsInstance(drawn, Ok)
        assert isinstance(drawn, Ok)
        payload = drawn.value
        self.assertTrue(payload.startswith(b"%PDF-"))
        self.assertGreaterEqual(len(_PAGE.findall(payload)), 5)
        self.assertIn(b" re f", payload)
        for _question_id, _answer_id, stem, external in _PAIRS:
            self.assertIn(external.encode("ascii"), payload)
            self.assertIn(stem.encode("ascii"), payload)
        self.assertNotIn(b"NameBait", payload)
        self.assertNotIn(b"stu1", payload)
        self.assertNotIn("姓名".encode("utf-8"), payload)
        blob = " ".join(str(value) for event in self.logger.events for value in event.fields().values())
        self.assertNotIn("ext01", blob)
        self.assertNotIn("stu1", blob)
        events = {event.event for event in self.logger.events}
        self.assertIn("print_bundle_layout", events)
        self.assertIn("print_bundle_draw", events)
        foreign = Paper(
            paper_id="paper-foreign-m03b",
            teacher_id=_TEACHER,
            student_id="stu-foreign",
            subject_id=_SUBJECT,
            question_version_id="q-d1",
            answer_version_id="a-d1",
            asset_ids=("page-m03b",),
            layout_template_id="layout-m03b",
            review_version_id="rev-m03b",
            file_id=None,
            status="可打印",
            item_order=("sq-1",),
            printed_external_id="ext-foreign",
        )
        self.practice.add_paper(foreign)
        denied = render_print_bundle(
            paper_ids=(ids[0], foreign.paper_id),
            actor_teacher_id=_TEACHER,
            auth=self.auth,
            store=self.practice,
            items=self.items,
            renderer=self.renderer,
            logger=self.logger,
            request_id="req-m03b-denied",
        )
        self.assertIsInstance(denied, Err)
        assert isinstance(denied, Err)
        self.assertEqual(denied.code, "unauthorized")

    def test_shared_questions_are_read_once_for_the_whole_batch(self) -> None:
        self._ready("q-shared-1", "a-shared-1", "8x+1=9", "ext01")
        self._ready("q-shared-2", "a-shared-2", "9x-2=7", "ext02")
        counting = _Counting(self.approvals)
        opened = open_batch_papers(
            teacher_id=_TEACHER,
            student_ids=tuple(f"stu{index}" for index in range(1, 6)),
            subject_id=_SUBJECT,
            review_version_id="rev-m03b",
            question_version_ids=("q-shared-1", "q-shared-2"),
            qr_printed=True,
            external_id_of=lambda student_id: self.externals[student_id],
            template_id="builtin-default",
            approvals=counting,  # type: ignore[arg-type]
            auth=self.auth,
            store=self.practice,
            items=self.items,
            writer=self.writer,
            files=self.files,
            renderer=self.renderer,
            logger=self.logger,
            request_id="req-m03b-reuse",
            attempt_text="wrote 9",
            publications=self.publications,
        )
        self.assertIsInstance(opened, Ok)
        assert isinstance(opened, Ok)
        self.assertEqual(len(opened.value), 5)
        self.assertEqual(counting.reads, 2)
        ids = {row.paper.student_id for row in opened.value}
        self.assertEqual(ids, {f"stu{index}" for index in range(1, 6)})

    def test_original_image_bytes_are_returned_unchanged(self) -> None:
        payload = b"\xff\xd8" + b"m03b-image" + b"\xff\xd9"
        paper = Paper(
            paper_id="paper-image-m03b",
            teacher_id=_TEACHER,
            student_id="stu1",
            subject_id=_SUBJECT,
            question_version_id="q-d1",
            answer_version_id="a-d1",
            asset_ids=(),
            layout_template_id="layout-m03b",
            review_version_id="rev-m03b",
            file_id=None,
            status="已发放",
            item_order=("sq-1",),
            printed_external_id="ext01",
        )
        page = IntakePage(
            intake_id="in-m03b-1",
            paper_id=paper.paper_id,
            page_no=1,
            file_id="file-m03b-image",
            checksum="ck-m03b-image",
            uploaded_by=_TEACHER,
            uploaded_at="2026-12-14T00:00:00Z",
            located_by="manual",
        )
        self.files.store_bytes(page.file_id, payload)

        class _Practice:
            def get_paper(self, paper_id: str) -> Paper | None:
                return paper if paper_id == paper.paper_id else None

        class _Intake:
            def get(self, intake_id: str) -> IntakePage | None:
                return page if intake_id == page.intake_id else None

        found = read_intake_image(
            intake_id=page.intake_id,
            actor_id=_TEACHER,
            actor_role="teacher",
            practice=_Practice(),
            auth=SimpleNamespace(allow=lambda *_: True),
            files=self.files,
            intake=_Intake(),
            logger=self.logger,
            request_id="req-m03b-image",
        )
        self.assertIsInstance(found, Ok)
        assert isinstance(found, Ok)
        data, content_type = found.value
        self.assertEqual(data, payload)
        self.assertEqual(content_type, "image/jpeg")
        self.assertEqual(self.files.read(page.file_id), payload)
        blob = " ".join(str(value) for event in self.logger.events for value in event.fields().values())
        self.assertNotIn("ext01", blob)
        self.assertNotIn("stu1", blob)

    def _ready(self, question_id: str, answer_id: str, stem: str, second_stem: str) -> None:
        second_question = question_id + "b"
        second_answer = answer_id + "b"
        self.approvals.put(_snapshot(question_id, answer_id, stem))
        self.approvals.put(_snapshot(second_question, second_answer, second_stem))
        self._activate(question_id, answer_id)
        self._activate(second_question, second_answer)

    def _activate(self, question_id: str, answer_id: str) -> None:
        self.publications.put(
            Publication(
                publication_id=f"pub-{question_id}",
                question_version_id=question_id,
                answer_version_id=answer_id,
                subject_id=_SUBJECT,
                status="active",
            )
        )

    def _open(self, student_ids: tuple[str, ...], question_ids: tuple[str, ...]) -> Ok[object] | Err:
        return open_batch_papers(
            teacher_id=_TEACHER,
            student_ids=student_ids,
            subject_id=_SUBJECT,
            review_version_id="rev-m03b",
            question_version_ids=question_ids,
            qr_printed=True,
            external_id_of=lambda student_id: self.externals.get(student_id, ""),
            template_id="builtin-default",
            approvals=self.approvals,
            auth=self.auth,
            store=self.practice,
            items=self.items,
            writer=self.writer,
            files=self.files,
            renderer=self.renderer,
            logger=self.logger,
            request_id="req-m03b-open",
            attempt_text="wrote 9",
            publications=self.publications,
        )


class M03bHttpIsolationTest(unittest.TestCase):
    def test_batch_and_filters_hide_an_unauthorized_paper(self) -> None:
        from http_client import signed_client

        with signed_client() as client:
            published = client.post("/api/catalog/q-v1/publish")
            self.assertEqual(published.status_code, 200, published.text)
            revised = client.post("/api/catalog/q-v1/revise", json={"stem": "2x+3=7", "answer_text": "2"})
            self.assertEqual(revised.status_code, 200, revised.text)
            second = str(revised.json()["question_version_id"])
            again = client.post("/api/catalog/" + second + "/publish")
            self.assertEqual(again.status_code, 200, again.text)
            before = client.get("/api/practice/papers").json()["count"]
            denied = client.post(
                "/api/practice/papers/batch",
                json={
                    "student_ids": ["student-synth", "student-other"],
                    "subject_id": "math",
                    "review_version_id": "rev-1",
                    "template_id": "builtin-default",
                    "items": [{"question_version_id": "q-v1"}, {"question_version_id": second}],
                },
            )
            self.assertEqual(denied.status_code, 403, denied.text)
            self.assertEqual(denied.json()["code"], "unauthorized")
            self.assertEqual(client.get("/api/practice/papers").json()["count"], before)
            opened = client.post(
                "/api/practice/papers/batch",
                json={
                    "student_ids": ["student-synth", "student-synth-2"],
                    "subject_id": "math",
                    "review_version_id": "rev-1",
                    "template_id": "builtin-default",
                    "teacher_id": "not-the-actor",
                    "items": [{"question_version_id": "q-v1"}, {"question_version_id": second}],
                },
            )
            self.assertEqual(opened.status_code, 200, opened.text)
            papers = opened.json()["papers"]
            self.assertEqual({row["student_id"] for row in papers}, {"student-synth", "student-synth-2"})
            self.assertEqual(len({row["paper_id"] for row in papers}), 2)
            client.app.state.loop.practice.add_paper(
                Paper(
                    paper_id="paper-other-m03b",
                    teacher_id="teacher-synth",
                    student_id="student-other",
                    subject_id="math",
                    question_version_id="q-v1",
                    answer_version_id="a-v1",
                    asset_ids=("page-m03b",),
                    layout_template_id="layout-m03b",
                    review_version_id="rev-1",
                    file_id=None,
                    status="已发放",
                    item_order=("sq-1",),
                    printed_external_id="ext-other",
                )
            )
            for params in ({}, {"intake_filter": "missing"}, {"intake_filter": "recheck"}, {"intake_filter": "received"}):
                listed = client.get("/api/practice/papers", params=params)
                self.assertEqual(listed.status_code, 200, listed.text)
                ids = [row["paper_id"] for row in listed.json()["papers"]]
                self.assertNotIn("paper-other-m03b", ids)
                self.assertEqual(len(ids), len(set(ids)))
            mixed = client.post(
                "/api/practice/papers/print-bundle",
                json={"paper_ids": [papers[0]["paper_id"], "paper-other-m03b"]},
            )
            self.assertEqual(mixed.status_code, 403, mixed.text)
            self.assertEqual(mixed.json()["code"], "unauthorized")
            self.assertFalse(mixed.content.startswith(b"%PDF-"))
            own = client.post("/api/practice/papers/print-bundle", json={"paper_ids": [row["paper_id"] for row in papers]})
            self.assertEqual(own.status_code, 200, own.text)
            self.assertTrue(own.content.startswith(b"%PDF-"))
            self.assertIn(b"synth-0001", own.content)
            self.assertIn(b"synth-0002", own.content)
            self.assertNotIn(b"student-synth", own.content)
            self.assertNotIn(b"ext-other", own.content)
            self.assertNotIn("姓名".encode("utf-8"), own.content)


def _snapshot(question_id: str, answer_id: str, stem: str) -> ApprovalSnapshot:
    return ApprovalSnapshot(
        question_version_id=question_id,
        answer_version_id=answer_id,
        asset_ids=("page-m03b",),
        layout_template_id="layout-m03b",
        question_approved=True,
        answer_approved=True,
        retired=False,
        subject_id=_SUBJECT,
        item_order=("sq-1",),
        stem=stem,
        answer_text="1",
    )


if __name__ == "__main__":
    unittest.main()
