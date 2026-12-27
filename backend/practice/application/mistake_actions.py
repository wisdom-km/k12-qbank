"""Teacher writes on one mistake. Question tags stay untouched."""

from __future__ import annotations

import time

from backend.catalog.api import ApprovalPort, Publications
from backend.kernel.logger import Logger
from backend.kernel.result import Err, Ok
from backend.practice.api import IssuePaperCommand
from backend.practice.application.mistake_commit import audit_write, clock_now, commit_step, new_event_id, refuse
from backend.practice.application.mistake_query import _source_paused, get_mistake
from backend.practice.application.open_paper import open_paper
from backend.practice.application.paper_access import may_read_student
from backend.practice.application.ports import Authorizer, FileStore, PageRenderer, PracticeStore
from backend.practice.domain.mistake import (
    plan_ai,
    plan_analysis,
    plan_issue_correction,
    plan_issue_verification,
    plan_mastery,
    verification_passed,
)

_TRIES = 3


class _AllowAll:
    def allow(self, teacher_id: str, student_id: str, subject_id: str) -> bool:
        del teacher_id, student_id, subject_id
        return True


def save_analysis(
    actor: object,
    mistake_id: str,
    *,
    cause_category: str,
    attributed_point_id: str,
    attributed_method_id: str,
    teacher_analysis: str,
    mistakes: object,
    decisions: object,
    items: object,
    intake: object,
    approvals: object,
    auth: object,
    tagger: object | None,
    bank: object | None,
    logger: Logger,
    request_id: str,
) -> Ok[dict[str, object]] | Err:
    started = time.perf_counter()
    loaded = _writable(actor, mistake_id, mistakes, auth, logger, request_id, started)
    if isinstance(loaded, Err):
        return loaded
    record = loaded
    point_id = attributed_point_id.strip()
    method_id = attributed_method_id.strip()
    checked = _label(bank, record.subject_id, point_id, method_id)
    if isinstance(checked, Err):
        return refuse(logger, request_id, started, checked.code, checked.message)
    now = clock_now()
    planned = plan_analysis(record, cause_category.strip(), point_id, method_id, teacher_analysis, _actor_id(actor), now)
    if isinstance(planned, Err):
        return refuse(logger, request_id, started, planned.code, planned.message)
    return _saved(
        actor,
        mistakes,
        record,
        planned,
        now,
        decisions,
        items,
        intake,
        approvals,
        auth,
        tagger,
        bank,
        logger,
        request_id,
        started,
    )


def save_ai_explanation(
    actor: object,
    mistake_id: str,
    text: str,
    *,
    mistakes: object,
    auth: object,
    logger: Logger,
    request_id: str,
) -> Ok[object] | Err:
    """Store AI text in its own field. This use case has no HTTP route."""
    started = time.perf_counter()
    loaded = _writable(actor, mistake_id, mistakes, auth, logger, request_id, started)
    if isinstance(loaded, Err):
        return loaded
    now = clock_now()
    planned = plan_ai(loaded, text, _actor_id(actor), now)
    if isinstance(planned, Err):
        return refuse(logger, request_id, started, planned.code, planned.message)
    saved = commit_step(mistakes, planned, new_event_id(), now, loaded)
    if saved is None:
        return _moved(mistakes, mistake_id, logger, request_id, started)
    audit_write(logger, request_id, started, _actor_id(actor), planned.event_type, saved.mistake_id, "", "")
    return Ok(saved)


def issue_correction(
    actor: object,
    mistake_id: str,
    *,
    template_id: str | None,
    paper_title: str,
    face: dict[str, str],
    mistakes: object,
    decisions: object,
    practice: PracticeStore,
    items: object,
    intake: object,
    approvals: ApprovalPort,
    auth: Authorizer,
    publications: Publications,
    files: FileStore,
    renderer: PageRenderer,
    layouts: object | None,
    templates: object | None,
    tagger: object | None,
    bank: object | None,
    logger: Logger,
    request_id: str,
    qr_printed: bool,
    printed_external_id: str,
    attempt_text: str,
    bind_attempt: bool,
) -> Ok[dict[str, object]] | Err:
    return _issue(
        actor,
        mistake_id,
        question_version_id="",
        template_id=template_id,
        paper_title=paper_title.strip()[:80] or "原题订正",
        face=face,
        kind="correction",
        mistakes=mistakes,
        decisions=decisions,
        practice=practice,
        items=items,
        intake=intake,
        approvals=approvals,
        auth=auth,
        publications=publications,
        files=files,
        renderer=renderer,
        layouts=layouts,
        templates=templates,
        tagger=tagger,
        bank=bank,
        logger=logger,
        request_id=request_id,
        qr_printed=qr_printed,
        printed_external_id=printed_external_id,
        attempt_text=attempt_text,
        bind_attempt=bind_attempt,
    )


def issue_verification(
    actor: object,
    mistake_id: str,
    *,
    question_version_id: str,
    template_id: str | None,
    paper_title: str,
    face: dict[str, str],
    mistakes: object,
    decisions: object,
    practice: PracticeStore,
    items: object,
    intake: object,
    approvals: ApprovalPort,
    auth: Authorizer,
    publications: Publications,
    files: FileStore,
    renderer: PageRenderer,
    layouts: object | None,
    templates: object | None,
    tagger: object | None,
    bank: object | None,
    logger: Logger,
    request_id: str,
    qr_printed: bool,
    printed_external_id: str,
    attempt_text: str,
    bind_attempt: bool,
) -> Ok[dict[str, object]] | Err:
    version = question_version_id.strip()
    if not version:
        started = time.perf_counter()
        return refuse(logger, request_id, started, "validation_failed", "请选择一道不同的新题")
    return _issue(
        actor,
        mistake_id,
        question_version_id=version,
        template_id=template_id,
        paper_title=paper_title.strip()[:80] or "独立验证",
        face=face,
        kind="verification",
        mistakes=mistakes,
        decisions=decisions,
        practice=practice,
        items=items,
        intake=intake,
        approvals=approvals,
        auth=auth,
        publications=publications,
        files=files,
        renderer=renderer,
        layouts=layouts,
        templates=templates,
        tagger=tagger,
        bank=bank,
        logger=logger,
        request_id=request_id,
        qr_printed=qr_printed,
        printed_external_id=printed_external_id,
        attempt_text=attempt_text,
        bind_attempt=bind_attempt,
    )


def set_mastery(
    actor: object,
    mistake_id: str,
    *,
    action: str,
    note: str,
    mistakes: object,
    decisions: object,
    items: object,
    intake: object,
    approvals: object,
    auth: object,
    tagger: object | None,
    bank: object | None,
    logger: Logger,
    request_id: str,
) -> Ok[dict[str, object]] | Err:
    started = time.perf_counter()
    loaded = _writable(actor, mistake_id, mistakes, auth, logger, request_id, started)
    if isinstance(loaded, Err):
        return loaded
    if _source_paused(decisions, loaded):
        return refuse(logger, request_id, started, "decision_needs_recheck", "这道题正在待复核，不能判定掌握。")
    current = None
    if loaded.verification_paper_id:
        current = decisions.current(loaded.verification_paper_id, loaded.verification_order_no)  # type: ignore[attr-defined]
    now = clock_now()
    planned = plan_mastery(loaded, action.strip(), note, _actor_id(actor), now, verification_passed(loaded, current))
    if isinstance(planned, Err):
        return refuse(logger, request_id, started, planned.code, planned.message)
    return _saved(
        actor,
        mistakes,
        loaded,
        planned,
        now,
        decisions,
        items,
        intake,
        approvals,
        auth,
        tagger,
        bank,
        logger,
        request_id,
        started,
    )


def _issue(
    actor: object,
    mistake_id: str,
    *,
    question_version_id: str,
    template_id: str | None,
    paper_title: str,
    face: dict[str, str],
    kind: str,
    mistakes: object,
    decisions: object,
    practice: PracticeStore,
    items: object,
    intake: object,
    approvals: ApprovalPort,
    auth: Authorizer,
    publications: Publications,
    files: FileStore,
    renderer: PageRenderer,
    layouts: object | None,
    templates: object | None,
    tagger: object | None,
    bank: object | None,
    logger: Logger,
    request_id: str,
    qr_printed: bool,
    printed_external_id: str,
    attempt_text: str,
    bind_attempt: bool,
) -> Ok[dict[str, object]] | Err:
    started = time.perf_counter()
    loaded = _writable(actor, mistake_id, mistakes, auth, logger, request_id, started)
    if isinstance(loaded, Err):
        return loaded
    if loaded.lifecycle_status == "invalidated":
        message = "这道错题已撤销，不能再发放订正卷。" if kind == "correction" else "这道错题已撤销，不能再发放验证卷。"
        return refuse(logger, request_id, started, "invalid_action", message)
    if _source_paused(decisions, loaded):
        return refuse(logger, request_id, started, "decision_needs_recheck", "这道题正在待复核，不能发放订正卷或验证卷。")
    source = practice.get_paper(loaded.source_paper_id)
    if source is None:
        return refuse(logger, request_id, started, "not_found", "not_found")
    version = loaded.source_question_version_id if kind == "correction" else question_version_id
    if kind == "verification" and version == loaded.source_question_version_id:
        return refuse(
            logger,
            request_id,
            started,
            "same_question_not_verification",
            "原题重做不算独立验证。请选择一道不同的新题。",
        )
    snapshot = approvals.read_snapshot(version)
    if snapshot is None or not snapshot.question_approved:
        return refuse(logger, request_id, started, "question_not_approved", "the question version is not approved")
    if not snapshot.answer_approved:
        return refuse(logger, request_id, started, "answer_not_approved", "the answer version is not approved")
    if snapshot.retired:
        return refuse(logger, request_id, started, "retired", "the question version is retired")
    if snapshot.subject_id != loaded.subject_id:
        return refuse(logger, request_id, started, "validation_failed", "新题学科与错题不一致")
    teacher_id = str(source.teacher_id) if _role(actor) == "admin" else _actor_id(actor)
    opener_auth: Authorizer = _AllowAll() if _role(actor) == "admin" else auth
    opened = open_paper(
        IssuePaperCommand(
            teacher_id=teacher_id,
            student_id=loaded.student_id,
            subject_id=loaded.subject_id,
            question_version_id=version,
            review_version_id=str(source.review_version_id),
            qr_printed=qr_printed,
            printed_external_id=printed_external_id,
            slots_per_page=1,
            layout_kind="flow",
            paper_title=paper_title,
            grade_snapshot=str(face.get("grade_snapshot") or ""),
            term_key=str(face.get("term_key") or ""),
            class_name_snapshot=str(face.get("class_name_snapshot") or ""),
        ),
        approvals,
        opener_auth,
        practice,
        files,
        renderer,
        logger,
        request_id,
        actor_teacher_id=teacher_id,
        attempt_text=attempt_text,
        publications=publications,
        items=items,  # type: ignore[arg-type]
        bind_attempt=bind_attempt,
        source_paper_id=loaded.source_paper_id,
        layouts=layouts,
        template_id=template_id,
        templates=templates,
    )
    if isinstance(opened, Err):
        return opened
    paper_id = opened.value.paper.paper_id
    now = clock_now()
    base = loaded
    for _ in range(_TRIES):
        if kind == "correction":
            planned = plan_issue_correction(base, paper_id, 1, _actor_id(actor), now)
        else:
            planned = plan_issue_verification(base, paper_id, 1, version, _actor_id(actor), now)
        fresh = mistakes.get(mistake_id)  # type: ignore[attr-defined]
        if fresh is None or fresh == base:
            break
        base = fresh
    if isinstance(planned, Err):
        return refuse(logger, request_id, started, planned.code, planned.message)
    saved = _saved(
        actor,
        mistakes,
        base,
        planned,
        now,
        decisions,
        items,
        intake,
        approvals,
        auth,
        tagger,
        bank,
        logger,
        request_id,
        started,
    )
    if isinstance(saved, Err):
        return saved
    return Ok({"paper": opened.value, "mistake": saved.value})


def _saved(
    actor: object,
    mistakes: object,
    base: object,
    planned: object,
    now: str,
    decisions: object,
    items: object,
    intake: object,
    approvals: object,
    auth: object,
    tagger: object | None,
    bank: object | None,
    logger: Logger,
    request_id: str,
    started: float,
) -> Ok[dict[str, object]] | Err:
    saved = commit_step(mistakes, planned, new_event_id(), now, base)  # type: ignore[arg-type]
    if saved is None:
        return _moved(mistakes, base.mistake_id, logger, request_id, started)  # type: ignore[attr-defined]
    audit_write(
        logger,
        request_id,
        started,
        _actor_id(actor),
        planned.event_type,  # type: ignore[attr-defined]
        saved.mistake_id,
        planned.paper_id,  # type: ignore[attr-defined]
        planned.decision_id,  # type: ignore[attr-defined]
    )
    return get_mistake(
        actor,
        saved.mistake_id,
        mistakes=mistakes,
        decisions=decisions,
        items=items,
        intake=intake,
        approvals=approvals,
        auth=auth,
        tagger=tagger,
        bank=bank,
        logger=logger,
        request_id=request_id,
    )


def _moved(mistakes: object, mistake_id: str, logger: Logger, request_id: str, started: float) -> Err:
    if mistakes.get(mistake_id) is None:  # type: ignore[attr-defined]
        return refuse(logger, request_id, started, "not_found", "not_found")
    return refuse(logger, request_id, started, "mistake_changed", "这道错题刚刚有新的变化，请刷新后再保存。")


def _writable(
    actor: object,
    mistake_id: str,
    mistakes: object,
    auth: object,
    logger: Logger,
    request_id: str,
    started: float,
) -> object | Err:
    record = mistakes.get(mistake_id)  # type: ignore[attr-defined]
    if record is None:
        return refuse(logger, request_id, started, "not_found", "not_found")
    if not may_read_student(auth, _role(actor), _actor_id(actor), record.student_id, record.subject_id):
        return refuse(logger, request_id, started, "permission_denied", "permission_denied")
    return record


def _label(bank: object | None, subject_id: str, point_id: str, method_id: str) -> None | Err:
    point_error = _one_label(bank, "point_of", point_id, subject_id, "知识点")
    if isinstance(point_error, Err):
        return point_error
    return _one_label(bank, "method_of", method_id, subject_id, "方法")


def _one_label(bank: object | None, method: str, identifier: str, subject_id: str, label: str) -> None | Err:
    if not identifier:
        return None
    reader = None if bank is None else getattr(bank, method, None)
    found = None if reader is None else reader(identifier)
    if found is None or str(getattr(found, "subject_id", "") or "") != subject_id:
        return Err("validation_failed", label + "不存在或不属于该学科")
    if str(getattr(found, "status", "") or "") == "retired":
        return Err("validation_failed", label + "已停用")
    return None


def _actor_id(actor: object) -> str:
    return str(getattr(actor, "user_id", "") or "")


def _role(actor: object) -> str:
    return str(getattr(actor, "role", "") or "")
