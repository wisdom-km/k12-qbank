"""Draw a flow PDF before a paper exists. Stores nothing."""

from __future__ import annotations

import time
from collections.abc import Sequence

from backend.catalog.api import ApprovalPort, resolved_space
from backend.kernel.logger import Logger
from backend.kernel.result import Err
from backend.kernel.use_log import emit
from backend.practice.application.issue_flow import place_flow
from backend.practice.application.layout_templates import effective_layout
from backend.practice.application.ports import PageRenderer
from backend.practice.application.render_paper import page_faces
from backend.practice.domain.item import PracticeItem
from backend.practice.application.layout_commands import build_override
from backend.practice.domain.layout_override import QuestionLayoutOverride, validate_override
from backend.practice.domain.layout_template import validate_template
from backend.practice.domain.paper import Paper

_MODULE = "practice.layout_preview"
_MAX = 30
_PREVIEW_ID = "preview"
_PRINTED = "preview-0001"


def preview_layout(
    question_version_ids: Sequence[str],
    draft_overrides: dict[str, dict[str, object]],
    *,
    approvals: ApprovalPort,
    layouts: object,
    renderer: PageRenderer,
    logger: Logger,
    request_id: str,
    template_id: str | None = None,
    draft_params: dict[str, object] | None = None,
    templates: object | None = None,
) -> bytes | Err:
    """Place and draw. Drafts replace saved overrides and are not written."""
    started = time.perf_counter()
    ids = [item.strip() for item in question_version_ids]
    if not ids or len(ids) > _MAX or any(not item for item in ids) or len(ids) != len(set(ids)):
        return _refuse(logger, request_id, started, "validation_failed", "question_version_ids must be 1 to 30 distinct ids")
    loaded = _preview_params(template_id, draft_params, templates, logger, request_id, started)
    if isinstance(loaded, Err):
        return loaded
    snapshots = []
    items: list[PracticeItem] = []
    overrides: dict[str, QuestionLayoutOverride] = {}
    stored = layouts.get_many(ids)  # type: ignore[attr-defined]
    for order_no, version_id in enumerate(ids, start=1):
        snapshot = approvals.read_snapshot(version_id)
        if snapshot is None:
            return _refuse(logger, request_id, started, "not_found", "the question version does not exist")
        override = _picked(version_id, draft_overrides, stored)
        if override is not None:
            base, _default = resolved_space(snapshot.answer_space, snapshot.type)
            blocked = validate_override(override, loaded, effective_space=base)
            if blocked is not None:
                return _refuse(logger, request_id, started, blocked.code, blocked.message)
            overrides[version_id] = override
        snapshots.append(snapshot)
        items.append(
            PracticeItem(
                paper_id=_PREVIEW_ID,
                order_no=order_no,
                question_version_id=version_id,
                answer_version_id=snapshot.answer_version_id,
                stem_text=snapshot.stem,
                answer_text="",
                option_text="\n".join(snapshot.options),
                stem_parts=snapshot.stem_parts,
                option_parts=snapshot.option_parts,
            )
        )
    flowed = place_flow(tuple(items), tuple(snapshots), overrides, loaded)
    if isinstance(flowed, Err):
        return _refuse(logger, request_id, started, flowed.code, flowed.message)
    placed, layout_params = flowed
    first = snapshots[0]
    show_sample = draft_params is not None or bool((template_id or "").strip())
    paper = Paper(
        paper_id=_PREVIEW_ID,
        teacher_id=_PREVIEW_ID,
        student_id=_PREVIEW_ID,
        subject_id=first.subject_id or _PREVIEW_ID,
        question_version_id=first.question_version_id,
        answer_version_id=first.answer_version_id,
        asset_ids=(),
        layout_template_id="",
        review_version_id=_PREVIEW_ID,
        file_id=None,
        status="待渲染",
        item_order=tuple(ids),
        qr_printed=show_sample,
        printed_external_id="preview" if show_sample else _PRINTED,
        slots_per_page=1,
        layout_kind="flow",
        layout_params=layout_params,
    )
    faces = page_faces(paper, placed)
    draw_document = getattr(renderer, "render_document", None)
    if draw_document is None:
        if len(faces) != 1:
            return _refuse(logger, request_id, started, "not_rendered", "this renderer cannot draw multiple pages")
        drawn = renderer.render(faces[0])
    else:
        drawn = draw_document(faces)
    if isinstance(drawn, Err):
        return _refuse(logger, request_id, started, drawn.code, drawn.message)
    return drawn


def _preview_params(
    template_id: str | None,
    draft_params: dict[str, object] | None,
    templates: object | None,
    logger: Logger,
    request_id: str,
    started: float,
) -> object:
    if draft_params is not None:
        checked = validate_template("预览", draft_params)
        if isinstance(checked, Err):
            return _refuse(logger, request_id, started, checked.code, checked.message)
        return checked.value
    resolved = effective_layout(template_id, templates)
    if isinstance(resolved, Err):
        return _refuse(logger, request_id, started, resolved.code, resolved.message)
    return resolved.value


def _picked(
    version_id: str,
    draft_overrides: dict[str, dict[str, object]],
    stored: dict[str, QuestionLayoutOverride],
) -> QuestionLayoutOverride | None:
    if version_id not in draft_overrides:
        return stored.get(version_id)
    raw = draft_overrides[version_id]
    return build_override(
        version_id,
        answer_space=None if raw.get("answer_space") is None else str(raw.get("answer_space")),
        option_cols=None if raw.get("option_cols") is None else str(raw.get("option_cols")),
        blank_widths=raw.get("blank_widths"),  # type: ignore[arg-type]
        box_height=None if raw.get("box_height") is None else raw.get("box_height"),  # type: ignore[arg-type]
        answer_style=None if raw.get("answer_style") is None else str(raw.get("answer_style")),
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
