"""Save a teacher conclusion. A suggestion stays a suggestion until this runs."""

from __future__ import annotations

import json
import time
import uuid
from collections.abc import Callable
from datetime import datetime, timezone
from typing import TypeVar

T = TypeVar("T")

from backend.catalog.api import ApprovalPort
from backend.kernel.logger import Logger
from backend.kernel.result import Err, Ok
from backend.kernel.use_log import emit, read_store
from backend.practice.application.mistake_sync import Fold, already_folded, audit_folds, fold_decision
from backend.practice.application.paper_access import may_open_paper
from backend.practice.application.ports import Authorizer, PracticeItems, PracticeStore
from backend.practice.domain.box_norm import normalized_boxes
from backend.practice.domain.decision import (
    PlannedDecision,
    SuggestionFact,
    TeacherDecision,
    confident_local,
    judge_commit,
    needs_review,
    plan_decision,
)
from backend.practice.domain.intake_page import paper_page_count
from backend.practice.domain.item import PracticeItem, dependent_pages
from backend.practice.domain.mistake import WRONG

_MODULE = "practice.decide"
_ROLES = frozenset({"admin", "teacher"})


def review_paper(
    *,
    paper_id: str,
    actor_id: str,
    actor_role: str,
    store: PracticeStore,
    auth: Authorizer,
    items: PracticeItems,
    approvals: ApprovalPort,
    decisions: object,
    facts: dict[str, object],
    logger: Logger,
    request_id: str,
) -> Ok[dict[str, object]] | Err:
    started = time.perf_counter()
    allowed = _paper(store, auth, paper_id, actor_id, actor_role, logger, request_id, started)
    if isinstance(allowed, Err):
        return allowed
    threshold = _threshold()
    paper_items = tuple(sorted(items.items_of(paper_id), key=lambda row: row.order_no))
    by_suggestion = {_fact(row) for row in _rows(facts, "suggestions")}
    suggestions = {fact.order_no: fact for fact in by_suggestion}
    stale = set(_numbers(facts, "stale_orders"))
    received = set(_numbers(facts, "received_pages"))
    page_intakes = _page_intakes(facts)
    current = {row.order_no: row for row in decisions.currents(paper_id)}  # type: ignore[attr-defined]
    body_items: list[dict[str, object]] = []
    recheck_orders: list[int] = []
    confirmed = 0
    correct = 0
    for item in paper_items:
        snapshot = approvals.read_snapshot(item.question_version_id)
        fact = suggestions.get(item.order_no)
        decision = current.get(item.order_no)
        intake_id = page_intakes.get(item.page_no, "")
        needs = bool(decision is not None and decision.needs_recheck)
        if needs:
            recheck_orders.append(item.order_no)
        counted = decision is not None and not needs and _item_has_photo(item, page_intakes)
        if counted:
            confirmed += 1
            if decision is not None and decision.verdict == "correct":
                correct += 1
        body_items.append(
            {
                "order_no": item.order_no,
                "question_type": "" if snapshot is None else str(getattr(snapshot, "type", "") or ""),
                "stem": item.stem_text,
                "standard_answer": item.answer_text,
                "page_no": item.page_no,
                "intake_status": "received" if item.page_no in received else "missing",
                "stale": fact is None and item.order_no in stale,
                "needs_recheck": needs,
                "recheck_reason": "" if decision is None else decision.recheck_reason,
                "current_intake_id": intake_id,
                "suggestion": None if fact is None else _suggestion_body(fact, threshold),
                "decision": None if decision is None else _decision_body(decision),
                "boxes": normalized_boxes(item),
            }
        )
    total = len(body_items)
    page_count = paper_page_count(
        str(getattr(allowed.value, "layout_kind", "slots") or "slots"),
        int(getattr(allowed.value, "slots_per_page", 1) or 1),
        tuple(item.page_no for item in paper_items),
    )
    pages_ready = all(page_intakes.get(number) for number in range(1, page_count + 1))
    every_settled = total > 0 and confirmed == total and not recheck_orders
    preview = _adopt_preview(paper_items, suggestions, current, page_intakes, threshold)
    return Ok(
        {
            "paper_id": paper_id,
            "threshold": threshold,
            "confirmed": confirmed,
            "total": total,
            "correct": correct,
            "done": bool(every_settled and pages_ready),
            "recheck_count": len(recheck_orders),
            "recheck_orders": recheck_orders,
            "adopt_preview": {"expected_threshold": threshold, "items": preview},
            "mismatch_pages": _numbers(facts, "mismatch_pages"),
            "items": body_items,
        }
    )


def save_decision(
    *,
    paper_id: str,
    order_no: int,
    action: str,
    verdict: str,
    corrected_transcription: str,
    comment: str,
    actor_id: str,
    actor_role: str,
    store: PracticeStore,
    auth: Authorizer,
    items: PracticeItems,
    decisions: object,
    facts: dict[str, object],
    logger: Logger,
    request_id: str,
    new_id: Callable[[], str] | None = None,
    expected_decision_id: str | None = None,
    operation_key: str = "",
    expected_intake_id: str = "",
    intake: object | None = None,
    mistakes: object | None = None,
) -> Ok[dict[str, object]] | Err:
    started = time.perf_counter()
    allowed = _paper(store, auth, paper_id, actor_id, actor_role, logger, request_id, started)
    if isinstance(allowed, Err):
        return allowed
    paper = allowed.value
    paper_items = tuple(items.items_of(paper_id))
    target_item = next((item for item in paper_items if item.order_no == order_no), None)
    if target_item is None:
        return _refuse(logger, request_id, started, "not_found")
    received = set(_numbers(facts, "received_pages"))
    needed = dependent_pages(target_item)
    if needed is None or any(page not in received for page in needed):
        return _refuse(
            logger,
            request_id,
            started,
            "intake_photo_required",
            "该题所在页面尚未收到真实作答影像，不能写入正式成绩",
        )
    pages = needed
    fact = _suggestion_for(facts, order_no)
    planned = plan_decision(
        action,
        verdict,
        fact,
        stale=fact is None and order_no in set(_numbers(facts, "stale_orders")),
        corrected_transcription=corrected_transcription,
        comment=comment,
    )
    if isinstance(planned, Err):
        return _refuse(logger, request_id, started, planned.code)
    identify = new_id or (lambda: uuid.uuid4().hex)
    incoming_id = "decision-" + identify()

    def work(view: object) -> Ok[tuple[TeacherDecision, bool, list[Fold]]] | Err:
        lives: dict[int, str] = {}
        for page in pages:
            found = _live_page(view, intake, paper_id, page)
            if not found:
                return Err(
                    "intake_photo_required",
                    "该题所在页面尚未收到真实作答影像，不能写入正式成绩",
                )
            lives[page] = found
        live = lives[target_item.page_no]
        current = view.current(paper_id, order_no)  # type: ignore[attr-defined]
        previous = tuple(view.item_rows(paper_id, order_no))  # type: ignore[attr-defined]
        incoming = _row_from_plan(
            incoming_id,
            paper_id,
            order_no,
            planned,
            actor_id,
            operation_key,
            live,
        )
        judged = judge_commit(
            current=current,
            previous=previous,
            incoming=incoming,
            expected_decision_id=expected_decision_id,
            expected_intake_id=expected_intake_id,
            live_intake_id=live,
        )
        if isinstance(judged, Err):
            return judged
        wrote = judged.decision_id == incoming.decision_id
        if wrote:
            view.insert(judged)  # type: ignore[attr-defined]
        was_wrong = wrote and current is not None and current.verdict in WRONG
        folds = _fold_rows(view, mistakes, paper, paper_items, (judged,), actor_id, wrote, was_wrong)
        return Ok((judged, wrote, folds))

    outcome = _locked(decisions, paper_id, work, logger, request_id, started)
    if isinstance(outcome, Err):
        return outcome
    row, wrote, folds = outcome.value
    if wrote:
        _audit(logger, request_id, started, actor_id, actor_role, row, action, planned.agrees)
    audit_folds(logger, request_id, started, actor_id, folds)
    return Ok(_decision_body(row))


def adopt_confident(
    *,
    paper_id: str,
    actor_id: str,
    actor_role: str,
    store: PracticeStore,
    auth: Authorizer,
    items: PracticeItems,
    decisions: object,
    facts: dict[str, object],
    logger: Logger,
    request_id: str,
    new_id: Callable[[], str] | None = None,
    expected_threshold: float | None = None,
    operation_key: str = "",
    preview_items: list[dict[str, object]] | None = None,
    intake: object | None = None,
    mistakes: object | None = None,
) -> Ok[dict[str, object]] | Err:
    """Adopt one exact preview. An empty preview writes nothing."""
    started = time.perf_counter()
    allowed = _paper(store, auth, paper_id, actor_id, actor_role, logger, request_id, started)
    if isinstance(allowed, Err):
        return allowed
    preview = list(preview_items or [])
    if not preview:
        return _refuse(logger, request_id, started, "batch_preview_required", "请先核对批量确认预览，再提交这一组题目")
    if expected_threshold is None or expected_threshold < 0 or expected_threshold > 1:
        return _refuse(logger, request_id, started, "validation_failed", "validation_failed")
    threshold = float(expected_threshold)
    paper_items = tuple(sorted(items.items_of(paper_id), key=lambda row: row.order_no))
    identify = new_id or (lambda: uuid.uuid4().hex)

    def work(view: object) -> Ok[tuple[list[int], list[tuple[TeacherDecision, bool]], list[Fold]]] | Err:
        def live_of(page_no: int) -> str:
            return _live_page(view, intake, paper_id, page_no)

        retry = _batch_retry(view, paper_id, actor_id, operation_key.strip(), preview, paper_items, live_of)
        if retry == "retry":
            orders = sorted(int(row["order_no"]) for row in preview)
            kept = tuple(view.current(paper_id, order_no) for order_no in orders)  # type: ignore[attr-defined]
            return Ok((orders, [], _fold_rows(view, mistakes, allowed.value, paper_items, kept, actor_id, False)))
        differences = _batch_differences(view, paper_id, paper_items, preview, facts, threshold, live_of)
        if differences:
            return Err(
                "batch_preview_changed",
                "预览之后卷面有变化，这一组没有写入",
                {"differences": differences},
            )
        prepared: list[tuple[TeacherDecision, bool]] = []
        for raw in sorted(preview, key=lambda row: int(row["order_no"])):
            order_no = int(raw["order_no"])
            fact = _suggestion_for(facts, order_no)
            planned = plan_decision("adopt", "", fact, stale=False, corrected_transcription="", comment="")
            if isinstance(planned, Err) or fact is None:
                return Err(
                    "batch_preview_changed",
                    "预览之后卷面有变化，这一组没有写入",
                    {"differences": [{"order_no": order_no, "reason": "suggestion_changed"}]},
                )
            prepared.append(
                (
                    _row_from_plan(
                        "decision-" + identify(),
                        paper_id,
                        order_no,
                        planned,
                        actor_id,
                        operation_key.strip(),
                        str(raw.get("intake_id") or ""),
                    ),
                    planned.agrees,
                )
            )
        for row, _agrees in prepared:
            view.insert(row)  # type: ignore[attr-defined]
        written = [row for row, _agrees in prepared]
        folds = _fold_rows(view, mistakes, allowed.value, paper_items, written, actor_id, True)
        return Ok(([row.order_no for row in written], prepared, folds))

    outcome = _locked(decisions, paper_id, work, logger, request_id, started)
    if isinstance(outcome, Err):
        return outcome
    orders, saved_rows, folds = outcome.value
    for row, agrees in saved_rows:
        _audit(logger, request_id, started, actor_id, actor_role, row, "adopt", agrees)
    audit_folds(logger, request_id, started, actor_id, folds)
    return Ok({"paper_id": paper_id, "order_nos": orders, "threshold": threshold})


def _locked(
    decisions: object,
    paper_id: str,
    work: Callable[[object], T],
    logger: Logger,
    request_id: str,
    started: float,
) -> T | Err:
    saved = read_store(
        lambda: decisions.locked_paper(paper_id, work),  # type: ignore[attr-defined]
        logger,
        request_id,
        _MODULE,
        started,
    )
    if isinstance(saved, Err):
        return saved
    result = saved.value
    if isinstance(result, Err):
        emit(
            logger,
            level="WARN",
            event="use_case_refused",
            request_id=request_id,
            module=_MODULE,
            outcome=result.code,
            started=started,
        )
        return result
    return result


def _row_from_plan(
    decision_id: str,
    paper_id: str,
    order_no: int,
    planned: PlannedDecision,
    actor_id: str,
    operation_key: str,
    evidence_intake_id: str,
) -> TeacherDecision:
    return TeacherDecision(
        decision_id=decision_id,
        paper_id=paper_id,
        order_no=order_no,
        verdict=planned.verdict,
        source=planned.source,
        decided_by=actor_id,
        decided_at=_now(),
        ai_run_id=planned.ai_run_id,
        ai_verdict=planned.ai_verdict,
        ai_confidence=planned.ai_confidence,
        corrected_transcription=planned.corrected_transcription,
        comment=planned.comment,
        operation_key=operation_key,
        evidence_intake_id=evidence_intake_id,
        needs_recheck=False,
    )


def _live_page(view: object, intake: object, paper_id: str, page_no: int) -> str:
    reader = getattr(view, "live_intake_id", None)
    if callable(reader):
        return str(reader(paper_id, page_no) or "")
    return _unlocked_intake(intake, paper_id, page_no)


def _unlocked_intake(intake: object, paper_id: str, page_no: int) -> str:
    if intake is None:
        return ""
    reader = getattr(intake, "current_unlocked", None)
    row = reader(paper_id, page_no) if callable(reader) else None
    if row is None or getattr(row, "archived_at", None) or getattr(row, "superseded_at", None):
        return ""
    return str(getattr(row, "intake_id", "") or "")


def _batch_retry(
    view: object,
    paper_id: str,
    actor_id: str,
    operation_key: str,
    preview: list[dict[str, object]],
    paper_items: tuple[PracticeItem, ...],
    live_of: Callable[[int], str],
) -> str:
    if not operation_key:
        return "fresh"
    pages = {item.order_no: item for item in paper_items}
    matched: list[tuple[dict[str, object], TeacherDecision, PracticeItem]] = []
    for raw in preview:
        order_no = int(raw["order_no"])
        item = pages.get(order_no)
        current = view.current(paper_id, order_no)  # type: ignore[attr-defined]
        if item is None or current is None:
            return "fresh"
        if current.operation_key != operation_key or current.decided_by != actor_id:
            return "fresh"
        matched.append((raw, current, item))
    for raw, current, item in matched:
        if current.needs_recheck or _photo_reason(item, raw, live_of):
            return "fresh"
        wanted = str(raw.get("intake_id") or "")
        if current.evidence_intake_id != wanted:
            return "fresh"
    return "retry" if matched else "fresh"


def _batch_differences(
    view: object,
    paper_id: str,
    paper_items: tuple[PracticeItem, ...],
    preview: list[dict[str, object]],
    facts: dict[str, object],
    threshold: float,
    live_of: Callable[[int], str],
) -> list[dict[str, object]]:
    orders = [int(raw["order_no"]) for raw in preview]
    if not orders or len(orders) != len(set(orders)) or any(order < 1 for order in orders):
        return [{"order_no": orders[0] if orders else 0, "reason": "set_changed"}]
    by_item = {item.order_no: item for item in paper_items}
    current_map: dict[int, TeacherDecision | None] = {}
    adoptable: set[int] = set()
    for item in paper_items:
        current = view.current(paper_id, item.order_no)  # type: ignore[attr-defined]
        current_map[item.order_no] = current
        fact = _suggestion_for(facts, item.order_no)
        if _can_adopt(item, fact, current, threshold, live_of):
            adoptable.add(item.order_no)
    differences: list[dict[str, object]] = []
    preview_set = set(orders)
    if preview_set != adoptable:
        for order_no in sorted(preview_set.symmetric_difference(adoptable)):
            differences.append({"order_no": order_no, "reason": "set_changed"})
    for raw in preview:
        order_no = int(raw["order_no"])
        item = by_item.get(order_no)
        if item is None:
            differences.append({"order_no": order_no, "reason": "set_changed"})
            continue
        photo = _photo_reason(item, raw, live_of)
        if photo:
            differences.append({"order_no": order_no, "reason": photo})
        fact = _suggestion_for(facts, order_no)
        if (
            fact is None
            or fact.run_id != str(raw.get("ai_run_id") or "")
            or fact.verdict != str(raw.get("verdict") or "")
            or fact.unreadable
            or not confident_local(fact, threshold)
        ):
            differences.append({"order_no": order_no, "reason": "suggestion_changed"})
        current = current_map.get(order_no)
        current_id = "" if current is None else current.decision_id
        expected_id = str(raw.get("expected_decision_id") or "")
        if current_id != expected_id or (current is not None and current.needs_recheck):
            differences.append({"order_no": order_no, "reason": "decision_changed"})
    return differences


def _pin_map(raw: object) -> dict[int, str] | None:
    if not isinstance(raw, list) or not raw:
        return None
    pins: dict[int, str] = {}
    for row in raw:
        if not isinstance(row, dict):
            return None
        try:
            page_no = int(row["page_no"])  # type: ignore[arg-type]
        except (KeyError, TypeError, ValueError):
            return None
        if page_no in pins:
            return None
        pins[page_no] = str(row.get("intake_id") or "")
    return pins


def _photo_reason(item: PracticeItem, raw: dict[str, object], live_of: Callable[[int], str]) -> str:
    """photo_missing, photo_changed, or an empty string when every dependent page still matches."""
    pages = dependent_pages(item)
    if pages is None or any(not live_of(page) for page in pages):
        return "photo_missing"
    if live_of(item.page_no) != str(raw.get("intake_id") or ""):
        return "photo_changed"
    pins = _pin_map(raw.get("page_intakes"))
    if len(pages) == 1 and pins is None:
        return ""
    if pins is None or set(pins) != set(pages) or any(live_of(page) != pins[page] for page in pages):
        return "photo_changed"
    return ""


def _can_adopt(
    item: PracticeItem,
    fact: SuggestionFact | None,
    current: TeacherDecision | None,
    threshold: float,
    live_of: Callable[[int], str],
) -> bool:
    if fact is None or fact.unreadable or not confident_local(fact, threshold) or current is not None:
        return False
    pages = dependent_pages(item)
    if pages is None:
        return False
    return all(bool(live_of(page)) for page in pages)


def _page_intakes(facts: dict[str, object]) -> dict[int, str]:
    found: dict[int, str] = {}
    for row in _rows(facts, "page_intakes"):
        found[int(row["page_no"])] = str(row.get("intake_id") or "")
    return found


def _item_has_photo(item: PracticeItem, page_intakes: dict[int, str]) -> bool:
    pages = dependent_pages(item)
    if pages is None:
        return bool(page_intakes.get(item.page_no))
    return all(bool(page_intakes.get(page)) for page in pages)


def _adopt_preview(
    paper_items: tuple[PracticeItem, ...],
    suggestions: dict[int, SuggestionFact],
    current: dict[int, TeacherDecision],
    page_intakes: dict[int, str],
    threshold: float,
) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for item in paper_items:
        fact = suggestions.get(item.order_no)
        decision = current.get(item.order_no)
        pages = dependent_pages(item)
        if fact is None or fact.unreadable or not confident_local(fact, threshold) or decision is not None:
            continue
        if pages is None or not all(page_intakes.get(page) for page in pages):
            continue
        rows.append(
            {
                "order_no": item.order_no,
                "intake_id": page_intakes.get(item.page_no, ""),
                "ai_run_id": fact.run_id,
                "verdict": fact.verdict,
                "expected_decision_id": "",
                "page_intakes": [
                    {"page_no": page, "intake_id": page_intakes.get(page, "")} for page in pages
                ],
            }
        )
    return rows


def _paper(
    store: PracticeStore,
    auth: Authorizer,
    paper_id: str,
    actor_id: str,
    actor_role: str,
    logger: Logger,
    request_id: str,
    started: float,
) -> Ok[object] | Err:
    if actor_role not in _ROLES:
        return _refuse(logger, request_id, started, "permission_denied")
    loaded = read_store(
        lambda: store.get_paper(paper_id),
        logger,
        request_id,
        _MODULE,
        started,
    )
    if isinstance(loaded, Err):
        return loaded
    paper = loaded.value
    if paper is None:
        return _refuse(logger, request_id, started, "not_found")
    if may_open_paper(auth, actor_role, actor_id, paper):
        return Ok(paper)
    return _refuse(logger, request_id, started, "permission_denied")


def _suggestion_for(facts: dict[str, object], order_no: int) -> SuggestionFact | None:
    for row in _rows(facts, "suggestions"):
        if int(row["order_no"]) == order_no:
            return _fact(row)
    return None


def _fact(row: dict[str, object]) -> SuggestionFact:
    return SuggestionFact(
        run_id=str(row["run_id"]),
        order_no=int(row["order_no"]),  # type: ignore[arg-type]
        transcription=str(row["transcription"]),
        confidence=float(row["confidence"]),  # type: ignore[arg-type]
        verdict=str(row["verdict"]),
        reason=str(row["reason"]),
        judged_by=str(row["judged_by"]),
        unreadable=bool(row["unreadable"]),
    )


def _rows(facts: dict[str, object], name: str) -> list[dict[str, object]]:
    raw = facts.get(name) or []
    if not isinstance(raw, list):
        return []
    return [row for row in raw if isinstance(row, dict)]


def _numbers(facts: dict[str, object], name: str) -> list[int]:
    raw = facts.get(name) or []
    if not isinstance(raw, list):
        return []
    return [int(item) for item in raw]


def _suggestion_body(fact: SuggestionFact, threshold: float) -> dict[str, object]:
    return {
        "run_id": fact.run_id,
        "transcription": fact.transcription,
        "confidence": fact.confidence,
        "verdict": fact.verdict,
        "reason": fact.reason,
        "judged_by": fact.judged_by,
        "unreadable": fact.unreadable,
        "needs_review": needs_review(fact.confidence, fact.unreadable, threshold),
    }


def _decision_body(row: TeacherDecision) -> dict[str, object]:
    return {
        "decision_id": row.decision_id,
        "verdict": row.verdict,
        "source": row.source,
        "decided_at": row.decided_at,
        "corrected_transcription": row.corrected_transcription,
        "comment": row.comment,
        "ai_verdict": row.ai_verdict,
        "ai_confidence": row.ai_confidence,
        "agrees": row.source == "adopted" or (row.source == "revised" and row.verdict == row.ai_verdict),
        "evidence_intake_id": row.evidence_intake_id,
        "needs_recheck": row.needs_recheck,
    }


def _audit(
    logger: Logger,
    request_id: str,
    started: float,
    actor_id: str,
    actor_role: str,
    row: TeacherDecision,
    action: str,
    agrees: bool,
) -> None:
    detail = json.dumps(
        {
            "paper_id": row.paper_id,
            "order_no": row.order_no,
            "action": action,
            "verdict": row.verdict,
            "agrees": agrees,
        },
        ensure_ascii=True,
        separators=(",", ":"),
    )
    emit(
        logger,
        level="INFO",
        event="teacher_decision_saved",
        request_id=request_id,
        module=_MODULE,
        outcome="ok",
        started=started,
        actor_user_id=actor_id,
        target_kind="teacher_decision",
        target_id=row.decision_id,
        audit=True,
        detail=detail,
        action="teacher_decision_saved",
        actor_role=actor_role,
    )


def _threshold() -> float:
    from backend.practice.api import current_review_threshold

    return current_review_threshold()


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _refuse(
    logger: Logger,
    request_id: str,
    started: float,
    code: str,
    message: str | None = None,
    extra: dict[str, object] | None = None,
) -> Err:
    emit(
        logger,
        level="WARN",
        event="use_case_refused",
        request_id=request_id,
        module=_MODULE,
        outcome=code,
        started=started,
    )
    return Err(code, code if message is None else message, extra)



def _fold_rows(
    view: object,
    mistakes: object | None,
    paper: object,
    items: tuple[PracticeItem, ...],
    rows: tuple[TeacherDecision, ...] | list[TeacherDecision],
    actor_id: str,
    wrote: bool,
    was_wrong: bool = False,
) -> list[Fold]:
    """The conclusion and its mistake are saved together, or neither is."""
    if mistakes is None:
        return []
    port = view.mistakes(mistakes)  # type: ignore[attr-defined]
    folds: list[Fold] = []
    for row in rows:
        if not wrote and already_folded(port, row):
            continue
        fold = fold_decision(port, paper, items, row, actor_id, was_wrong=was_wrong)
        if fold is not None:
            folds.append(fold)
    return folds
