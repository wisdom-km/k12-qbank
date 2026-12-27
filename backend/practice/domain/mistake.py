"""Mistake lifecycle. The first wrong verdict is never erased."""

from __future__ import annotations

from dataclasses import dataclass, replace

from backend.kernel.result import Err

WRONG = frozenset({"incorrect", "partial", "blank"})
CAUSES = frozenset({"concept", "method", "execution", "reading", "blank_unattempted", "unattributed"})
LIFECYCLE = frozenset(
    {
        "pending_correction",
        "corrected",
        "pending_verification",
        "mastered",
        "needs_consolidation",
        "interval_review",
        "reopened",
        "invalidated",
    }
)
CORRECTED_OR_LATER = frozenset(
    {
        "corrected",
        "pending_verification",
        "mastered",
        "needs_consolidation",
        "interval_review",
        "reopened",
    }
)
_MOVE_TO_CORRECTED = frozenset({"pending_correction", "reopened", "needs_consolidation", "corrected"})
_KEEP_ON_VERIFY = frozenset({"mastered", "interval_review"})
_TEXT_CAP = 4000
_MASTERY_REFUSED = "还不能确认掌握。请先用一道不同的新题完成独立验证，并由教师确认为正确。原题重做不算独立验证。"
_SAME_QUESTION = "原题重做不算独立验证。请选择一道不同的新题。"


@dataclass(frozen=True)
class MistakeRecord:
    mistake_id: str
    student_id: str
    subject_id: str
    source_paper_id: str
    source_order_no: int
    source_question_version_id: str
    source_decision_id: str
    first_verdict: str
    lifecycle_status: str = "pending_correction"
    cause_category: str = "unattributed"
    attributed_point_id: str = ""
    attributed_method_id: str = ""
    teacher_analysis: str = ""
    ai_explanation: str = ""
    correction_paper_id: str = ""
    correction_order_no: int = 0
    verification_paper_id: str = ""
    verification_order_no: int = 0
    verification_question_version_id: str = ""
    verification_confirmed_at: str = ""
    repeat_error_count: int = 0
    previous_mastery_status: str = ""
    mastered_by: str = ""
    mastered_at: str = ""
    created_at: str = ""
    updated_at: str = ""


@dataclass(frozen=True)
class MistakeEvent:
    event_id: str
    mistake_id: str
    event_type: str
    from_status: str = ""
    to_status: str = ""
    paper_id: str = ""
    order_no: int = 0
    question_version_id: str = ""
    decision_id: str = ""
    actor_user_id: str = ""
    note: str = ""
    occurred_at: str = ""


@dataclass(frozen=True)
class Step:
    record: MistakeRecord
    event_type: str = ""
    from_status: str = ""
    note: str = ""
    paper_id: str = ""
    order_no: int = 0
    question_version_id: str = ""
    decision_id: str = ""
    actor_user_id: str = ""
    insert: bool = False


def admits(verdict: str, needs_recheck: bool) -> bool:
    return (not needs_recheck) and verdict in WRONG


def verification_passed(record: MistakeRecord, decision: object | None) -> bool:
    """A different new question, confirmed correct, and not waiting for a new photo."""
    version = record.verification_question_version_id
    if not version or version == record.source_question_version_id or not record.verification_confirmed_at:
        return False
    if decision is None or bool(getattr(decision, "needs_recheck", False)):
        return False
    if str(getattr(decision, "voided_at", "") or ""):
        return False
    return str(getattr(decision, "verdict", "") or "") == "correct"


def summary(rows: list[MistakeRecord]) -> dict[str, object]:
    """Rates are null when the effective denominator is zero."""
    counts = {
        "pending_correction": 0,
        "corrected": 0,
        "pending_verification": 0,
        "mastered": 0,
        "needs_consolidation": 0,
        "interval_review": 0,
        "reopened": 0,
    }
    for row in rows:
        if row.lifecycle_status in counts:
            counts[row.lifecycle_status] += 1
    total = len(rows)
    corrected = sum(counts[name] for name in counts if name in CORRECTED_OR_LATER)
    verified = counts["mastered"] + counts["interval_review"]
    return {
        "total_mistakes": total,
        **counts,
        "correction_rate": None if total == 0 else round(corrected / total, 4),
        "verified_mastery_rate": None if total == 0 else round(verified / total, 4),
    }


def plan_source(
    existing: MistakeRecord | None,
    *,
    mistake_id: str,
    student_id: str,
    subject_id: str,
    paper_id: str,
    order_no: int,
    question_version_id: str,
    decision: object,
    actor_id: str,
    now: str,
) -> Step | None:
    verdict = str(getattr(decision, "verdict", "") or "")
    decision_id = str(getattr(decision, "decision_id", "") or "")
    if bool(getattr(decision, "needs_recheck", False)):
        return None
    if verdict == "correct":
        if existing is None or existing.lifecycle_status == "invalidated":
            return None
        return _step(
            replace(existing, source_decision_id=decision_id, lifecycle_status="invalidated", updated_at=now),
            "reverted_by_correction",
            existing.lifecycle_status,
            paper_id=paper_id,
            order_no=order_no,
            decision_id=decision_id,
            actor_id=actor_id,
        )
    if verdict not in WRONG:
        return None
    if existing is None:
        opened = MistakeRecord(
            mistake_id=mistake_id,
            student_id=student_id,
            subject_id=subject_id,
            source_paper_id=paper_id,
            source_order_no=order_no,
            source_question_version_id=question_version_id,
            source_decision_id=decision_id,
            first_verdict=verdict,
            created_at=str(getattr(decision, "decided_at", "") or "") or now,
            updated_at=now,
        )
        return _step(
            opened,
            "mistake_recorded",
            "",
            paper_id=paper_id,
            order_no=order_no,
            question_version_id=question_version_id,
            decision_id=decision_id,
            actor_id=actor_id,
            insert=True,
        )
    if existing.lifecycle_status == "invalidated":
        return _step(
            replace(
                existing,
                lifecycle_status="pending_correction",
                source_decision_id=decision_id,
                updated_at=now,
            ),
            "source_reconfirmed",
            "invalidated",
            paper_id=paper_id,
            order_no=order_no,
            decision_id=decision_id,
            actor_id=actor_id,
        )
    if existing.source_decision_id == decision_id:
        return None
    return _step(
        replace(existing, source_decision_id=decision_id, updated_at=now),
        "",
        existing.lifecycle_status,
        paper_id=paper_id,
        order_no=order_no,
        decision_id=decision_id,
        actor_id=actor_id,
    )


def plan_bound(
    record: MistakeRecord,
    kind: str,
    decision: object,
    question_version_id: str,
    actor_id: str,
    now: str,
    *,
    was_wrong: bool = False,
) -> Step | None:
    """was_wrong: this same answer was already judged wrong. Judging it again is not one more error."""
    if record.lifecycle_status == "invalidated" or bool(getattr(decision, "needs_recheck", False)):
        return None
    verdict = str(getattr(decision, "verdict", "") or "")
    decision_id = str(getattr(decision, "decision_id", "") or "")
    paper_id = str(getattr(decision, "paper_id", "") or "")
    order_no = int(getattr(decision, "order_no", 0) or 0)
    if was_wrong and verdict in WRONG:
        return None
    if was_wrong and verdict == "correct":
        record = replace(record, repeat_error_count=max(0, record.repeat_error_count - 1))
    if kind == "correction":
        return _correction_grade(record, verdict, decision_id, paper_id, order_no, actor_id, now)
    if kind == "verification":
        return _verification_grade(
            record, verdict, decision_id, paper_id, order_no, question_version_id, actor_id, now
        )
    return None


def plan_analysis(
    record: MistakeRecord,
    cause: str,
    point_id: str,
    method_id: str,
    analysis: str,
    actor_id: str,
    now: str,
) -> Step | Err:
    if cause not in CAUSES:
        return Err("validation_failed", "错因类别无效")
    if len(analysis) > _TEXT_CAP:
        return Err("note_too_long", "分析文字过长")
    return _step(
        replace(
            record,
            cause_category=cause,
            attributed_point_id=point_id,
            attributed_method_id=method_id,
            teacher_analysis=analysis,
            updated_at=now,
        ),
        "analysis_saved",
        record.lifecycle_status,
        note=cause,
        actor_id=actor_id,
    )


def plan_ai(record: MistakeRecord, text: str, actor_id: str, now: str) -> Step | Err:
    """Write the AI field only. Teacher analysis, cause, and status stay put."""
    if len(text) > _TEXT_CAP:
        return Err("note_too_long", "note_too_long")
    return _step(
        replace(record, ai_explanation=text, updated_at=now),
        "ai_explanation_saved",
        record.lifecycle_status,
        actor_id=actor_id,
    )


def plan_issue_correction(record: MistakeRecord, paper_id: str, order_no: int, actor_id: str, now: str) -> Step | Err:
    if record.lifecycle_status == "invalidated":
        return Err("invalid_action", "这道错题已撤销，不能再发放订正卷。")
    return _step(
        replace(record, correction_paper_id=paper_id, correction_order_no=order_no, updated_at=now),
        "correction_issued",
        record.lifecycle_status,
        paper_id=paper_id,
        order_no=order_no,
        question_version_id=record.source_question_version_id,
        actor_id=actor_id,
    )


def plan_issue_verification(
    record: MistakeRecord,
    paper_id: str,
    order_no: int,
    question_version_id: str,
    actor_id: str,
    now: str,
) -> Step | Err:
    if record.lifecycle_status == "invalidated":
        return Err("invalid_action", "这道错题已撤销，不能再发放验证卷。")
    if question_version_id == record.source_question_version_id:
        return Err("same_question_not_verification", _SAME_QUESTION)
    return _step(
        replace(
            record,
            verification_paper_id=paper_id,
            verification_order_no=order_no,
            verification_question_version_id=question_version_id,
            verification_confirmed_at="",
            lifecycle_status="pending_verification",
            updated_at=now,
        ),
        "verification_issued",
        record.lifecycle_status,
        paper_id=paper_id,
        order_no=order_no,
        question_version_id=question_version_id,
        actor_id=actor_id,
    )


def plan_withdraw(record: MistakeRecord, paper_id: str, before: str, actor_id: str, now: str) -> Step | None:
    """The correction or verification paper was deleted unused. The mistake waits for a new one again.

    before is the status the mistake had when that verification paper was issued.
    """
    status = record.lifecycle_status
    if record.verification_paper_id == paper_id:
        freed = replace(
            record,
            verification_paper_id="",
            verification_order_no=0,
            verification_question_version_id="",
            verification_confirmed_at="",
            lifecycle_status=(before or "pending_correction") if status == "pending_verification" else status,
            updated_at=now,
        )
    elif record.correction_paper_id == paper_id:
        freed = replace(record, correction_paper_id="", correction_order_no=0, updated_at=now)
    else:
        return None
    return _step(freed, "paper_withdrawn", status, paper_id=paper_id, actor_id=actor_id)


def plan_mastery(
    record: MistakeRecord,
    action: str,
    note: str,
    actor_id: str,
    now: str,
    verified: bool,
) -> Step | Err:
    if record.lifecycle_status == "invalidated":
        return Err("invalid_action", "这道错题已撤销，不能再判定掌握。")
    if len(note) > _TEXT_CAP:
        return Err("note_too_long", "note_too_long")
    if action == "mastered":
        if not verified:
            return Err("independent_verification_required", _MASTERY_REFUSED)
        return _step(
            replace(record, lifecycle_status="mastered", mastered_by=actor_id, mastered_at=now, updated_at=now),
            "mastery_set",
            record.lifecycle_status,
            note=note,
            actor_id=actor_id,
        )
    if action == "interval_review":
        if record.lifecycle_status != "mastered" and not verified:
            return Err(
                "independent_verification_required",
                "还不能标记间隔检查。请先完成独立验证，或当前已处于已掌握。",
            )
        return _step(
            replace(record, lifecycle_status="interval_review", updated_at=now),
            "mastery_set",
            record.lifecycle_status,
            note=note,
            actor_id=actor_id,
        )
    if action == "needs_consolidation":
        return _step(
            replace(record, lifecycle_status="needs_consolidation", updated_at=now),
            "mastery_set",
            record.lifecycle_status,
            note=note,
            actor_id=actor_id,
        )
    return Err("validation_failed", "action 应为 mastered、needs_consolidation 或 interval_review")


def _correction_grade(
    record: MistakeRecord,
    verdict: str,
    decision_id: str,
    paper_id: str,
    order_no: int,
    actor_id: str,
    now: str,
) -> Step | None:
    if verdict == "correct":
        if record.lifecycle_status not in _MOVE_TO_CORRECTED:
            return None
        return _step(
            replace(record, lifecycle_status="corrected", updated_at=now),
            "correction_confirmed",
            record.lifecycle_status,
            paper_id=paper_id,
            order_no=order_no,
            decision_id=decision_id,
            actor_id=actor_id,
        )
    if verdict not in WRONG:
        return None
    status = "pending_correction" if record.lifecycle_status == "corrected" else record.lifecycle_status
    return _step(
        replace(record, lifecycle_status=status, repeat_error_count=record.repeat_error_count + 1, updated_at=now),
        "repeat_error",
        record.lifecycle_status,
        paper_id=paper_id,
        order_no=order_no,
        decision_id=decision_id,
        actor_id=actor_id,
    )


def _verification_grade(
    record: MistakeRecord,
    verdict: str,
    decision_id: str,
    paper_id: str,
    order_no: int,
    question_version_id: str,
    actor_id: str,
    now: str,
) -> Step | None:
    if verdict == "correct":
        status = record.lifecycle_status if record.lifecycle_status in _KEEP_ON_VERIFY else "pending_verification"
        return _step(
            replace(record, lifecycle_status=status, verification_confirmed_at=now, updated_at=now),
            "verification_confirmed",
            record.lifecycle_status,
            paper_id=paper_id,
            order_no=order_no,
            question_version_id=question_version_id,
            decision_id=decision_id,
            actor_id=actor_id,
        )
    if verdict not in WRONG:
        return None
    previous = record.previous_mastery_status
    status = "needs_consolidation"
    if record.lifecycle_status in _KEEP_ON_VERIFY:
        previous = "mastered"
        status = "reopened"
    return _step(
        replace(
            record,
            lifecycle_status=status,
            previous_mastery_status=previous,
            repeat_error_count=record.repeat_error_count + 1,
            verification_confirmed_at="",
            updated_at=now,
        ),
        "repeat_error",
        record.lifecycle_status,
        paper_id=paper_id,
        order_no=order_no,
        question_version_id=question_version_id,
        decision_id=decision_id,
        actor_id=actor_id,
    )


def _step(
    record: MistakeRecord,
    event_type: str,
    from_status: str,
    *,
    note: str = "",
    paper_id: str = "",
    order_no: int = 0,
    question_version_id: str = "",
    decision_id: str = "",
    actor_id: str = "",
    insert: bool = False,
) -> Step:
    return Step(
        record=record,
        event_type=event_type,
        from_status=from_status,
        note=note,
        paper_id=paper_id,
        order_no=order_no,
        question_version_id=question_version_id,
        decision_id=decision_id,
        actor_user_id=actor_id,
        insert=insert,
    )
