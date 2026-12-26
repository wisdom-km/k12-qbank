"""Save and read one intake page. The browser's paper id is checked again here."""

from __future__ import annotations

import hashlib
import json
import os
import time
import uuid
from collections.abc import Sequence
from datetime import datetime, timezone

from backend.kernel.logger import Logger
from backend.kernel.result import Err, Ok, StoreFault
from backend.kernel.use_log import emit
from backend.practice.domain.intake_image import content_type_of, image_kind, strip_jpeg_capture
from backend.practice.domain.intake_page import IntakePage, paper_page_count
from backend.practice.domain.item import PracticeItem, recheck_targets
from backend.practice.domain.paper import Paper
from backend.practice.domain.qr_code import parse_qr_payload

_MODULE = "practice.intake"
_KINDS = {"image/jpeg": "jpeg", "image/png": "png"}
_LOCATED = {"qr", "manual"}


def intake_max_bytes() -> int:
    """K12_INTAKE_MAX_BYTES, or 10 MiB when the value is missing or not a positive integer."""
    raw = os.environ.get("K12_INTAKE_MAX_BYTES", "").strip()
    if not raw:
        return 10 * 1024 * 1024
    try:
        value = int(raw)
    except ValueError:
        return 10 * 1024 * 1024
    if value < 1:
        return 10 * 1024 * 1024
    return value


def pages_of(paper: Paper, items: Sequence[PracticeItem]) -> int:
    return paper_page_count(
        paper.layout_kind,
        paper.slots_per_page,
        tuple(item.page_no for item in items),
    )


def upload_intake(
    *,
    paper_id: str,
    page_no: int,
    body: bytes,
    content_type: str,
    located_by: str,
    qr_text: str,
    replace: bool,
    actor_id: str,
    actor_role: str,
    practice: object,
    auth: object,
    items: object,
    files: object,
    intake: object,
    logger: Logger,
    request_id: str,
    decisions: object | None = None,
) -> Ok[dict[str, object]] | Err:
    started = time.perf_counter()
    if located_by not in _LOCATED:
        return _refuse(logger, request_id, started, "validation_failed", "validation_failed")
    kind = _KINDS.get(content_type)
    if kind is None:
        return _refuse(logger, request_id, started, "not_image", "not_image")
    if len(body) > intake_max_bytes():
        return _refuse(logger, request_id, started, "too_large", "too_large")
    if actor_role not in {"admin", "teacher"}:
        return _refuse(logger, request_id, started, "permission_denied", "permission_denied")
    paper = practice.get_paper(paper_id)  # type: ignore[attr-defined]
    if paper is None:
        return _refuse(logger, request_id, started, "paper_not_found", "paper_not_found")
    if not _allows(auth, actor_role, actor_id, paper):
        return _refuse(logger, request_id, started, "permission_denied", "permission_denied")
    count = pages_of(paper, items.items_of(paper_id))  # type: ignore[attr-defined]
    if page_no < 1 or page_no > count:
        return _refuse(logger, request_id, started, "page_out_of_range", "page_out_of_range")
    if located_by == "qr":
        parsed = parse_qr_payload(qr_text)
        if parsed is None or parsed != (paper_id, page_no):
            return _refuse(logger, request_id, started, "qr_mismatch", "qr_mismatch")
    seen = image_kind(body)
    if seen != kind:
        return _refuse(logger, request_id, started, "not_image", "not_image")
    stored = strip_jpeg_capture(body) if seen == "jpeg" else body
    if image_kind(stored) != seen or len(stored) > intake_max_bytes():
        return _refuse(logger, request_id, started, "not_image", "not_image")
    digest = hashlib.sha256(stored).hexdigest()
    file_id = "file-" + digest[:16]
    purpose = intake.file_purpose(file_id)  # type: ignore[attr-defined]
    if purpose not in {None, "intake"}:
        return _refuse(logger, request_id, started, "file_purpose_conflict", "file_purpose_conflict")
    current = intake.current(paper_id, page_no)  # type: ignore[attr-defined]
    if current is not None and current.checksum == digest and not current.archived_at:
        return Ok(_duplicate_body(current))
    if current is not None and not replace:
        return _refuse(logger, request_id, started, "page_already_received", "page_already_received")
    matches = tuple(intake.find_active_by_checksum(digest))  # type: ignore[attr-defined]
    if _elsewhere(matches, paper_id, page_no):
        return _refuse_ownership(
            logger,
            request_id,
            started,
            _conflict_scope(practice, paper, matches, paper_id, page_no),
        )
    files.store_bytes(file_id, stored)  # type: ignore[attr-defined]
    row = IntakePage(
        intake_id="intake-" + uuid.uuid4().hex,
        paper_id=paper_id,
        page_no=page_no,
        file_id=file_id,
        checksum=digest,
        uploaded_by=actor_id,
        uploaded_at=_now(),
        located_by=located_by,
    )
    try:
        held = intake.place(row, replace=replace)  # type: ignore[attr-defined]
    except StoreFault as fault:
        if fault.code == "intake_ownership_conflict":
            raced = tuple(intake.find_active_by_checksum(digest))  # type: ignore[attr-defined]
            return _refuse_ownership(
                logger,
                request_id,
                started,
                _conflict_scope(practice, paper, raced, paper_id, page_no),
            )
        return _refuse(logger, request_id, started, fault.code, fault.code)
    except Exception:
        emit(
            logger,
            level="ERROR",
            event="use_case_failed",
            request_id=request_id,
            module=_MODULE,
            outcome="store_failed",
            started=started,
        )
        return Err("store_failed", "the store failed")
    if held.intake_id != row.intake_id:
        return Ok(_duplicate_body(held))
    replaced = replace and current is not None
    flags = _empty_recheck()
    if replaced and decisions is not None:
        flags = _flag_recheck(decisions, tuple(items.items_of(paper_id)), paper_id, page_no)  # type: ignore[attr-defined]
    _audit(
        logger,
        request_id,
        started,
        "intake_uploaded",
        actor_id,
        actor_role,
        paper_id,
        page_no,
        located_by,
        replace,
    )
    return Ok(
        {
            "intake_id": row.intake_id,
            "paper_id": paper_id,
            "page_no": page_no,
            "file_id": file_id,
            "located_by": located_by,
            "replaced": replaced,
            "affected_orders": flags["affected_orders"],
            "recheck_orders": flags["recheck_orders"],
            "recheck_required": flags["recheck_required"],
        }
    )


def intake_status(
    *,
    paper_id: str,
    actor_id: str,
    actor_role: str,
    practice: object,
    auth: object,
    items: object,
    intake: object,
    logger: Logger,
    request_id: str,
) -> Ok[dict[str, object]] | Err:
    started = time.perf_counter()
    if actor_role not in {"admin", "teacher"}:
        return _refuse(logger, request_id, started, "permission_denied", "permission_denied")
    paper = practice.get_paper(paper_id)  # type: ignore[attr-defined]
    if paper is None:
        return _refuse(logger, request_id, started, "paper_not_found", "paper_not_found")
    if not _allows(auth, actor_role, actor_id, paper):
        return _refuse(logger, request_id, started, "permission_denied", "permission_denied")
    count = pages_of(paper, items.items_of(paper_id))  # type: ignore[attr-defined]
    found = {row.page_no: row for row in intake.currents(paper_id)}  # type: ignore[attr-defined]
    pages: list[dict[str, object]] = []
    for number in range(1, count + 1):
        row = found.get(number)
        pages.append(
            {
                "page_no": number,
                "received": row is not None,
                "uploaded_at": None if row is None else row.uploaded_at,
                "located_by": None if row is None else row.located_by,
                "intake_id": None if row is None else row.intake_id,
            }
        )
    return Ok({"paper_id": paper_id, "page_count": count, "pages": pages})


def read_intake_image(
    *,
    intake_id: str,
    actor_id: str,
    actor_role: str,
    practice: object,
    auth: object,
    files: object,
    intake: object,
    logger: Logger,
    request_id: str,
) -> Ok[tuple[bytes, str]] | Err:
    started = time.perf_counter()
    if actor_role not in {"admin", "teacher"}:
        return _refuse(logger, request_id, started, "permission_denied", "permission_denied")
    row = intake.get(intake_id)  # type: ignore[attr-defined]
    if row is None:
        return _refuse(logger, request_id, started, "not_found", "not_found")
    paper = practice.get_paper(row.paper_id)  # type: ignore[attr-defined]
    if paper is None or not _allows(auth, actor_role, actor_id, paper):
        return _refuse(logger, request_id, started, "permission_denied", "permission_denied")
    if row.archived_at:
        return _refuse(logger, request_id, started, "intake_archived", "收卷照片已到期归档")
    data = files.read(row.file_id)  # type: ignore[attr-defined]
    if data is None:
        return _refuse(logger, request_id, started, "file_missing", "file_missing")
    kind = image_kind(data)
    if kind is None:
        return _refuse(logger, request_id, started, "not_image", "not_image")
    _audit(
        logger,
        request_id,
        started,
        "intake_read",
        actor_id,
        actor_role,
        row.paper_id,
        row.page_no,
        row.located_by,
        False,
    )
    return Ok((data, content_type_of(kind)))


def _duplicate_body(row: IntakePage) -> dict[str, object]:
    body = {
        "intake_id": row.intake_id,
        "paper_id": row.paper_id,
        "page_no": row.page_no,
        "file_id": row.file_id,
        "uploaded_at": row.uploaded_at,
        "located_by": row.located_by,
        "duplicate": True,
    }
    body.update(_empty_recheck())
    return body


def _empty_recheck() -> dict[str, object]:
    return {"affected_orders": [], "recheck_orders": [], "recheck_required": False}


def _flag_recheck(decisions: object, rows: tuple[PracticeItem, ...], paper_id: str, page_no: int) -> dict[str, object]:
    reason, affected = recheck_targets(rows, page_no)
    marked_at = _now()

    def work(view: object) -> dict[str, object]:
        if reason:
            current_orders = tuple(row.order_no for row in view.currents(paper_id))  # type: ignore[attr-defined]
            marked = view.mark(paper_id, current_orders, reason, marked_at)  # type: ignore[attr-defined]
            return {
                "affected_orders": list(current_orders),
                "recheck_orders": list(marked),
                "recheck_required": bool(marked),
            }
        marked = view.mark(paper_id, affected, "photo_replaced", marked_at)  # type: ignore[attr-defined]
        return {
            "affected_orders": list(affected),
            "recheck_orders": list(marked),
            "recheck_required": bool(marked),
        }

    return decisions.locked_paper(paper_id, work)  # type: ignore[attr-defined, no-any-return]


def _elsewhere(matches: tuple[IntakePage, ...], paper_id: str, page_no: int) -> bool:
    return any((row.paper_id, row.page_no) != (paper_id, page_no) for row in matches)


def _conflict_scope(
    practice: object,
    paper: Paper,
    matches: tuple[IntakePage, ...],
    paper_id: str,
    page_no: int,
) -> str:
    saw_other_paper = False
    for row in matches:
        if (row.paper_id, row.page_no) == (paper_id, page_no):
            continue
        if row.paper_id == paper_id:
            continue
        other = practice.get_paper(row.paper_id)  # type: ignore[attr-defined]
        other_student = "" if other is None else str(getattr(other, "student_id", "") or "")
        if other_student != paper.student_id:
            return "other_student"
        saw_other_paper = True
    if saw_other_paper:
        return "other_paper"
    return "other_page"


def _refuse_ownership(logger: Logger, request_id: str, started: float, scope: str) -> Err:
    detail = json.dumps({"conflict_scope": scope}, ensure_ascii=True, separators=(",", ":"))
    emit(
        logger,
        level="WARN",
        event="intake_ownership_conflict",
        request_id=request_id,
        module=_MODULE,
        outcome="intake_ownership_conflict",
        started=started,
        detail=detail,
    )
    return Err("intake_ownership_conflict", "这张照片已归属其他试卷或页面，请核对归属后再处理")


def _allows(auth: object, actor_role: str, actor_id: str, paper: Paper) -> bool:
    """Having issued the paper is not enough. A revoked grant closes the photos too."""
    if actor_role == "admin":
        return True
    if actor_role != "teacher" or paper.teacher_id != actor_id:
        return False
    return bool(auth.allow(actor_id, paper.student_id, paper.subject_id))  # type: ignore[attr-defined]


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _audit(
    logger: Logger,
    request_id: str,
    started: float,
    event: str,
    actor_id: str,
    actor_role: str,
    paper_id: str,
    page_no: int,
    located_by: str,
    replaced: bool,
) -> None:
    detail = json.dumps(
        {
            "paper_id": paper_id,
            "page_no": page_no,
            "located_by": located_by,
            "replaced": replaced,
        },
        ensure_ascii=True,
        separators=(",", ":"),
    )
    emit(
        logger,
        level="INFO",
        event=event,
        request_id=request_id,
        module=_MODULE,
        outcome="ok",
        started=started,
        actor_user_id=actor_id,
        target_kind="paper",
        target_id=paper_id,
        audit=True,
        detail=detail,
        action=event,
        actor_role=actor_role,
    )


def _refuse(logger: Logger, request_id: str, started: float, code: str, message: str) -> Err:
    emit(
        logger,
        level="WARN",
        event="use_case_refused",
        request_id=request_id,
        module=_MODULE,
        outcome=code,
        started=started,
    )
    return Err(code, message)
