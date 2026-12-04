"""Revise keeps structured stems. Memory always runs. PostgreSQL runs when K12_PG_DSN is set."""

from __future__ import annotations

import os
import unittest

from backend.catalog.adapters.memory import MemoryApprovals
from backend.catalog.application.publish_version import revise_text
from backend.catalog.domain.formula_parts import parse_inline_math
from backend.catalog.domain.snapshot import ApprovalSnapshot
from backend.kernel.log_event import LogEvent
from backend.kernel.result import Err, Ok
from backend.practice.application.issue_flow import place_flow
from backend.practice.domain.item import PracticeItem
from http_client import signed_client


class _Log:
    def __init__(self) -> None:
        self.events: list[LogEvent] = []

    def log(self, event: LogEvent) -> None:
        self.events.append(event)


def _snapshot(
    question_version_id: str = "qv-synth-p2-mem-v1",
    *,
    stem: str = r"计算 $\frac{1}{2}$",
    answer_text: str = "synth-old",
    stem_parts: tuple[tuple[str, str], ...] | None = (("text", "计算 "), ("math", r"\frac{1}{2}")),
    option_parts: tuple[tuple[str, tuple[tuple[str, str], ...]], ...] | None = (
        ("A", (("text", "synth-a"),)),
    ),
    options: tuple[str, ...] = ("A. synth-a",),
) -> ApprovalSnapshot:
    return ApprovalSnapshot(
        question_version_id=question_version_id,
        answer_version_id="av-synth-p2-mem-v1",
        asset_ids=(),
        layout_template_id="",
        question_approved=True,
        answer_approved=True,
        retired=False,
        subject_id="math",
        item_order=("1",),
        stem=stem,
        answer_text=answer_text,
        type="single_choice",
        structure="choice",
        options=options,
        stem_parts=stem_parts,
        option_parts=option_parts,
    )


class ParseInlineMathTest(unittest.TestCase):
    def test_plain_text_stays_structured_and_broken_dollars_stay_none(self) -> None:
        self.assertEqual(parse_inline_math("plain"), (("text", "plain"),))
        self.assertEqual(
            parse_inline_math(r"a $x$ b"),
            (("text", "a "), ("math", "x"), ("text", " b")),
        )
        self.assertEqual(parse_inline_math(r"$\frac{1}{2}$"), (("math", r"\frac{1}{2}"),))
        self.assertIsNone(parse_inline_math(r"\frac{1}{2}"))
        self.assertIsNone(parse_inline_math("a $$ b"))
        self.assertIsNone(parse_inline_math("unclosed $x"))


class RevisePartsTest(unittest.TestCase):
    def test_an_answer_edit_keeps_parts_and_still_places(self) -> None:
        approvals = MemoryApprovals()
        current = _snapshot()
        approvals.put(current)
        revised = revise_text(
            current.question_version_id,
            current.stem,
            "synth-new",
            approvals,
            _Log(),
            "req-synth",
        )
        self.assertIsInstance(revised, Ok)
        assert isinstance(revised, Ok)
        self.assertNotEqual(revised.value.question_version_id, current.question_version_id)
        self.assertEqual(revised.value.stem_parts, current.stem_parts)
        self.assertEqual(revised.value.option_parts, current.option_parts)
        self.assertEqual(revised.value.options, current.options)
        self.assertFalse(revised.value.question_approved)
        self.assertFalse(revised.value.answer_approved)
        kept = approvals.read_snapshot(current.question_version_id)
        assert kept is not None
        self.assertTrue(kept.question_approved)
        self.assertEqual(kept.stem_parts, current.stem_parts)
        item = PracticeItem(
            paper_id="paper-synth-p2",
            order_no=1,
            question_version_id=revised.value.question_version_id,
            answer_version_id=revised.value.answer_version_id,
            stem_text=revised.value.stem,
            option_text="A. synth-a",
            stem_parts=revised.value.stem_parts,
            option_parts=revised.value.option_parts,
        )
        placed = place_flow((item,), (revised.value,))
        self.assertNotIsInstance(placed, Err)

    def test_a_dollar_stem_rebuilds_parts_and_keeps_options(self) -> None:
        approvals = MemoryApprovals()
        current = _snapshot()
        approvals.put(current)
        revised = revise_text(
            current.question_version_id,
            r"见 $x+1$ 完",
            current.answer_text,
            approvals,
            _Log(),
            "req-synth",
        )
        self.assertIsInstance(revised, Ok)
        assert isinstance(revised, Ok)
        self.assertEqual(
            revised.value.stem_parts,
            (("text", "见 "), ("math", "x+1"), ("text", " 完")),
        )
        self.assertEqual(revised.value.option_parts, current.option_parts)
        self.assertEqual(revised.value.options, current.options)

    def test_a_bare_command_clears_only_the_stem_parts(self) -> None:
        approvals = MemoryApprovals()
        current = _snapshot()
        approvals.put(current)
        revised = revise_text(
            current.question_version_id,
            r"计算 \frac{1}{2}",
            current.answer_text,
            approvals,
            _Log(),
            "req-synth",
        )
        self.assertIsInstance(revised, Ok)
        assert isinstance(revised, Ok)
        self.assertIsNone(revised.value.stem_parts)
        self.assertEqual(revised.value.option_parts, current.option_parts)
        self.assertEqual(revised.value.options, current.options)

    def test_explicit_parts_replace_the_stem_and_the_option_lines(self) -> None:
        approvals = MemoryApprovals()
        current = _snapshot()
        approvals.put(current)
        stem_parts = (("text", "synth-next "), ("math", "y"))
        option_parts = (("B", (("text", "synth-b"),)),)
        revised = revise_text(
            current.question_version_id,
            "",
            current.answer_text,
            approvals,
            _Log(),
            "req-synth",
            stem_parts=stem_parts,
            option_parts=option_parts,
        )
        self.assertIsInstance(revised, Ok)
        assert isinstance(revised, Ok)
        self.assertEqual(revised.value.stem, "synth-next y")
        self.assertEqual(revised.value.stem_parts, stem_parts)
        self.assertEqual(revised.value.option_parts, option_parts)
        self.assertEqual(revised.value.options, ("B. synth-b",))


class ReviseHttpTest(unittest.TestCase):
    def test_post_and_get_round_trip_parts_and_reject_a_bad_list(self) -> None:
        current = _snapshot("qv-synth-p2-http-v1")
        current = ApprovalSnapshot(
            question_version_id="qv-synth-p2-http-v1",
            answer_version_id="av-synth-p2-http-v1",
            asset_ids=current.asset_ids,
            layout_template_id=current.layout_template_id,
            question_approved=True,
            answer_approved=True,
            retired=False,
            subject_id=current.subject_id,
            item_order=current.item_order,
            stem=current.stem,
            answer_text=current.answer_text,
            type=current.type,
            structure=current.structure,
            options=current.options,
            stem_parts=current.stem_parts,
            option_parts=current.option_parts,
        )
        with signed_client() as client:
            client.app.state.loop.approvals.put(current)
            edited = client.post(
                "/api/catalog/qv-synth-p2-http-v1/revise",
                json={"stem": current.stem, "answer_text": "synth-typo"},
            )
            self.assertEqual(edited.status_code, 200, edited.text)
            body = edited.json()
            self.assertEqual(body["question_version_id"], "qv-synth-p2-http-v2")
            self.assertEqual(body["formula_note"], "")
            self.assertEqual(
                body["stem_parts"],
                [{"type": "text", "value": "计算 "}, {"type": "math", "latex": r"\frac{1}{2}"}],
            )
            self.assertEqual(
                body["option_parts"],
                [{"key": "A", "content": [{"type": "text", "value": "synth-a"}]}],
            )
            read = client.get("/api/catalog/qv-synth-p2-http-v2")
            self.assertEqual(read.status_code, 200, read.text)
            self.assertEqual(read.json()["formula_note"], "")
            self.assertEqual(read.json()["stem_parts"], body["stem_parts"])
            self.assertEqual(read.json()["option_parts"], body["option_parts"])
            original = client.get("/api/catalog/qv-synth-p2-http-v1").json()
            self.assertEqual(original["answer_text"], "synth-old")
            self.assertTrue(original["question_approved"])
            explicit = client.post(
                "/api/catalog/qv-synth-p2-http-v2/revise",
                json={
                    "stem": "synth-set",
                    "answer_text": "synth-typo",
                    "stem_parts": [{"type": "text", "value": "synth-set"}],
                    "option_parts": [{"key": "C", "content": [{"type": "math", "latex": "z"}]}],
                },
            )
            self.assertEqual(explicit.status_code, 200, explicit.text)
            saved = client.get("/api/catalog/" + explicit.json()["question_version_id"]).json()
            self.assertEqual(saved["stem"], "synth-set")
            self.assertEqual(saved["stem_parts"], [{"type": "text", "value": "synth-set"}])
            self.assertEqual(
                saved["option_parts"],
                [{"key": "C", "content": [{"type": "math", "latex": "z"}]}],
            )
            refused = client.post(
                "/api/catalog/qv-synth-p2-http-v1/revise",
                json={
                    "stem": "synth-bad",
                    "answer_text": "1",
                    "stem_parts": [{"type": "text"}],
                },
            )
            self.assertEqual(refused.status_code, 400)
            self.assertEqual(refused.json()["code"], "validation_failed")
            self.assertEqual(client.get("/api/catalog/qv-synth-p2-http-v1").json()["stem"], current.stem)


class PgRevisePartsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.pool = None
        if not os.environ.get("K12_PG_DSN", "").strip():
            self.skipTest("K12_PG_DSN is not set")
        from psycopg_pool import ConnectionPool

        from backend.bootstrap.compose import repo_root
        from backend.bootstrap.migrate import migrate
        from backend.catalog.adapters.pg_approvals import PgApprovals

        dsn = os.environ["K12_PG_DSN"]
        migrate(dsn, repo_root(), "up")
        self.pool = ConnectionPool(dsn, min_size=1, max_size=1, open=True)
        self.approvals = PgApprovals(self.pool)
        self._wipe()

    def tearDown(self) -> None:
        if self.pool is None:
            return
        self._wipe()
        self.pool.close()

    def test_postgres_keeps_parts_when_only_the_answer_changes(self) -> None:
        current = ApprovalSnapshot(
            question_version_id="qv-synth-p2-pg-v1",
            answer_version_id="av-synth-p2-pg-v1",
            asset_ids=(),
            layout_template_id="",
            question_approved=False,
            answer_approved=False,
            retired=False,
            subject_id="math",
            item_order=("1",),
            stem=r"计算 $\frac{1}{2}$",
            answer_text="synth-old",
            type="single_choice",
            structure="choice",
            options=("A. synth-a",),
            stem_parts=(("text", "计算 "), ("math", r"\frac{1}{2}")),
            option_parts=(("A", (("text", "synth-a"),)),),
        )
        self.approvals.put(current)
        revised = revise_text(
            current.question_version_id,
            current.stem,
            "synth-new",
            self.approvals,  # type: ignore[arg-type]
            _Log(),
            "req-synth",
        )
        self.assertIsInstance(revised, Ok)
        assert isinstance(revised, Ok)
        stored = self.approvals.read_snapshot(revised.value.question_version_id)
        assert stored is not None
        self.assertEqual(stored.stem_parts, current.stem_parts)
        self.assertEqual(stored.option_parts, current.option_parts)
        self.assertEqual(stored.answer_text, "synth-new")
        original = self.approvals.read_snapshot(current.question_version_id)
        assert original is not None
        self.assertEqual(original.stem_parts, current.stem_parts)
        self.assertEqual(original.answer_text, "synth-old")

    def _wipe(self) -> None:
        with self.pool.connection() as conn:  # type: ignore[attr-defined]
            conn.execute(
                "DELETE FROM approvals WHERE question_version_id LIKE %s OR answer_version_id LIKE %s",
                ("qv-synth-p2-pg-%", "av-synth-p2-pg-%"),
            )
