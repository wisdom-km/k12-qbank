"""Turn the points a teacher picked into the steps of one lesson. Plain data in, plain data out. No I/O.

The draft is a proposal. Nothing is stored until the teacher saves a plan or starts the lesson.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from backend.practice.domain.teaching import WIDGETS

MAX_POINTS = 12
MAX_STEPS = 30
_CARD_ORDER = {"concept": 0, "formula": 1, "method": 2, "confusion": 3, "example": 4}
_LEVELS = {"basic": 0, "medium": 1, "hard": 2}
_QUESTIONS = 2
_WEAK_QUESTIONS = 3
# A tool is offered when the point name says what it shows. The teacher can remove the step.
_WIDGET_WORDS = {
    "number_line": ("数轴", "绝对值", "相反数", "有理数的大小比较"),
    "number_add": ("有理数加", "有理数的加", "有理数减", "有理数的减"),
    "coordinate_plane": ("直角坐标系", "点的坐标", "坐标与对称"),
    "linear_function": ("一次函数", "正比例函数"),
    "inverse_function": ("反比例函数",),
    "quadratic_function": ("二次函数", "抛物线"),
    "parallel_angles": ("平行线", "同位角", "内错角", "同旁内角", "对顶角"),
    "triangle": ("三角形的内角", "三角形内角和", "三角形的分类", "三角形的高", "三角形的中线", "三角形的角平分线"),
    "pythagoras": ("勾股定理",),
    "circle_angle": ("圆周角", "圆心角"),
    "trig_ratio": ("锐角三角函数", "正弦", "余弦", "正切"),
    "data_center": ("平均数", "中位数", "众数"),
}


@dataclass(frozen=True)
class DraftPoint:
    point_id: str
    name: str
    prerequisite_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class DraftCard:
    card_id: str
    title: str
    card_type: str
    point_ids: tuple[str, ...]


@dataclass(frozen=True)
class DraftQuestion:
    question_version_id: str
    stem: str
    difficulty: str
    point_ids: tuple[str, ...]


def widget_for(name: str, subject_id: str = "math") -> str:
    """Every tool so far is a mathematics tool."""
    if subject_id != "math":
        return ""
    for key, words in _WIDGET_WORDS.items():
        if any(word in name for word in words):
            return key
    return ""


def teaching_order(chosen: Sequence[str], points: Mapping[str, DraftPoint], book_order: Sequence[str]) -> tuple[str, ...]:
    """Textbook order, except that a prerequisite always comes before the point that needs it."""
    place = {point_id: index for index, point_id in enumerate(book_order)}
    waiting = sorted(dict.fromkeys(chosen), key=lambda item: (place.get(item, len(place)), chosen.index(item)))
    done: list[str] = []
    while waiting:
        ready = next(
            (item for item in waiting if not any(need in waiting for need in points[item].prerequisite_ids if need != item)),
            waiting[0],
        )
        waiting.remove(ready)
        done.append(ready)
    return tuple(done)


def draft_lesson(
    chosen: Sequence[str],
    points: Mapping[str, DraftPoint],
    cards: Iterable[DraftCard],
    questions: Iterable[DraftQuestion],
    book_order: Sequence[str],
    weak: Mapping[str, int],
    subject_id: str = "math",
) -> dict[str, object]:
    order = teaching_order(chosen, points, book_order)
    card_rows = sorted(cards, key=lambda row: (_CARD_ORDER.get(row.card_type, 9), row.title, row.card_id))
    question_rows = sorted(questions, key=lambda row: (_LEVELS.get(row.difficulty, 3), row.question_version_id))
    budget = max(1, MAX_STEPS // max(1, len(order)))
    used: set[str] = set()
    steps: list[dict[str, object]] = []
    lacking: list[dict[str, object]] = []
    trimmed = False
    example_no = 0
    for point_id in order:
        point = points[point_id]
        own_cards = [row for row in card_rows if point_id in row.point_ids]
        own_questions = [row for row in question_rows if point_id in row.point_ids]
        lacks = [name for name, rows in (("card", own_cards), ("question", own_questions)) if not rows]
        if lacks:
            lacking.append({"point_id": point_id, "name": point.name, "lacks": lacks})
        fresh_cards = [row for row in own_cards if row.card_id not in used]
        fresh_questions = [row for row in own_questions if row.question_version_id not in used]
        widget = widget_for(point.name, subject_id)
        if widget in used or budget < 3:
            widget = ""
        wanted = _spread(fresh_questions, _WEAK_QUESTIONS if weak.get(point_id) else _QUESTIONS)
        room = budget - (1 if widget else 0)
        keep_questions = min(len(wanted), max(1, room - len(fresh_cards)))
        keep_cards = min(len(fresh_cards), room - keep_questions)
        trimmed = trimmed or keep_questions < len(wanted) or keep_cards < len(fresh_cards)
        for card in fresh_cards[:keep_cards]:
            used.add(card.card_id)
            steps.append(_step(point_id, "card", card.title, card_id=card.card_id))
        if widget:
            used.add(widget)
            steps.append(_step(point_id, "interactive", WIDGETS[widget], widget=widget))
        for question in wanted[:keep_questions]:
            used.add(question.question_version_id)
            example_no += 1
            title = f"例题 {example_no} · {point.name}"
            steps.append(_step(point_id, "question", title[:120], question_version_id=question.question_version_id))
        if not any(step["point_id"] == point_id for step in steps):
            # The point stays on the plan as a heading, so the teacher sees what still has to be prepared.
            steps.append(_step(point_id, "note", point.name))
    return {
        "point_ids": list(order),
        "steps": steps,
        "lacking": lacking,
        "trimmed": trimmed,
        "prerequisites": _open_prerequisites(order, points, weak),
    }


def _spread(rows: Sequence[DraftQuestion], limit: int) -> list[DraftQuestion]:
    """One of each difficulty first, easy to hard, then fill up."""
    picked: list[DraftQuestion] = []
    seen: set[str] = set()
    for row in rows:
        if row.difficulty not in seen and len(picked) < limit:
            seen.add(row.difficulty)
            picked.append(row)
    for row in rows:
        if len(picked) >= limit:
            break
        if row not in picked:
            picked.append(row)
    return sorted(picked, key=lambda row: _LEVELS.get(row.difficulty, 3))


def _open_prerequisites(
    order: Sequence[str], points: Mapping[str, DraftPoint], weak: Mapping[str, int]
) -> list[dict[str, object]]:
    found: dict[str, dict[str, object]] = {}
    for point_id in order:
        for need in points[point_id].prerequisite_ids:
            if need in points and need not in order and need not in found:
                found[need] = {"point_id": need, "name": points[need].name, "student_count": weak.get(need, 0)}
    return sorted(found.values(), key=lambda row: -int(str(row["student_count"])))


def _step(point_id: str, kind: str, title: str, **fields: str) -> dict[str, object]:
    row: dict[str, object] = {
        "point_id": point_id,
        "step_type": kind,
        "title": title,
        "card_id": "",
        "question_version_id": "",
        "widget": "",
    }
    row.update(fields)
    return row
