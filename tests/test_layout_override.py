"""Question layout overrides. Stems are synthetic. PostgreSQL runs only when K12_PG_DSN is set."""

from __future__ import annotations

import os
import unittest
from unittest import mock

from fastapi.testclient import TestClient

from backend.bootstrap.http_app import create_app
from backend.bootstrap.synthetic import ACTOR_TEACHER_ID, SYNTH_SECRET
from backend.catalog.adapters.memory import MemoryApprovals
from backend.catalog.adapters.memory_publications import MemoryPublications
from backend.catalog.domain.publication import Publication
from backend.catalog.domain.snapshot import ApprovalSnapshot
from backend.kernel.result import Err, Ok
from backend.practice.adapters.files import MemoryFiles
from backend.practice.adapters.memory import MemoryAuth, MemoryPractice
from backend.practice.adapters.memory_decision import MemoryDecisions
from backend.practice.adapters.memory_items import MemoryComposedWriter, MemoryPracticeItems
from backend.practice.adapters.memory_layout import MemoryLayoutOverrides
from backend.practice.adapters.pdf_page import StdPdf
from backend.practice.api import IssuePaperCommand
from backend.practice.application.follow_up import issue_follow_up
from backend.practice.application.open_multi import open_multi_paper
from backend.practice.application.open_paper import open_paper
from backend.practice.domain.decision import TeacherDecision
from backend.practice.domain.flow_layout import FlowQuestion, ItemTooLong, content_size, flow_place
from backend.practice.domain.layout_override import QuestionLayoutOverride, validate_override
from backend.practice.domain.layout_params import load_layout
from backend.kernel.log_event import LogEvent

_TEACHER = "teacher-synth-l2"
_STUDENT = "student-synth-l2"
_SUBJECT = "math"
_STEM = "synth-l2-stem"
_ANSWER = "synth-l2-answer"


class ValidateOverrideTest(unittest.TestCase):
    def test_bounds(self) -> None:
        params = _params()
        width = params.page_width - params.margin_left - params.margin_right
        self.assertEqual(width, content_size(params)[0])
        limit = content_size(params)[1] - params.line_height - params.box_top_gap
        self.assertIsNone(_check(params, blank_widths=(36, width)))
        self.assertIsNone(_check(params, box_height=24, answer_space="small"))
        self.assertIsNone(_check(params, box_height=limit, answer_space="large"))
        self.assertEqual(_check(params, blank_widths=()).code, "validation_failed")  # type: ignore[union-attr]
        self.assertEqual(_check(params, blank_widths=(35.9,)).code, "validation_failed")  # type: ignore[union-attr]
        self.assertEqual(_check(params, blank_widths=(width + 1,)).code, "validation_failed")  # type: ignore[union-attr]
        self.assertEqual(_check(params, blank_widths=(True,)).code, "validation_failed")  # type: ignore[union-attr]
        self.assertEqual(_check(params, blank_widths=(float("nan"),)).code, "validation_failed")  # type: ignore[union-attr]
        self.assertEqual(_check(params, blank_widths=(float("inf"),)).code, "validation_failed")  # type: ignore[union-attr]
        self.assertEqual(_check(params, blank_widths=tuple(36 for _ in range(21))).code, "validation_failed")  # type: ignore[union-attr]
        self.assertEqual(_check(params, answer_space="nope").code, "validation_failed")  # type: ignore[union-attr]
        self.assertEqual(_check(params, option_cols="3").code, "validation_failed")  # type: ignore[union-attr]
        self.assertEqual(_check(params, box_height=True).code, "validation_failed")  # type: ignore[union-attr]
        self.assertEqual(_check(params, box_height=23).code, "validation_failed")  # type: ignore[union-attr]
        self.assertEqual(_check(params, box_height=limit + 0.1).code, "validation_failed")  # type: ignore[union-attr]
        self.assertEqual(_check(params, box_height=40, answer_space="letter").code, "validation_failed")  # type: ignore[union-attr]
        self.assertEqual(_check(params, box_height=40, answer_space="blanks").code, "validation_failed")  # type: ignore[union-attr]
        self.assertEqual(_check(params, box_height=40, answer_space="full").code, "validation_failed")  # type: ignore[union-attr]
        blanks = validate_override(
            QuestionLayoutOverride("qv-synth-l2", box_height=40),
            params,
            effective_space="blanks",
        )
        self.assertIsInstance(blanks, Err)
        assert isinstance(blanks, Err)
        self.assertEqual(blanks.code, "validation_failed")
        self.assertIn("small", blanks.message)
        blocked = validate_override(
            QuestionLayoutOverride("qv-synth-l2", box_height=40),
            params,
            effective_space="letter",
        )
        self.assertIsInstance(blocked, Err)
        assert isinstance(blocked, Err)
        self.assertEqual(blocked.code, "validation_failed")
        self.assertIsNone(
            validate_override(
                QuestionLayoutOverride("qv-synth-l2", answer_space="small", box_height=40),
                params,
                effective_space="letter",
            )
        )


class FlowOverrideTest(unittest.TestCase):
    def test_custom_blank_widths_wrap_and_match_the_height(self) -> None:
        params = _params()
        question = FlowQuestion(1, "qv-synth-widths", "synth ____ ____", (), "blanks", 2, blank_widths=(300, 300))
        placed = flow_place((question,), params)
        self.assertNotIsInstance(placed, ItemTooLong)
        assert not isinstance(placed, ItemTooLong)
        boxes = placed[0].boxes
        self.assertEqual([box.w for box in boxes], [300, 300])
        self.assertNotEqual(boxes[0].y, boxes[1].y)
        self.assertEqual(boxes[0].x, params.margin_left)
        self.assertEqual(boxes[1].x, params.margin_left)
        self.assertEqual(boxes[0].y - boxes[1].y, params.blank_height + params.blank_gap)

    def test_uniform_widths_keep_the_old_grid(self) -> None:
        params = _params()
        question = FlowQuestion(1, "qv-synth-grid", "synth ____ ____ ____", (), "blanks", 3, answer_style="box")
        placed = flow_place((question,), params)
        assert not isinstance(placed, ItemTooLong)
        slot = params.blank_width + params.blank_gap
        left = params.margin_left
        self.assertEqual([box.x for box in placed[0].boxes], [left, left + slot, left + 2 * slot])
        self.assertEqual({box.y for box in placed[0].boxes}, {placed[0].boxes[0].y})

    def test_custom_box_height_and_item_too_long(self) -> None:
        params = _params()
        placed = flow_place((FlowQuestion(1, "qv-synth-box", _STEM, (), "small", 1, box_height=100),), params)
        assert not isinstance(placed, ItemTooLong)
        self.assertEqual(placed[0].boxes[0].h, 100)
        self.assertEqual(placed[0].boxes[0].kind, "small")
        too_tall = flow_place(
            (FlowQuestion(1, "qv-synth-tall", _STEM, (), "small", 1, box_height=content_size(params)[1]),),
            params,
        )
        self.assertIsInstance(too_tall, ItemTooLong)


class MemoryLayoutContractTest(unittest.TestCase):
    def test_save_get_many_and_delete(self) -> None:
        store = MemoryLayoutOverrides()
        row = QuestionLayoutOverride("qv-synth-l2", answer_space="small", option_cols="2", blank_widths=(80, 90), box_height=100)
        self.assertIsNone(store.get("qv-synth-l2"))
        self.assertEqual(store.get_many(("qv-synth-l2",)), {})
        store.save(row, "admin-synth")
        self.assertEqual(store.get("qv-synth-l2"), row)
        self.assertEqual(store.get_many(("missing", "qv-synth-l2")), {"qv-synth-l2": row})
        self.assertTrue(store.delete("qv-synth-l2"))
        self.assertFalse(store.delete("qv-synth-l2"))
        self.assertIsNone(store.get("qv-synth-l2"))


class IssueOverrideTest(unittest.TestCase):
    def test_new_paper_uses_the_override_and_the_old_paper_stays(self) -> None:
        world = _World()
        world.put("qv-synth-l2-one", "solution")
        first = world.issue("qv-synth-l2-one")
        before = world.boxes(first.paper_id)
        before_params = world.paper(first.paper_id).layout_params
        self.assertEqual(before[0][2], "large")
        self.assertEqual(before[0][1], 240)
        world.layouts.save(QuestionLayoutOverride("qv-synth-l2-one", box_height=100), "admin-synth")
        self.assertEqual(world.boxes(first.paper_id), before)
        self.assertEqual(world.paper(first.paper_id).layout_params, before_params)
        second = world.issue("qv-synth-l2-one")
        self.assertNotEqual(second.paper_id, first.paper_id)
        self.assertEqual(world.boxes(second.paper_id)[0][1], 100)
        self.assertEqual(world.boxes(first.paper_id), before)

    def test_follow_up_reads_the_latest_override(self) -> None:
        world = _World()
        world.put("qv-synth-l2-follow", "single_choice")
        source = world.issue("qv-synth-l2-follow")
        before = world.boxes(source.paper_id)
        self.assertEqual(before[0][2], "letter")
        world.layouts.save(QuestionLayoutOverride("qv-synth-l2-follow", answer_space="small", box_height=80), "admin-synth")
        world.decisions.replace(
            TeacherDecision(
                decision_id="decision-synth-l2",
                paper_id=source.paper_id,
                order_no=1,
                verdict="incorrect",
                source="manual",
                decided_by=_TEACHER,
                decided_at="2026-12-02T00:00:00Z",
            )
        )
        opened = issue_follow_up(
            source.paper_id,
            order_nos=[1],
            review_version_id="rev-synth-l2",
            actor_teacher_id=_TEACHER,
            approvals=world.approvals,
            auth=world.auth,
            store=world.practice,
            items=world.items,
            decisions=world.decisions,
            writer=world.writer,
            files=world.files,
            renderer=world.renderer,
            publications=world.publications,
            logger=world.logger,
            request_id="req-synth-l2",
            qr_printed=False,
            printed_external_id="synth-0002",
            attempt_text="synth-attempt",
            bind_attempt=True,
            layouts=world.layouts,
        )
        self.assertIsInstance(opened, Ok)
        assert isinstance(opened, Ok)
        new_id = opened.value.paper.paper_id
        self.assertNotEqual(new_id, source.paper_id)
        self.assertEqual(world.boxes(new_id)[0], (world.boxes(new_id)[0][0], 80, "small"))
        self.assertEqual(world.boxes(source.paper_id), before)
        self.assertEqual(world.paper(source.paper_id).layout_params, source.layout_params)

    def test_multi_paper_applies_only_the_overridden_item(self) -> None:
        world = _World()
        world.put("qv-synth-l2-a", "fill_blank", stem="synth ____ ____")
        world.put("qv-synth-l2-b", "fill_blank", stem="synth ____ ____")
        world.layouts.save(QuestionLayoutOverride("qv-synth-l2-b", blank_widths=(300, 300)), "admin-synth")
        opened = open_multi_paper(
            teacher_id=_TEACHER,
            student_id=_STUDENT,
            subject_id=_SUBJECT,
            review_version_id="rev-synth-l2",
            question_version_ids=("qv-synth-l2-a", "qv-synth-l2-b"),
            qr_printed=False,
            printed_external_id="synth-0003",
            slots_per_page=1,
            layout_kind="flow",
            approvals=world.approvals,
            auth=world.auth,
            store=world.practice,
            items=world.items,
            writer=world.writer,
            files=world.files,
            renderer=world.renderer,
            logger=world.logger,
            request_id="req-synth-l2-multi",
            attempt_text="synth-attempt",
            publications=world.publications,
            layouts=world.layouts,
        )
        self.assertIsInstance(opened, Ok)
        assert isinstance(opened, Ok)
        rows = world.items.items_of(opened.value.paper.paper_id)
        self.assertEqual([box.w for box in rows[0].boxes], [_params().blank_width, _params().blank_width])
        self.assertEqual([box.w for box in rows[1].boxes], [300, 300])
        self.assertNotEqual(rows[1].boxes[0].y, rows[1].boxes[1].y)


class LayoutHttpTest(unittest.TestCase):
    def test_teacher_is_forbidden_and_admin_can_preview_without_writing(self) -> None:
        app = _app()
        with TestClient(app) as teacher:
            token = _login(teacher, ACTOR_TEACHER_ID, SYNTH_SECRET)
            refused = teacher.get("/api/admin/layout/questions/qv-synth-l2")
            preview = teacher.post(
                "/api/admin/layout/preview",
                json={"question_version_ids": ["qv-synth-l2"]},
                headers={"X-K12-CSRF": token},
            )
        self.assertEqual(refused.status_code, 403)
        self.assertEqual(refused.json()["code"], "permission_denied")
        self.assertEqual(preview.status_code, 403)
        self.assertEqual(preview.json()["code"], "permission_denied")

        app.state.loop.approvals.put(_snapshot("qv-synth-l2", "solution", question_approved=False))
        papers_before = len(app.state.loop.practice.list_papers())
        files_before = len(app.state.loop.files._items)
        with TestClient(app) as admin:
            token = _login_admin(admin)
            missing = admin.get("/api/admin/layout/questions/qv-missing")
            self.assertEqual(missing.status_code, 404)
            self.assertEqual(missing.json()["code"], "not_found")
            audits_before = len(app.state.loop.identity.audits.rows)
            current = admin.get("/api/admin/layout/questions/qv-synth-l2")
            self.assertEqual(current.status_code, 200, current.text)
            self.assertFalse(current.json()["has_override"])
            self.assertIsNone(current.json()["override"])
            self.assertEqual(current.json()["effective_space"], "large")
            self.assertEqual(current.json()["default_box_height"], 240)
            self.assertEqual(len(app.state.loop.identity.audits.rows), audits_before)
            bad = admin.put(
                "/api/admin/layout/questions/qv-synth-l2",
                json={"box_height": 10},
                headers={"X-K12-CSRF": token},
            )
            self.assertEqual(bad.status_code, 400)
            self.assertEqual(bad.json()["code"], "validation_failed")
            app.state.loop.approvals.put(_snapshot("qv-synth-l2-blanks", "fill_blank"))
            by_type = admin.put(
                "/api/admin/layout/questions/qv-synth-l2-blanks",
                json={"box_height": 40},
                headers={"X-K12-CSRF": token},
            )
            self.assertEqual(by_type.status_code, 400)
            self.assertEqual(by_type.json()["code"], "validation_failed")
            by_space = admin.put(
                "/api/admin/layout/questions/qv-synth-l2",
                json={"answer_space": "blanks", "box_height": 40},
                headers={"X-K12-CSRF": token},
            )
            self.assertEqual(by_space.status_code, 400)
            self.assertEqual(by_space.json()["code"], "validation_failed")
            naked = admin.post("/api/admin/layout/preview", json={"question_version_ids": ["qv-synth-l2"]})
            self.assertEqual(naked.status_code, 403)
            self.assertEqual(naked.json()["code"], "csrf")
            saved = admin.put(
                "/api/admin/layout/questions/qv-synth-l2",
                json={"answer_space": "small", "option_cols": "2", "blank_widths": [80], "box_height": 100},
                headers={"X-K12-CSRF": token},
            )
            self.assertEqual(saved.status_code, 200, saved.text)
            self.assertEqual(saved.json()["outcome"], "saved")
            drawn = admin.post(
                "/api/admin/layout/preview",
                json={
                    "question_version_ids": ["qv-synth-l2"],
                    "draft_overrides": {"qv-synth-l2": {"answer_space": "medium", "box_height": 48}},
                },
                headers={"X-K12-CSRF": token},
            )
            self.assertEqual(drawn.status_code, 200, drawn.content[:80])
            self.assertEqual(drawn.headers["content-type"], "application/pdf")
            self.assertTrue(drawn.content.startswith(b"%PDF-"))
            self.assertIn(b"preview-0001", drawn.content)
            self.assertEqual(len(app.state.loop.practice.list_papers()), papers_before)
            self.assertEqual(len(app.state.loop.files._items), files_before)
            audit = [row for row in app.state.loop.identity.audits.rows if row.action == "question_layout_updated"]
            self.assertEqual(len(audit), 1)
            self.assertEqual(audit[0].target_kind, "question_version")
            self.assertEqual(audit[0].target_id, "qv-synth-l2")
            self.assertNotIn(_STEM, audit[0].detail_json)
            self.assertNotIn(_ANSWER, audit[0].detail_json)
            preview_audit = [row for row in app.state.loop.identity.audits.rows if "preview" in row.action]
            self.assertEqual(preview_audit, [])
            cleared = admin.put(
                "/api/admin/layout/questions/qv-synth-l2",
                json={"answer_space": None, "option_cols": None, "blank_widths": None, "box_height": None},
                headers={"X-K12-CSRF": token},
            )
            self.assertEqual(cleared.status_code, 200, cleared.text)
            self.assertEqual(cleared.json()["outcome"], "reset")
            again = admin.delete("/api/admin/layout/questions/qv-synth-l2", headers={"X-K12-CSRF": token})
            self.assertEqual(again.status_code, 200, again.text)
            self.assertEqual(again.json()["outcome"], "absent")
        reset = [row for row in app.state.loop.identity.audits.rows if row.action == "question_layout_reset"]
        self.assertEqual(len(reset), 1)
        self.assertEqual(len(app.state.loop.practice.list_papers()), papers_before)
        self.assertEqual(len(app.state.loop.files._items), files_before)


class LayoutStyleHttpTest(unittest.TestCase):
    def test_answer_style_is_saved_listed_and_kept_off_the_page(self) -> None:
        app = _app()
        app.state.loop.approvals.put(_snapshot("qv-synth-style", "single_choice", stem="synth ()"))
        with TestClient(app) as teacher:
            token = _login(teacher, ACTOR_TEACHER_ID, SYNTH_SECRET)
            refused = teacher.get("/api/admin/layout/overrides", headers={"X-K12-CSRF": token})
        self.assertEqual(refused.status_code, 403)
        with TestClient(app) as admin:
            token = _login_admin(admin)
            saved = admin.put(
                "/api/admin/layout/questions/qv-synth-style",
                json={"answer_style": "inline"},
                headers={"X-K12-CSRF": token},
            )
            self.assertEqual(saved.status_code, 200, saved.text)
            current = admin.get("/api/admin/layout/questions/qv-synth-style")
            self.assertEqual(current.status_code, 200, current.text)
            self.assertEqual(current.json()["effective_style"], "inline")
            self.assertEqual(current.json()["override"]["answer_style"], "inline")
            self.assertNotIn("synth ()", current.text)
            self.assertNotIn(_ANSWER, current.text)
            listed = admin.get("/api/admin/layout/overrides")
            self.assertEqual(listed.status_code, 200, listed.text)
            self.assertEqual(listed.json()["question_version_ids"], ["qv-synth-style"])
            bad = admin.put(
                "/api/admin/layout/questions/qv-synth-style",
                json={"answer_style": "wide"},
                headers={"X-K12-CSRF": token},
            )
            self.assertEqual(bad.status_code, 400)
            self.assertEqual(bad.json()["code"], "validation_failed")


class PgLayoutContractTest(unittest.TestCase):
    def test_v021_round_trip_and_override_crud(self) -> None:
        dsn = os.environ.get("K12_PG_DSN", "").strip()
        if not dsn:
            self.skipTest("K12_PG_DSN is not set")
        _pg_round_trip(dsn)


def _check(params: object, **kwargs: object) -> Err | None:
    return validate_override(QuestionLayoutOverride("qv-synth-l2", **kwargs), params)  # type: ignore[arg-type]


def _params() -> object:
    loaded = load_layout()
    if hasattr(loaded, "field"):
        raise AssertionError(loaded.message)
    return loaded


class _Log:
    def log(self, event: LogEvent) -> None:
        return None


class _World:
    def __init__(self) -> None:
        self.approvals = MemoryApprovals()
        self.publications = MemoryPublications()
        self.practice = MemoryPractice()
        self.items = MemoryPracticeItems()
        self.writer = MemoryComposedWriter(self.practice, self.items)
        self.decisions = MemoryDecisions()
        self.auth = MemoryAuth()
        self.auth.grant(_TEACHER, _STUDENT, _SUBJECT)
        self.files = MemoryFiles()
        self.renderer = StdPdf()
        self.layouts = MemoryLayoutOverrides()
        self.logger = _Log()

    def put(self, version_id: str, question_type: str, stem: str = _STEM) -> None:
        self.approvals.put(_snapshot(version_id, question_type, stem=stem))
        self.publications.put(
            Publication(
                publication_id="pub-" + version_id,
                question_version_id=version_id,
                answer_version_id="a-" + version_id,
                subject_id=_SUBJECT,
                status="active",
            )
        )

    def issue(self, version_id: str) -> object:
        opened = open_paper(
            IssuePaperCommand(
                teacher_id=_TEACHER,
                student_id=_STUDENT,
                subject_id=_SUBJECT,
                question_version_id=version_id,
                review_version_id="rev-synth-l2",
                printed_external_id="synth-0001",
                layout_kind="flow",
            ),
            self.approvals,
            self.auth,
            self.practice,
            self.files,
            self.renderer,
            self.logger,
            "req-synth-l2-issue",
            actor_teacher_id=_TEACHER,
            attempt_text="synth-attempt",
            publications=self.publications,
            items=self.items,
            layouts=self.layouts,
        )
        if not isinstance(opened, Ok):
            raise AssertionError(opened.message)
        return opened.value.paper

    def boxes(self, paper_id: str) -> tuple[tuple[float, float, str], ...]:
        rows = self.items.items_of(paper_id)
        return tuple((box.x, box.h, box.kind) for row in rows for box in row.boxes)

    def paper(self, paper_id: str) -> object:
        found = self.practice.get_paper(paper_id)
        if found is None:
            raise AssertionError(paper_id)
        return found


def _snapshot(
    version_id: str,
    question_type: str,
    *,
    stem: str = _STEM,
    question_approved: bool = True,
) -> ApprovalSnapshot:
    return ApprovalSnapshot(
        question_version_id=version_id,
        answer_version_id="a-" + version_id,
        asset_ids=(),
        layout_template_id="layout-synth",
        question_approved=question_approved,
        answer_approved=question_approved,
        retired=False,
        subject_id=_SUBJECT,
        item_order=("sq-1",),
        stem=stem,
        answer_text=_ANSWER,
        type=question_type,
    )


def _app() -> object:
    with mock.patch.dict(
        os.environ,
        {"K12_BOOTSTRAP_ADMIN_USERNAME": "admin", "K12_BOOTSTRAP_ADMIN_PASSWORD": "admin-pass1"},
    ):
        return create_app(seed=True)


def _login(client: TestClient, username: str, secret: str) -> str:
    response = client.post("/api/login", json={"username": username, "secret": secret})
    if response.status_code != 200:
        raise AssertionError(response.text)
    token = response.json()["csrf_token"]
    if not isinstance(token, str):
        raise AssertionError("csrf token missing")
    return token


def _login_admin(client: TestClient) -> str:
    token = _login(client, "admin", "admin-pass1")
    changed = client.post(
        "/api/account/password",
        json={"old_secret": "admin-pass1", "new_secret": "admin-pass2"},
        headers={"X-K12-CSRF": token},
    )
    if changed.status_code != 200:
        raise AssertionError(changed.text)
    return _login(client, "admin", "admin-pass2")


def _pg_round_trip(dsn: str) -> None:
    import psycopg

    from backend.bootstrap.compose import repo_root
    from backend.bootstrap.migrate import discover, migrate, sql_statements
    from backend.practice.adapters.pg_layout import PgLayoutOverrides

    root = repo_root()
    migrate(dsn, root, "up")
    found = discover(root)
    item = next(row for row in found if row.version == "V021")
    newer = next(row for row in found if row.version == "V022")
    _expect_v021(dsn, True)
    store = PgLayoutOverrides(_pool(dsn))
    row = QuestionLayoutOverride("qv-synth-l2-pg", answer_space="medium", option_cols="1", blank_widths=(40, 50), box_height=48)
    try:
        store.save(row, "admin-synth")
        found = store.get("qv-synth-l2-pg")
        if found != row:
            raise AssertionError(found)
        many = store.get_many(("qv-synth-l2-pg", "missing"))
        if many != {"qv-synth-l2-pg": row}:
            raise AssertionError(many)
        if store.delete("qv-synth-l2-pg") is not True or store.get("qv-synth-l2-pg") is not None:
            raise AssertionError("delete did not remove the row")
        with psycopg.connect(dsn) as conn:
            with conn.transaction():
                for statement in sql_statements(newer.down.read_text(encoding="utf-8")):
                    conn.execute(statement)
                conn.execute("DELETE FROM schema_migrations WHERE version = %s", ("V022",))
                for statement in sql_statements(item.down.read_text(encoding="utf-8")):
                    conn.execute(statement)
                conn.execute("DELETE FROM schema_migrations WHERE version = %s", ("V021",))
        _expect_v021(dsn, False)
    finally:
        migrate(dsn, root, "up")
        _expect_v021(dsn, True)


def _pool(dsn: str) -> object:
    from psycopg_pool import ConnectionPool

    pool = ConnectionPool(dsn, min_size=1, max_size=1, open=True)
    return pool


def _expect_v021(dsn: str, present: bool) -> None:
    import psycopg

    with psycopg.connect(dsn) as conn:
        tables = {
            row[0]
            for row in conn.execute(
                """
                SELECT table_name FROM information_schema.tables
                WHERE table_name IN ('paper_layout_template', 'question_layout_override')
                """
            ).fetchall()
        }
        index = conn.execute(
            "SELECT indexdef FROM pg_indexes WHERE indexname = 'paper_layout_template_one_default'"
        ).fetchone()
    if present:
        if tables != {"paper_layout_template", "question_layout_override"}:
            raise AssertionError(tables)
        if index is None or "WHERE is_default" not in index[0]:
            raise AssertionError(index)
        return
    if tables or index is not None:
        raise AssertionError((tables, index))
