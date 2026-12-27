"""Teacher and admin roster writes. Audit rows never store a name or an external id."""

from __future__ import annotations

import json
import uuid
from dataclasses import replace
from datetime import date, datetime

from backend.identity.application.academic_admin import (
    add_event,
    enrollment_year,
    load_settings,
    subject_ids,
)
from backend.identity.application.conflict import Conflict
from backend.identity.application.deps import Deps
from backend.identity.application.guard import signed_in
from backend.identity.application.notes import note, started
from backend.identity.application.op_digest import student_create_digest
from backend.identity.application.student_accounts import suspend_student_login
from backend.identity.domain.academic_calendar import resolve_student_grade
from backend.identity.domain.academic_settings import SUBJECT_LABELS
from backend.identity.domain.records import Grant, Student
from backend.identity.domain.rules import external_id_ok, label_ok, subject_ok
from backend.kernel.result import Err, Ok

TAKEN = "该学号已建档，请联系管理员或教务老师为您添加该生授权"
_SCOPES = frozenset({"none", "own", "school"})


def set_teacher_permissions(
    db: object,
    actor: object,
    user_id: str,
    scope: str,
    can_view_all: bool,
    deps: Deps,
    request_id: str,
) -> Ok[object] | Err:
    from backend.identity.application.guard import admin_only

    mark = started()
    refused = admin_only(actor)
    if refused is not None:
        note(deps, request_id, mark, action="teacher_permissions_updated", actor=actor, target_kind="user", target_id=user_id, outcome="err", reason_code="permission_denied")
        return refused
    if scope not in _SCOPES or not isinstance(can_view_all, bool):
        note(deps, request_id, mark, action="teacher_permissions_updated", actor=actor, target_kind="user", target_id=user_id, outcome="err", reason_code="validation_failed")
        return Err("validation_failed", "validation_failed")
    user = db.users.by_id(user_id)  # type: ignore[attr-defined]
    if user is None or user.role != "teacher":
        note(deps, request_id, mark, action="teacher_permissions_updated", actor=actor, target_kind="user", target_id=user_id, outcome="err", reason_code="not_found")
        return Err("not_found", "not_found")
    now = deps.clock.now()
    db.users.set_roster_flags(user_id, scope, can_view_all, now)  # type: ignore[attr-defined]
    detail = json.dumps({"student_roster_scope": scope, "can_view_all_subjects": can_view_all}, ensure_ascii=True)
    note(deps, request_id, mark, action="teacher_permissions_updated", actor=actor, target_kind="user", target_id=user_id, outcome="ok", detail=detail)
    return Ok(db.users.by_id(user_id))  # type: ignore[attr-defined]


def create_roster_student(
    db: object,
    actor: object,
    payload: dict[str, object],
    deps: Deps,
    request_id: str,
) -> Ok[Student] | Err:
    mark = started()
    refused = _can_create(actor)
    if refused is not None:
        return _err(deps, request_id, mark, actor, "student_created", "", refused)
    settings = load_settings(db)
    parsed = _create_fields(payload, settings.enabled_subjects, settings.max_grade_code, deps.clock.now().date())
    if isinstance(parsed, Err):
        return _err(deps, request_id, mark, actor, "student_created", "", parsed)
    name, external_id, class_name, grade_code, enrolled_on, subjects, auto = parsed
    supplied = str(payload.get("external_id") or "").strip()
    key = str(payload.get("operation_key") or "").strip()
    if len(key) > 80:
        return _err(deps, request_id, mark, actor, "student_created", "", Err("validation_failed", "operation_key 过长"))
    actor_id = str(getattr(actor, "user_id", "") or "")
    fingerprint = student_create_digest(name, class_name, grade_code, enrolled_on, subjects, supplied)
    if key:
        lock = getattr(db, "student_create_lock", None)
        if lock is None:
            return _err(deps, request_id, mark, actor, "student_created", "", Err("store_failed", "the store failed"))
        with lock(actor_id, key):
            return _create_with_key(
                db, actor, deps, request_id, mark, actor_id, key, fingerprint,
                name, external_id, class_name, grade_code, enrolled_on, subjects, auto, supplied,
            )
    return _insert_student(
        db, actor, deps, request_id, mark,
        name, external_id, class_name, grade_code, enrolled_on, subjects, auto, supplied,
    )


def _create_with_key(
    db: object,
    actor: object,
    deps: Deps,
    request_id: str,
    mark: float,
    actor_id: str,
    key: str,
    fingerprint: str,
    name: str,
    external_id: str,
    class_name: str,
    grade_code: int,
    enrolled_on: date,
    subjects: tuple[str, ...],
    auto: bool,
    supplied: str,
) -> Ok[Student] | Err:
    prior = db.read_student_create(actor_id, key)  # type: ignore[attr-defined]
    if prior is not None:
        prior_digest, student_id = prior
        if prior_digest != fingerprint:
            return _err(
                deps,
                request_id,
                mark,
                actor,
                "student_created",
                "",
                Err("student_create_conflict", "this operation key already created a different student"),
            )
        current = db.students.by_id(student_id)  # type: ignore[attr-defined]
        if current is None:
            return _err(deps, request_id, mark, actor, "student_created", "", Err("not_found", "not_found"))
        return Ok(current)
    saved = _insert_student(
        db, actor, deps, request_id, mark,
        name, external_id, class_name, grade_code, enrolled_on, subjects, auto, supplied,
    )
    if isinstance(saved, Err):
        return saved
    db.save_student_create(actor_id, key, fingerprint, saved.value.student_id)  # type: ignore[attr-defined]
    return saved


def _insert_student(
    db: object,
    actor: object,
    deps: Deps,
    request_id: str,
    mark: float,
    name: str,
    external_id: str,
    class_name: str,
    grade_code: int,
    enrolled_on: date,
    subjects: tuple[str, ...],
    auto: bool,
    supplied: str,
) -> Ok[Student] | Err:
    if supplied and db.students.by_external_id(supplied) is not None:  # type: ignore[attr-defined]
        return _err(deps, request_id, mark, actor, "student_created", "", Err("external_id_taken", TAKEN))
    if not supplied:
        external_id = _allocate(db, enrollment_year(enrolled_on, db), grade_code)
    year = enrollment_year(enrolled_on, db)
    now = deps.clock.now()
    settings = load_settings(db)
    draft = Student(
        student_id=str(uuid.uuid4()),
        external_id=external_id,
        name=name,
        grade="",
        subject_id=subjects[0],
        status="active",
        created_by=str(getattr(actor, "user_id", "") or ""),
        created_at=now,
        updated_at=now,
        class_name=class_name,
        entry_grade_code=grade_code,
        entry_academic_year=year,
        enrolled_on=enrolled_on,
        grade_offset=0,
        auto_promote=auto,
    )
    view = resolve_student_grade(draft, now.date(), settings.max_grade_code, settings.override_map())
    student = replace(draft, grade=view.label)
    try:
        db.students.insert(student)  # type: ignore[attr-defined]
    except Conflict as exc:
        if exc.code == "external_id_taken" and supplied:
            return _err(deps, request_id, mark, actor, "student_created", "", Err("external_id_taken", TAKEN))
        raise
    db.subjects.replace(student.student_id, subjects, now)  # type: ignore[attr-defined]
    if _scope(actor) == "own":
        _grant_own(db, actor, student.student_id, subjects, now)
    add_event(
        db,
        student_id=student.student_id,
        event_type="enrolled",
        occurred_at=now,
        grade_label=view.label,
        class_name=class_name,
        grade_offset=0,
        actor_user_id=str(getattr(actor, "user_id", "") or ""),
        note_text="enrolled",
    )
    note(deps, request_id, mark, action="student_created", actor=actor, target_kind="student", target_id=student.student_id, outcome="ok")
    return Ok(student)


def update_roster_student(
    db: object,
    actor: object,
    student_id: str,
    payload: dict[str, object],
    deps: Deps,
    request_id: str,
) -> Ok[Student] | Err:
    mark = started()
    current = db.students.by_id(student_id)  # type: ignore[attr-defined]
    refused = _can_edit(db, actor, current)
    if refused is not None:
        return _err(deps, request_id, mark, actor, "student_updated", student_id, refused)
    assert current is not None
    settings = load_settings(db)
    parsed = _update_fields(
        payload,
        current,
        settings.enabled_subjects,
        settings.max_grade_code,
        deps.clock.now().date(),
        settings.override_map(),
        subject_ids(db, current),
    )
    if isinstance(parsed, Err):
        return _err(deps, request_id, mark, actor, "student_updated", student_id, parsed)
    name, class_name, enrolled_on, subjects, auto, offset, entry_grade, entry_year = parsed
    now = deps.clock.now()
    saved = replace(
        current,
        name=name,
        class_name=class_name,
        subject_id=subjects[0],
        enrolled_on=enrolled_on,
        entry_grade_code=entry_grade,
        entry_academic_year=entry_year,
        grade_offset=offset,
        auto_promote=auto,
        updated_at=now,
    )
    view = resolve_student_grade(saved, now.date(), settings.max_grade_code, settings.override_map())
    if not view.legacy:
        saved = replace(saved, grade=view.label)
    db.students.update(saved)  # type: ignore[attr-defined]
    db.subjects.replace(saved.student_id, subjects, now)  # type: ignore[attr-defined]
    actor_id = str(getattr(actor, "user_id", "") or "")
    if class_name != str(current.class_name or ""):
        add_event(db, student_id=student_id, event_type="class_changed", occurred_at=now, grade_label=saved.grade, class_name=class_name, grade_offset=offset, actor_user_id=actor_id, note_text="class")
    if offset != int(getattr(current, "grade_offset", 0) or 0) or entry_grade != getattr(current, "entry_grade_code", None):
        add_event(db, student_id=student_id, event_type="grade_adjusted", occurred_at=now, grade_label=saved.grade, class_name=class_name, grade_offset=offset, actor_user_id=actor_id, note_text="grade")
    note(deps, request_id, mark, action="student_updated", actor=actor, target_kind="student", target_id=student_id, outcome="ok")
    return Ok(saved)


def archive_roster_student(
    db: object,
    actor: object,
    student_id: str,
    deps: Deps,
    request_id: str,
) -> Ok[Student] | Err:
    mark = started()
    current = db.students.by_id(student_id)  # type: ignore[attr-defined]
    refused = _can_edit(db, actor, current)
    if refused is not None:
        return _err(deps, request_id, mark, actor, "student_archived", student_id, refused)
    assert current is not None
    if current.status != "active":
        return _err(deps, request_id, mark, actor, "student_archived", student_id, Err("validation_failed", "validation_failed"))
    now = deps.clock.now()
    db.students.set_status(student_id, "archived", now)  # type: ignore[attr-defined]
    db.grants.revoke_student(student_id, now)  # type: ignore[attr-defined]
    suspend_student_login(db, student_id, now)
    saved = db.students.by_id(student_id)  # type: ignore[attr-defined]
    add_event(
        db,
        student_id=student_id,
        event_type="archived",
        occurred_at=now,
        grade_label=str(saved.grade or ""),
        class_name=str(saved.class_name or ""),
        grade_offset=int(getattr(saved, "grade_offset", 0) or 0),
        actor_user_id=str(getattr(actor, "user_id", "") or ""),
        note_text="archived",
    )
    note(deps, request_id, mark, action="student_archived", actor=actor, target_kind="student", target_id=student_id, outcome="ok")
    return Ok(saved)


def reactivate_roster_student(
    db: object,
    actor: object,
    student_id: str,
    payload: dict[str, object],
    deps: Deps,
    request_id: str,
) -> Ok[Student] | Err:
    mark = started()
    current = db.students.by_id(student_id)  # type: ignore[attr-defined]
    refused = _can_lifecycle(db, actor, current)
    if refused is not None:
        return _err(deps, request_id, mark, actor, "student_reactivated", student_id, refused)
    assert current is not None
    if current.status != "archived":
        return _err(deps, request_id, mark, actor, "student_reactivated", student_id, Err("validation_failed", "validation_failed"))
    settings = load_settings(db)
    class_name = str(current.class_name or "")
    if "class_name" in payload and payload.get("class_name") is not None:
        cleaned = _class(payload.get("class_name"))
        if cleaned is None:
            return _err(deps, request_id, mark, actor, "student_reactivated", student_id, Err("validation_failed", "validation_failed"))
        class_name = cleaned
    subjects = subject_ids(db, current)
    if "subject_ids" in payload and payload.get("subject_ids") is not None:
        cleaned_subjects = _subjects(payload.get("subject_ids"), settings.enabled_subjects)
        if cleaned_subjects is None:
            return _err(deps, request_id, mark, actor, "student_reactivated", student_id, Err("validation_failed", "validation_failed"))
        subjects = cleaned_subjects
    now = deps.clock.now()
    draft = replace(current, status="active", class_name=class_name, subject_id=subjects[0] if subjects else current.subject_id, updated_at=now)
    view = resolve_student_grade(draft, now.date(), settings.max_grade_code, settings.override_map())
    saved = replace(draft, grade=view.label if not view.legacy else draft.grade)
    db.students.update(saved)  # type: ignore[attr-defined]
    db.students.set_status(student_id, "active", now)  # type: ignore[attr-defined]
    if subjects:
        db.subjects.replace(student_id, subjects, now)  # type: ignore[attr-defined]
    if _scope(actor) == "own" and subjects:
        _grant_own(db, actor, student_id, subjects, now)
    saved = db.students.by_id(student_id)  # type: ignore[attr-defined]
    add_event(
        db,
        student_id=student_id,
        event_type="reactivated",
        occurred_at=now,
        grade_label=view.label,
        class_name=class_name,
        grade_offset=int(getattr(saved, "grade_offset", 0) or 0),
        actor_user_id=str(getattr(actor, "user_id", "") or ""),
        note_text="reactivated",
    )
    note(deps, request_id, mark, action="student_reactivated", actor=actor, target_kind="student", target_id=student_id, outcome="ok")
    return Ok(saved)


def list_enrollment_events(db: object, actor: object, student_id: str) -> Ok[tuple[object, ...]] | Err:
    current = db.students.by_id(student_id)  # type: ignore[attr-defined]
    refused = _can_lifecycle(db, actor, current)
    if refused is not None:
        return refused
    return Ok(db.events.list_for(student_id))  # type: ignore[attr-defined]


def list_roster_students(db: object, actor: object, status: str) -> Ok[tuple[Student, ...]] | Err:
    refused = signed_in(actor)
    if refused is not None:
        return refused
    if status not in {"active", "archived"}:
        return Err("validation_failed", "validation_failed")
    role = str(getattr(actor, "role", ""))
    rows = list(db.students.list_all())  # type: ignore[attr-defined]
    if role == "admin" or _scope(actor) == "school":
        return Ok(tuple(row for row in rows if row.status == status))
    if role != "teacher" or _scope(actor) != "own":
        return Ok(())
    teacher = str(getattr(actor, "user_id", "") or "")
    chosen = []
    for row in rows:
        if row.status != status:
            continue
        if status == "active" and _active_any(db, teacher, row.student_id):
            chosen.append(row)
        elif status == "archived" and _ever(db, teacher, row.student_id):
            chosen.append(row)
    return Ok(tuple(chosen))


def handover_grants(
    db: object,
    actor: object,
    payload: dict[str, object],
    deps: Deps,
    request_id: str,
) -> Ok[tuple[str, ...]] | Err:
    """Return the students whose grant moved."""
    from backend.identity.application.guard import admin_or_school

    mark = started()
    refused = admin_or_school(actor)
    if refused is not None:
        return _err(deps, request_id, mark, actor, "grants_handed_over", "", refused)
    source = str(payload.get("from_teacher_id") or "").strip()
    target = str(payload.get("to_teacher_id") or "").strip()
    subject = str(payload.get("subject_id") or "").strip()
    if not subject_ok(subject) or not source or not target or source == target:
        return _err(deps, request_id, mark, actor, "grants_handed_over", "", Err("validation_failed", "validation_failed"))
    if not _active_teacher(db, source) or not _active_teacher(db, target):
        return _err(deps, request_id, mark, actor, "grants_handed_over", target, Err("not_found", "not_found"))
    requested = payload.get("student_ids")
    if requested is None:
        student_ids = _active_students(db, source, subject)
    elif isinstance(requested, list):
        student_ids = [str(item) for item in requested if str(item).strip()]
    else:
        return _err(deps, request_id, mark, actor, "grants_handed_over", "", Err("validation_failed", "validation_failed"))
    now = deps.clock.now()
    moved: list[str] = []
    for student_id in student_ids:
        existing = db.grants.active(source, student_id, subject)  # type: ignore[attr-defined]
        if existing is None:
            continue
        db.grants.revoke(existing.grant_id, now)  # type: ignore[attr-defined]
        if db.grants.active(target, student_id, subject) is None:  # type: ignore[attr-defined]
            db.grants.insert(  # type: ignore[attr-defined]
                Grant(
                    grant_id=str(uuid.uuid4()),
                    teacher_id=target,
                    student_id=student_id,
                    subject_id=subject,
                    granted_by=str(getattr(actor, "user_id", "") or ""),
                    granted_at=now,
                )
            )
        moved.append(student_id)
    count = len(moved)
    detail = json.dumps({"from_teacher_id": source, "to_teacher_id": target, "subject_id": subject, "count": count}, ensure_ascii=True)
    note(deps, request_id, mark, action="grants_handed_over", actor=actor, target_kind="grant", target_id=target, outcome="ok", detail=detail)
    return Ok(tuple(moved))


def student_card(db: object, student: object, today: date) -> dict[str, object]:
    settings = load_settings(db)
    view = resolve_student_grade(student, today, settings.max_grade_code, settings.override_map())
    enrolled = getattr(student, "enrolled_on", None)
    return {
        "student_id": student.student_id,
        "external_id": student.external_id,
        "name": student.name or None,
        "grade": student.grade,
        "grade_label": view.label,
        "graduated": view.graduated,
        "subject_id": student.subject_id,
        "subject_ids": list(subject_ids(db, student)),
        "class_name": str(getattr(student, "class_name", "") or ""),
        "status": student.status,
        "entry_grade_code": getattr(student, "entry_grade_code", None),
        "entry_academic_year": getattr(student, "entry_academic_year", None),
        "enrolled_on": None if enrolled is None else enrolled.isoformat(),
        "grade_offset": int(getattr(student, "grade_offset", 0) or 0),
        "auto_promote": bool(getattr(student, "auto_promote", True)),
        "term_label": view.term_label,
    }


def event_card(event: object) -> dict[str, object]:
    moment = event.occurred_at  # type: ignore[attr-defined]
    return {
        "event_id": event.event_id,  # type: ignore[attr-defined]
        "event_type": event.event_type,  # type: ignore[attr-defined]
        "grade_label": event.grade_label,  # type: ignore[attr-defined]
        "class_name": event.class_name,  # type: ignore[attr-defined]
        "grade_offset": event.grade_offset,  # type: ignore[attr-defined]
        "occurred_at": moment.isoformat(),
    }


def _can_create(actor: object) -> Err | None:
    role = str(getattr(actor, "role", ""))
    if role == "admin":
        return None
    if role == "teacher" and _scope(actor) in {"own", "school"}:
        return None
    return Err("permission_denied", "permission_denied")


def _can_edit(db: object, actor: object, student: Student | None) -> Err | None:
    if student is None:
        return Err("not_found", "not_found")
    role = str(getattr(actor, "role", ""))
    if role == "admin" or _scope(actor) == "school":
        return None
    if role == "teacher" and _scope(actor) == "own" and _active_any(db, str(actor.user_id), student.student_id):  # type: ignore[attr-defined]
        return None
    return Err("permission_denied", "permission_denied")


def _can_lifecycle(db: object, actor: object, student: Student | None) -> Err | None:
    if student is None:
        return Err("not_found", "not_found")
    role = str(getattr(actor, "role", ""))
    if role == "admin" or _scope(actor) == "school":
        return None
    if role == "teacher" and _scope(actor) == "own" and _ever(db, str(actor.user_id), student.student_id):  # type: ignore[attr-defined]
        return None
    return Err("permission_denied", "permission_denied")


def _scope(actor: object) -> str:
    if str(getattr(actor, "role", "")) == "admin":
        return "school"
    return str(getattr(actor, "student_roster_scope", "none") or "none")


def _create_fields(
    payload: dict[str, object],
    enabled: tuple[str, ...],
    max_grade: int,
    today: date,
) -> tuple[str, str, str, int, date, tuple[str, ...], bool] | Err:
    name = _name(payload.get("name"))
    class_name = _class(payload.get("class_name"))
    subjects = _subjects(payload.get("subject_ids") or payload.get("subject_id"), enabled)
    grade_code = _grade_code(payload.get("grade_code"), max_grade)
    enrolled = _day(payload.get("enrolled_on"), today)
    auto = payload.get("auto_promote", True)
    supplied = str(payload.get("external_id") or "").strip()
    if name is None or class_name is None or subjects is None or grade_code is None or enrolled is None:
        return Err("validation_failed", "validation_failed")
    if not isinstance(auto, bool):
        return Err("validation_failed", "validation_failed")
    if supplied and not external_id_ok(supplied):
        return Err("validation_failed", "validation_failed")
    return name, supplied, class_name, grade_code, enrolled, subjects, auto


def _update_fields(
    payload: dict[str, object],
    current: Student,
    enabled: tuple[str, ...],
    max_grade: int,
    today: date,
    overrides: dict[str, str],
    current_subjects: tuple[str, ...],
) -> tuple[str, str, date | None, tuple[str, ...], bool, int, int | None, int | None] | Err:
    name = current.name if "name" not in payload else _name(payload.get("name"))
    class_name = str(current.class_name or "") if "class_name" not in payload else _class(payload.get("class_name"))
    if "subject_ids" in payload:
        subjects = _subjects(payload.get("subject_ids"), enabled)
    else:
        subjects = current_subjects or subject_ids_of(current)
    enrolled = getattr(current, "enrolled_on", None)
    if "enrolled_on" in payload and payload.get("enrolled_on") not in {None, ""}:
        enrolled = _day(payload.get("enrolled_on"), None)
    auto = bool(getattr(current, "auto_promote", True)) if "auto_promote" not in payload else payload.get("auto_promote")
    entry_grade = getattr(current, "entry_grade_code", None)
    entry_year = getattr(current, "entry_academic_year", None)
    offset = int(getattr(current, "grade_offset", 0) or 0)
    if name is None or class_name is None or subjects is None or not isinstance(auto, bool):
        return Err("validation_failed", "validation_failed")
    if "enrolled_on" in payload and payload.get("enrolled_on") not in {None, ""} and not isinstance(enrolled, date):
        return Err("validation_failed", "validation_failed")
    if isinstance(enrolled, date) and "enrolled_on" in payload and entry_grade is not None:
        entry_year = enrollment_year_of(enrolled, overrides)
    target = payload.get("target_grade_code", payload.get("grade_code") if "grade_code" in payload else None)
    if "target_grade_code" in payload or "grade_code" in payload:
        code = _grade_code(target, max_grade)
        if code is None:
            return Err("validation_failed", "validation_failed")
        anchor = enrolled if isinstance(enrolled, date) else today
        if entry_grade is None or entry_year is None:
            entry_grade = code
            entry_year = enrollment_year_of(anchor, overrides)
            offset = 0
            auto = True
        else:
            from backend.identity.domain.academic_calendar import current_term

            natural = int(entry_grade) + (current_term(today, overrides).academic_year - int(entry_year))
            offset = code - natural
            if offset < -4 or offset > 4:
                return Err("validation_failed", "validation_failed")
    elif "grade_offset" in payload:
        raw = payload.get("grade_offset")
        if isinstance(raw, bool) or not isinstance(raw, int) or raw < -4 or raw > 4:
            return Err("validation_failed", "validation_failed")
        offset = raw
    return name, class_name, enrolled if isinstance(enrolled, date) or enrolled is None else None, subjects, auto, offset, entry_grade, entry_year


def subject_ids_of(student: Student) -> tuple[str, ...]:
    primary = str(student.subject_id or "")
    if primary:
        return (primary,)
    return ()


def enrollment_year_of(day: date, overrides: dict[str, str] | None = None) -> int:
    from backend.identity.domain.academic_calendar import entry_academic_year

    return entry_academic_year(day, overrides or {})


def _allocate(db: object, year: int, grade_code: int) -> str:
    lock = getattr(db, "external_id_lock", None)
    if lock is not None:
        lock()
    prefix = f"{year}{grade_code:02d}"
    seq = 1
    while seq <= 9999:
        candidate = f"{prefix}{seq:03d}"
        if db.students.by_external_id(candidate) is None:  # type: ignore[attr-defined]
            return candidate
        seq += 1
    return prefix + uuid.uuid4().hex[:6]


def _grant_own(db: object, actor: object, student_id: str, subjects: tuple[str, ...], now: datetime) -> None:
    teacher = str(getattr(actor, "user_id", "") or "")
    for subject_id in subjects:
        if db.grants.active(teacher, student_id, subject_id) is not None:  # type: ignore[attr-defined]
            continue
        db.grants.insert(  # type: ignore[attr-defined]
            Grant(
                grant_id=str(uuid.uuid4()),
                teacher_id=teacher,
                student_id=student_id,
                subject_id=subject_id,
                granted_by=teacher,
                granted_at=now,
            )
        )


def _active_any(db: object, teacher_id: str, student_id: str) -> bool:
    for grant in db.grants.list_all():  # type: ignore[attr-defined]
        if grant.teacher_id == teacher_id and grant.student_id == student_id and grant.revoked_at is None:
            return True
    return False


def _ever(db: object, teacher_id: str, student_id: str) -> bool:
    ever = getattr(db.grants, "ever", None)  # type: ignore[attr-defined]
    if ever is not None:
        return bool(ever(teacher_id, student_id))
    for grant in db.grants.list_all():  # type: ignore[attr-defined]
        if grant.teacher_id == teacher_id and grant.student_id == student_id:
            return True
    return False


def _active_students(db: object, teacher_id: str, subject_id: str) -> list[str]:
    found: list[str] = []
    for grant in db.grants.list_all():  # type: ignore[attr-defined]
        if grant.teacher_id == teacher_id and grant.subject_id == subject_id and grant.revoked_at is None:
            found.append(grant.student_id)
    return found


def _active_teacher(db: object, user_id: str) -> bool:
    user = db.users.by_id(user_id)  # type: ignore[attr-defined]
    return user is not None and user.role == "teacher" and user.status == "active"


def _name(value: object) -> str | None:
    if value is None:
        return ""
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return ""
    if not label_ok(text, 80):
        return None
    return text


def _class(value: object) -> str | None:
    if value is None:
        return ""
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return ""
    if not label_ok(text, 32):
        return None
    return text


def _subjects(value: object, enabled: tuple[str, ...]) -> tuple[str, ...] | None:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list) or not value:
        return None
    chosen: list[str] = []
    allowed = set(enabled)
    for item in value:
        if not isinstance(item, str) or not subject_ok(item) or item not in allowed or item in chosen:
            if not isinstance(item, str) or not subject_ok(item) or item not in allowed:
                return None
            continue
        chosen.append(item)
    if not chosen:
        return None
    return tuple(chosen)


def _grade_code(value: object, max_grade: int) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    if value < 1 or value > 12 or value > max_grade:
        return None
    return value


def _day(value: object, default: date | None) -> date | None:
    if value is None or value == "":
        return default
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value.strip()[:10])
    except ValueError:
        return None


def _err(deps: Deps, request_id: str, mark: float, actor: object, action: str, target_id: str, err: Err) -> Err:
    note(deps, request_id, mark, action=action, actor=actor, target_kind="student", target_id=target_id, outcome="err", reason_code=err.code)
    return err


def label_of(subject_id: str) -> str:
    return SUBJECT_LABELS.get(subject_id, subject_id)
