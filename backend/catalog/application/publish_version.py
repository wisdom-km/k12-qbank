"""Approve and publish one question version. Refusal is Err, not an exception."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import replace

from backend.catalog.api import ApprovalPort, Publications
from backend.catalog.application.ensure_publication import ensure_publication_on_both_approved
from backend.catalog.domain.formula_parts import parse_inline_math, plain_from_parts, validate_option_parts, validate_stem_parts
from backend.catalog.domain.snapshot import ApprovalSnapshot
from backend.kernel.logger import Logger
from backend.kernel.result import Err, Ok
from backend.kernel.use_log import emit, read_store


_SAVE_ATTEMPTS = 8
_RETIRED_PUBLICATION = "publication retired, not recreated by publish_version"


class ApprovalWriter(ApprovalPort):
    def put(self, snapshot: ApprovalSnapshot) -> None:
        """Store the snapshot. A later put with the same question id replaces it."""

    def has_version_id(self, version_id: str) -> bool:
        """True when this question id is already stored. Adapters also see answer ids."""
        return self.read_snapshot(version_id) is not None

    def insert_if_absent(self, snapshot: ApprovalSnapshot) -> bool:
        """Insert a new version. Return False when the question id or answer id is taken.

        This does not replace an existing row. Adapters check and insert together.
        """
        if self.has_version_id(snapshot.question_version_id) or self.has_version_id(snapshot.answer_version_id):
            return False
        self.put(snapshot)
        return True

    def replace_if_current(self, expected: ApprovalSnapshot, updated: ApprovalSnapshot) -> bool:
        """Replace expected with updated only when the stored row is still expected."""
        if updated.question_version_id != expected.question_version_id:
            return False
        if self.read_snapshot(expected.question_version_id) != expected:
            return False
        self.put(updated)
        return True


def publish_version(
    question_version_id: str,
    approvals: ApprovalWriter,
    logger: Logger,
    request_id: str,
    *,
    publications: Publications,
) -> Ok[ApprovalSnapshot] | Err:
    """Mark the question and the answer approved. A retired version stays retired."""
    started = time.perf_counter()
    for _ in range(_SAVE_ATTEMPTS):
        loaded = read_store(
            lambda: approvals.read_snapshot(question_version_id),
            logger,
            request_id,
            "catalog.publish",
            started,
        )
        if isinstance(loaded, Err):
            return loaded
        snapshot = loaded.value
        if snapshot is None:
            return _refuse(logger, request_id, started, "not_found", "the question version does not exist")
        if snapshot.retired:
            return _refuse(logger, request_id, started, "retired", "the question version is retired")
        if snapshot.question_approved and snapshot.answer_approved:
            _ensure_publication(publications, snapshot, logger, request_id, started)
            return Ok(snapshot)
        updated = replace(snapshot, question_approved=True, answer_approved=True)
        saved = read_store(
            lambda row=updated, current=snapshot: approvals.replace_if_current(current, row),
            logger,
            request_id,
            "catalog.publish",
            started,
        )
        if isinstance(saved, Err):
            return saved
        if saved.value:
            emit(
                logger,
                level="INFO",
                event="question_published",
                request_id=request_id,
                module="catalog.publish",
                outcome=updated.question_version_id,
                started=started,
            )
            _ensure_publication(publications, updated, logger, request_id, started)
            return Ok(updated)
    return _refuse(
        logger,
        request_id,
        started,
        "version_conflict",
        "the question version changed while it was being saved",
    )


def retire_version(
    question_version_id: str,
    approvals: ApprovalWriter,
    logger: Logger,
    request_id: str,
) -> Ok[ApprovalSnapshot] | Err:
    """Mark the publication retired. Papers already stored keep their file id."""
    started = time.perf_counter()
    for _ in range(_SAVE_ATTEMPTS):
        loaded = read_store(
            lambda: approvals.read_snapshot(question_version_id),
            logger,
            request_id,
            "catalog.publish",
            started,
        )
        if isinstance(loaded, Err):
            return loaded
        snapshot = loaded.value
        if snapshot is None:
            return _refuse(logger, request_id, started, "not_found", "the question version does not exist")
        if snapshot.retired:
            return Ok(snapshot)
        updated = replace(snapshot, retired=True)
        saved = read_store(
            lambda row=updated, current=snapshot: approvals.replace_if_current(current, row),
            logger,
            request_id,
            "catalog.publish",
            started,
        )
        if isinstance(saved, Err):
            return saved
        if saved.value:
            emit(
                logger,
                level="INFO",
                event="question_published",
                request_id=request_id,
                module="catalog.retire",
                outcome=updated.question_version_id,
                started=started,
            )
            return Ok(updated)
    return _refuse(
        logger,
        request_id,
        started,
        "version_conflict",
        "the question version changed while it was being saved",
    )


def restore_version(
    question_version_id: str,
    approvals: ApprovalWriter,
    logger: Logger,
    request_id: str,
) -> Ok[ApprovalSnapshot] | Err:
    """Clear the retired flag. Papers already stored keep their file id."""
    started = time.perf_counter()
    for _ in range(_SAVE_ATTEMPTS):
        loaded = read_store(
            lambda: approvals.read_snapshot(question_version_id),
            logger,
            request_id,
            "catalog.restore",
            started,
        )
        if isinstance(loaded, Err):
            return loaded
        snapshot = loaded.value
        if snapshot is None:
            return _refuse(logger, request_id, started, "not_found", "the question version does not exist")
        if not snapshot.retired:
            return Ok(snapshot)
        updated = replace(snapshot, retired=False)
        saved = read_store(
            lambda row=updated, current=snapshot: approvals.replace_if_current(current, row),
            logger,
            request_id,
            "catalog.restore",
            started,
        )
        if isinstance(saved, Err):
            return saved
        if saved.value:
            emit(
                logger,
                level="INFO",
                event="question_published",
                request_id=request_id,
                module="catalog.restore",
                outcome=updated.question_version_id,
                started=started,
            )
            return Ok(updated)
    return _refuse(
        logger,
        request_id,
        started,
        "version_conflict",
        "the question version changed while it was being saved",
    )


def parts_for_revise(
    raw_stem: object,
    raw_options: object,
) -> Ok[tuple[tuple[tuple[str, str], ...] | None, tuple[tuple[str, tuple[tuple[str, str], ...]], ...] | None]] | Err:
    """Validate optional revise fragments. None means the caller omitted the field."""
    stem_parts: tuple[tuple[str, str], ...] | None = None
    option_parts: tuple[tuple[str, tuple[tuple[str, str], ...]], ...] | None = None
    if raw_stem is not None:
        checked = validate_stem_parts(raw_stem)
        if isinstance(checked, Err):
            return checked
        stem_parts = checked.value
    if raw_options is not None:
        checked_options = validate_option_parts(raw_options)
        if isinstance(checked_options, Err):
            return checked_options
        option_parts = checked_options.value
    return Ok((stem_parts, option_parts))


def revise_text(
    question_version_id: str,
    stem: str,
    answer_text: str,
    approvals: ApprovalWriter,
    logger: Logger,
    request_id: str,
    *,
    stem_parts: tuple[tuple[str, str], ...] | None = None,
    option_parts: tuple[tuple[str, tuple[tuple[str, str], ...]], ...] | None = None,
) -> Ok[ApprovalSnapshot] | Err:
    """Store a new unapproved version. The original version and its approval stay."""
    started = time.perf_counter()
    loaded = read_store(
        lambda: approvals.read_snapshot(question_version_id),
        logger,
        request_id,
        "catalog.revise",
        started,
    )
    if isinstance(loaded, Err):
        return loaded
    snapshot = loaded.value
    if snapshot is None:
        return _refuse(logger, request_id, started, "not_found", "the question version does not exist")
    next_stem, next_stem_parts, next_options, next_option_parts = _revised_parts(
        snapshot,
        stem,
        stem_parts,
        option_parts,
    )
    unchanged = (
        next_stem == snapshot.stem
        and answer_text == snapshot.answer_text
        and next_stem_parts == snapshot.stem_parts
        and next_option_parts == snapshot.option_parts
    )
    if unchanged:
        return Ok(snapshot)
    for _ in range(_SAVE_ATTEMPTS):
        question_id = _next_free_id(snapshot.question_version_id, approvals.has_version_id)
        answer_id = _next_free_id(snapshot.answer_version_id, approvals.has_version_id)
        if answer_id == question_id:
            answer_id = _next_free_id(answer_id, approvals.has_version_id)
        updated = replace(
            snapshot,
            question_version_id=question_id,
            answer_version_id=answer_id,
            stem=next_stem,
            answer_text=answer_text,
            question_approved=False,
            answer_approved=False,
            retired=False,
            options=next_options,
            stem_parts=next_stem_parts,
            option_parts=next_option_parts,
        )
        saved = read_store(
            lambda row=updated: approvals.insert_if_absent(row),
            logger,
            request_id,
            "catalog.revise",
            started,
        )
        if isinstance(saved, Err):
            return saved
        if saved.value:
            emit(
                logger,
                level="INFO",
                event="question_published",
                request_id=request_id,
                module="catalog.revise",
                outcome=updated.question_version_id,
                started=started,
            )
            return Ok(updated)
    return _refuse(logger, request_id, started, "version_conflict", "the new version id was taken")


def _revised_parts(
    snapshot: ApprovalSnapshot,
    stem: str,
    stem_parts: tuple[tuple[str, str], ...] | None,
    option_parts: tuple[tuple[str, tuple[tuple[str, str], ...]], ...] | None,
) -> tuple[str, tuple[tuple[str, str], ...] | None, tuple[str, ...], tuple[tuple[str, tuple[tuple[str, str], ...]], ...] | None]:
    next_stem = stem
    if stem_parts is not None:
        next_stem_parts = stem_parts
        if next_stem == "":
            next_stem = plain_from_parts(stem_parts)
    elif stem == snapshot.stem:
        next_stem_parts = snapshot.stem_parts
    else:
        next_stem_parts = parse_inline_math(stem)
    if option_parts is None:
        return next_stem, next_stem_parts, snapshot.options, snapshot.option_parts
    lines = tuple(f"{key}. {plain_from_parts(content)}".strip() for key, content in option_parts)
    return next_stem, next_stem_parts, lines, option_parts


def _next_free_id(current: str, taken: Callable[[str], bool]) -> str:
    prefix, sep, number = current.rpartition("-v")
    if sep and number.isdigit():
        nxt = int(number) + 1
        while taken(f"{prefix}-v{nxt}"):
            nxt += 1
        return f"{prefix}-v{nxt}"
    nxt = 2
    while taken(f"{current}-v{nxt}"):
        nxt += 1
    return f"{current}-v{nxt}"


def _ensure_publication(
    publications: Publications,
    snapshot: ApprovalSnapshot,
    logger: Logger,
    request_id: str,
    started: float,
) -> None:
    """subject_id comes from the approval row. A retired publication is not recreated."""
    outcome = ensure_publication_on_both_approved(
        publications,
        snapshot.question_version_id,
        snapshot.answer_version_id,
        snapshot.subject_id,
    )
    if outcome != "retired_present":
        return
    emit(
        logger,
        level="WARN",
        event="publication_not_recreated",
        request_id=request_id,
        module="catalog.publish",
        outcome=_RETIRED_PUBLICATION,
        started=started,
    )


def _refuse(logger: Logger, request_id: str, started: float, code: str, message: str) -> Err:
    emit(
        logger,
        level="WARN",
        event="use_case_refused",
        request_id=request_id,
        module="catalog.publish",
        outcome=code,
        started=started,
    )
    return Err(code, message)
