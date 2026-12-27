"""Resume a batch by operation key. A failed student does not drop earlier papers."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Sequence

from backend.kernel.result import Err, Ok

_KEPT = "succeeded"


def resume_batch(
    *,
    store: object,
    teacher_id: str,
    operation_key: str,
    intent_digest: str,
    student_ids: Sequence[str],
    open_student: Callable[[str, str], Ok[object] | Err],
    load_opened: Callable[[str], object | None],
    find_issued: Callable[[str, str], str] | None = None,
) -> Ok[dict[str, object]] | Err:
    """find_issued names the paper this batch already gave a student when a stop came before the note of it."""
    def work(session: object) -> Ok[dict[str, object]] | Err:
        header = session.header()  # type: ignore[attr-defined]
        resumed = header is not None
        if header is None:
            batch_id = uuid.uuid4().hex
            session.save_header(intent_digest, batch_id, "pending")  # type: ignore[attr-defined]
        elif str(header["intent_digest"]) != intent_digest:
            return Err("batch_intent_conflict", "this operation key already belongs to a different batch")
        else:
            batch_id = str(header["batch_id"])
        prior = {str(row["student_id"]): row for row in session.items()}  # type: ignore[attr-defined]
        results: list[dict[str, object]] = []
        for student_id in student_ids:
            row = prior.get(student_id)
            if row is not None and str(row["status"]) == _KEPT and str(row["paper_id"]):
                opened = load_opened(str(row["paper_id"]))
                if opened is not None:
                    results.append(_kept(student_id, str(row["paper_id"]), opened))
                    continue
            issued = find_issued(student_id, batch_id) if resumed and find_issued is not None else ""
            opened = load_opened(issued) if issued else None
            if opened is not None:
                session.save_item(student_id, _KEPT, issued, "", "")  # type: ignore[attr-defined]
                results.append(_kept(student_id, issued, opened))
                continue
            outcome = _open(open_student, student_id, batch_id)
            if isinstance(outcome, Err):
                code, message = _safe(outcome.code, outcome.message, student_id)
                session.save_item(student_id, "failed", "", code, message)  # type: ignore[attr-defined]
                results.append(_failed(student_id, code, message))
                continue
            paper_id = str(outcome.value.paper.paper_id)  # type: ignore[attr-defined]
            session.save_item(student_id, _KEPT, paper_id, "", "")  # type: ignore[attr-defined]
            results.append(_kept(student_id, paper_id, outcome.value))
        status = _status(results)
        session.save_header(intent_digest, batch_id, status)  # type: ignore[attr-defined]
        return Ok(_payload(operation_key, batch_id, status, results))

    return store.run(teacher_id, operation_key, work)  # type: ignore[attr-defined, no-any-return]


def issue_once(
    store: object,
    *,
    actor_id: str,
    operation_key: str,
    intent_digest: str,
    student_id: str,
    issue: Callable[[], Ok[dict[str, object]] | Err],
    replay: Callable[[str], Ok[dict[str, object]] | Err],
) -> Ok[dict[str, object]] | Err:
    """One paper for one key. A second click waits for the first, then gets the same paper."""
    def work(session: object) -> Ok[dict[str, object]] | Err:
        header = session.header()  # type: ignore[attr-defined]
        if header is not None and str(header["intent_digest"]) != intent_digest:
            return Err("batch_intent_conflict", "this operation key already belongs to a different batch")
        batch_id = uuid.uuid4().hex if header is None else str(header["batch_id"])
        for row in session.items() if header is not None else []:  # type: ignore[attr-defined]
            if str(row["status"]) == _KEPT and str(row["paper_id"]):
                return replay(str(row["paper_id"]))
        session.save_header(intent_digest, batch_id, "pending")  # type: ignore[attr-defined]
        outcome = issue()
        if isinstance(outcome, Err):
            session.save_header(intent_digest, batch_id, "failed")  # type: ignore[attr-defined]
            return outcome
        paper_id = str(outcome.value["paper"].paper.paper_id)  # type: ignore[attr-defined]
        session.save_item(student_id, _KEPT, paper_id, "", "")  # type: ignore[attr-defined]
        session.save_header(intent_digest, batch_id, "completed")  # type: ignore[attr-defined]
        return outcome

    return store.run(actor_id, "mistake:" + operation_key, work)  # type: ignore[attr-defined, no-any-return]


def read_saved_batch(
    store: object,
    teacher_id: str,
    operation_key: str,
    load_opened: Callable[[str], object | None],
) -> dict[str, object] | None:
    def work(session: object) -> dict[str, object] | None:
        header = session.header()  # type: ignore[attr-defined]
        if header is None:
            return None
        results: list[dict[str, object]] = []
        for row in session.items():  # type: ignore[attr-defined]
            student_id = str(row["student_id"])
            paper_id = str(row["paper_id"] or "")
            if str(row["status"]) == _KEPT and paper_id:
                opened = load_opened(paper_id)
                if opened is not None:
                    results.append(_kept(student_id, paper_id, opened))
                    continue
            if str(row["status"]) == _KEPT:
                results.append(_failed(student_id, "paper_not_found", "the paper does not exist"))
            else:
                results.append(_failed(student_id, str(row["error_code"] or ""), str(row["error_message"] or "")))
        status = _status(results) if results else str(header["status"])
        return _payload(operation_key, str(header["batch_id"]), status, results)

    return store.run(teacher_id, operation_key, work)  # type: ignore[attr-defined, no-any-return]


def _open(open_student: Callable[[str, str], Ok[object] | Err], student_id: str, batch_id: str) -> Ok[object] | Err:
    try:
        return open_student(student_id, batch_id)
    except Exception:
        return Err("store_failed", "the store failed")


def _kept(student_id: str, paper_id: str, opened: object | None) -> dict[str, object]:
    return {
        "student_id": student_id,
        "status": _KEPT,
        "paper_id": paper_id,
        "error_code": "",
        "error_message": "",
        "opened": opened,
    }


def _failed(student_id: str, code: str, message: str) -> dict[str, object]:
    return {
        "student_id": student_id,
        "status": "failed",
        "paper_id": "",
        "error_code": code,
        "error_message": message,
        "opened": None,
    }


def _status(results: list[dict[str, object]]) -> str:
    if results and all(row["status"] == _KEPT for row in results):
        return "completed"
    if results and all(row["status"] == "failed" for row in results):
        return "failed"
    return "partial_failed"


def _payload(operation_key: str, batch_id: str, status: str, results: list[dict[str, object]]) -> dict[str, object]:
    return {
        "operation_key": operation_key,
        "batch_id": batch_id,
        "status": status,
        "results": results,
    }


def _safe(code: str, message: str, student_id: str) -> tuple[str, str]:
    text = (message or "").replace(student_id, "")
    for word in ("学号", "姓名"):
        text = text.replace(word, "")
    text = " ".join(text.split())[:160]
    if not text:
        text = "the store failed"
    return code or "store_failed", text
