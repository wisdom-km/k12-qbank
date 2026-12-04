"""Hybrid natural flow. Stems are synthetic. PostgreSQL runs only when K12_PG_DSN is set."""

from __future__ import annotations

import os
import unittest

from backend.catalog.domain.snapshot import ApprovalSnapshot
from backend.kernel.result import Err
from backend.practice.adapters.memory_layout import MemoryLayoutOverrides
from backend.practice.adapters.pdf_page import StdPdf, _num
from backend.practice.application.issue_flow import place_flow
from backend.practice.application.render_paper import page_faces
from backend.practice.domain.flow_layout import FlowQuestion, FormulaStop, ItemTooLong, _content, flow_place
from backend.practice.domain.item import PracticeItem
from backend.practice.domain.layout_override import QuestionLayoutOverride, is_blank, validate_override
from backend.practice.domain.layout_params import load_layout
from backend.practice.domain.natural_flow import effective_style
from backend.practice.domain.paper import freeze_paper


def _params():
    loaded = load_layout()
    if not hasattr(loaded, "letter_width"):
        raise AssertionError(loaded)
    return loaded


class NaturalFlowTest(unittest.TestCase):
    def test_letter_with_an_empty_paren_sits_inside_the_stem(self) -> None:
        params = _params()
        placed = flow_place((FlowQuestion(1, "qv-synth-letter", "synth ()", (), "letter", 1),), params)
        self.assertNotIsInstance(placed, (ItemTooLong, FormulaStop))
        assert not isinstance(placed, (ItemTooLong, FormulaStop))
        box = placed[0].boxes[0]
        right = params.page_width - params.margin_right - params.letter_width
        self.assertEqual(box.kind, "letter_inline")
        self.assertEqual((box.w, box.h), (params.letter_width, params.letter_height))
        self.assertNotEqual(box.x, right)
        self.assertAlmostEqual(box.y + box.h, _content(params).top)
        text = "".join(line.text for line in placed[0].lines)
        self.assertIn("(", text)
        self.assertIn(")", text)
        self.assertEqual(effective_style(FlowQuestion(1, "qv-synth-letter", "synth ()", (), "letter", 1)), "inline")

    def test_letter_box_override_keeps_the_right_edge(self) -> None:
        params = _params()
        question = FlowQuestion(1, "qv-synth-letter-box", "synth ()", (), "letter", 1, answer_style="box")
        placed = flow_place((question,), params)
        assert not isinstance(placed, (ItemTooLong, FormulaStop))
        box = placed[0].boxes[0]
        right = params.page_width - params.margin_right - params.letter_width
        self.assertEqual(box.kind, "letter")
        self.assertEqual(box.x, right)
        self.assertIn("()", "".join(line.text for line in placed[0].lines))
        self.assertEqual(effective_style(question), "box")

    def test_formula_letter_and_blank_slots_do_not_stop(self) -> None:
        params = _params()
        letter = FlowQuestion(
            1,
            "qv-synth-letter-f",
            r"3\pm2=()",
            (),
            "letter",
            1,
            stem_parts=(("math", r"3\pm2"), ("text", "=()")),
        )
        blank = FlowQuestion(
            1,
            "qv-synth-blank-f",
            r"\frac{1}{2}+____",
            (),
            "blanks",
            1,
            stem_parts=(("math", r"\frac{1}{2}"), ("text", "+____")),
            answer_text="3",
        )
        for question, kind in ((letter, "letter_inline"), (blank, "blank_inline")):
            placed = flow_place((question,), params)
            self.assertNotIsInstance(placed, FormulaStop)
            self.assertNotIsInstance(placed, ItemTooLong)
            assert not isinstance(placed, (ItemTooLong, FormulaStop))
            self.assertEqual(placed[0].boxes[0].kind, kind)
            self.assertEqual(placed[0].boxes[0].w, params.letter_width if kind == "letter_inline" else 110.0)
        letter_placed = flow_place((letter,), params)
        assert not isinstance(letter_placed, (ItemTooLong, FormulaStop))
        ops = letter_placed[0].draw or ()
        opened = [op for op in ops if op[0] == "g" and op[1] == "("]
        closed = [op for op in ops if op[0] == "g" and op[1] == ")"]
        slot = letter_placed[0].boxes[0]
        self.assertLess(float(opened[-1][2]), slot.x)
        self.assertAlmostEqual(float(closed[-1][2]), slot.x + slot.w)

    def test_short_blank_is_an_underline_and_a_long_one_is_a_box(self) -> None:
        params = _params()
        short = FlowQuestion(1, "qv-synth-short", "n ____", (), "blanks", 1, answer_text="42")
        placed = flow_place((short,), params)
        assert not isinstance(placed, (ItemTooLong, FormulaStop))
        box = placed[0].boxes[0]
        self.assertEqual(box.kind, "blank_inline")
        self.assertEqual(box.w, 110.0)
        self.assertEqual(box.h, params.blank_height)
        self.assertAlmostEqual(_content(params).top - (box.y + box.h), 6)
        rules = [op for op in (placed[0].draw or ()) if op[0] == "r"]
        self.assertEqual(len(rules), 1)
        self.assertAlmostEqual(float(rules[0][1]), box.x)
        self.assertAlmostEqual(float(rules[0][2]), box.y)
        self.assertAlmostEqual(float(rules[0][3]), box.x + box.w)
        pair = flow_place((FlowQuestion(1, "qv-synth-pair", "a ____ b ____", (), "blanks", 2, answer_text="1;2"),), params)
        assert not isinstance(pair, (ItemTooLong, FormulaStop))
        self.assertEqual([item.kind for item in pair[0].boxes], ["blank_inline", "blank_inline"])
        forced = flow_place((FlowQuestion(1, "qv-synth-force", "n ____", (), "blanks", 1, answer_style="box", answer_text="1"),), params)
        assert not isinstance(forced, (ItemTooLong, FormulaStop))
        self.assertEqual(forced[0].boxes[0].kind, "blanks")
        self.assertIn("___", "".join(line.text for line in forced[0].lines))
        self.assertNotIn("____", "".join(line.text for line in forced[0].lines))
        long = flow_place(
            (FlowQuestion(1, "qv-synth-long", "a ____ b ____", (), "blanks", 2, answer_text=r"\frac{1}{2};1"),),
            params,
        )
        assert not isinstance(long, (ItemTooLong, FormulaStop))
        self.assertEqual([item.kind for item in long[0].boxes], ["blanks", "blanks"])
        labeled = "".join(line.text for line in long[0].lines)
        self.assertIn("（①）", labeled)
        self.assertIn("（②）", labeled)
        inline = flow_place(
            (FlowQuestion(1, "qv-synth-keep", "n ____", (), "blanks", 1, answer_style="inline", answer_text=r"\frac{1}{2}"),),
            params,
        )
        assert not isinstance(inline, (ItemTooLong, FormulaStop))
        self.assertEqual(inline[0].boxes[0].kind, "blank_inline")

    def test_inline_slots_are_not_stroked_and_boxes_are_gray(self) -> None:
        params = _params()
        inline_pdf, inline_item = _pdf(FlowQuestion(1, "qv-synth-ink", "n ____", (), "blanks", 1, answer_text="k9"))
        box = inline_item.boxes[0]
        token = f"{_num(box.x)} {_num(box.y)} {_num(box.w)} {_num(box.h)} re S".encode("ascii")
        self.assertEqual(box.kind, "blank_inline")
        self.assertNotIn(token, inline_pdf)
        self.assertNotIn(b"0.55 0.55 0.55 RG", inline_pdf)
        shown = "".join(text for text, _x, _y in inline_item.placed_lines)
        if inline_item.formula_draw:
            shown += "".join(str(op[1]) for op in inline_item.formula_draw if op and op[0] == "g")
        self.assertNotIn("k9", shown)
        self.assertTrue(inline_item.placed_lines)
        rule = f"{_num(box.x)} {_num(box.y)} m {_num(box.x + box.w)} {_num(box.y)} l S".encode("ascii")
        self.assertIn(rule, inline_pdf)
        self.assertIn(b"0 0 0 rg", inline_pdf)
        gray_pdf, gray_item = _pdf(FlowQuestion(1, "qv-synth-gray", "synth", (), "medium", 1))
        gray_box = gray_item.boxes[0]
        gray_token = f"{_num(gray_box.x)} {_num(gray_box.y)} {_num(gray_box.w)} {_num(gray_box.h)} re S".encode("ascii")
        self.assertEqual(gray_box.kind, "medium")
        self.assertIn(b"0.55 0.55 0.55 RG", gray_pdf)
        self.assertIn(b"0.6 w", gray_pdf)
        self.assertIn(gray_token, gray_pdf)
        self.assertLess(gray_pdf.find(b"0.55 0.55 0.55 RG"), gray_pdf.find(gray_token))
        self.assertIn(b"0 0 0 rg", gray_pdf)
        self.assertIn(b" re f", gray_pdf)


class OverrideStyleTest(unittest.TestCase):
    def test_memory_round_trip_and_rejected_style(self) -> None:
        params = _params()
        self.assertTrue(is_blank(QuestionLayoutOverride("qv-synth-empty")))
        self.assertFalse(is_blank(QuestionLayoutOverride("qv-synth-empty", answer_style="auto")))
        rejected = validate_override(QuestionLayoutOverride("qv-synth-empty", answer_style="wide"), params)
        self.assertIsInstance(rejected, Err)
        assert isinstance(rejected, Err)
        self.assertEqual(rejected.code, "validation_failed")
        self.assertIsNone(validate_override(QuestionLayoutOverride("qv-synth-empty", answer_style="inline"), params))
        store = MemoryLayoutOverrides()
        for style in (None, "auto", "inline", "box"):
            row = QuestionLayoutOverride("qv-synth-style", answer_style=style)
            store.save(row, "admin-synth")
            self.assertEqual(store.get("qv-synth-style"), row)
        self.assertEqual(store.ids(), ("qv-synth-style",))

    def test_pg_round_trip_answer_style(self) -> None:
        dsn = os.environ.get("K12_PG_DSN", "").strip()
        if not dsn:
            self.skipTest("K12_PG_DSN is not set")
        from psycopg_pool import ConnectionPool

        from backend.bootstrap.compose import repo_root
        from backend.bootstrap.migrate import migrate
        from backend.practice.adapters.pg_layout import PgLayoutOverrides

        migrate(dsn, repo_root(), "up")
        pool = ConnectionPool(dsn, min_size=1, max_size=1, open=True)
        store = PgLayoutOverrides(pool)
        try:
            for style in (None, "auto", "inline", "box"):
                row = QuestionLayoutOverride("qv-synth-l4-pg", answer_style=style)
                store.save(row, "admin-synth")
                if store.get("qv-synth-l4-pg") != row:
                    raise AssertionError(store.get("qv-synth-l4-pg"))
            if "qv-synth-l4-pg" not in store.ids():
                raise AssertionError(store.ids())
            try:
                store.save(QuestionLayoutOverride("qv-synth-l4-bad", answer_style="wide"), "admin-synth")
            except Exception:
                rejected = True
            else:
                rejected = False
            if not rejected:
                raise AssertionError("wide answer_style was stored")
            if store.delete("qv-synth-l4-pg") is not True:
                raise AssertionError("delete")
        finally:
            pool.close()


def _pdf(question: FlowQuestion) -> tuple[bytes, PracticeItem]:
    params = _params()
    item = PracticeItem(
        paper_id="paper-synth-l4",
        order_no=question.order_no,
        question_version_id=question.question_version_id,
        answer_version_id="av-synth-l4",
        stem_text=question.stem,
        stem_parts=question.stem_parts,
        option_text="\n".join(question.options),
    )
    snapshot = ApprovalSnapshot(
        question_version_id=question.question_version_id,
        answer_version_id="av-synth-l4",
        asset_ids=(),
        layout_template_id="layout-synth",
        question_approved=True,
        answer_approved=True,
        retired=False,
        subject_id="math",
        stem=question.stem,
        answer_text=question.answer_text,
        answer_space=question.space,
        type="fill_blank" if question.space == "blanks" else "single_choice",
        stem_parts=question.stem_parts,
    )
    placed = place_flow((item,), (snapshot,), None, params)
    if isinstance(placed, Err):
        raise AssertionError(placed.message)
    stored, chrome = placed
    frozen = freeze_paper(
        paper_id="paper-synth-l4",
        teacher_id="teacher-synth",
        student_id="student-synth",
        subject_id="math",
        question_version_id=question.question_version_id,
        answer_version_id="av-synth-l4",
        asset_ids=(),
        layout_template_id="layout-synth",
        review_version_id="rev-synth-l4",
        qr_printed=True,
        printed_external_id="synth-0001",
        layout_kind="flow",
        layout_params=chrome,
    )
    if isinstance(frozen, Err):
        raise AssertionError(frozen.message)
    drawn = StdPdf().render_document(page_faces(frozen, stored))
    if isinstance(drawn, Err):
        raise AssertionError(drawn.message)
    return drawn, stored[0]
