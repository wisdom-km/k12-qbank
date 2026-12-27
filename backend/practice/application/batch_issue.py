"""Issue one paper per student, then draw those papers into one print file.

Checks finish before the first paper is stored. A refusal leaves no new paper.
The print bundle is bytes only. It does not write a file or change a paper.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence

from backend.catalog.api import ApprovalPort, Publications, issuable_snapshot
from backend.kernel.logger import Logger
from backend.kernel.result import Err, Ok
from backend.kernel.use_log import emit
from backend.practice.api import IssuePaperCommand, OpenedPaper
from backend.practice.application.layout_templates import effective_layout
from backend.practice.application.open_multi import open_multi_paper
from backend.practice.application.open_paper import open_paper
from backend.practice.application.paper_face import face_kwargs
from backend.practice.application.ports import (
    Authorizer,
    ComposedPaperStore,
    FileStore,
    PageRenderer,
    PracticeItems,
    PracticeStore,
)
from backend.practice.application.render_paper import page_faces
from backend.practice.application.request_reuse import GrantReuse, PublicationReuse, SnapshotReuse
from backend.practice.application.resolve_items import _resolve_items
from backend.practice.domain.item import PaperEmpty
from backend.practice.domain.page_face import PaperPage


def prepare_batch(
    *,
    teacher_id: str,
    student_ids: Sequence[str],
    subject_id: str,
    question_version_ids: Sequence[str],
    template_id: str | None,
    approvals: ApprovalPort,
    auth: Authorizer,
    publications: Publications,
    logger: Logger,
    request_id: str,
    templates: object | None = None,
) -> Ok[tuple[tuple[str, ...], tuple[str, ...]]] | Err:
    """Check the whole batch. A refusal writes no paper."""
    started = time.perf_counter()
    students = _distinct(student_ids, "student_id", "学生数量必须在 1 到 100 之间")
    if isinstance(students, Err):
        return _refuse(logger, request_id, started, students)
    versions = _versions(question_version_ids)
    if isinstance(versions, Err):
        return _refuse(logger, request_id, started, versions)
    for student_id in students:
        if not auth.allow(teacher_id, student_id, subject_id):
            return _refuse(
                logger,
                request_id,
                started,
                Err("unauthorized", "this teacher cannot issue for that student and subject"),
            )
    resolved = effective_layout(template_id, templates)
    if isinstance(resolved, Err):
        return _refuse(logger, request_id, started, resolved)
    blocked = _questions_ready(versions, subject_id, approvals, publications, logger, request_id)
    if blocked is not None:
        return blocked
    return Ok((students, versions))


def prepare_varied_batch(
    *,
    teacher_id: str,
    student_ids: Sequence[str],
    subject_id: str,
    student_lists: Sequence[tuple[str, Sequence[str]]],
    template_id: str | None,
    approvals: ApprovalPort,
    auth: Authorizer,
    publications: Publications,
    logger: Logger,
    request_id: str,
    templates: object | None = None,
) -> Ok[tuple[tuple[str, ...], dict[str, tuple[str, ...]]]] | Err:
    """Check a per-student batch. A refusal writes no paper."""
    started = time.perf_counter()
    students = _distinct(student_ids, "student_id", "学生数量必须在 1 到 100 之间")
    if isinstance(students, Err):
        return _refuse(logger, request_id, started, students)
    mapped: dict[str, tuple[str, ...]] = {}
    for student_id, raw_versions in student_lists:
        key = str(student_id).strip()
        if not key:
            return _refuse(logger, request_id, started, Err("validation_failed", "student_id 不能为空"))
        if key in mapped:
            return _refuse(logger, request_id, started, Err("validation_failed", "逐人题单里的学生重复"))
        versions = _unique_versions(raw_versions)
        if isinstance(versions, Err):
            return _refuse(logger, request_id, started, versions)
        mapped[key] = versions
    if set(mapped) != set(students):
        return _refuse(logger, request_id, started, Err("validation_failed", "逐人题单必须与学生名单一致"))
    for student_id in students:
        if not auth.allow(teacher_id, student_id, subject_id):
            return _refuse(
                logger,
                request_id,
                started,
                Err("unauthorized", "this teacher cannot issue for that student and subject"),
            )
    resolved = effective_layout(template_id, templates)
    if isinstance(resolved, Err):
        return _refuse(logger, request_id, started, resolved)
    for student_id in students:
        blocked = _questions_ready(mapped[student_id], subject_id, approvals, publications, logger, request_id)
        if blocked is not None:
            return blocked
    return Ok((students, mapped))


def open_prepared_student(
    *,
    teacher_id: str,
    student_id: str,
    subject_id: str,
    review_version_id: str,
    question_version_ids: tuple[str, ...],
    qr_printed: bool,
    printed_external_id: str,
    template_id: str | None,
    approvals: ApprovalPort,
    auth: Authorizer,
    store: PracticeStore,
    items: PracticeItems,
    writer: ComposedPaperStore,
    files: FileStore,
    renderer: PageRenderer,
    logger: Logger,
    request_id: str,
    attempt_text: str,
    publications: Publications,
    bind_attempt: bool = True,
    layouts: object | None = None,
    templates: object | None = None,
    face: dict[str, str] | None = None,
) -> Ok[OpenedPaper] | Err:
    return _open_one(
        teacher_id=teacher_id,
        student_id=student_id,
        subject_id=subject_id,
        review_version_id=review_version_id,
        question_version_ids=question_version_ids,
        qr_printed=qr_printed,
        printed_external_id=printed_external_id,
        template_id=template_id,
        approvals=approvals,
        auth=auth,
        store=store,
        items=items,
        writer=writer,
        files=files,
        renderer=renderer,
        logger=logger,
        request_id=request_id,
        attempt_text=attempt_text,
        publications=publications,
        bind_attempt=bind_attempt,
        layouts=layouts,
        templates=templates,
        face=face,
    )


def open_batch_papers(
    *,
    teacher_id: str,
    student_ids: Sequence[str],
    subject_id: str,
    review_version_id: str,
    question_version_ids: Sequence[str],
    qr_printed: bool,
    external_id_of: Callable[[str], str],
    template_id: str | None,
    approvals: ApprovalPort,
    auth: Authorizer,
    store: PracticeStore,
    items: PracticeItems,
    writer: ComposedPaperStore,
    files: FileStore,
    renderer: PageRenderer,
    logger: Logger,
    request_id: str,
    attempt_text: str,
    publications: Publications,
    bind_attempt: bool = True,
    layouts: object | None = None,
    templates: object | None = None,
    face_of: Callable[[str], dict[str, str]] | None = None,
) -> Ok[tuple[OpenedPaper, ...]] | Err:
    """Open one independent paper for each student. The first failure stops the rest."""
    started = time.perf_counter()
    auth = GrantReuse(auth)
    approvals = SnapshotReuse(approvals)
    publications = PublicationReuse(publications)
    prepared = prepare_batch(
        teacher_id=teacher_id,
        student_ids=student_ids,
        subject_id=subject_id,
        question_version_ids=question_version_ids,
        template_id=template_id,
        approvals=approvals,
        auth=auth,
        publications=publications,
        logger=logger,
        request_id=request_id,
        templates=templates,
    )
    if isinstance(prepared, Err):
        return prepared
    students, versions = prepared.value
    opened: list[OpenedPaper] = []
    for student_id in students:
        result = open_prepared_student(
            teacher_id=teacher_id,
            student_id=student_id,
            subject_id=subject_id,
            review_version_id=review_version_id,
            question_version_ids=versions,
            qr_printed=qr_printed,
            printed_external_id=external_id_of(student_id),
            template_id=template_id,
            approvals=approvals,
            auth=auth,
            store=store,
            items=items,
            writer=writer,
            files=files,
            renderer=renderer,
            logger=logger,
            request_id=request_id,
            attempt_text=attempt_text,
            publications=publications,
            bind_attempt=bind_attempt,
            layouts=layouts,
            templates=templates,
            face=(None if face_of is None else face_of(student_id)),
        )
        if isinstance(result, Err):
            return result
        opened.append(result.value)
    emit(
        logger,
        level="INFO",
        event="batch_paper_created",
        request_id=request_id,
        module="practice.issue",
        outcome=str(len(opened)),
        started=started,
    )
    return Ok(tuple(opened))


def render_print_bundle(
    *,
    paper_ids: Sequence[str],
    actor_teacher_id: str,
    auth: Authorizer,
    store: PracticeStore,
    items: PracticeItems,
    renderer: PageRenderer,
    logger: Logger,
    request_id: str,
) -> Ok[bytes] | Err:
    """Draw the papers in order into one PDF. Store nothing."""
    started = time.perf_counter()
    auth = GrantReuse(auth)
    ids = _distinct(paper_ids, "paper_id", "卷数量必须在 1 到 100 之间")
    if isinstance(ids, Err):
        return _refuse(logger, request_id, started, ids)
    layout_started = time.perf_counter()
    faces: list[PaperPage] = []
    for paper_id in ids:
        loaded = store.get_paper(paper_id)
        if loaded is None:
            return _refuse(logger, request_id, started, Err("not_found", "the paper does not exist"))
        if not auth.allow(actor_teacher_id, loaded.student_id, loaded.subject_id):
            return _refuse(
                logger,
                request_id,
                started,
                Err("unauthorized", "this teacher cannot issue for that student and subject"),
            )
        if loaded.status == "待渲染":
            return _refuse(logger, request_id, started, Err("not_printable", "this paper is not printable yet"))
        try:
            resolved = _resolve_items(paper_id, store, items)
        except PaperEmpty:
            return _refuse(logger, request_id, started, Err("not_printable", "this paper is not printable yet"))
        faces.extend(page_faces(loaded, resolved))
    emit(
        logger,
        level="INFO",
        event="print_bundle_layout",
        request_id=request_id,
        module="practice.issue",
        outcome=str(len(faces)),
        started=layout_started,
    )
    draw_started = time.perf_counter()
    drawn = renderer.render_document(tuple(faces))
    if isinstance(drawn, Err):
        return _refuse(logger, request_id, started, drawn)
    emit(
        logger,
        level="INFO",
        event="print_bundle_draw",
        request_id=request_id,
        module="practice.issue",
        outcome=str(len(faces)),
        started=draw_started,
    )
    return Ok(drawn)


def _open_one(
    *,
    teacher_id: str,
    student_id: str,
    subject_id: str,
    review_version_id: str,
    question_version_ids: tuple[str, ...],
    qr_printed: bool,
    printed_external_id: str,
    template_id: str | None,
    approvals: ApprovalPort,
    auth: Authorizer,
    store: PracticeStore,
    items: PracticeItems,
    writer: ComposedPaperStore,
    files: FileStore,
    renderer: PageRenderer,
    logger: Logger,
    request_id: str,
    attempt_text: str,
    publications: Publications,
    bind_attempt: bool,
    layouts: object | None,
    templates: object | None,
    face: dict[str, str] | None = None,
) -> Ok[OpenedPaper] | Err:
    if len(question_version_ids) >= 2:
        return open_multi_paper(
            teacher_id=teacher_id,
            student_id=student_id,
            subject_id=subject_id,
            review_version_id=review_version_id,
            question_version_ids=question_version_ids,
            qr_printed=qr_printed,
            printed_external_id=printed_external_id,
            approvals=approvals,
            auth=auth,
            store=store,
            items=items,
            writer=writer,
            files=files,
            renderer=renderer,
            logger=logger,
            request_id=request_id,
            attempt_text=attempt_text,
            publications=publications,
            slots_per_page=1,
            layout_kind="flow",
            bind_attempt=bind_attempt,
            layouts=layouts,
            template_id=template_id,
            templates=templates,
            **face_kwargs(face),
        )
    painted = face_kwargs(face)
    return open_paper(
        IssuePaperCommand(
            teacher_id=teacher_id,
            student_id=student_id,
            subject_id=subject_id,
            question_version_id=question_version_ids[0],
            review_version_id=review_version_id,
            qr_printed=qr_printed,
            printed_external_id=printed_external_id,
            slots_per_page=1,
            layout_kind="flow",
            paper_title=painted["paper_title"],
            batch_id=painted["batch_id"],
            grade_snapshot=painted["grade_snapshot"],
            term_key=painted["term_key"],
            class_name_snapshot=painted["class_name_snapshot"],
            heading=painted["heading"],
        ),
        approvals,
        auth,
        store,
        files,
        renderer,
        logger,
        request_id,
        actor_teacher_id=teacher_id,
        attempt_text=attempt_text,
        publications=publications,
        items=items,
        bind_attempt=bind_attempt,
        layouts=layouts,
        template_id=template_id,
        templates=templates,
    )


def _questions_ready(
    versions: tuple[str, ...],
    subject_id: str,
    approvals: ApprovalPort,
    publications: Publications,
    logger: Logger,
    request_id: str,
) -> Err | None:
    started = time.perf_counter()
    for version_id in versions:
        snapshot = approvals.read_snapshot(version_id)
        ready = issuable_snapshot(snapshot)
        if isinstance(ready, Err):
            return _refuse(logger, request_id, started, ready)
        if ready.subject_id != subject_id:
            return _refuse(
                logger,
                request_id,
                started,
                Err("subject_mismatch", "the requested subject does not match the catalog record"),
            )
        if not ready.item_order:
            return _refuse(logger, request_id, started, Err("not_frozen", "the paper has no item order"))
        if publications.active_of(ready.question_version_id, ready.answer_version_id) is None:
            return _refuse(
                logger,
                request_id,
                started,
                Err(
                    "no_active_publication",
                    "the question version and the answer version have no active publication",
                ),
            )
    return None


def _unique_versions(values: Sequence[str]) -> tuple[str, ...] | Err:
    cleaned = [str(raw).strip() for raw in values]
    if any(not value for value in cleaned):
        return Err("validation_failed", "question_version_id 不能为空")
    if not cleaned or len(cleaned) > 50:
        return Err("validation_failed", "每位学生的题数必须在 1 到 50 之间")
    if len(cleaned) != len(set(cleaned)):
        return Err("validation_failed", "同一学生卷内题目重复")
    return tuple(cleaned)


def _versions(values: Sequence[str]) -> tuple[str, ...] | Err:
    cleaned = [str(raw).strip() for raw in values]
    if any(not value for value in cleaned):
        return Err("validation_failed", "question_version_id 不能为空")
    if not cleaned:
        return Err("validation_failed", "至少选择一道题")
    return tuple(cleaned)


def _distinct(values: Sequence[str], label: str, count_message: str) -> tuple[str, ...] | Err:
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in values:
        value = str(raw).strip()
        if not value:
            return Err("validation_failed", label + " 不能为空")
        if value in seen:
            return Err("validation_failed", label + " 重复")
        seen.add(value)
        cleaned.append(value)
    if not cleaned or len(cleaned) > 100:
        return Err("validation_failed", count_message)
    return tuple(cleaned)


def _refuse(logger: Logger, request_id: str, started: float, err: Err) -> Err:
    emit(
        logger,
        level="WARN",
        event="use_case_refused",
        request_id=request_id,
        module="practice.issue",
        outcome=err.code,
        started=started,
    )
    return err
