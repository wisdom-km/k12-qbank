"""P0-03 intake ownership and D01 photo gate. Memory cases always run.

PostgreSQL cases skip unless K12_PG_DSN names a scratch database.
"""

from __future__ import annotations

import hashlib
import os
import tempfile
import threading
import unittest
import uuid
from contextlib import redirect_stdout
from dataclasses import replace
from datetime import datetime, timezone
from io import StringIO
from pathlib import Path
from unittest import mock
from types import SimpleNamespace

from fastapi.testclient import TestClient

from backend.bootstrap.http_app import create_app
from backend.bootstrap.synthetic import ACTOR_TEACHER_ID, SYNTH_SECRET
from backend.identity.domain.records import Grant, Student
from backend.kernel.log_event import LogEvent
from backend.kernel.result import Err, Ok
from backend.practice.adapters.pg_files import PgFiles
from backend.practice.application.decide import save_decision
from backend.practice.application.intake_photo import upload_intake
from backend.practice.domain.item import PracticeItem
from backend.practice.domain.paper import freeze_paper

STUDENT_A = "student-m01b-a"
STUDENT_B = "student-m01b-b"
NAME_A = "name-bait-m01b-a"
NAME_B = "name-bait-m01b-b"
EXT_A = "ext-bait-m01b-a"
EXT_B = "ext-bait-m01b-b"
OWNERSHIP = "这张照片已归属其他试卷或页面，请核对归属后再处理"
PHOTO_REQUIRED = "该题所在页面尚未收到真实作答影像，不能写入正式成绩"


class _Capture:
    def __init__(self) -> None:
        self.events: list[LogEvent] = []

    def log(self, event: LogEvent) -> None:
        self.events.append(event)


class MemoryIntakeOwnershipTest(unittest.TestCase):
    def test_same_bytes_return_the_original_intake_when_replace_is_false(self) -> None:
        app = _app()
        with TestClient(app) as client:
            token = _login(client)
            _plant(app)
            paper_id = _issue(client, token, STUDENT_A)
            first = _put(client, token, paper_id, 1, _jpeg())
            again = _put(client, token, paper_id, 1, _jpeg())
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(again.status_code, 200, again.text)
        self.assertEqual(again.json()["intake_id"], first.json()["intake_id"])
        self.assertIs(again.json()["duplicate"], True)
        self.assertEqual(again.json()["uploaded_at"], first.json().get("uploaded_at") or _current_at(app, paper_id))
        self.assertEqual(app.state.loop.intake.count(), 1)  # type: ignore[attr-defined]

    def test_same_bytes_return_the_original_intake_when_replace_is_true(self) -> None:
        app = _app()
        with TestClient(app) as client:
            token = _login(client)
            _plant(app)
            paper_id = _issue(client, token, STUDENT_A)
            first = _put(client, token, paper_id, 1, _jpeg())
            again = _put(client, token, paper_id, 1, _jpeg(), replace="true")
        self.assertEqual(again.status_code, 200, again.text)
        self.assertEqual(again.json()["intake_id"], first.json()["intake_id"])
        self.assertIs(again.json()["duplicate"], True)
        self.assertEqual(app.state.loop.intake.count(), 1)  # type: ignore[attr-defined]
        current = app.state.loop.intake.current(paper_id, 1)  # type: ignore[attr-defined]
        self.assertEqual(current.intake_id, first.json()["intake_id"])
        self.assertIsNone(current.superseded_at)

    def test_different_bytes_are_refused_when_replace_is_false(self) -> None:
        app = _app()
        with TestClient(app) as client:
            token = _login(client)
            _plant(app)
            paper_id = _issue(client, token, STUDENT_A)
            first = _put(client, token, paper_id, 1, _jpeg())
            again = _put(client, token, paper_id, 1, _jpeg(b"OTHER"))
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(again.status_code, 409, again.text)
        self.assertEqual(again.json()["code"], "page_already_received")
        self.assertEqual(app.state.loop.intake.count(), 1)  # type: ignore[attr-defined]

    def test_different_bytes_replace_and_keep_history_when_replace_is_true(self) -> None:
        app = _app()
        with TestClient(app) as client:
            token = _login(client)
            _plant(app)
            paper_id = _issue(client, token, STUDENT_A)
            first = _put(client, token, paper_id, 1, _jpeg())
            replaced = _put(client, token, paper_id, 1, _jpeg(b"OTHER"), replace="true")
        self.assertEqual(replaced.status_code, 200, replaced.text)
        self.assertNotEqual(replaced.json()["intake_id"], first.json()["intake_id"])
        self.assertTrue(replaced.json()["replaced"])
        self.assertNotIn("duplicate", replaced.json())
        old = app.state.loop.intake.get(first.json()["intake_id"])  # type: ignore[attr-defined]
        self.assertIsNotNone(old.superseded_at)
        self.assertEqual(app.state.loop.intake.count(), 2)  # type: ignore[attr-defined]
        self.assertEqual(len(app.state.loop.intake.currents(paper_id)), 1)  # type: ignore[attr-defined]

    def test_same_bytes_are_refused_when_the_photo_belongs_to_another_student(self) -> None:
        self._ownership("other_student", STUDENT_B, 1, second_page=False)

    def test_same_bytes_are_refused_when_the_photo_belongs_to_another_paper(self) -> None:
        self._ownership("other_paper", STUDENT_A, 1, second_page=False)

    def test_same_bytes_are_refused_when_the_photo_belongs_to_another_page(self) -> None:
        self._ownership("other_page", STUDENT_A, 2, second_page=True)

    def test_one_owner_wins_when_two_threads_upload_the_same_bytes(self) -> None:
        app = _app()
        with TestClient(app) as client:
            token = _login(client)
            _plant(app)
            left = _issue(client, token, STUDENT_A)
            right = _issue(client, token, STUDENT_B)
            barrier = threading.Barrier(2)
            found: list[object] = []
            lock = threading.Lock()

            def send(paper_id: str) -> None:
                barrier.wait()
                result = _upload_direct(app, paper_id, 1, _jpeg(), _Capture())
                with lock:
                    found.append(result)

            threads = [
                threading.Thread(target=send, args=(left,)),
                threading.Thread(target=send, args=(right,)),
            ]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        oks = [item for item in found if isinstance(item, Ok)]
        errs = [item for item in found if isinstance(item, Err)]
        self.assertEqual(len(oks), 1)
        self.assertEqual(len(errs), 1)
        assert isinstance(errs[0], Err)
        self.assertEqual(errs[0].code, "intake_ownership_conflict")
        live = [
            row
            for row in app.state.loop.intake.all_pages()  # type: ignore[attr-defined]
            if row.superseded_at is None
        ]
        self.assertEqual(len(live), 1)

    def _ownership(self, scope: str, student_id: str, page_no: int, *, second_page: bool) -> None:
        app = _app()
        logger = _Capture()
        with TestClient(app) as client:
            token = _login(client)
            _plant(app)
            first_id = _issue(client, token, STUDENT_A)
            if second_page:
                _two_pages(app, first_id)
                second_id = first_id
            else:
                second_id = _issue(client, token, student_id)
                if page_no != 1:
                    _two_pages(app, second_id)
            first = _put(client, token, first_id, 1, _jpeg())
            self.assertEqual(first.status_code, 200, first.text)
            writes: list[str] = []
            files = app.state.loop.files  # type: ignore[attr-defined]
            original = files.store_bytes

            def wrapped(file_id: str, data: bytes) -> str:
                writes.append(file_id)
                return original(file_id, data)

            files.store_bytes = wrapped
            before = app.state.loop.intake.count()  # type: ignore[attr-defined]
            with redirect_stdout(StringIO()) as buffer:
                refused = _upload_direct(app, second_id, page_no, _jpeg(), logger)
            text = buffer.getvalue()
        self.assertIsInstance(refused, Err)
        assert isinstance(refused, Err)
        self.assertEqual(refused.code, "intake_ownership_conflict")
        self.assertEqual(refused.message, OWNERSHIP)
        self.assertEqual(writes, [])
        self.assertIsNone(app.state.loop.intake.current(second_id, page_no) if not second_page else _page_if_new(app, second_id, page_no, before))
        if not second_page:
            self.assertEqual(app.state.loop.intake.count(), before)  # type: ignore[attr-defined]
        else:
            self.assertEqual(app.state.loop.intake.count(), before)  # type: ignore[attr-defined]
            self.assertIsNone(app.state.loop.intake.current(second_id, page_no))  # type: ignore[attr-defined]
        blob = refused.message + "\n" + text + "\n" + "\n".join(event.detail for event in logger.events)
        for hidden in (NAME_A, NAME_B, EXT_A, EXT_B, STUDENT_A, STUDENT_B, first_id):
            if hidden == second_id:
                continue
            self.assertNotIn(hidden, blob)
        if second_id != first_id:
            self.assertNotIn(first_id, blob)
        owned = [event for event in logger.events if event.event == "intake_ownership_conflict"]
        self.assertEqual(len(owned), 1)
        self.assertEqual(owned[0].level, "WARN")
        self.assertEqual(owned[0].module, "practice.intake")
        self.assertIn('"conflict_scope":"' + scope + '"', owned[0].detail)
        self.assertNotIn("student_id", owned[0].detail)
        self.assertNotIn("student_name", owned[0].detail)


class MemoryPhotoGateTest(unittest.TestCase):
    def test_manual_adopt_and_revise_are_refused_when_the_page_has_no_photo(self) -> None:
        app = _app()
        with TestClient(app) as client:
            token = _login(client)
            _plant(app)
            paper_id = _issue(client, token, STUDENT_A)
            before = len(app.state.loop.decisions.history(paper_id))  # type: ignore[attr-defined]
            refused = [
                _decide(client, token, paper_id, 1, {"action": action, "verdict": "incorrect"})
                for action in ("manual", "adopt", "revise")
            ]
        for item in refused:
            self.assertEqual(item.status_code, 409, item.text)
            self.assertEqual(item.json()["code"], "intake_photo_required")
            self.assertEqual(item.json()["message"], PHOTO_REQUIRED)
        self.assertEqual(len(app.state.loop.decisions.history(paper_id)), before)  # type: ignore[attr-defined]

    def test_manual_is_saved_when_the_page_photo_is_received(self) -> None:
        app = _app()
        with TestClient(app) as client:
            token = _login(client)
            _plant(app)
            paper_id = _issue(client, token, STUDENT_A)
            uploaded = _put(client, token, paper_id, 1, _jpeg())
            saved = _decide(client, token, paper_id, 1, {"action": "manual", "verdict": "incorrect"})
        self.assertEqual(uploaded.status_code, 200, uploaded.text)
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(saved.json()["source"], "manual")
        self.assertEqual(len(app.state.loop.decisions.currents(paper_id)), 1)  # type: ignore[attr-defined]

    def test_page_one_can_be_graded_when_only_that_page_is_received(self) -> None:
        app = _app()
        with TestClient(app) as client:
            token = _login(client)
            _plant(app)
            paper_id = _issue(client, token, STUDENT_A)
            _two_pages(app, paper_id)
            uploaded = _put(client, token, paper_id, 1, _jpeg())
            saved = _decide(client, token, paper_id, 1, {"action": "manual", "verdict": "correct"})
            blocked = _decide(client, token, paper_id, 2, {"action": "manual", "verdict": "incorrect"})
        self.assertEqual(uploaded.status_code, 200, uploaded.text)
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(blocked.status_code, 409, blocked.text)
        self.assertEqual(blocked.json()["code"], "intake_photo_required")
        currents = app.state.loop.decisions.currents(paper_id)  # type: ignore[attr-defined]
        self.assertEqual([row.order_no for row in currents], [1])


class PgFilesAtomicWriteTest(unittest.TestCase):
    def test_shared_temp_suffix_is_not_the_write_path(self) -> None:
        text = Path("backend/practice/adapters/pg_files.py").read_text(encoding="utf-8")
        self.assertNotIn('with_suffix(".tmp")', text)

    def test_concurrent_writes_keep_the_digest_when_the_file_id_matches(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        files = PgFiles(object(), Path(directory.name))
        data = b"\xff\xd8same-bytes-m01b\xff\xd9"
        file_id = "file-" + hashlib.sha256(data).hexdigest()[:16]
        errors: list[BaseException] = []
        lock = threading.Lock()

        def write() -> None:
            try:
                files.store_bytes(file_id, data)
            except BaseException as exc:  # noqa: BLE001 - the test records the race
                with lock:
                    errors.append(exc)

        threads = [threading.Thread(target=write) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(errors, [])
        stored = (Path(directory.name) / file_id).read_bytes()
        self.assertEqual(stored, data)
        self.assertEqual(hashlib.sha256(stored).hexdigest(), hashlib.sha256(data).hexdigest())
        leftovers = [path.name for path in Path(directory.name).iterdir() if path.name != file_id]
        self.assertEqual(leftovers, [])


class PgIntakeOwnershipTest(unittest.TestCase):
    def setUp(self) -> None:
        if not os.environ.get("K12_PG_DSN", "").strip():
            self.skipTest("K12_PG_DSN is not set")
        from psycopg_pool import ConnectionPool

        from backend.bootstrap.compose import repo_root
        from backend.bootstrap.migrate import migrate
        from backend.practice.adapters.pg_decision import PgDecisions
        from backend.practice.adapters.pg_intake import PgIntake
        from backend.practice.adapters.pg_items import PgPracticeItems
        from backend.practice.adapters.pg_practice import PgPractice

        self.dsn = os.environ["K12_PG_DSN"]
        migrate(self.dsn, repo_root(), "up")
        self.pool = ConnectionPool(self.dsn, min_size=2, max_size=4, open=True)
        self.directory = tempfile.TemporaryDirectory()
        self.files = PgFiles(self.pool, Path(self.directory.name))
        self.intake = PgIntake(self.pool)
        self.practice = PgPractice(self.pool)
        self.items = PgPracticeItems(self.pool)
        self.decisions = PgDecisions(self.pool)
        self.logger = _Capture()
        self.papers: list[str] = []
        self.file_ids: list[str] = []

    def tearDown(self) -> None:
        pool = getattr(self, "pool", None)
        if pool is not None:
            self._cleanup()
            pool.close()
        directory = getattr(self, "directory", None)
        if directory is not None:
            directory.cleanup()

    def test_same_bytes_return_the_original_intake_when_replace_is_false_or_true(self) -> None:
        paper_id = self._issue("paper-m01b-same", STUDENT_A)
        first = self._upload(paper_id, 1, _jpeg(), replace=False)
        again = self._upload(paper_id, 1, _jpeg(), replace=False)
        forced = self._upload(paper_id, 1, _jpeg(), replace=True)
        self.assertIsInstance(first, Ok)
        assert isinstance(first, Ok) and isinstance(again, Ok) and isinstance(forced, Ok)
        self.assertIs(again.value["duplicate"], True)
        self.assertIs(forced.value["duplicate"], True)
        self.assertEqual(again.value["intake_id"], first.value["intake_id"])
        self.assertEqual(forced.value["intake_id"], first.value["intake_id"])
        self.assertEqual(self._row_count(paper_id), 1)

    def test_different_bytes_conflict_or_replace_when_replace_changes(self) -> None:
        paper_id = self._issue("paper-m01b-diff", STUDENT_A)
        first = self._upload(paper_id, 1, _jpeg(), replace=False)
        refused = self._upload(paper_id, 1, _jpeg(b"OTHER"), replace=False)
        replaced = self._upload(paper_id, 1, _jpeg(b"OTHER"), replace=True)
        self.assertIsInstance(first, Ok)
        self.assertIsInstance(refused, Err)
        assert isinstance(refused, Err) and isinstance(first, Ok) and isinstance(replaced, Ok)
        self.assertEqual(refused.code, "page_already_received")
        self.assertTrue(replaced.value["replaced"])
        self.assertNotEqual(replaced.value["intake_id"], first.value["intake_id"])
        self.assertEqual(self._row_count(paper_id), 2)
        self.assertEqual(len(self.intake.currents(paper_id)), 1)

    def test_same_bytes_are_refused_when_the_owner_differs(self) -> None:
        first_id = self._issue("paper-m01b-own-a", STUDENT_A)
        other_student = self._issue("paper-m01b-own-b", STUDENT_B)
        other_paper = self._issue("paper-m01b-own-c", STUDENT_A)
        same = self._issue("paper-m01b-own-d", STUDENT_A, pages=2)
        names = (STUDENT_A, STUDENT_B, first_id, other_student, other_paper, same)
        held = self._upload(first_id, 1, _jpeg(), replace=False)
        self.assertIsInstance(held, Ok)
        before_files = {path.name for path in Path(self.directory.name).iterdir()}
        cases = (
            (other_student, 1, "other_student"),
            (other_paper, 1, "other_paper"),
            (first_id, 2, "other_page"),
        )
        self._pages(first_id, 2)
        for paper_id, page_no, scope in cases:
            logger = _Capture()
            refused = self._upload(paper_id, page_no, _jpeg(), replace=False, logger=logger)
            self.assertIsInstance(refused, Err)
            assert isinstance(refused, Err)
            self.assertEqual(refused.code, "intake_ownership_conflict")
            self.assertEqual(refused.message, OWNERSHIP)
            self.assertIsNone(self.intake.current(paper_id, page_no) if paper_id != first_id or page_no != 1 else self.intake.current(first_id, 1))
            blob = refused.message + "\n" + "\n".join(event.detail for event in logger.events)
            for hidden in names:
                if hidden == paper_id:
                    continue
                self.assertNotIn(hidden, blob)
            owned = [event for event in logger.events if event.event == "intake_ownership_conflict"]
            self.assertEqual(len(owned), 1)
            self.assertIn('"conflict_scope":"' + scope + '"', owned[0].detail)
        self.assertEqual({path.name for path in Path(self.directory.name).iterdir()}, before_files)
        self.assertEqual(self._active_checksums(_digest(_jpeg())), 1)

    def test_one_owner_wins_when_two_threads_upload_the_same_bytes(self) -> None:
        left = self._issue("paper-m01b-race-a", STUDENT_A)
        right = self._issue("paper-m01b-race-b", STUDENT_B)
        barrier = threading.Barrier(2)
        found: list[object] = []
        lock = threading.Lock()

        def send(paper_id: str) -> None:
            barrier.wait()
            result = self._upload(paper_id, 1, _jpeg(), replace=False, logger=_Capture())
            with lock:
                found.append(result)

        threads = [threading.Thread(target=send, args=(left,)), threading.Thread(target=send, args=(right,))]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        oks = [item for item in found if isinstance(item, Ok)]
        errs = [item for item in found if isinstance(item, Err)]
        self.assertEqual(len(oks), 1)
        self.assertEqual(len(errs), 1)
        assert isinstance(errs[0], Err)
        self.assertEqual(errs[0].code, "intake_ownership_conflict")
        self.assertEqual(self._active_checksums(_digest(_jpeg())), 1)

    def test_decisions_wait_for_the_page_photo_when_the_formal_paper_has_none(self) -> None:
        paper_id = self._issue("paper-m01b-d01", STUDENT_A, pages=2)
        for action in ("manual", "adopt", "revise"):
            refused = self._decide(paper_id, 1, action, received=())
            self.assertIsInstance(refused, Err)
            assert isinstance(refused, Err)
            self.assertEqual(refused.code, "intake_photo_required")
            self.assertEqual(refused.message, PHOTO_REQUIRED)
        self.assertEqual(self.decisions.history(paper_id), ())
        uploaded = self._upload(paper_id, 1, _jpeg(b"PAGE1"), replace=False)
        self.assertIsInstance(uploaded, Ok)
        saved = self._decide(paper_id, 1, "manual", received=(1,))
        blocked = self._decide(paper_id, 2, "manual", received=(1,))
        self.assertIsInstance(saved, Ok)
        self.assertIsInstance(blocked, Err)
        assert isinstance(blocked, Err)
        self.assertEqual(blocked.code, "intake_photo_required")
        self.assertEqual([row.order_no for row in self.decisions.currents(paper_id)], [1])

    def _issue(self, paper_id: str, student_id: str, pages: int = 1) -> str:
        frozen = freeze_paper(
            paper_id=paper_id,
            teacher_id="teacher-m01b",
            student_id=student_id,
            subject_id="math",
            question_version_id="qv-m01b",
            answer_version_id="av-m01b",
            asset_ids=(),
            layout_template_id="",
            review_version_id="rev-m01b",
            item_order=tuple("sq-" + str(index) for index in range(1, pages + 1)),
            printed_external_id="ext-" + student_id,
            issued_on="2026-12-13",
        )
        self.assertNotIsInstance(frozen, Err)
        assert not isinstance(frozen, Err)
        self.papers.append(paper_id)
        rows = tuple(
            PracticeItem(
                paper_id=paper_id,
                order_no=index,
                question_version_id="qv-m01b",
                answer_version_id="av-m01b",
                stem_text="synth",
                answer_text="2",
                page_no=index,
            )
            for index in range(1, pages + 1)
        )
        self.items.place_composed(frozen, rows)
        return paper_id

    def _pages(self, paper_id: str, count: int) -> None:
        current = self.items.items_of(paper_id)
        first = current[0]
        rows = [replace(first, order_no=1, page_no=1)]
        for index in range(2, count + 1):
            rows.append(replace(first, order_no=index, page_no=index))
        self.items.set_items(paper_id, tuple(rows))

    def _upload(
        self,
        paper_id: str,
        page_no: int,
        body: bytes,
        *,
        replace: bool,
        logger: _Capture | None = None,
    ) -> Ok[dict[str, object]] | Err:
        result = upload_intake(
            paper_id=paper_id,
            page_no=page_no,
            body=body,
            content_type="image/jpeg",
            located_by="manual",
            qr_text="",
            replace=replace,
            actor_id="teacher-m01b",
            actor_role="teacher",
            practice=self.practice,
            auth=SimpleNamespace(allow=lambda *_: True),
            items=self.items,
            files=self.files,
            intake=self.intake,
            logger=logger or self.logger,
            request_id="req-m01b-" + uuid.uuid4().hex[:8],
        )
        if isinstance(result, Ok):
            self.file_ids.append(str(result.value["file_id"]))
        return result

    def _decide(self, paper_id: str, order_no: int, action: str, *, received: tuple[int, ...]) -> Ok[dict[str, object]] | Err:
        return save_decision(
            paper_id=paper_id,
            order_no=order_no,
            action=action,
            verdict="incorrect",
            corrected_transcription="",
            comment="",
            actor_id="teacher-m01b",
            actor_role="teacher",
            store=self.practice,
            auth=SimpleNamespace(allow=lambda *_: True),
            items=self.items,
            decisions=self.decisions,
            facts={"received_pages": list(received), "suggestions": [], "stale_orders": []},
            logger=self.logger,
            request_id="req-m01b-decide",
        )

    def _row_count(self, paper_id: str) -> int:
        with self.pool.connection() as conn:  # type: ignore[attr-defined]
            row = conn.execute("SELECT count(*) FROM intake_page WHERE paper_id = %s", (paper_id,)).fetchone()
        return int(row[0]) if row is not None else 0

    def _active_checksums(self, checksum: str) -> int:
        with self.pool.connection() as conn:  # type: ignore[attr-defined]
            row = conn.execute(
                """
                SELECT count(*)
                FROM intake_page AS intake
                JOIN files ON files.file_id = intake.file_id
                WHERE intake.superseded_at IS NULL AND files.checksum = %s
                """,
                (checksum,),
            ).fetchone()
        return int(row[0]) if row is not None else 0

    def _cleanup(self) -> None:
        papers = list(dict.fromkeys(self.papers))
        file_ids = list(dict.fromkeys(self.file_ids))
        if not papers and not file_ids:
            return
        with self.pool.connection() as conn:  # type: ignore[attr-defined]
            with conn.transaction():
                if papers:
                    conn.execute("DELETE FROM teacher_decision WHERE paper_id = ANY(%s)", (papers,))
                    conn.execute("DELETE FROM intake_page WHERE paper_id = ANY(%s)", (papers,))
                    conn.execute("DELETE FROM practice_item_box WHERE paper_id = ANY(%s)", (papers,))
                    conn.execute("DELETE FROM practice_item WHERE paper_id = ANY(%s)", (papers,))
                    conn.execute("DELETE FROM paper_pages WHERE paper_id = ANY(%s)", (papers,))
                    conn.execute("DELETE FROM attempts WHERE paper_id = ANY(%s)", (papers,))
                    conn.execute("DELETE FROM confirmations WHERE paper_id = ANY(%s)", (papers,))
                    conn.execute("DELETE FROM papers WHERE paper_id = ANY(%s)", (papers,))
                if file_ids:
                    conn.execute("DELETE FROM files WHERE file_id = ANY(%s)", (file_ids,))


def _page_if_new(app: object, paper_id: str, page_no: int, before: int) -> object:
    return app.state.loop.intake.current(paper_id, page_no)  # type: ignore[attr-defined]


def _current_at(app: object, paper_id: str) -> str:
    row = app.state.loop.intake.current(paper_id, 1)  # type: ignore[attr-defined]
    return "" if row is None else row.uploaded_at


def _two_pages(app: object, paper_id: str) -> None:
    rows = app.state.loop.items.items_of(paper_id)  # type: ignore[attr-defined]
    first = rows[0]
    app.state.loop.items.set_items(  # type: ignore[attr-defined]
        paper_id,
        (replace(first, order_no=1, page_no=1), replace(first, order_no=2, page_no=2)),
    )


def _upload_direct(app: object, paper_id: str, page_no: int, body: bytes, logger: _Capture) -> Ok[dict[str, object]] | Err:
    loop = app.state.loop  # type: ignore[attr-defined]
    return upload_intake(
        paper_id=paper_id,
        page_no=page_no,
        body=body,
        content_type="image/jpeg",
        located_by="manual",
        qr_text="",
        replace=False,
        actor_id=ACTOR_TEACHER_ID,
        actor_role="teacher",
        practice=loop.practice,
        auth=loop.auth,
        items=loop.items,
        files=loop.files,
        intake=loop.intake,
        logger=logger,
        request_id="req-m01b-direct",
    )


def _jpeg(extra: bytes = b"") -> bytes:
    return b"\xff\xd8" + b"M01B" + extra + b"\xff\xd9"


def _digest(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def _app() -> object:
    with mock.patch.dict(os.environ, {"K12_LOG_FILE": "0", "K12_PG_DSN": "", "K12_PAPER_QR": "on"}):
        return create_app(seed=True)


def _login(client: TestClient) -> str:
    response = client.post("/api/login", json={"username": ACTOR_TEACHER_ID, "secret": SYNTH_SECRET})
    if response.status_code != 200:
        raise AssertionError(response.text)
    return str(response.json()["csrf_token"])


def _issue(client: TestClient, token: str, student_id: str) -> str:
    published = client.post("/api/catalog/q-v1/publish", headers={"X-K12-CSRF": token})
    if published.status_code not in (200, 409):
        raise AssertionError(published.text)
    opened = client.post(
        "/api/practice/papers",
        json={
            "student_id": student_id,
            "subject_id": "math",
            "question_version_id": "q-v1",
            "review_version_id": "rev-1",
        },
        headers={"X-K12-CSRF": token},
    )
    if opened.status_code != 200:
        raise AssertionError(opened.text)
    return str(opened.json()["paper_id"])


def _put(client: TestClient, token: str, paper_id: str, page: int, body: bytes, **query: str) -> object:
    target = "/api/practice/papers/" + paper_id + "/pages/" + str(page) + "/intake?located_by=manual"
    if query:
        target += "&" + "&".join(key + "=" + value for key, value in query.items())
    return client.put(
        target,
        content=body,
        headers={"Content-Type": "image/jpeg", "X-K12-CSRF": token},
    )


def _decide(client: TestClient, token: str, paper_id: str, order_no: int, body: dict[str, str]) -> object:
    return client.put(
        "/api/practice/papers/" + paper_id + "/items/" + str(order_no) + "/decision",
        json=body,
        headers={"X-K12-CSRF": token},
    )


def _plant(app: object) -> None:
    identity = app.state.loop.identity  # type: ignore[attr-defined]
    now = datetime.now(timezone.utc)
    rows = (
        (STUDENT_A, EXT_A, NAME_A),
        (STUDENT_B, EXT_B, NAME_B),
    )
    for student_id, external_id, name in rows:
        if identity.students.by_id(student_id) is not None:
            continue
        identity.students.insert(
            Student(
                student_id=student_id,
                external_id=external_id,
                name=name,
                grade="g7",
                subject_id="math",
                status="active",
                created_by=ACTOR_TEACHER_ID,
                created_at=now,
                updated_at=now,
            )
        )
        identity.grants.insert(
            Grant(
                grant_id=str(uuid.uuid4()),
                teacher_id=ACTOR_TEACHER_ID,
                student_id=student_id,
                subject_id="math",
                granted_by=ACTOR_TEACHER_ID,
                granted_at=now,
            )
        )
