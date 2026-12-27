"""Teaching desk. A session copies plan steps and never writes the shared template back."""

from __future__ import annotations

import json
import time
import uuid
from datetime import datetime, timezone

from backend.kernel.logger import Logger
from backend.kernel.result import Err, Ok
from backend.kernel.use_log import emit
from backend.practice.application.learning_report import SUBJECTS
from backend.practice.domain.teaching import (
    ATTENDANCE,
    COURSE_STATUSES,
    PATH_MODES,
    PLAN_KINDS,
    PLAN_STATUSES,
    SCOPES,
    SESSION_STATUSES,
    AttendanceRow,
    TeachingCourse,
    TeachingPlan,
    TeachingSession,
    clean_id_list,
    clean_steps,
    copy_steps,
)

_MODULE = "practice"
_NOTE = "只读预览，不记录为实际上课"


def list_plans(actor: object, subject_id: str, teaching: object) -> Ok[dict[str, object]] | Err:
    refused = _signed(actor)
    if refused is not None:
        return refused
    subject = _subject(subject_id)
    if subject is None:
        return Err("validation_failed", "学科不合法")
    rows = teaching.plans_visible(subject, _actor_id(actor))  # type: ignore[attr-defined]
    return Ok({"subject_id": subject, "plans": [_plan_body(row) for row in rows]})


def save_plan(
    actor: object,
    plan_id: str,
    body: dict[str, object],
    teaching: object,
    *,
    points: object = None,
    methods: object = None,
    approvals: object = None,
    bank: object = None,
    logger: Logger | None = None,
    request_id: str = "",
) -> Ok[dict[str, object]] | Err:
    refused = _signed(actor)
    if refused is not None:
        return refused
    built = _plan_fields(actor, body, points, methods, approvals, bank)
    if isinstance(built, Err):
        return built
    now = _now()
    if plan_id:
        current = teaching.plan(plan_id)  # type: ignore[attr-defined]
        if current is None:
            return Err("not_found", "not_found")
        blocked = _plan_write(actor, current)
        if blocked is not None:
            return blocked
        if built["scope"] != current.scope:
            return Err("validation_failed", "教案范围不合法")
        if built["subject_id"] != current.subject_id:
            return Err("validation_failed", "教案学科不可更改")
        stored = TeachingPlan(
            plan_id=current.plan_id,
            subject_id=current.subject_id,
            title=str(built["title"]),
            plan_kind=str(built["plan_kind"]),
            scope=current.scope,
            owner_user_id=current.owner_user_id,
            path_mode=str(built["path_mode"]),
            textbook_node_ids=built["textbook_node_ids"],  # type: ignore[arg-type]
            point_ids=built["point_ids"],  # type: ignore[arg-type]
            method_ids=built["method_ids"],  # type: ignore[arg-type]
            steps=built["steps"],  # type: ignore[arg-type]
            status=str(built["status"]),
            created_by=current.created_by,
            created_at=current.created_at,
            updated_at=now,
        )
    else:
        stored = TeachingPlan(
            plan_id=_new("tplan-"),
            subject_id=str(built["subject_id"]),
            title=str(built["title"]),
            plan_kind=str(built["plan_kind"]),
            scope=str(built["scope"]),
            owner_user_id=str(built["owner_user_id"]),
            path_mode=str(built["path_mode"]),
            textbook_node_ids=built["textbook_node_ids"],  # type: ignore[arg-type]
            point_ids=built["point_ids"],  # type: ignore[arg-type]
            method_ids=built["method_ids"],  # type: ignore[arg-type]
            steps=built["steps"],  # type: ignore[arg-type]
            status="active",
            created_by=_actor_id(actor),
            created_at=now,
            updated_at=None,
        )
    saved = teaching.save_plan(stored)  # type: ignore[attr-defined]
    _audit(logger, request_id, actor, "teaching_plan_saved", "teaching_plan", saved.plan_id, saved.subject_id)
    return Ok(_plan_body(saved))


def list_courses(actor: object, subject_id: str, teaching: object) -> Ok[dict[str, object]] | Err:
    refused = _signed(actor)
    if refused is not None:
        return refused
    subject = _subject(subject_id)
    if subject is None:
        return Err("validation_failed", "学科不合法")
    rows = teaching.courses_for(subject, _actor_id(actor))  # type: ignore[attr-defined]
    return Ok({"subject_id": subject, "courses": [_course_body(row) for row in rows]})


def save_course(
    actor: object,
    course_id: str,
    body: dict[str, object],
    teaching: object,
    auth: object,
    *,
    logger: Logger | None = None,
    request_id: str = "",
) -> Ok[dict[str, object]] | Err:
    refused = _signed(actor)
    if refused is not None:
        return refused
    subject = _subject(str(body.get("subject_id") or ""))
    title = str(body.get("title") or "").strip()
    status = str(body.get("status") or "active").strip()
    students = clean_id_list(body.get("student_ids"), limit=40)
    if subject is None:
        return Err("validation_failed", "学科不合法")
    if not title or len(title) > 120:
        return Err("validation_failed", "请填写课程标题")
    if status not in COURSE_STATUSES:
        return Err("validation_failed", "课程状态不合法")
    if students is None or not students:
        return Err("validation_failed", "请至少选择一名学生")
    if course_id:
        current = teaching.course(course_id)  # type: ignore[attr-defined]
        if current is None:
            return Err("not_found", "not_found")
        if current.teacher_id != _actor_id(actor) or current.subject_id != subject:
            return Err("permission_denied", "permission_denied")
    for student_id in students:
        if not _allowed(auth, _actor_id(actor), student_id, subject):
            return Err("permission_denied", "permission_denied")
    now = _now()
    if course_id:
        stored = TeachingCourse(
            course_id,
            subject,
            title,
            _actor_id(actor),
            students,
            status,
            current.created_at,  # type: ignore[union-attr]
            now,
        )
    else:
        stored = TeachingCourse(_new("tcrs-"), subject, title, _actor_id(actor), students, "active", now, None)
    saved = teaching.save_course(stored)  # type: ignore[attr-defined]
    _audit(logger, request_id, actor, "teaching_course_saved", "teaching_course", saved.course_id, saved.subject_id)
    return Ok(_course_body(saved))


def list_sessions(
    actor: object,
    course_id: str,
    subject_id: str,
    teaching: object,
) -> Ok[dict[str, object]] | Err:
    course, refused = _own_course(actor, course_id, teaching)
    if refused is not None:
        return refused
    subject = _subject(subject_id) or course.subject_id  # type: ignore[union-attr]
    if subject != course.subject_id:  # type: ignore[union-attr]
        return Err("validation_failed", "学科不合法")
    rows = teaching.sessions_for(course.course_id, subject)  # type: ignore[attr-defined, union-attr]
    return Ok({"course_id": course.course_id, "sessions": [_session_body(row) for row in rows]})  # type: ignore[union-attr]


def open_session(actor: object, session_id: str, teaching: object) -> Ok[dict[str, object]] | Err:
    session, refused = _own_session(actor, session_id, teaching)
    if refused is not None:
        return refused
    rows = teaching.attendance_of(session.session_id)  # type: ignore[attr-defined, union-attr]
    return Ok({**_session_body(session), "attendance": [_attendance_body(row) for row in rows]})  # type: ignore[arg-type]


def save_session(
    actor: object,
    session_id: str,
    body: dict[str, object],
    teaching: object,
    *,
    approvals: object = None,
    bank: object = None,
    logger: Logger | None = None,
    request_id: str = "",
) -> Ok[dict[str, object]] | Err:
    if session_id:
        return _update_session(actor, session_id, body, teaching, approvals, bank, logger, request_id)
    course, refused = _own_course(actor, str(body.get("course_id") or ""), teaching)
    if refused is not None:
        return refused
    subject = course.subject_id  # type: ignore[union-attr]
    title = str(body.get("title") or "").strip()
    scheduled = str(body.get("scheduled_on") or "").strip()
    duration = _duration(body.get("duration_minutes", 60))
    source_id = str(body.get("source_plan_id") or "").strip()
    if not title or len(title) > 120:
        return Err("validation_failed", "请填写课次标题")
    if not _date(scheduled):
        return Err("validation_failed", "上课日期不合法")
    if duration is None:
        return Err("validation_failed", "课时时长不合法")
    steps: tuple[dict[str, object], ...] = ()
    if source_id:
        plan = teaching.plan(source_id)  # type: ignore[attr-defined]
        if plan is None or plan.subject_id != subject:
            return Err("not_found", "not_found")
        if _plan_read(actor, plan) is not None:
            return Err("permission_denied", "permission_denied")
        if plan.status != "active":
            return Err("validation_failed", "教案已归档")
        frozen = _lock_steps(plan.steps, subject, actor, approvals, bank)
        if isinstance(frozen, Err):
            return frozen
        steps = frozen.value
    homework = clean_id_list(body.get("homework_paper_ids") or [], limit=20)
    if homework is None:
        return Err("validation_failed", "作业卷编号不合法")
    now = _now()
    stored = TeachingSession(
        _new("tses-"),
        course.course_id,  # type: ignore[union-attr]
        subject,
        course.teacher_id,  # type: ignore[union-attr]
        source_id,
        title,
        scheduled,
        duration,
        "planned",
        steps,
        (),
        homework,
        "",
        now,
        None,
    )
    saved = teaching.save_session(stored)  # type: ignore[attr-defined]
    _audit(logger, request_id, actor, "teaching_session_saved", "teaching_session", saved.session_id, saved.subject_id)
    return Ok(_session_body(saved))


def save_attendance(
    actor: object,
    session_id: str,
    body: dict[str, object],
    teaching: object,
    *,
    logger: Logger | None = None,
    request_id: str = "",
) -> Ok[dict[str, object]] | Err:
    session, course, refused = _session_course(actor, session_id, teaching)
    if refused is not None:
        return refused
    raw = body.get("items")
    if not isinstance(raw, list) or not raw:
        return Err("validation_failed", "请至少登记一名学生")
    now = _now()
    rows: list[AttendanceRow] = []
    seen: set[str] = set()
    allowed = set(course.student_ids)  # type: ignore[union-attr]
    for item in raw:
        if not isinstance(item, dict):
            return Err("validation_failed", "出勤状态不合法")
        student_id = str(item.get("student_id") or "").strip()
        status = str(item.get("attendance_status") or "").strip()
        note = str(item.get("observation_note") or "")
        if student_id not in allowed or student_id in seen:
            return Err("validation_failed", "学生不在这个小班")
        if status not in ATTENDANCE or len(note) > 500:
            return Err("validation_failed", "出勤状态不合法")
        seen.add(student_id)
        rows.append(AttendanceRow(session.session_id, student_id, status, note, _actor_id(actor), now))  # type: ignore[union-attr]
    saved = teaching.save_attendance(tuple(rows))  # type: ignore[attr-defined]
    _audit(logger, request_id, actor, "teaching_attendance_saved", "teaching_session", session.session_id, session.subject_id)  # type: ignore[union-attr]
    return Ok({"session_id": session.session_id, "attendance": [_attendance_body(row) for row in saved]})  # type: ignore[union-attr]


def prep_preview(
    actor: object,
    session_id: str,
    teaching: object,
    practice: object,
    decisions: object,
    items: object = None,
) -> Ok[dict[str, object]] | Err:
    session, course, refused = _session_course(actor, session_id, teaching)
    if refused is not None:
        return refused
    plan = teaching.plan(session.source_plan_id) if session.source_plan_id else None  # type: ignore[attr-defined, union-attr]
    point_ids = () if plan is None or _plan_read(actor, plan) is not None else plan.point_ids
    method_ids = () if plan is None or _plan_read(actor, plan) is not None else plan.method_ids
    common, pending = _weakness(
        practice,
        decisions,
        items,
        set(course.student_ids),  # type: ignore[union-attr]
        session.subject_id,  # type: ignore[union-attr]
    )
    return Ok(
        {
            "session_id": session.session_id,  # type: ignore[union-attr]
            "status": session.status,  # type: ignore[union-attr]
            "read_only": True,
            "notice": _NOTE,
            "planned_steps": [dict(step) for step in session.planned_steps],  # type: ignore[union-attr]
            "taught_step_ids": list(session.taught_step_ids),  # type: ignore[union-attr]
            "point_ids": list(point_ids),
            "method_ids": list(method_ids),
            "common_mistakes": common,
            "pending_recheck_count": pending,
            "student_count": len(course.student_ids),  # type: ignore[union-attr]
        }
    )


def _update_session(
    actor: object,
    session_id: str,
    body: dict[str, object],
    teaching: object,
    approvals: object,
    bank: object,
    logger: Logger | None,
    request_id: str,
) -> Ok[dict[str, object]] | Err:
    session, refused = _own_session(actor, session_id, teaching)
    if refused is not None:
        return refused
    title = str(body.get("title") or session.title).strip()  # type: ignore[union-attr]
    scheduled = str(body.get("scheduled_on") or session.scheduled_on).strip()  # type: ignore[union-attr]
    duration = _duration(body.get("duration_minutes", session.duration_minutes))  # type: ignore[union-attr]
    status = str(body.get("status") or session.status).strip()  # type: ignore[union-attr]
    summary = str(body.get("summary") if "summary" in body else session.summary)  # type: ignore[union-attr]
    if not title or len(title) > 120 or not _date(scheduled) or duration is None:
        return Err("validation_failed", "课次不合法")
    if status not in SESSION_STATUSES or len(summary) > 2000:
        return Err("validation_failed", "课次不合法")
    if "planned_steps" in body:
        frozen = _lock_steps(body.get("planned_steps"), session.subject_id, actor, approvals, bank)  # type: ignore[union-attr]
        if isinstance(frozen, Err):
            return frozen
        steps = frozen.value
    else:
        steps = session.planned_steps  # type: ignore[union-attr]
    taught = clean_id_list(body.get("taught_step_ids", list(session.taught_step_ids)), limit=30)  # type: ignore[union-attr]
    homework = clean_id_list(body.get("homework_paper_ids", list(session.homework_paper_ids)), limit=20)  # type: ignore[union-attr]
    if taught is None or homework is None:
        return Err("validation_failed", "课次不合法")
    known = {str(step.get("step_id") or "") for step in steps}
    if any(step_id not in known for step_id in taught):
        return Err("validation_failed", "已讲步骤不在本节计划里")
    stored = TeachingSession(
        session.session_id,  # type: ignore[union-attr]
        session.course_id,  # type: ignore[union-attr]
        session.subject_id,  # type: ignore[union-attr]
        session.teacher_id,  # type: ignore[union-attr]
        session.source_plan_id,  # type: ignore[union-attr]
        title,
        scheduled,
        duration,
        status,
        steps,
        taught,
        homework,
        summary,
        session.created_at,  # type: ignore[union-attr]
        _now(),
    )
    saved = teaching.save_session(stored)  # type: ignore[attr-defined]
    _audit(logger, request_id, actor, "teaching_session_saved", "teaching_session", saved.session_id, saved.subject_id)
    return Ok(_session_body(saved))


def _plan_fields(
    actor: object,
    body: dict[str, object],
    points: object,
    methods: object,
    approvals: object,
    bank: object,
) -> dict[str, object] | Err:
    subject = _subject(str(body.get("subject_id") or ""))
    title = str(body.get("title") or "").strip()
    kind = str(body.get("plan_kind") or "adhoc").strip()
    scope = str(body.get("scope") or "teacher_private").strip()
    path = str(body.get("path_mode") or "textbook").strip()
    status = str(body.get("status") or "active").strip()
    if subject is None or not title or len(title) > 120:
        return Err("validation_failed", "请填写教案标题")
    if kind not in PLAN_KINDS or scope not in SCOPES or path not in PATH_MODES or status not in PLAN_STATUSES:
        return Err("validation_failed", "教案范围不合法")
    if scope == "org_standard" and _role(actor) != "admin":
        return Err("permission_denied", "permission_denied")
    nodes = clean_id_list(body.get("textbook_node_ids") or [], limit=40)
    point_ids = clean_id_list(body.get("point_ids") or [], limit=40)
    method_ids = clean_id_list(body.get("method_ids") or [], limit=40)
    if nodes is None or point_ids is None or method_ids is None:
        return Err("validation_failed", "知识点编号不合法")
    if not _targets_ok(points, point_ids, subject) or not _methods_ok(methods, method_ids, subject):
        return Err("validation_failed", "知识点不属于这个学科")
    frozen = _lock_steps(body.get("steps") or [], subject, actor, approvals, bank)
    if isinstance(frozen, Err):
        return frozen
    return {
        "subject_id": subject,
        "title": title,
        "plan_kind": kind,
        "scope": scope,
        "owner_user_id": "" if scope == "org_standard" else _actor_id(actor),
        "path_mode": path,
        "textbook_node_ids": nodes,
        "point_ids": point_ids,
        "method_ids": method_ids,
        "steps": frozen.value,
        "status": status,
    }


def _lock_steps(
    raw: object,
    subject_id: str,
    actor: object,
    approvals: object,
    bank: object,
) -> Ok[tuple[dict[str, object], ...]] | Err:
    cleaned, problem = clean_steps(raw)
    if problem or cleaned is None:
        return Err("validation_failed", problem or "步骤不合法")
    frozen: list[dict[str, object]] = []
    for step in cleaned:
        row = dict(step)
        if not str(row["step_id"]):
            row["step_id"] = _new("stp-")
        if row["step_type"] == "card":
            locked = _card_version(bank, _role(actor), _actor_id(actor), str(row["card_id"]), subject_id)
            if isinstance(locked, Err):
                return locked
            row["card_version_no"] = locked.value
        if row["step_type"] == "question":
            checked = _question_ok(approvals, str(row["question_version_id"]), subject_id)
            if isinstance(checked, Err):
                return checked
        frozen.append(row)
    return Ok(tuple(frozen))


def _card_version(bank: object, role: str, user_id: str, card_id: str, subject_id: str) -> Ok[int] | Err:
    getter = getattr(bank, "get_card", None)
    if getter is None:
        return Err("validation_failed", "知识卡不存在")
    try:
        found = getter(role, user_id, card_id)
    except Exception as exc:
        if str(getattr(exc, "code", "") or "") == "permission_denied":
            return Err("permission_denied", "permission_denied")
        return Err("validation_failed", "知识卡不存在")
    card = found[0] if isinstance(found, tuple) else found
    if str(getattr(card, "subject_id", "")) != subject_id:
        return Err("validation_failed", "知识卡不属于这个学科")
    version = int(getattr(card, "active_version_no", 0) or 0)
    if str(getattr(card, "status", "")) != "approved" or version < 1:
        return Err("validation_failed", "知识卡尚未核准")
    return Ok(version)


def _question_ok(approvals: object, question_id: str, subject_id: str) -> Ok[str] | Err:
    reader = getattr(approvals, "read_snapshot", None)
    snapshot = None if reader is None else reader(question_id)
    approved = bool(getattr(snapshot, "question_approved", False)) and bool(getattr(snapshot, "answer_approved", False))
    if snapshot is None or bool(getattr(snapshot, "retired", False)) or not approved:
        return Err("validation_failed", "题目需要双核准且未停用")
    if str(getattr(snapshot, "subject_id", "")) != subject_id:
        return Err("validation_failed", "题目不属于这个学科")
    return Ok(question_id)


def _weakness(
    practice: object,
    decisions: object,
    items: object,
    student_ids: set[str],
    subject_id: str,
) -> tuple[list[dict[str, object]], int]:
    papers = _class_papers(practice, student_ids, subject_id)
    paper_ids = [str(paper.paper_id) for paper in papers]
    students = {str(paper.paper_id): str(paper.student_id) for paper in papers}
    versions = _question_by_order(items, paper_ids)
    decided = _grouped(decisions, ("currents_for_papers", "currents_of_many"), "currents", paper_ids)
    wrong: dict[str, set[str]] = {}
    pending = 0
    for paper_id in paper_ids:
        for decision in decided.get(paper_id, ()):
            if bool(getattr(decision, "needs_recheck", False)):
                pending += 1
                continue
            if str(getattr(decision, "verdict", "") or "") not in {"incorrect", "partial", "blank"}:
                continue
            question_id = versions.get((paper_id, int(getattr(decision, "order_no", 0) or 0)), "")
            if question_id:
                wrong.setdefault(question_id, set()).add(students[paper_id])
    common = [
        {"question_version_id": question_id, "student_count": len(found)}
        for question_id, found in sorted(wrong.items())
    ]
    return common, pending


def _class_papers(practice: object, student_ids: set[str], subject_id: str) -> tuple[object, ...]:
    batch = getattr(practice, "list_papers_for_students", None)
    if batch is not None:
        rows = tuple(batch(sorted(student_ids)))
    else:
        rows = tuple(practice.list_papers())  # type: ignore[attr-defined]
    return tuple(
        paper
        for paper in rows
        if str(getattr(paper, "student_id", "") or "") in student_ids
        and str(getattr(paper, "subject_id", "") or "") == subject_id
    )


def _question_by_order(items: object, paper_ids: list[str]) -> dict[tuple[str, int], str]:
    found = _grouped(items, ("items_for_papers", "items_of_many"), "items_of", paper_ids)
    versions: dict[tuple[str, int], str] = {}
    for paper_id, rows in found.items():
        for item in rows:
            question_id = str(getattr(item, "question_version_id", "") or "").strip()
            if question_id:
                versions[(paper_id, int(getattr(item, "order_no", 0) or 0))] = question_id
    return versions


def _grouped(
    store: object,
    batch_names: tuple[str, ...],
    one_name: str,
    paper_ids: list[str],
) -> dict[str, tuple[object, ...]]:
    if store is None or not paper_ids:
        return {}
    batch = None
    for name in batch_names:
        batch = getattr(store, name, None)
        if batch is not None:
            break
    if batch is not None:
        found = dict(batch(paper_ids))
        return {paper_id: tuple(found.get(paper_id, ())) for paper_id in paper_ids}
    one = getattr(store, one_name, None)
    if one is None:
        return {paper_id: () for paper_id in paper_ids}
    return {paper_id: tuple(one(paper_id)) for paper_id in paper_ids}


def _targets_ok(points: object, point_ids: tuple[str, ...], subject_id: str) -> bool:
    finder = getattr(points, "by_id", None)
    if finder is None:
        return True
    for point_id in point_ids:
        row = finder(point_id)
        if row is None or str(getattr(row, "subject_id", "")) != subject_id:
            return False
    return True


def _methods_ok(methods: object, method_ids: tuple[str, ...], subject_id: str) -> bool:
    finder = getattr(methods, "method_of", None) or getattr(methods, "by_id", None)
    if finder is None:
        return True
    for method_id in method_ids:
        row = finder(method_id)
        if row is None or str(getattr(row, "subject_id", "")) != subject_id:
            return False
    return True


def _own_course(actor: object, course_id: str, teaching: object) -> tuple[TeachingCourse | None, Err | None]:
    refused = _signed(actor)
    if refused is not None:
        return None, refused
    course = teaching.course(course_id)  # type: ignore[attr-defined]
    if course is None:
        return None, Err("not_found", "not_found")
    if course.teacher_id != _actor_id(actor):
        return None, Err("permission_denied", "permission_denied")
    return course, None


def _own_session(actor: object, session_id: str, teaching: object) -> tuple[TeachingSession | None, Err | None]:
    session, _course, refused = _session_course(actor, session_id, teaching)
    return session, refused


def _session_course(
    actor: object,
    session_id: str,
    teaching: object,
) -> tuple[TeachingSession | None, TeachingCourse | None, Err | None]:
    refused = _signed(actor)
    if refused is not None:
        return None, None, refused
    session = teaching.session(session_id)  # type: ignore[attr-defined]
    if session is None:
        return None, None, Err("not_found", "not_found")
    course = teaching.course(session.course_id)  # type: ignore[attr-defined]
    if course is None or course.teacher_id != _actor_id(actor) or session.teacher_id != _actor_id(actor):
        return None, None, Err("permission_denied", "permission_denied")
    return session, course, None


def _plan_write(actor: object, plan: TeachingPlan) -> Err | None:
    if plan.scope == "org_standard":
        if _role(actor) != "admin":
            return Err("permission_denied", "permission_denied")
        return None
    if plan.owner_user_id != _actor_id(actor):
        return Err("permission_denied", "permission_denied")
    return None


def _plan_read(actor: object, plan: TeachingPlan) -> Err | None:
    if plan.scope == "org_standard":
        return None
    if plan.owner_user_id != _actor_id(actor):
        return Err("permission_denied", "permission_denied")
    return None


def _allowed(auth: object, teacher_id: str, student_id: str, subject_id: str) -> bool:
    allow = getattr(auth, "allow", None)
    return bool(allow(teacher_id, student_id, subject_id)) if allow is not None else False


def _signed(actor: object) -> Err | None:
    if _role(actor) not in {"admin", "teacher"} or not _actor_id(actor):
        return Err("permission_denied", "permission_denied")
    return None


def _role(actor: object) -> str:
    return str(getattr(actor, "role", "") or "")


def _actor_id(actor: object) -> str:
    return str(getattr(actor, "user_id", "") or "")


def _subject(value: str) -> str | None:
    text = value.strip()
    if text in {code for code, _label in SUBJECTS}:
        return text
    return None


def _duration(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    if value < 1 or value > 480:
        return None
    return value


def _date(value: str) -> bool:
    if len(value) != 10:
        return False
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return False
    return True


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def _new(prefix: str) -> str:
    return prefix + uuid.uuid4().hex[:16]



def _audit(
    logger: Logger | None,
    request_id: str,
    actor: object,
    event: str,
    target_kind: str,
    target_id: str,
    subject_id: str,
) -> None:
    if logger is None:
        return
    emit(
        logger,
        level="INFO",
        event=event,
        request_id=request_id,
        module=_MODULE,
        outcome="ok",
        started=time.perf_counter(),
        actor_user_id=_actor_id(actor),
        target_kind=target_kind,
        target_id=target_id,
        audit=True,
        action=event,
        detail=json.dumps({"subject_id": subject_id}, ensure_ascii=True),
    )


def _plan_body(plan: TeachingPlan) -> dict[str, object]:
    return {
        "plan_id": plan.plan_id,
        "subject_id": plan.subject_id,
        "title": plan.title,
        "plan_kind": plan.plan_kind,
        "scope": plan.scope,
        "owner_user_id": plan.owner_user_id,
        "path_mode": plan.path_mode,
        "textbook_node_ids": list(plan.textbook_node_ids),
        "point_ids": list(plan.point_ids),
        "method_ids": list(plan.method_ids),
        "steps": [dict(step) for step in copy_steps(plan.steps)],
        "status": plan.status,
        "created_by": plan.created_by,
        "created_at": plan.created_at.isoformat(),
        "updated_at": None if plan.updated_at is None else plan.updated_at.isoformat(),
    }


def _course_body(course: TeachingCourse) -> dict[str, object]:
    return {
        "course_id": course.course_id,
        "subject_id": course.subject_id,
        "title": course.title,
        "teacher_id": course.teacher_id,
        "student_ids": list(course.student_ids),
        "status": course.status,
        "class_name_unchanged": True,
        "created_at": course.created_at.isoformat(),
        "updated_at": None if course.updated_at is None else course.updated_at.isoformat(),
    }


def _session_body(session: TeachingSession) -> dict[str, object]:
    return {
        "session_id": session.session_id,
        "course_id": session.course_id,
        "subject_id": session.subject_id,
        "teacher_id": session.teacher_id,
        "source_plan_id": session.source_plan_id,
        "title": session.title,
        "scheduled_on": session.scheduled_on,
        "duration_minutes": session.duration_minutes,
        "status": session.status,
        "planned_steps": [dict(step) for step in copy_steps(session.planned_steps)],
        "taught_step_ids": list(session.taught_step_ids),
        "homework_paper_ids": list(session.homework_paper_ids),
        "summary": session.summary,
        "created_at": session.created_at.isoformat(),
        "updated_at": None if session.updated_at is None else session.updated_at.isoformat(),
    }


def _attendance_body(row: AttendanceRow) -> dict[str, object]:
    return {
        "session_id": row.session_id,
        "student_id": row.student_id,
        "attendance_status": row.attendance_status,
        "observation_note": row.observation_note,
        "updated_at": row.updated_at.isoformat(),
    }
