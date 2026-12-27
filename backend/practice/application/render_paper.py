"""Draw one frozen page and store its bytes. A failure leaves the paper waiting."""

from __future__ import annotations

import hashlib
import json
import time

from backend.catalog.api import ApprovalPort
from backend.kernel.logger import Logger
from backend.kernel.result import Err, Ok
from backend.kernel.use_log import emit, read_store
from backend.practice.application.ports import Authorizer, FileStore, PageRenderer, PracticeItems, PracticeStore
from backend.practice.application.resolve_items import _resolve_items
from backend.practice.domain.flow_layout import header_text
from backend.practice.domain.formula import split_draw
from backend.practice.domain.item import PracticeItem
from backend.practice.domain.page_face import PaperPage, SlotFace, formula_from_stem
from backend.practice.domain.page_layout import slot_answer_box
from backend.practice.domain.paper import Paper, mark_issued, mark_printable, recall_file


def render_paper(
    paper_id: str,
    approvals: ApprovalPort,
    auth: Authorizer,
    store: PracticeStore,
    files: FileStore,
    renderer: PageRenderer,
    logger: Logger,
    request_id: str,
    *,
    actor_teacher_id: str,
    items: PracticeItems | None = None,
) -> Ok[Paper] | Err:
    started = time.perf_counter()
    loaded = _load_allowed(paper_id, auth, store, logger, request_id, started, actor_teacher_id)
    if isinstance(loaded, Err):
        return loaded
    paper = loaded.value
    if paper.status != "待渲染":
        return _refuse(logger, request_id, started, "not_rendering", "only a paper waiting for render can become printable")
    # The stem and formula were copied at issue. A later bank edit must not change this page.
    resolved = _resolve_items(paper.paper_id, store, items)
    faces = page_faces(paper, resolved)
    if len(faces) == 1:
        drawn = renderer.render(faces[0])
    else:
        draw_document = getattr(renderer, "render_document", None)
        if draw_document is None:
            return _refuse(logger, request_id, started, "not_rendered", "this renderer cannot draw multiple pages")
        drawn = draw_document(faces)
    if isinstance(drawn, Err):
        emit(
            logger,
            level="WARN",
            event="use_case_refused",
            request_id=request_id,
            module="practice.render",
            outcome=drawn.code,
            started=started,
        )
        return drawn
    stored = read_store(
        lambda: files.add(drawn),
        logger,
        request_id,
        "practice.render",
        started,
    )
    if isinstance(stored, Err):
        return stored
    file_id, checksum = stored.value
    printable = mark_printable(paper, file_id=file_id, checksum=checksum)
    if isinstance(printable, Err):
        return _refuse(logger, request_id, started, printable.code, printable.message)
    saved = read_store(
        lambda: store.replace_paper(printable),
        logger,
        request_id,
        "practice.render",
        started,
    )
    if isinstance(saved, Err):
        return saved
    emit(
        logger,
        level="INFO",
        event="page_stored",
        request_id=request_id,
        module="practice.render",
        outcome=file_id,
        started=started,
    )
    return Ok(printable)


def hand_out_paper(
    paper_id: str,
    approvals: ApprovalPort,
    auth: Authorizer,
    store: PracticeStore,
    logger: Logger,
    request_id: str,
    *,
    actor_teacher_id: str,
    items: PracticeItems | None = None,
) -> Ok[Paper] | Err:
    """Hand-out reads retirement again. A retired publication does not change the file id."""
    started = time.perf_counter()
    loaded = _load_allowed(paper_id, auth, store, logger, request_id, started, actor_teacher_id)
    if isinstance(loaded, Err):
        return loaded
    paper = loaded.value
    resolved = _resolve_items(paper.paper_id, store, items)
    version_id = resolved[0].question_version_id
    snapshot = read_store(
        lambda: approvals.read_snapshot(version_id),
        logger,
        request_id,
        "practice.handout",
        started,
    )
    if isinstance(snapshot, Err):
        return snapshot
    if snapshot.value is None:
        return _refuse(logger, request_id, started, "not_found", "the question version does not exist")
    issued = mark_issued(paper, publication_retired=snapshot.value.retired)
    if isinstance(issued, Err):
        return _refuse(logger, request_id, started, issued.code, issued.message)
    saved = read_store(
        lambda: store.replace_paper(issued),
        logger,
        request_id,
        "practice.handout",
        started,
    )
    if isinstance(saved, Err):
        return saved
    emit(
        logger,
        level="INFO",
        event="adapter_completed",
        request_id=request_id,
        module="practice.handout",
        outcome=issued.paper_id,
        started=started,
    )
    return Ok(issued)


def read_file(
    file_id: str,
    auth: Authorizer,
    store: PracticeStore,
    files: FileStore,
    logger: Logger,
    request_id: str,
    *,
    actor_teacher_id: str,
) -> Ok[bytes] | Err:
    """Return the bytes stored for this file id. A changed checksum keeps the old id."""
    started = time.perf_counter()
    loaded = read_store(
        lambda: store.find_paper_by_file(file_id),
        logger,
        request_id,
        "practice.file",
        started,
    )
    if isinstance(loaded, Err):
        return loaded
    paper = loaded.value
    if paper is None:
        return _refuse(logger, request_id, started, "not_rendered", "this paper has no stored file")
    if paper.teacher_id != actor_teacher_id or not auth.allow(
        actor_teacher_id, paper.student_id, paper.subject_id
    ):
        return _refuse(logger, request_id, started, "unauthorized", "this teacher cannot read that file")
    data = read_store(
        lambda: files.read(file_id),
        logger,
        request_id,
        "practice.file",
        started,
    )
    if isinstance(data, Err):
        return data
    if data.value is None or paper.file_checksum is None:
        return _refuse(logger, request_id, started, "not_rendered", "this paper has no stored file")
    digest = hashlib.sha256(data.value).hexdigest()
    blocked = recall_file(paper, file_id=file_id, checksum=digest)
    if blocked is not None:
        return _refuse(logger, request_id, started, blocked.code, blocked.message)
    return Ok(data.value)


def page_faces(paper: Paper, items: tuple[PracticeItem, ...]) -> tuple[PaperPage, ...]:
    """slots_per_page 1 keeps one legacy page per item. 4 groups by page_no.

    A flow paper draws the lines and boxes stored at issue time.
    """
    if paper.layout_kind == "flow":
        return _flow_faces(paper, items)
    if paper.slots_per_page <= 1:
        count = len(items)
        return tuple(_face(paper, item, count) for item in items)
    grouped: dict[int, list[PracticeItem]] = {}
    for item in items:
        grouped.setdefault(max(item.page_no, 1), []).append(item)
    count = max(grouped) if grouped else 1
    faces: list[PaperPage] = []
    for page_no in sorted(grouped):
        group = grouped[page_no]
        slots = tuple(_slot(paper.slots_per_page, item) for item in group)
        runs, rules = _page_draw(group)
        first = group[0]
        faces.append(
            PaperPage(
                question_version_id=first.question_version_id,
                answer_version_id=first.answer_version_id,
                formula="",
                student_id=paper.student_id,
                page_number=page_no,
                item_order=paper.item_order,
                asset_ids=paper.asset_ids,
                layout_template_id=paper.layout_template_id,
                paper_id=paper.paper_id,
                page_count=count,
                printed_external_id=paper.printed_external_id,
                qr_printed=paper.qr_printed,
                stem=first.stem_text,
                slots=slots,
                extra_runs=runs,
                draw_rules=rules,
            )
        )
    return tuple(faces)


def _flow_faces(paper: Paper, items: tuple[PracticeItem, ...]) -> tuple[PaperPage, ...]:
    chrome = json.loads(paper.layout_params) if paper.layout_params else {}
    header = chrome.get("header") or {}
    body_size = float(chrome.get("body_font_size") or 12)
    header_size = float(header.get("font_size") or body_size)
    header_x = float(header.get("x") or 48)
    header_y = float(header.get("y") or 800)
    marks = tuple(tuple(float(part) for part in mark) for mark in chrome.get("marks") or ())
    qr_raw = chrome.get("qr") or {}
    qr = None
    if paper.qr_printed and qr_raw:
        qr = (float(qr_raw["x"]), float(qr_raw["y"]), float(qr_raw["module"]))
    grouped: dict[int, list[PracticeItem]] = {}
    for item in items:
        grouped.setdefault(max(item.page_no, 1), []).append(item)
    count = max(grouped) if grouped else 1
    faces: list[PaperPage] = []
    for page_no in sorted(grouped):
        group = grouped[page_no]
        lines: list[tuple[str, float, float, float]] = [
            (header_text(paper.printed_external_id, page_no, count), header_x, header_y, header_size)
        ]
        if page_no == 1:
            lines.extend((str(text), float(x), float(y), float(size)) for text, x, y, size in chrome.get("heading") or ())
        boxes: list[tuple[float, float, float, float]] = []
        rules: list[tuple[float, float, float, float]] = []
        for item in group:
            glyphs: tuple[tuple[object, ...], ...] = ()
            if item.formula_draw is not None:
                glyphs, item_rules = split_draw(item.formula_draw)
                rules.extend(item_rules)
            if glyphs:
                lines.extend(glyphs)
            else:
                for text, x, y in item.placed_lines:
                    lines.append((text, x, y, body_size))
            for box in item.boxes:
                if box.kind in {"letter_inline", "blank_inline"}:
                    continue
                boxes.append((box.x, box.y, box.w, box.h))
        first = group[0]
        faces.append(
            PaperPage(
                question_version_id=first.question_version_id,
                answer_version_id=first.answer_version_id,
                formula="",
                student_id=paper.student_id,
                page_number=page_no,
                item_order=paper.item_order,
                asset_ids=paper.asset_ids,
                layout_template_id=paper.layout_template_id,
                paper_id=paper.paper_id,
                page_count=count,
                printed_external_id=paper.printed_external_id,
                qr_printed=paper.qr_printed,
                stem=first.stem_text,
                flow=True,
                flow_lines=tuple(lines),
                flow_boxes=tuple(boxes),
                flow_marks=tuple(marks),  # type: ignore[arg-type]
                flow_qr=qr,
                draw_rules=tuple(rules),
            )
        )
    return tuple(faces)


def _slot(slots_per_page: int, item: PracticeItem) -> SlotFace:
    options = tuple(line for line in item.option_text.split("\n") if line)
    drawn = item.formula_draw is not None
    return SlotFace(
        order_no=item.order_no,
        slot_no=item.slot_no,
        slot_span=item.slot_span,
        stem="" if drawn else item.stem_text,
        options=() if drawn else options,
        answer_box=slot_answer_box(slots_per_page, item.slot_no, item.slot_span),
        drawn=drawn,
    )


def _face(paper: Paper, item: PracticeItem, count: int) -> PaperPage:
    formula = formula_from_stem(item.stem_text) if item.stem_text else paper.formula
    runs: tuple[tuple[object, ...], ...] = ()
    rules: tuple[tuple[float, float, float, float], ...] = ()
    if item.formula_draw is not None:
        runs, rules = split_draw(item.formula_draw)
        formula = ""
    return PaperPage(
        question_version_id=item.question_version_id,
        answer_version_id=item.answer_version_id,
        formula=formula,
        student_id=paper.student_id,
        page_number=item.order_no,
        item_order=paper.item_order,
        asset_ids=paper.asset_ids,
        layout_template_id=paper.layout_template_id,
        paper_id=paper.paper_id,
        page_count=count,
        printed_external_id=paper.printed_external_id,
        qr_printed=paper.qr_printed,
        stem=item.stem_text,
        extra_runs=runs,
        draw_rules=rules,
    )


def _page_draw(
    items: list[PracticeItem],
) -> tuple[tuple[tuple[object, ...], ...], tuple[tuple[float, float, float, float], ...]]:
    runs: list[tuple[object, ...]] = []
    rules: list[tuple[float, float, float, float]] = []
    for item in items:
        if item.formula_draw is None:
            continue
        glyphs, item_rules = split_draw(item.formula_draw)
        runs.extend(glyphs)
        rules.extend(item_rules)
    return tuple(runs), tuple(rules)


def _load_allowed(
    paper_id: str,
    auth: Authorizer,
    store: PracticeStore,
    logger: Logger,
    request_id: str,
    started: float,
    actor_teacher_id: str,
) -> Ok[Paper] | Err:
    loaded = read_store(
        lambda: store.get_paper(paper_id),
        logger,
        request_id,
        "practice.render",
        started,
    )
    if isinstance(loaded, Err):
        return loaded
    paper = loaded.value
    if paper is None:
        return _refuse(logger, request_id, started, "not_found", "the paper does not exist")
    if paper.teacher_id != actor_teacher_id or not auth.allow(
        actor_teacher_id, paper.student_id, paper.subject_id
    ):
        return _refuse(logger, request_id, started, "unauthorized", "this teacher cannot handle that paper")
    return Ok(paper)


def _refuse(logger: Logger, request_id: str, started: float, code: str, message: str) -> Err:
    emit(
        logger,
        level="WARN",
        event="use_case_refused",
        request_id=request_id,
        module="practice.render",
        outcome=code,
        started=started,
    )
    return Err(code, message)
