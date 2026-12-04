"""Formula layout, issue refusal, and a rendered page that does not print source."""

from __future__ import annotations

import re
import unittest
from dataclasses import replace

from backend.catalog.adapters.memory import MemoryApprovals
from backend.catalog.application.publish_version import revise_text
from backend.catalog.application.question_stem import question_stem_parts, question_stem_plain
from backend.catalog.domain.snapshot import ApprovalSnapshot
from backend.catalog.domain.validate import MathPart, QuestionDraft, SubQuestion, TextPart
from backend.kernel.log_event import LogEvent
from backend.kernel.result import Err, Ok
from backend.practice.adapters.pdf_font import load_system_face
from backend.practice.adapters.pdf_page import StdPdf
from backend.practice.application.compose_multi import compose_multi_item_paper
from backend.practice.application.issue_flow import place_flow
from backend.practice.application.render_paper import page_faces
from backend.practice.domain.flow_layout import FlowQuestion, FormulaStop, ItemTooLong, dump_layout, flow_place
from backend.practice.domain.formula import (
    FormulaFault,
    _advance,
    layout_math,
    layout_question,
    place_lines,
    row_extent,
    plain_has_command,
    unsupported_commands,
)
from backend.practice.domain.item import ItemBox, PracticeItem
from backend.practice.domain.layout_params import load_layout
from backend.practice.domain.page_face import PaperPage
from backend.practice.domain.page_layout import pack_items
from backend.practice.domain.paper import Paper, freeze_paper

_SIZE = 12.0


class _Log:
    def log(self, event: LogEvent) -> None:
        self.events.append(event)

    def __init__(self) -> None:
        self.events: list[LogEvent] = []


class FormulaLayoutTest(unittest.TestCase):
    def test_fraction_stacks_the_numerator_above_the_bar(self) -> None:
        box = layout_math(r"\frac{1}{2}", _SIZE)
        bar = _bars(box.rules)
        self.assertEqual(len(bar), 1)
        one = _glyph(box, "1")
        two = _glyph(box, "2")
        self.assertGreater(one.y, bar[0].y1)
        self.assertLess(two.y, bar[0].y1)
        self.assertGreater(box.height, _SIZE)
        self.assertGreater(box.width, 0)
        self.assertEqual(box.baseline, box.descent)
        again = layout_math(r"\frac{1}{2}", _SIZE)
        self.assertEqual(again, box)

    def test_dfrac_and_tfrac_use_the_same_stack(self) -> None:
        base = layout_math(r"\frac{1}{2}", _SIZE)
        self.assertEqual(layout_math(r"\dfrac{1}{2}", _SIZE), base)
        self.assertEqual(layout_math(r"\tfrac{1}{2}", _SIZE), base)

    def test_superscript_rises_and_subscript_drops_at_a_smaller_size(self) -> None:
        sup = layout_math("a^{2}", _SIZE)
        base = _glyph(sup, "a")
        two = _glyph(sup, "2")
        self.assertGreater(two.y, base.y)
        self.assertAlmostEqual(two.size, _SIZE * 0.7)
        sub = layout_math("a_{1}", _SIZE)
        one = _glyph(sub, "1")
        self.assertLess(one.y, 0)
        self.assertAlmostEqual(one.size, _SIZE * 0.7)

    def test_nested_fraction_mixed_number_and_absolute_value(self) -> None:
        nested = layout_math(r"\frac{1}{\frac{2}{3}}", _SIZE)
        bars = _bars(nested.rules)
        self.assertEqual(len(bars), 2)
        self.assertGreater(max(bar.y1 for bar in bars), min(bar.y1 for bar in bars))
        mixed = layout_math(r"2\frac{1}{3}", _SIZE)
        self.assertGreater(mixed.width, layout_math(r"\frac{1}{3}", _SIZE).width)
        self.assertEqual(_glyph(mixed, "2").y, 0)
        wrapped = layout_math(r"\left| \frac{1}{2} \right|", _SIZE)
        upright = [rule for rule in wrapped.rules if rule.x1 == rule.x2]
        self.assertEqual(len(upright), 2)
        self.assertGreater(upright[0].y2 - upright[0].y1, _SIZE)
        bare = layout_math("|x|", _SIZE)
        self.assertEqual(len([rule for rule in bare.rules if rule.x1 == rule.x2]), 2)
        self.assertEqual([glyph.text for glyph in bare.glyphs], ["x"])

    def test_parentheses_stretch_and_scripts_bind_to_the_previous_atom(self) -> None:
        stretched = layout_math(r"\left( \frac{1}{2} \right)", _SIZE)
        paren = _glyph(stretched, "(")
        self.assertGreater(paren.scale_y, 1)
        self.assertEqual(paren.font, "latin")
        squared = layout_math("(-3)^{2}", _SIZE)
        close = _glyph(squared, ")")
        two = _glyph(squared, "2")
        self.assertGreater(two.y, close.y)
        self.assertGreater(two.x, close.x)
        power = layout_math("-2^{3}", _SIZE)
        minus = _glyph(power, "-")
        base = _glyph(power, "2")
        three = _glyph(power, "3")
        self.assertEqual(minus.y, 0)
        self.assertGreater(three.y, base.y)
        term = layout_math("3a^{2}b", _SIZE)
        letter = _glyph(term, "a")
        exponent = [glyph for glyph in term.glyphs if glyph.text == "2"][0]
        trail = _glyph(term, "b")
        self.assertGreater(exponent.y, letter.y)
        self.assertGreater(trail.x, letter.x)
        self.assertEqual(trail.y, 0)

    def test_operators_angle_text_and_spacing(self) -> None:
        ops = layout_math(r"\times\div\pm\cdot\neq\approx\leq\geq\le\ge", _SIZE)
        self.assertEqual([glyph.text for glyph in ops.glyphs], list("×÷±·≠≈≤≥≤≥"))
        self.assertTrue(all(glyph.font == "cjk" for glyph in ops.glyphs))
        angle = layout_math(r"\angle AOB=90^{\circ}", _SIZE)
        self.assertEqual(_glyph(angle, "∠").font, "cjk")
        degree = _glyph(angle, "°")
        self.assertGreater(degree.y, 0)
        self.assertAlmostEqual(degree.size, _SIZE * 0.7)
        self.assertIn("π", [glyph.text for glyph in layout_math(r"\pi", _SIZE).glyphs])
        self.assertIn("′", [glyph.text for glyph in layout_math(r"\prime", _SIZE).glyphs])
        self.assertEqual(_glyph(layout_math(r"\%", _SIZE), "%").text, "%")
        word = layout_math(r"\text{甲}", _SIZE)
        self.assertEqual(_glyph(word, "甲").font, "cjk")
        roman = layout_math(r"\mathrm{甲}", _SIZE)
        self.assertEqual(_glyph(roman, "甲").font, "cjk")
        tight = layout_math("ab", _SIZE)
        spaced = layout_math(r"a\,b", _SIZE)
        self.assertGreater(spaced.width, tight.width)
        self.assertGreater(layout_math(r"a\quad b", _SIZE).width, layout_math("a~b", _SIZE).width)

    def test_an_unknown_command_names_itself_and_returns_no_glyphs(self) -> None:
        self.assertEqual(unsupported_commands(r"\sqrt{2}+\frac{1}{2}"), (r"\sqrt",))
        with self.assertRaises(FormulaFault) as caught:
            layout_math(r"\sqrt{2}", _SIZE)
        self.assertEqual(caught.exception.code, "formula_unsupported")
        self.assertEqual(caught.exception.command, r"\sqrt")
        self.assertFalse(plain_has_command("(-3)+5"))
        self.assertTrue(plain_has_command(r"计算：\frac{1}{2}"))

    def test_a_formula_wider_than_the_line_is_refused_and_a_narrow_first_line_wraps_whole(self) -> None:
        with self.assertRaises(FormulaFault) as caught:
            layout_question("", (("math", "x" * 40),), (), size=_SIZE, first_width=20, width=20)
        self.assertEqual(caught.exception.code, "formula_too_wide")
        rows = layout_question("", (("math", "abc"),), (), size=11, first_width=10, width=100)
        self.assertEqual(rows[0].glyphs, ())
        self.assertEqual([glyph.text for glyph in rows[1].glyphs], ["a", "b", "c"])

    def test_a_fraction_makes_the_next_question_start_lower_and_the_place_is_stable(self) -> None:
        params = load_layout()
        plain = (
            FlowQuestion(1, "qv-synth-a", "synth-a", (), "medium", 1),
            FlowQuestion(2, "qv-synth-b", "synth-b", (), "medium", 1),
        )
        fraction = (
            FlowQuestion(
                1,
                "qv-synth-a",
                r"synth:\frac{1}{2}",
                (),
                "medium",
                1,
                stem_parts=(("math", r"\frac{1}{2}"),),
                option_parts=(),
            ),
            plain[1],
        )
        first = flow_place(plain, params)
        tall = flow_place(fraction, params)
        self.assertNotIsInstance(first, ItemTooLong)
        self.assertNotIsInstance(tall, ItemTooLong)
        assert not isinstance(first, ItemTooLong)
        assert not isinstance(tall, FormulaStop)
        assert not isinstance(tall, ItemTooLong)
        self.assertLess(tall[1].boxes[0].y, first[1].boxes[0].y)
        self.assertGreater(tall[0].draw[0][4], 0)  # type: ignore[index]
        self.assertEqual(flow_place(fraction, params), tall)
        self.assertEqual(tall[0].lines, ())

    def test_a_fraction_option_keeps_four_points_under_the_stem(self) -> None:
        size = 12.0
        line_height = 16.0
        plain = layout_question("Q. ", (("text", "stem"),), (), size=size, first_width=400, width=400)
        self.assertEqual(row_extent(plain[0], line_height, 0), line_height)
        rows = layout_question(
            "Q. ",
            (("text", "stem ()"),),
            (("B", (("math", r"\frac{1}{3}"),)),),
            size=size,
            first_width=400,
            width=400,
            option_cols="1",
        )
        self.assertEqual(len(rows), 2)
        self.assertGreater(rows[1].ascent + rows[1].descent, line_height)
        top = 800.0
        previous_bottom = top - row_extent(rows[0], line_height, 0)
        ops, _height = place_lines(rows, 40, top, line_height)
        ones = [op for op in ops if op[0] == "g" and op[1] == "1"]
        self.assertEqual(len(ones), 1)
        numerator_top = float(ones[0][3]) + float(ones[0][4]) * 0.75
        self.assertGreaterEqual(previous_bottom - numerator_top, 4.0)

    def test_issue_refuses_unsupported_unstructured_and_too_wide_without_writing(self) -> None:
        params = load_layout()
        bad = FlowQuestion(
            1,
            "qv-synth-sqrt",
            r"\sqrt{2}",
            (),
            "medium",
            1,
            stem_parts=(("math", r"\sqrt{2}"),),
            option_parts=(),
        )
        stopped = flow_place((bad,), params)
        self.assertIsInstance(stopped, FormulaStop)
        assert isinstance(stopped, FormulaStop)
        self.assertEqual(stopped.code, "formula_unsupported")
        self.assertEqual(stopped.command, r"\sqrt")
        item = _item(r"\sqrt{2}", stem_parts=(("math", r"\sqrt{2}"),), option_parts=())
        snapshot = _snapshot(item.question_version_id, item.stem_text, item.stem_parts, item.option_parts)
        refused = place_flow((item,), (snapshot,))
        self.assertIsInstance(refused, Err)
        assert isinstance(refused, Err)
        self.assertEqual(refused.code, "formula_unsupported")
        self.assertIn("qv-synth-sqrt", refused.message)
        self.assertIn(r"\sqrt", refused.message)
        self.assertNotIn("{2}", refused.message)
        old = _item(r"计算：\frac{1}{2}")
        unstructured = place_flow((old,), (_snapshot(old.question_version_id, old.stem_text, None, None),))
        self.assertIsInstance(unstructured, Err)
        assert isinstance(unstructured, Err)
        self.assertEqual(unstructured.code, "formula_unstructured")
        self.assertIn(old.question_version_id, unstructured.message)
        wide = _item("x" * 120, stem_parts=(("math", "x" * 120),), option_parts=())
        too_wide = place_flow((wide,), (_snapshot(wide.question_version_id, wide.stem_text, wide.stem_parts, ()),))
        self.assertIsInstance(too_wide, Err)
        assert isinstance(too_wide, Err)
        self.assertEqual(too_wide.code, "formula_too_wide")
        writer = _Writer()
        composed = compose_multi_item_paper(
            "paper-synth-formula",
            (_item(r"\frac{1}{2}", "qv-synth-u1", order=1), _item("synth-b", "qv-synth-u2", order=2)),
            teacher_id="teacher-synth",
            student_id="student-synth",
            review_version_id="rev-synth",
            approvals=_Approvals(),
            publications=_Publications(),
            writer=writer,
        )
        self.assertIsInstance(composed, Err)
        assert isinstance(composed, Err)
        self.assertEqual(composed.code, "formula_unstructured")
        self.assertFalse(writer.called)

    def test_an_old_flow_paper_keeps_its_stored_lines(self) -> None:
        params = load_layout()
        question = FlowQuestion(1, "qv-synth-old", "synth-old (-3)+5", (), "medium", 1)
        placed = flow_place((question,), params)
        again = flow_place((question,), params)
        self.assertEqual(placed, again)
        assert not isinstance(placed, ItemTooLong)
        assert not isinstance(placed, FormulaStop)
        item = PracticeItem(
            paper_id="paper-synth-old",
            order_no=1,
            question_version_id="qv-synth-old",
            answer_version_id="av-synth-old",
            stem_text="synth-old (-3)+5",
            page_no=placed[0].page_no,
            placed_lines=tuple((line.text, line.x, line.y) for line in placed[0].lines),
            formula_draw=None,
        )
        frozen = freeze_paper(
            paper_id=item.paper_id,
            teacher_id="teacher-synth",
            student_id="student-synth",
            subject_id="math",
            question_version_id=item.question_version_id,
            answer_version_id=item.answer_version_id,
            asset_ids=(),
            layout_template_id="",
            review_version_id="rev-synth",
            item_order=("sq-1",),
            slots_per_page=1,
            layout_kind="flow",
            layout_params="{}",
            printed_external_id="synth-0001",
        )
        assert not isinstance(frozen, Err)
        face = page_faces(frozen, (item,))[0]
        body = [row for row in face.flow_lines if row[0] == item.placed_lines[0][0]]
        self.assertEqual((body[0][0], body[0][1], body[0][2]), item.placed_lines[0])

    def test_a_choice_slot_and_the_pdf_stream_have_no_command(self) -> None:
        stem_parts = (("math", r"2\frac{1}{3}+\left|(-3)^{2}\right|-2^{3}"),)
        option_parts = (
            ("A", (("math", r"\frac{1}{2}"),)),
            ("B", (("math", r"\frac{3}{4}"),)),
        )
        item = _item("synth", "qv-synth-slot", stem_parts=stem_parts, option_parts=option_parts)
        packed = pack_items((item,), 4)
        self.assertIsNotNone(packed[0].formula_draw)
        self.assertEqual(packed[0].placed_lines, ())
        ops, _height = place_lines(
            layout_question("1. ", (("math", r"\frac{1}{2}"),), (), size=12, first_width=480, width=480),
            48,
            700,
            16,
        )
        runs = tuple(op[1:] for op in ops if op[0] == "g")
        rules = tuple(op[1:] for op in ops if op[0] == "r")
        page = PaperPage(
            question_version_id="qv-synth",
            answer_version_id="av-synth",
            formula="",
            student_id="student-synth",
            page_number=1,
            item_order=(),
            asset_ids=(),
            layout_template_id="",
            paper_id="paper-synth",
            page_count=1,
            extra_runs=runs,
            draw_rules=rules,  # type: ignore[arg-type]
        )
        drawn = StdPdf().render(page)
        self.assertIsInstance(drawn, bytes)
        assert isinstance(drawn, bytes)
        text = drawn.decode("latin-1")
        self.assertIsNone(re.search(r"\\[A-Za-z]", text))
        self.assertNotIn("frac", text)
        self.assertIn("(1)", text)
        self.assertIn("(2)", text)
        self.assertIn(" l S", text)

    def test_breaks_and_tabs_split_rows_and_leave_no_control_glyph(self) -> None:
        parts = (("text", "line-a\nline-b\r\nline-c\rline-d\tline-e"),)
        rows = layout_question("", parts, (), size=10, first_width=400, width=400)
        self.assertEqual(_row_text(rows), ["line-a", "line-b", "line-c", "line-d line-e"])
        _assert_no_controls(self, rows)

    def test_repeated_breaks_add_no_blank_row_and_the_next_row_uses_the_full_width(self) -> None:
        leading = layout_question("", (("text", "\n\nab\n\n"),), (), size=10, first_width=15, width=80)
        self.assertEqual(_row_text(leading), ["ab"])
        _assert_no_controls(self, leading)
        wrapped = layout_question("", (("text", "ab\ncdefghij"),), (), size=10, first_width=15, width=80)
        self.assertEqual(_row_text(wrapped), ["ab", "cdefghij"])
        _assert_no_controls(self, wrapped)
        opened = layout_question("", (("text", "\ncdefghij"),), (), size=10, first_width=15, width=80)
        self.assertEqual(_row_text(opened), ["cdefghij"])

    def test_breaks_inside_a_formula_are_skipped_and_draw_no_control_glyph(self) -> None:
        plain = layout_math(r"\frac{1}{2}+\frac{1}{3}", _SIZE)
        broken = layout_math("\\frac{1}{2}\n+\t\\frac{1}{3}", _SIZE)
        windows = layout_math("\\frac{1}{2}\r\n+\t\\frac{1}{3}", _SIZE)
        self.assertEqual(broken, plain)
        self.assertEqual(windows, plain)
        self.assertTrue(all(ord(char) >= 32 for glyph in broken.glyphs for char in glyph.text))

    def test_a_multiline_stem_renders_a_pdf(self) -> None:
        params = load_layout()
        parts = (
            ("text", "synth-a\r\nsynth-b\tmore"),
            ("math", r"\frac{1}{2}"),
            ("text", "\nend"),
        )
        question = FlowQuestion(
            1,
            "qv-synth-ml",
            "synth-a\r\nsynth-b\tmore",
            (),
            "medium",
            1,
            stem_parts=parts,
            option_parts=(),
        )
        placed = flow_place((question,), params)
        self.assertNotIsInstance(placed, ItemTooLong)
        self.assertNotIsInstance(placed, FormulaStop)
        assert not isinstance(placed, ItemTooLong)
        assert not isinstance(placed, FormulaStop)
        drawn = placed[0]
        assert drawn.draw is not None
        self.assertTrue(all(ord(char) >= 32 for op in drawn.draw if op[0] == "g" for char in str(op[1])))
        frozen = freeze_paper(
            paper_id="paper-synth-ml",
            teacher_id="teacher-synth",
            student_id="student-synth",
            subject_id="math",
            question_version_id="qv-synth-ml",
            answer_version_id="av-synth-ml",
            asset_ids=(),
            layout_template_id="",
            review_version_id="rev-synth",
            item_order=("sq-1",),
            slots_per_page=1,
            layout_kind="flow",
            layout_params=dump_layout(params),
            printed_external_id="synth-0001",
        )
        assert not isinstance(frozen, Err)
        item = PracticeItem(
            paper_id=frozen.paper_id,
            order_no=1,
            question_version_id="qv-synth-ml",
            answer_version_id="av-synth-ml",
            stem_text="synth-a synth-b more",
            answer_text="synth-hidden",
            page_no=drawn.page_no,
            placed_lines=(),
            boxes=tuple(
                ItemBox(box.box_no, box.page_no, box.x, box.y, box.w, box.h, box.kind) for box in drawn.boxes
            ),
            stem_parts=parts,
            option_parts=(),
            formula_draw=drawn.draw,
        )
        faces = page_faces(frozen, (item,))
        pdf = StdPdf().render_document(faces)
        if isinstance(pdf, Err) and pdf.code == "pdf_font_missing":
            latin = replace(
                faces[0],
                flow_lines=tuple(row for row in faces[0].flow_lines if not _row_needs_face(row)),
            )
            pdf = StdPdf().render_document((latin,))
        self.assertIsInstance(pdf, bytes)
        assert isinstance(pdf, bytes)
        self.assertTrue(pdf.startswith(b"%PDF-"))
        self.assertNotIsInstance(pdf, Err)

    def test_subquestion_lines_render_a_pdf(self) -> None:
        question = QuestionDraft(
            key="synth-sub",
            section="1",
            number="7",
            type="solution",
            structure="worked",
            status="confirmed",
            stem=(TextPart("synth-lead"),),
            options=(),
            subquestions=(
                SubQuestion("1", (TextPart("synth-a "), MathPart(r"\frac{1}{2}"))),
                SubQuestion("(2)", (TextPart("synth-b "), MathPart("+3"))),
                SubQuestion("（3）", (TextPart("synth-c "), MathPart("-2"))),
            ),
            assets=(),
            geometry=None,
        )
        parts = question_stem_parts(question)
        self.assertIn(("math", r"\frac{1}{2}"), parts)
        self.assertIn(("math", "+3"), parts)
        self.assertIn(("math", "-2"), parts)
        self.assertIn(("text", "\n"), parts)
        stem = question_stem_plain(question)
        self.assertIn("\n(1) ", stem)
        self.assertIn("\n(2) ", stem)
        self.assertIn("\n（3） ", stem)
        self.assertNotIn("((2))", stem)
        params = load_layout()
        placed = flow_place(
            (
                FlowQuestion(
                    1,
                    "qv-synth-sub",
                    stem,
                    (),
                    "large",
                    1,
                    stem_parts=parts,
                    option_parts=(),
                ),
            ),
            params,
        )
        self.assertNotIsInstance(placed, ItemTooLong)
        self.assertNotIsInstance(placed, FormulaStop)
        assert not isinstance(placed, ItemTooLong)
        assert not isinstance(placed, FormulaStop)
        drawn = placed[0]
        assert drawn.draw is not None
        self.assertTrue(all(ord(char) >= 32 for op in drawn.draw if op[0] == "g" for char in str(op[1])))
        rows = _glyph_rows(drawn.draw)
        first = next(index for index, row in enumerate(rows) if "(1)" in row)
        second = next(index for index, row in enumerate(rows) if "(2)" in row)
        third = next(index for index, row in enumerate(rows) if "（3）" in row)
        self.assertLess(first, second)
        self.assertLess(second, third)
        self.assertTrue(any(op[0] == "r" for op in drawn.draw))
        frozen = freeze_paper(
            paper_id="paper-synth-sub",
            teacher_id="teacher-synth",
            student_id="student-synth",
            subject_id="math",
            question_version_id="qv-synth-sub",
            answer_version_id="av-synth-sub",
            asset_ids=(),
            layout_template_id="",
            review_version_id="rev-synth",
            item_order=("7",),
            slots_per_page=1,
            layout_kind="flow",
            layout_params=dump_layout(params),
            printed_external_id="synth-0001",
        )
        assert not isinstance(frozen, Err)
        item = PracticeItem(
            paper_id=frozen.paper_id,
            order_no=1,
            question_version_id="qv-synth-sub",
            answer_version_id="av-synth-sub",
            stem_text=stem,
            answer_text="synth-hidden",
            page_no=drawn.page_no,
            placed_lines=(),
            boxes=tuple(
                ItemBox(box.box_no, box.page_no, box.x, box.y, box.w, box.h, box.kind) for box in drawn.boxes
            ),
            stem_parts=parts,
            option_parts=(),
            formula_draw=drawn.draw,
        )
        faces = page_faces(frozen, (item,))
        pdf = StdPdf().render_document(faces)
        if isinstance(pdf, Err) and pdf.code == "pdf_font_missing":
            latin = replace(
                faces[0],
                flow_lines=tuple(row for row in faces[0].flow_lines if not _row_needs_face(row)),
            )
            pdf = StdPdf().render_document((latin,))
        self.assertIsInstance(pdf, bytes)
        assert isinstance(pdf, bytes)
        self.assertTrue(pdf.startswith(b"%PDF-"))

    def test_a_chinese_multiline_stem_renders_when_a_face_is_installed(self) -> None:
        if load_system_face() is None:
            self.skipTest("no CJK face is installed")
        params = load_layout()
        parts = (("text", "synth\n\u7532\tb"), ("math", r"\frac{1}{2}"))
        question = FlowQuestion(
            1,
            "qv-synth-cjk",
            "synth",
            (),
            "medium",
            1,
            stem_parts=parts,
            option_parts=(),
        )
        placed = flow_place((question,), params)
        self.assertNotIsInstance(placed, FormulaStop)
        assert not isinstance(placed, ItemTooLong)
        assert not isinstance(placed, FormulaStop)
        drawn = placed[0]
        assert drawn.draw is not None
        frozen = freeze_paper(
            paper_id="paper-synth-cjk",
            teacher_id="teacher-synth",
            student_id="student-synth",
            subject_id="math",
            question_version_id="qv-synth-cjk",
            answer_version_id="av-synth-cjk",
            asset_ids=(),
            layout_template_id="",
            review_version_id="rev-synth",
            item_order=("sq-1",),
            slots_per_page=1,
            layout_kind="flow",
            layout_params=dump_layout(params),
            printed_external_id="synth-0001",
        )
        assert not isinstance(frozen, Err)
        item = PracticeItem(
            paper_id=frozen.paper_id,
            order_no=1,
            question_version_id="qv-synth-cjk",
            answer_version_id="av-synth-cjk",
            stem_text="synth",
            page_no=drawn.page_no,
            formula_draw=drawn.draw,
            stem_parts=parts,
            option_parts=(),
        )
        pdf = StdPdf().render_document(page_faces(frozen, (item,)))
        self.assertIsInstance(pdf, bytes)
        assert isinstance(pdf, bytes)
        self.assertTrue(pdf.startswith(b"%PDF-"))

    def test_revise_keeps_parts_and_structures_plain_text(self) -> None:
        approvals = MemoryApprovals()
        current = _snapshot("qv-synth-rev", r"\frac{1}{2}", (("math", r"\frac{1}{2}"),), ())
        approvals.put(current)
        same = revise_text("qv-synth-rev", current.stem, current.answer_text, approvals, _Log(), "req-synth")
        self.assertIsInstance(same, Ok)
        assert isinstance(same, Ok)
        self.assertEqual(same.value.question_version_id, current.question_version_id)
        self.assertEqual(same.value.stem_parts, current.stem_parts)
        revised = revise_text("qv-synth-rev", "plain", current.answer_text, approvals, _Log(), "req-synth")
        self.assertIsInstance(revised, Ok)
        assert isinstance(revised, Ok)
        self.assertEqual(revised.value.stem_parts, (("text", "plain"),))
        self.assertEqual(revised.value.option_parts, ())
        self.assertEqual(approvals.read_snapshot("qv-synth-rev").stem_parts, current.stem_parts)  # type: ignore[union-attr]

    def test_choice_columns_follow_width_and_keep_the_fraction_row(self) -> None:
        size = 11.0
        width = 499.0
        short = tuple((key, (("math", r"\frac{1}{3}"),)) for key in "ABCD")
        rows = layout_question("1. ", (("text", "synth"),), short, size=size, first_width=width, width=width)
        self.assertEqual(len(rows), 2)
        option = rows[1]
        letters = [glyph for glyph in option.glyphs if glyph.text in "ABCD" and glyph.y == 0.0]
        self.assertEqual([glyph.text for glyph in letters], list("ABCD"))
        self.assertEqual([glyph.x for glyph in letters], sorted(glyph.x for glyph in letters))
        self.assertEqual(len({glyph.x for glyph in letters}), 4)
        _assert_column_gap(self, option)
        frac = layout_math(r"\frac{1}{3}", size)
        self.assertGreaterEqual(option.ascent, frac.ascent)
        self.assertGreaterEqual(option.descent, frac.descent)

        gap = max(10.0, 12.0)
        narrow = 400.0
        col4 = (narrow - 3 * gap) / 4
        col2 = (narrow - gap) / 2
        prefix = sum(_advance(char, 10.0) for char in "A. ")
        unit = _advance("m", 10.0)
        medium = int((col4 - prefix) // unit) + 1
        self.assertGreater(prefix + medium * unit, col4)
        self.assertLessEqual(prefix + medium * unit, col2)
        middle = tuple((key, (("text", "m" * medium),)) for key in "ABCD")
        packed = layout_question("", (("text", "q"),), middle, size=10.0, first_width=narrow, width=narrow)
        self.assertEqual(len(packed), 3)
        self.assertEqual(_choice_letters(packed[1]), ["A", "B"])
        self.assertEqual(_choice_letters(packed[2]), ["C", "D"])
        forced_two = layout_question(
            "", (("text", "q"),), middle, size=10.0, first_width=narrow, width=narrow, option_cols="4"
        )
        self.assertEqual(len(forced_two), 3)
        self.assertEqual(_choice_letters(forced_two[1]), ["A", "B"])

        long_n = int((narrow - prefix) // unit) + 1
        long_opts = tuple((key, (("text", "m" * long_n),)) for key in "ABCD")
        long_rows = layout_question(
            "", (("text", "q"),), long_opts, size=10.0, first_width=narrow, width=narrow
        )
        self.assertGreater(len(long_rows), 5)
        for row in long_rows[1:]:
            self.assertLessEqual(len(_choice_letters(row)), 1)

        single = layout_question(
            "", (("text", "q"),), short, size=size, first_width=width, width=width, option_cols="1"
        )
        self.assertEqual(len(single), 5)
        for row in single[1:]:
            self.assertEqual(len(_choice_letters(row)), 1)

        broken = (
            ("A", (("text", "2\n2"),)),
            ("B", (("text", "3"),)),
            ("C", (("text", "4"),)),
            ("D", (("text", "5"),)),
        )
        split = layout_question("", (("text", "q"),), broken, size=size, first_width=width, width=width)
        for row in split[1:]:
            self.assertLessEqual(len(_choice_letters(row)), 1)

    def test_fullwidth_symbols_do_not_overlap_the_next_glyph(self) -> None:
        size = 12.0
        text = layout_question(
            "", (("text", "250 g ± 5 g"),), (), size=size, first_width=400, width=400
        )
        _assert_symbol_clear(self, text[0].glyphs, "±", size)
        five = _glyph_after(text[0].glyphs, "±", "5")
        pm = _glyph(text[0], "±")
        self.assertGreaterEqual(five.x, pm.x + size * 0.95)  # type: ignore[attr-defined]
        math = layout_math(r"250\pm 5", size)
        _assert_symbol_clear(self, math.glyphs, "±", size)
        self.assertGreaterEqual(_glyph_after(math.glyphs, "±", "5").x, _glyph(math, "±").x + size * 0.95)  # type: ignore[attr-defined]
        samples = (
            (("text", "2×3"), "×"),
            (("text", "8÷2"), "÷"),
            (("text", "2πr"), "π"),
        )
        for part, symbol in samples:
            row = layout_question("", (part,), (), size=size, first_width=200, width=200)[0]
            _assert_symbol_clear(self, row.glyphs, symbol, size)
        for source, symbol in ((r"2\times 3", "×"), (r"8\div 2", "÷"), (r"2\pi r", "π")):
            box = layout_math(source, size)
            _assert_symbol_clear(self, box.glyphs, symbol, size)
        circled = layout_math(r"\textcircled{1}2", size)
        _assert_symbol_clear(self, circled.glyphs, "\u2460", size)

    def test_a_mixed_synthetic_paper_renders_a_pdf(self) -> None:
        params = load_layout()
        choice_parts = (("text", "synth"),)
        choice_options = tuple((key, (("text", "2"),)) for key in "ABCD")
        plus_parts = (("text", "250 g ± 5 g"),)
        work_parts = (("text", "synth-work"),)
        questions = (
            FlowQuestion(
                1,
                "qv-synth-l1a",
                "synth",
                ("A. 2", "B. 3", "C. 4", "D. 5"),
                "letter",
                1,
                stem_parts=choice_parts,
                option_parts=choice_options,
            ),
            FlowQuestion(
                2,
                "qv-synth-l1b",
                "250 g ± 5 g",
                (),
                "blanks",
                1,
                stem_parts=plus_parts,
                option_parts=(),
            ),
            FlowQuestion(
                3,
                "qv-synth-l1c",
                "synth-work",
                (),
                "large",
                1,
                stem_parts=work_parts,
                option_parts=(),
            ),
        )
        placed = flow_place(questions, params)
        self.assertNotIsInstance(placed, ItemTooLong)
        self.assertNotIsInstance(placed, FormulaStop)
        assert not isinstance(placed, ItemTooLong)
        assert not isinstance(placed, FormulaStop)
        frozen = freeze_paper(
            paper_id="paper-synth-l1",
            teacher_id="teacher-synth",
            student_id="student-synth",
            subject_id="math",
            question_version_id="qv-synth-l1a",
            answer_version_id="av-synth-l1a",
            asset_ids=(),
            layout_template_id="",
            review_version_id="rev-synth",
            item_order=("sq-1", "sq-2", "sq-3"),
            slots_per_page=1,
            layout_kind="flow",
            layout_params=dump_layout(params),
            printed_external_id="synth-0001",
        )
        assert not isinstance(frozen, Err)
        parts = (choice_parts, plus_parts, work_parts)
        options = (choice_options, (), ())
        items = []
        for question, drawn, stem_parts, option_parts in zip(questions, placed, parts, options):
            assert drawn.draw is not None
            self.assertTrue(all(ord(char) >= 32 for op in drawn.draw if op[0] == "g" for char in str(op[1])))
            items.append(
                PracticeItem(
                    paper_id=frozen.paper_id,
                    order_no=question.order_no,
                    question_version_id=question.question_version_id,
                    answer_version_id="av-" + question.question_version_id,
                    stem_text=question.stem,
                    page_no=drawn.page_no,
                    boxes=tuple(
                        ItemBox(box.box_no, box.page_no, box.x, box.y, box.w, box.h, box.kind)
                        for box in drawn.boxes
                    ),
                    stem_parts=stem_parts,
                    option_parts=option_parts,
                    formula_draw=drawn.draw,
                )
            )
        faces = page_faces(frozen, tuple(items))
        pdf = StdPdf().render_document(faces)
        if isinstance(pdf, Err) and pdf.code == "pdf_font_missing":
            latin = tuple(
                replace(
                    face,
                    flow_lines=tuple(row for row in face.flow_lines if not _row_needs_face(row)),
                )
                for face in faces
            )
            pdf = StdPdf().render_document(latin)
        self.assertIsInstance(pdf, bytes)
        assert isinstance(pdf, bytes)
        self.assertTrue(pdf.startswith(b"%PDF-"))


def _bars(rules: tuple[object, ...]) -> list[object]:
    return [rule for rule in rules if rule.y1 == rule.y2]  # type: ignore[attr-defined]


def _glyph_rows(draw: tuple[tuple[object, ...], ...]) -> list[str]:
    grouped: dict[float, list[str]] = {}
    for op in draw:
        if op[0] != "g":
            continue
        grouped.setdefault(round(float(op[3]), 3), []).append(str(op[1]))
    return ["".join(grouped[y]) for y in sorted(grouped, reverse=True)]


def _row_text(rows: tuple[object, ...] | list[object]) -> list[str]:
    return ["".join(glyph.text for glyph in row.glyphs) for row in rows]  # type: ignore[attr-defined]


def _assert_no_controls(case: unittest.TestCase, rows: tuple[object, ...] | list[object]) -> None:
    for row in rows:
        for glyph in row.glyphs:  # type: ignore[attr-defined]
            case.assertTrue(glyph.text)
            case.assertTrue(all(ord(char) >= 32 for char in glyph.text))


def _row_needs_face(row: tuple[object, ...]) -> bool:
    if len(row) > 4 and row[4] == "cjk":
        return True
    return any("\u4e00" <= char <= "\u9fff" for char in str(row[0]))


def _choice_letters(row: object) -> list[str]:
    return [glyph.text for glyph in row.glyphs if glyph.text in "ABCD" and glyph.y == 0.0]  # type: ignore[attr-defined]


def _assert_column_gap(case: unittest.TestCase, line: object) -> None:
    letters = [glyph for glyph in line.glyphs if glyph.text in "ABCD" and glyph.y == 0.0]  # type: ignore[attr-defined]
    letters.sort(key=lambda glyph: glyph.x)
    bounds = [glyph.x for glyph in letters] + [10**9]
    for start, stop in zip(bounds, bounds[1:]):
        glyphs = [glyph for glyph in line.glyphs if start <= glyph.x < stop]  # type: ignore[attr-defined]
        rules = [rule for rule in line.rules if start <= rule.x1 < stop]  # type: ignore[attr-defined]
        edge = max(_advance(glyph.text, glyph.size) + glyph.x for glyph in glyphs)
        if rules:
            edge = max(edge, max(rule.x2 for rule in rules))
        case.assertLessEqual(edge, stop)


def _assert_symbol_clear(case: unittest.TestCase, glyphs: tuple[object, ...], symbol: str, size: float) -> None:
    index = next(i for i, glyph in enumerate(glyphs) if glyph.text == symbol)  # type: ignore[attr-defined]
    nxt = glyphs[index + 1]
    case.assertGreaterEqual(nxt.x, glyphs[index].x + size * 0.95)  # type: ignore[attr-defined]


def _glyph_after(glyphs: tuple[object, ...], symbol: str, text: str) -> object:
    index = next(i for i, glyph in enumerate(glyphs) if glyph.text == symbol)  # type: ignore[attr-defined]
    return next(glyph for glyph in glyphs[index + 1 :] if glyph.text == text)  # type: ignore[attr-defined]


def _glyph(box: object, text: str) -> object:
    found = [glyph for glyph in box.glyphs if glyph.text == text]  # type: ignore[attr-defined]
    if not found:
        raise AssertionError(text)
    return found[0]


def _item(
    stem: str,
    question_version_id: str = "qv-synth-sqrt",
    *,
    order: int = 1,
    stem_parts: tuple[tuple[str, str], ...] | None = None,
    option_parts: tuple[tuple[str, tuple[tuple[str, str], ...]], ...] | None = None,
) -> PracticeItem:
    return PracticeItem(
        paper_id="paper-synth-formula",
        order_no=order,
        question_version_id=question_version_id,
        answer_version_id="av-" + question_version_id[3:],
        stem_text=stem,
        stem_parts=stem_parts,
        option_parts=option_parts,
    )


def _snapshot(
    question_version_id: str,
    stem: str,
    stem_parts: tuple[tuple[str, str], ...] | None,
    option_parts: tuple[tuple[str, tuple[tuple[str, str], ...]], ...] | None,
) -> ApprovalSnapshot:
    return ApprovalSnapshot(
        question_version_id=question_version_id,
        answer_version_id="av-" + question_version_id[3:],
        asset_ids=(),
        layout_template_id="",
        question_approved=True,
        answer_approved=True,
        retired=False,
        subject_id="math",
        item_order=("sq-1",),
        stem=stem,
        answer_text="1",
        type="fill_blank",
        structure="fill",
        stem_parts=stem_parts,
        option_parts=option_parts,
    )


class _Writer:
    def __init__(self) -> None:
        self.called = False

    def place_composed(self, paper: Paper, items: tuple[PracticeItem, ...]) -> None:
        self.called = True


class _Publications:
    def active_of(self, question_version_id: str, answer_version_id: str) -> object:
        return object()


class _Approvals:
    def read_snapshot(self, question_version_id: str) -> ApprovalSnapshot:
        return replace(
            _snapshot(question_version_id, r"\frac{1}{2}", None, None),
            question_approved=True,
            answer_approved=True,
        )
