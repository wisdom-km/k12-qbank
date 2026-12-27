"""Teaching plans, small courses, and classroom practice. No I/O."""

from __future__ import annotations

import copy
import re
from dataclasses import dataclass
from datetime import datetime

_STEP_TYPES = frozenset({"card", "question", "interactive", "note"})
_ID = re.compile(r"^[A-Za-z0-9_-]{1,80}\Z")
# An imported question keeps its book and page in the id, so it carries a dot: qv-book.p0001-1-1.
_QUESTION_ID = re.compile(r"^[A-Za-z0-9._:-]{1,80}\Z")
CACT_ID = re.compile(r"^cact-[a-z0-9_-]{8,64}\Z")
# An interactive step names the tool the classroom screen opens. Blank is an older text-only step.
# The same keys are listed in apps/web/src/widgets/index.jsx. Never rename one: saved lessons point at it.
WIDGETS = {
    "number_line": "数轴与绝对值",
    "number_add": "有理数加减",
    "coordinate_plane": "平面直角坐标系",
    "linear_function": "一次函数",
    "inverse_function": "反比例函数",
    "quadratic_function": "二次函数",
    "parallel_angles": "平行线与角",
    "triangle": "三角形",
    "pythagoras": "勾股定理",
    "circle_angle": "圆周角与圆心角",
    "trig_ratio": "锐角三角函数",
    "data_center": "平均数与中位数",
}
PLAN_KINDS = frozenset({"adhoc", "template"})
SCOPES = frozenset({"org_standard", "teacher_private"})
PATH_MODES = frozenset({"textbook", "logic", "custom"})
PLAN_STATUSES = frozenset({"active", "archived"})
COURSE_STATUSES = frozenset({"active", "archived"})
SESSION_STATUSES = frozenset({"planned", "in_progress", "completed", "cancelled"})
ATTENDANCE = frozenset({"planned", "present", "absent", "late"})
DELIVERY = frozenset({"common", "group", "individual", "personalized"})
PARTICIPATION = frozenset({"answered", "observed_oral", "watched"})
VERDICTS = frozenset({"", "correct", "partial", "incorrect", "blank"})
_ORAL = frozenset({"watched", "observed_oral"})


@dataclass(frozen=True)
class TeachingPlan:
    plan_id: str
    subject_id: str
    title: str
    plan_kind: str
    scope: str
    owner_user_id: str
    path_mode: str
    textbook_node_ids: tuple[str, ...]
    point_ids: tuple[str, ...]
    method_ids: tuple[str, ...]
    steps: tuple[dict[str, object], ...]
    status: str
    created_by: str
    created_at: datetime
    updated_at: datetime | None


@dataclass(frozen=True)
class TeachingCourse:
    course_id: str
    subject_id: str
    title: str
    teacher_id: str
    student_ids: tuple[str, ...]
    status: str
    created_at: datetime
    updated_at: datetime | None


@dataclass(frozen=True)
class TeachingSession:
    session_id: str
    course_id: str
    subject_id: str
    teacher_id: str
    source_plan_id: str
    title: str
    scheduled_on: str
    duration_minutes: int
    status: str
    planned_steps: tuple[dict[str, object], ...]
    taught_step_ids: tuple[str, ...]
    homework_paper_ids: tuple[str, ...]
    summary: str
    created_at: datetime
    updated_at: datetime | None


@dataclass(frozen=True)
class AttendanceRow:
    session_id: str
    student_id: str
    attendance_status: str
    observation_note: str
    updated_by: str
    updated_at: datetime


@dataclass(frozen=True)
class ClassroomActivity:
    activity_id: str
    session_id: str
    subject_id: str
    title: str
    delivery_mode: str
    question_version_id: str
    target_student_ids: tuple[str, ...]
    created_by: str
    created_at: datetime


@dataclass(frozen=True)
class ClassroomResponse:
    response_id: str
    activity_id: str
    session_id: str
    student_id: str
    participation_kind: str
    evidence_file_id: str
    verdict: str
    teacher_note: str
    confirmed_by: str
    confirmed_at: datetime | None
    created_at: datetime


def copy_steps(steps: tuple[dict[str, object], ...] | list[dict[str, object]]) -> tuple[dict[str, object], ...]:
    """A session keeps its own step list. Later edits do not share the dicts."""
    copied = copy.deepcopy(list(steps))
    return tuple(item for item in copied if isinstance(item, dict))


def clean_id_list(raw: object, *, limit: int) -> tuple[str, ...] | None:
    if raw is None:
        return ()
    if not isinstance(raw, list):
        return None
    if len(raw) > limit:
        return None
    found: list[str] = []
    for item in raw:
        text = str(item or "").strip()
        if not text or _ID.fullmatch(text) is None or text in found:
            return None
        found.append(text)
    return tuple(found)


def clean_steps(raw: object) -> tuple[tuple[dict[str, object], ...] | None, str]:
    if raw is None:
        return (), ""
    if isinstance(raw, tuple):
        raw = list(raw)
    if not isinstance(raw, list):
        return None, "步骤不合法"
    if len(raw) > 30:
        return None, "步骤不合法"
    found: list[dict[str, object]] = []
    seen: set[str] = set()
    for item in raw:
        if not isinstance(item, dict):
            return None, "步骤不合法"
        kind = str(item.get("step_type") or "").strip()
        if kind not in _STEP_TYPES:
            return None, "步骤不合法"
        title = str(item.get("title") or "").strip()
        if not title or len(title) > 120:
            return None, "步骤不合法"
        step_id = str(item.get("step_id") or "").strip()
        if step_id and (_ID.fullmatch(step_id) is None or step_id in seen):
            return None, "步骤不合法"
        public_body = str(item.get("public_body") or "")
        teacher_note = str(item.get("teacher_note") or "")
        if len(public_body) > 2000 or len(teacher_note) > 500:
            return None, "步骤不合法"
        reveal = item.get("reveal_answer", False)
        if not isinstance(reveal, bool):
            return None, "步骤不合法"
        card_id = str(item.get("card_id") or "").strip()
        question_id = str(item.get("question_version_id") or "").strip()
        if kind == "card" and _ID.fullmatch(card_id) is None:
            return None, "步骤不合法"
        if kind == "question" and _QUESTION_ID.fullmatch(question_id) is None:
            return None, "步骤不合法"
        if card_id and _ID.fullmatch(card_id) is None:
            return None, "步骤不合法"
        if question_id and _QUESTION_ID.fullmatch(question_id) is None:
            return None, "步骤不合法"
        widget = str(item.get("widget") or "").strip()
        if widget and (kind != "interactive" or widget not in WIDGETS):
            return None, "没有这个互动工具"
        version_no = item.get("card_version_no", 0)
        if isinstance(version_no, bool) or not isinstance(version_no, int) or version_no < 0:
            return None, "步骤不合法"
        if step_id:
            seen.add(step_id)
        found.append(
            {
                "step_id": step_id,
                "step_type": kind,
                "title": title,
                "card_id": card_id if kind == "card" else "",
                "card_version_no": version_no if kind == "card" else 0,
                "question_version_id": question_id if kind == "question" else "",
                "public_body": public_body,
                "teacher_note": teacher_note,
                "reveal_answer": reveal,
                **({"widget": widget} if widget else {}),
            }
        )
    return tuple(found), ""


def evidence_problem(kind: str, verdict: str, file_id: str) -> str:
    """Oral observation and watching are not scores. A real answer needs a cact- photo."""
    if kind in _ORAL and verdict:
        return "围观属于听讲、口头观察暂作观察，不能充当评分证据"
    if kind == "answered" and verdict and CACT_ID.fullmatch(file_id) is None:
        return "本人实作需要作答照片后才能确认结论"
    return ""
