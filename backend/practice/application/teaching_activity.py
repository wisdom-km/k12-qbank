"""Classroom practice. A verdict needs a cact- photo and never becomes an exam score."""

from __future__ import annotations

import hashlib

from backend.kernel.logger import Logger
from backend.kernel.result import Err, Ok
from backend.practice.application.teaching_desk import (
    _actor_id,
    _audit,
    _new,
    _now,
    _question_ok,
    _session_course,
    _signed,
)
from backend.practice.domain.teaching import (
    CACT_ID,
    DELIVERY,
    PARTICIPATION,
    VERDICTS,
    ClassroomActivity,
    ClassroomResponse,
    clean_id_list,
    evidence_problem,
)

_PNG = b"\x89PNG"
_JPEG = b"\xff\xd8\xff"
_LIMIT = 10 * 1024 * 1024


def save_activity(
    actor: object,
    session_id: str,
    body: dict[str, object],
    teaching: object,
    approvals: object,
    *,
    logger: Logger | None = None,
    request_id: str = "",
) -> Ok[dict[str, object]] | Err:
    session, course, refused = _session_course(actor, session_id, teaching)
    if refused is not None:
        return refused
    title = str(body.get("title") or "").strip()
    mode = str(body.get("delivery_mode") or "").strip()
    question_id = str(body.get("question_version_id") or "").strip()
    targets = clean_id_list(body.get("target_student_ids") or [], limit=40)
    if not title or len(title) > 120 or mode not in DELIVERY or targets is None:
        return Err("validation_failed", "课堂练习不合法")
    checked = _question_ok(approvals, question_id, session.subject_id)  # type: ignore[union-attr]
    if isinstance(checked, Err):
        return checked
    allowed = set(course.student_ids)  # type: ignore[union-attr]
    chosen = tuple(allowed) if mode == "common" and not targets else targets
    if not chosen or any(student_id not in allowed for student_id in chosen):
        return Err("validation_failed", "学生不在这个小班")
    stored = ClassroomActivity(
        _new("tact-"),
        session.session_id,  # type: ignore[union-attr]
        session.subject_id,  # type: ignore[union-attr]
        title,
        mode,
        question_id,
        chosen,
        _actor_id(actor),
        _now(),
    )
    saved = teaching.save_activity(stored)  # type: ignore[attr-defined]
    _audit(logger, request_id, actor, "teaching_activity_saved", "classroom_activity", saved.activity_id, saved.subject_id)
    return Ok(_activity_body(saved))


def store_evidence(
    actor: object,
    activity_id: str,
    payload: bytes,
    teaching: object,
    files: object,
    *,
    logger: Logger | None = None,
    request_id: str = "",
) -> Ok[dict[str, str]] | Err:
    activity, refused = _own_activity(actor, activity_id, teaching)
    if refused is not None:
        return refused
    if len(payload) > _LIMIT:
        return Err("payload_too_large", "payload_too_large")
    if _media(payload) == "":
        return Err("not_image", "not_image")
    file_id = _activity_file_prefix(activity.activity_id) + hashlib.sha256(payload).hexdigest()[:16]  # type: ignore[union-attr]
    store = getattr(files, "store_bytes", None)
    if store is None:
        return Err("not_found", "not_found")
    store(file_id, payload)
    _audit(logger, request_id, actor, "teaching_evidence_saved", "classroom_activity", activity.activity_id, activity.subject_id)  # type: ignore[union-attr]
    return Ok({"file_id": file_id, "activity_id": activity.activity_id})  # type: ignore[union-attr]


def read_evidence(
    actor: object,
    activity_id: str,
    student_id: str,
    teaching: object,
    files: object,
) -> Ok[tuple[bytes, str]] | Err:
    activity, refused = _own_activity(actor, activity_id, teaching)
    if refused is not None:
        return refused
    if student_id not in set(activity.target_student_ids):  # type: ignore[union-attr]
        return Err("permission_denied", "permission_denied")
    row = teaching.response_of(activity_id, student_id)  # type: ignore[attr-defined]
    file_id = "" if row is None else row.evidence_file_id
    if not _photo_belongs(activity.activity_id, file_id):  # type: ignore[union-attr]
        return Err("not_found", "not_found")
    data = files.read(file_id)  # type: ignore[attr-defined]
    media = _media(data)
    if data is None or media == "":
        return Err("not_found", "not_found")
    return Ok((data, media))


def save_response(
    actor: object,
    activity_id: str,
    student_id: str,
    body: dict[str, object],
    teaching: object,
    files: object,
    *,
    logger: Logger | None = None,
    request_id: str = "",
) -> Ok[dict[str, object]] | Err:
    activity, refused = _own_activity(actor, activity_id, teaching)
    if refused is not None:
        return refused
    if student_id not in set(activity.target_student_ids):  # type: ignore[union-attr]
        return Err("validation_failed", "学生不在这个小班")
    kind = str(body.get("participation_kind") or "").strip()
    verdict = str(body.get("verdict") or "").strip()
    note = str(body.get("teacher_note") or "")
    supplied = body.get("evidence_file_id")
    if kind not in PARTICIPATION or verdict not in VERDICTS or len(note) > 500:
        return Err("validation_failed", "课堂练习记录不合法")
    current = teaching.response_of(activity_id, student_id)  # type: ignore[attr-defined]
    file_id = current.evidence_file_id if current is not None and supplied is None else str(supplied or "").strip()
    if file_id and not _photo_belongs(activity.activity_id, file_id):  # type: ignore[union-attr]
        return Err("validation_failed", "课堂练习照片编号不合法")
    problem = evidence_problem(kind, verdict, file_id)
    if problem:
        return Err("classroom_evidence_required", problem)
    if file_id:
        data = files.read(file_id)  # type: ignore[attr-defined]
        if data is None or _media(data) == "":
            return Err("classroom_evidence_required", "本人实作需要作答照片后才能确认结论")
    now = _now()
    confirmed_by = _actor_id(actor) if verdict else ""
    confirmed_at = now if verdict else None
    stored = ClassroomResponse(
        _new("tresp-"),
        activity.activity_id,  # type: ignore[union-attr]
        activity.session_id,  # type: ignore[union-attr]
        student_id,
        kind,
        file_id,
        verdict,
        note,
        confirmed_by,
        confirmed_at,
        now,
    )
    saved = teaching.save_response(stored)  # type: ignore[attr-defined]
    _audit(logger, request_id, actor, "teaching_response_saved", "classroom_response", saved.response_id, activity.subject_id)  # type: ignore[union-attr]
    return Ok(_response_body(saved))


def _activity_file_prefix(activity_id: str) -> str:
    act_tag = hashlib.sha256(activity_id.encode("utf-8")).hexdigest()[:8]
    return f"cact-{act_tag}-"


def _photo_belongs(activity_id: str, file_id: str) -> bool:
    if not file_id or not file_id.startswith(_activity_file_prefix(activity_id)):
        return False
    return CACT_ID.fullmatch(file_id) is not None


def _own_activity(actor: object, activity_id: str, teaching: object) -> tuple[ClassroomActivity | None, Err | None]:
    refused = _signed(actor)
    if refused is not None:
        return None, refused
    activity = teaching.activity(activity_id)  # type: ignore[attr-defined]
    if activity is None:
        return None, Err("not_found", "not_found")
    session = teaching.session(activity.session_id)  # type: ignore[attr-defined]
    if session is None or session.teacher_id != _actor_id(actor):
        return None, Err("permission_denied", "permission_denied")
    return activity, None


def _media(data: bytes | None) -> str:
    if data is None:
        return ""
    if data.startswith(_PNG):
        return "image/png"
    if data.startswith(_JPEG):
        return "image/jpeg"
    return ""


def _activity_body(activity: ClassroomActivity) -> dict[str, object]:
    return {
        "activity_id": activity.activity_id,
        "session_id": activity.session_id,
        "subject_id": activity.subject_id,
        "title": activity.title,
        "delivery_mode": activity.delivery_mode,
        "question_version_id": activity.question_version_id,
        "target_student_ids": list(activity.target_student_ids),
        "source": "classroom_practice",
        "created_at": activity.created_at.isoformat(),
    }


def _response_body(row: ClassroomResponse) -> dict[str, object]:
    return {
        "response_id": row.response_id,
        "activity_id": row.activity_id,
        "session_id": row.session_id,
        "student_id": row.student_id,
        "participation_kind": row.participation_kind,
        "evidence_file_id": row.evidence_file_id,
        "verdict": row.verdict,
        "teacher_note": row.teacher_note,
        "source": "classroom_practice",
        "confirmed_at": None if row.confirmed_at is None else row.confirmed_at.isoformat(),
    }
