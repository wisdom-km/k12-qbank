"""The classroom tools: one list on both sides, and a point name that finds the right tool."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

from backend.practice.application.lesson_draft import DraftPoint, draft_lesson, widget_for
from backend.practice.domain.teaching import WIDGETS, clean_steps

_INDEX = Path(__file__).resolve().parents[1] / "apps" / "web" / "src" / "widgets" / "index.jsx"


class N09WidgetTest(unittest.TestCase):
    def test_web_and_server_list_the_same_tools(self) -> None:
        shown = dict(re.findall(r'^  (\w+): \["([^"]+)"', _INDEX.read_text(encoding="utf-8"), re.MULTILINE))
        self.assertEqual(shown, WIDGETS)

    def test_every_tool_can_be_saved_and_older_keys_still_work(self) -> None:
        self.assertIn("number_line", WIDGETS)
        for key, label in WIDGETS.items():
            steps, problem = clean_steps([{"step_type": "interactive", "title": label, "widget": key}])
            self.assertEqual((problem, steps[0]["widget"] if steps else ""), ("", key))

    def test_point_names_find_their_tool(self) -> None:
        for name, key in {
            "有理数的加法": "number_add",
            "有理数减法": "number_add",
            "平面直角坐标系": "coordinate_plane",
            "一次函数的图象与性质": "linear_function",
            "反比例函数": "inverse_function",
            "二次函数与一元二次方程": "quadratic_function",
            "平行线的性质": "parallel_angles",
            "三角形的内角和": "triangle",
            "勾股定理的逆定理": "pythagoras",
            "圆周角定理": "circle_angle",
            "锐角三角函数": "trig_ratio",
            "平均数": "data_center",
        }.items():
            self.assertEqual(widget_for(name), key, name)
        for name in ("全等三角形", "有理数的乘法", "一元一次方程", "因式分解"):
            self.assertEqual(widget_for(name), "", name)

    def test_only_mathematics_gets_a_tool(self) -> None:
        self.assertEqual(widget_for("平均数", "physics"), "")
        points = {"p": DraftPoint("p", "平均数")}
        kinds = [step["step_type"] for step in draft_lesson(["p"], points, [], [], [], {}, "physics")["steps"]]
        self.assertEqual(kinds, ["note"])

    def test_two_points_that_share_a_tool_open_it_once(self) -> None:
        points = {"a": DraftPoint("a", "有理数的加法"), "b": DraftPoint("b", "有理数的减法")}
        steps = draft_lesson(["a", "b"], points, [], [], ["a", "b"], {})["steps"]
        self.assertEqual([step["widget"] for step in steps], ["number_add", ""])


if __name__ == "__main__":
    unittest.main()
