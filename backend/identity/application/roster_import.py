"""Preview a roster file, then write it in one transaction. Audit stores counts only."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, replace
from datetime import date, datetime

from backend.identity.application.academic_admin import add_event, enrollment_year, load_settings, subject_ids
from backend.identity.application.op_digest import digest, sha256_bytes, sha256_text
from backend.identity.application.deps import Deps
from backend.identity.application.guard import admin_or_school
from backend.identity.application.notes import note, started
from backend.identity.application.roster import _allocate
from backend.identity.application.roster_sheet import HEADERS, SheetFault, read_table
from backend.identity.domain.academic_calendar import GRADE_NAMES, resolve_student_grade
from backend.identity.domain.academic_settings import KNOWN_SUBJECTS
from backend.identity.domain.records import Grant, Student
from backend.identity.domain.rules import external_id_ok, label_ok
from backend.kernel.result import Err, Ok

_LABELS = {label: code for code, label in KNOWN_SUBJECTS}
_GRADES = {label: code for code, label in GRADE_NAMES.items()}


@dataclass
class _Plan:
    row_no: int
    action: str
    external_id: str
    name: str
    grade_code: int
    class_name: str
    enrolled_on: date
    subjects: tuple[str, ...]
    teacher_id: str
    student_id: str


_CHANGED = "文件内容或名册已变化，请重新预演后再确认写入"
_REQUIRED = "请先预演后再确认写入"


def import_roster(
    db: object,
    actor: object,
    payload: bytes,
    filename: str,
    dry_run: bool,
    deps: Deps,
    request_id: str,
    binding: dict[str, str] | None = None,
) -> Ok[dict[str, object]] | Err:
    mark = started()
    refused = admin_or_school(actor)
    if refused is not None:
        return refused
    try:
        table = read_table(payload, filename)
    except SheetFault as exc:
        return Err("validation_failed", exc.message)
    settings = load_settings(db)
    plans, errors = _check(db, table, settings.enabled_subjects, settings.max_grade_code)
    preview = _preview(table, plans, errors)
    file_sha = sha256_bytes(payload)
    revision = _roster_revision(db)
    plan_digest = _plan_digest(plans)
    token = sha256_text(file_sha + "\n" + revision + "\n" + plan_digest)
    preview["file_sha256"] = file_sha
    preview["roster_revision"] = revision
    preview["plan_digest"] = plan_digest
    preview["preview_token"] = token
    if dry_run:
        preview["applied"] = False
        return Ok(preview)
    fields = binding or {}
    expected_token = str(fields.get("preview_token") or "").strip()
    expected_file = str(fields.get("expected_file_sha256") or "").strip()
    expected_plan = str(fields.get("expected_plan_digest") or "").strip()
    expected_revision = str(fields.get("expected_roster_revision") or "").strip()
    if not expected_token or not expected_file or not expected_plan or not expected_revision:
        return Err("import_preview_required", _REQUIRED)
    quoted = sha256_text(expected_file + "\n" + expected_revision + "\n" + expected_plan)
    if file_sha != expected_file or expected_token != quoted:
        return Err("import_preview_changed", _CHANGED)
    key = str(fields.get("operation_key") or "").strip()
    if len(key) > 80:
        return Err("validation_failed", "operation_key 过长")
    current_matches = (
        expected_token == token
        and expected_file == file_sha
        and expected_plan == plan_digest
        and expected_revision == revision
    )
    actor_id = str(getattr(actor, "user_id", "") or "")
    if key:
        lock = getattr(db, "roster_import_lock", None)
        if lock is None:
            return Err("store_failed", "the store failed")
        with lock(actor_id, key):
            prior = db.read_roster_import(actor_id, key)  # type: ignore[attr-defined]
            if prior is not None:
                prior_token, summary = prior
                if prior_token != expected_token:
                    return Err("import_preview_changed", _CHANGED)
                loaded = json.loads(summary)
                if isinstance(loaded, dict):
                    return Ok(loaded)
                return Err("import_preview_changed", _CHANGED)
            if not current_matches:
                return Err("import_preview_changed", _CHANGED)
            if errors:
                preview["applied"] = False
                return Ok(preview)
            done = _apply(db, actor, plans, settings, deps, request_id, mark, preview)
            db.save_roster_import(actor_id, key, token, json.dumps(done, ensure_ascii=True, default=str))  # type: ignore[attr-defined]
            return Ok(done)
    if not current_matches:
        return Err("import_preview_changed", _CHANGED)
    if errors:
        preview["applied"] = False
        return Ok(preview)
    return Ok(_apply(db, actor, plans, settings, deps, request_id, mark, preview))


def _apply(
    db: object,
    actor: object,
    plans: list[_Plan],
    settings: object,
    deps: Deps,
    request_id: str,
    mark: float,
    preview: dict[str, object],
) -> dict[str, object]:
    created = updated = reactivated = 0
    made: list[str] = []
    try:
        now = deps.clock.now()
        for plan in plans:
            kind, student_id = _write_one(db, actor, plan, settings, now)
            if kind == "create":
                created += 1
                made.append(student_id)
            elif kind == "reactivate":
                reactivated += 1
            else:
                updated += 1
    except Exception:
        _undo(db, made)
        raise
    detail = json.dumps(
        {"created": created, "updated": updated, "reactivated": reactivated},
        ensure_ascii=True,
    )
    note(
        deps,
        request_id,
        mark,
        action="students_batch_imported",
        actor=actor,
        target_kind="student",
        target_id="batch",
        outcome="ok",
        detail=detail,
    )
    done = dict(preview)
    done["applied"] = True
    done["created"] = created
    done["updated"] = updated
    done["reactivated"] = reactivated
    return done


def _roster_revision(db: object) -> str:
    settings = load_settings(db)
    students = []
    for student in sorted(db.students.list_all(), key=lambda row: row.student_id):  # type: ignore[attr-defined]
        students.append(
            {
                "student_id": student.student_id,
                "external_id": student.external_id,
                "name": student.name,
                "grade": student.grade,
                "class_name": student.class_name,
                "status": student.status,
                "enrolled_on": _stamp(student.enrolled_on),
                "updated_at": _stamp(student.updated_at),
                "grade_offset": student.grade_offset,
                "subjects": list(subject_ids(db, student)),
            }
        )
    teachers = []
    for user in sorted(db.users.list_role("teacher"), key=lambda row: row.user_id):  # type: ignore[attr-defined]
        teachers.append(
            {
                "user_id": user.user_id,
                "status": user.status,
                "student_roster_scope": user.student_roster_scope,
            }
        )
    return digest(
        {
            "students": students,
            "enabled_subjects": list(settings.enabled_subjects),
            "max_grade_code": settings.max_grade_code,
            "teachers": teachers,
        }
    )


def _plan_digest(plans: list[_Plan]) -> str:
    rows = [
        {
            "row_no": plan.row_no,
            "action": plan.action,
            "external_id": plan.external_id,
            "name": plan.name,
            "grade_code": plan.grade_code,
            "class_name": plan.class_name,
            "enrolled_on": plan.enrolled_on.isoformat(),
            "subjects": list(plan.subjects),
            "teacher_id": plan.teacher_id,
            "student_id": plan.student_id,
        }
        for plan in sorted(plans, key=lambda plan: plan.row_no)
    ]
    return digest({"plans": rows})


def _stamp(value: object) -> str:
    if value is None:
        return ""
    iso = getattr(value, "isoformat", None)
    if callable(iso):
        return str(iso())
    return str(value)


def _check(
    db: object,
    table: list[dict[str, str]],
    enabled: tuple[str, ...],
    max_grade: int,
) -> tuple[list[_Plan], list[dict[str, object]]]:
    plans: list[_Plan] = []
    errors: list[dict[str, object]] = []
    seen: set[str] = set()
    for raw in table:
        row_no = int(raw["__row"])
        plan, row_errors = _row(db, raw, row_no, enabled, max_grade, seen)
        errors.extend(row_errors)
        if plan is not None and not row_errors:
            plans.append(plan)
            if plan.external_id:
                seen.add(plan.external_id)
    return plans, errors


def _row(
    db: object,
    raw: dict[str, str],
    row_no: int,
    enabled: tuple[str, ...],
    max_grade: int,
    seen: set[str],
) -> tuple[_Plan | None, list[dict[str, object]]]:
    errors: list[dict[str, object]] = []
    name = raw["姓名"]
    if not label_ok(name, 32):
        errors.append(_error(row_no, "姓名", "姓名不能为空，且不超过 32 字"))
    grade = _grade(raw["当前年级"], max_grade)
    if grade is None:
        errors.append(_error(row_no, "当前年级", "年级要写成 1-12，或一年级到高三"))
    enrolled = _day(raw["入学日期"])
    if enrolled is None:
        errors.append(_error(row_no, "入学日期", "入学日期要写成 YYYY-MM-DD"))
    room = raw["班级"]
    if room and not label_ok(room, 32):
        errors.append(_error(row_no, "班级", "班级不超过 32 字"))
    subjects = _subjects(raw["报读学科"], enabled)
    if subjects is None:
        errors.append(_error(row_no, "报读学科", "报读学科要是已开通的学科，用逗号分隔"))
    teacher_id = ""
    account = raw["任课老师账号"]
    if account:
        user = db.users.by_username(account)  # type: ignore[attr-defined]
        if user is None or user.role != "teacher" or user.status != "active":
            errors.append(_error(row_no, "任课老师账号", "任课老师账号不存在或未启用"))
        else:
            teacher_id = user.user_id
    external = raw["学号"]
    if external and not external_id_ok(external):
        errors.append(_error(row_no, "学号", "学号只能包含字母、数字、点、下划线和短横线"))
    if external and external in seen:
        errors.append(_error(row_no, "学号", "文件里学号重复"))
    if errors or grade is None or enrolled is None or subjects is None:
        return None, errors
    existing = db.students.by_external_id(external) if external else None  # type: ignore[attr-defined]
    if existing is None:
        action = "create"
        student_id = ""
    elif existing.status == "archived":
        action = "reactivate"
        student_id = existing.student_id
    else:
        action = "update"
        student_id = existing.student_id
    return (
        _Plan(row_no, action, external, name.strip(), grade, room, enrolled, subjects, teacher_id, student_id),
        errors,
    )


def _write_one(db: object, actor: object, plan: _Plan, settings: object, now: datetime) -> tuple[str, str]:
    if plan.action == "create":
        external = plan.external_id or _allocate(db, enrollment_year(plan.enrolled_on, db), plan.grade_code)
        draft = Student(
            student_id=str(uuid.uuid4()),
            external_id=external,
            name=plan.name,
            grade="",
            subject_id=plan.subjects[0],
            status="active",
            created_by=str(getattr(actor, "user_id", "") or ""),
            created_at=now,
            updated_at=now,
            class_name=plan.class_name,
            entry_grade_code=plan.grade_code,
            entry_academic_year=enrollment_year(plan.enrolled_on, db),
            enrolled_on=plan.enrolled_on,
        )
        view = resolve_student_grade(draft, now.date(), settings.max_grade_code, settings.override_map())  # type: ignore[attr-defined]
        student = replace(draft, grade=view.label)
        db.students.insert(student)  # type: ignore[attr-defined]
        db.subjects.replace(student.student_id, plan.subjects, now)  # type: ignore[attr-defined]
        _grant(db, actor, student.student_id, plan, now)
        add_event(db, student_id=student.student_id, event_type="enrolled", occurred_at=now, grade_label=view.label, class_name=plan.class_name, grade_offset=0, actor_user_id=str(getattr(actor, "user_id", "") or ""), note_text="import")
        return "create", student.student_id
    current = db.students.by_id(plan.student_id)  # type: ignore[attr-defined]
    status = "active"
    saved = replace(
        current,
        name=plan.name,
        class_name=plan.class_name,
        subject_id=plan.subjects[0],
        status=status,
        updated_at=now,
        enrolled_on=plan.enrolled_on,
    )
    view = resolve_student_grade(saved, now.date(), settings.max_grade_code, settings.override_map())  # type: ignore[attr-defined]
    saved = replace(saved, grade=view.label if not view.legacy else saved.grade)
    db.students.update(saved)  # type: ignore[attr-defined]
    if current.status != "active":
        db.students.set_status(plan.student_id, "active", now)  # type: ignore[attr-defined]
    db.subjects.replace(plan.student_id, plan.subjects, now)  # type: ignore[attr-defined]
    _grant(db, actor, plan.student_id, plan, now)
    kind = "reactivate" if current.status == "archived" else "update"
    add_event(db, student_id=plan.student_id, event_type="reactivated" if kind == "reactivate" else "imported_update", occurred_at=now, grade_label=view.label, class_name=plan.class_name, grade_offset=int(getattr(saved, "grade_offset", 0) or 0), actor_user_id=str(getattr(actor, "user_id", "") or ""), note_text=kind)
    return kind, plan.student_id


def _grant(db: object, actor: object, student_id: str, plan: _Plan, now: datetime) -> None:
    if not plan.teacher_id:
        return
    for subject in plan.subjects:
        if db.grants.active(plan.teacher_id, student_id, subject) is not None:  # type: ignore[attr-defined]
            continue
        db.grants.insert(  # type: ignore[attr-defined]
            Grant(
                grant_id=str(uuid.uuid4()),
                teacher_id=plan.teacher_id,
                student_id=student_id,
                subject_id=subject,
                granted_by=str(getattr(actor, "user_id", "") or ""),
                granted_at=now,
            )
        )


def _undo(db: object, student_ids: list[str]) -> None:
    for student_id in student_ids:
        drop = getattr(db.students, "remove", None)  # type: ignore[attr-defined]
        if drop is not None:
            drop(student_id)
        forget = getattr(db.subjects, "drop_student", None)  # type: ignore[attr-defined]
        if forget is not None:
            forget(student_id)
        events = getattr(db.events, "drop_student", None)  # type: ignore[attr-defined]
        if events is not None:
            events(student_id)
        grants = getattr(db.grants, "drop_student", None)  # type: ignore[attr-defined]
        if grants is not None:
            grants(student_id)


def _preview(table: list[dict[str, str]], plans: list[_Plan], errors: list[dict[str, object]]) -> dict[str, object]:
    return {
        "total_rows": len(table),
        "to_create": [_card(plan) for plan in plans if plan.action == "create"],
        "to_reactivate_or_update": [_card(plan) for plan in plans if plan.action != "create"],
        "errors": errors,
    }


def _card(plan: _Plan) -> dict[str, object]:
    return {
        "row": plan.row_no,
        "action": plan.action,
        "external_id": plan.external_id,
        "name": plan.name,
        "grade_code": plan.grade_code,
        "class_name": plan.class_name,
        "subjects": list(plan.subjects),
    }


def _error(row_no: int, column: str, message: str) -> dict[str, object]:
    return {"row": row_no, "column": column, "message": message}


def _grade(text: str, max_grade: int) -> int | None:
    if text.isdigit():
        code = int(text)
    else:
        code = _GRADES.get(text.strip())
    if code is None or code < 1 or code > max_grade:
        return None
    return code


def _day(text: str) -> date | None:
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _subjects(text: str, enabled: tuple[str, ...]) -> tuple[str, ...] | None:
    parts = [part.strip() for part in text.replace("，", ",").split(",") if part.strip()]
    chosen: list[str] = []
    allowed = set(enabled)
    for part in parts:
        code = part if part in allowed else _LABELS.get(part)
        if code is None or code not in allowed or code in chosen:
            if code in chosen:
                continue
            return None
        chosen.append(code)
    if not chosen:
        return None
    return tuple(chosen)


def columns() -> tuple[str, ...]:
    return HEADERS
